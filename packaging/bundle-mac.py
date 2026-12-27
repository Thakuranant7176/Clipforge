"""Build a private Apple Silicon distribution from the prepared local runtime.
Run after tauri build --bundles app. No user data, model cache or preferences.
"""
import argparse, json, os, platform, shutil, subprocess, sys
from pathlib import Path

repo=Path(__file__).resolve().parents[1]
support=Path.home()/'Library/Application Support/ClipForge'
runtime=support/'runtime'
parser=argparse.ArgumentParser()
parser.add_argument('output',type=Path)
parser.add_argument('--prepare',action='store_true')
parser.add_argument('--zip',action='store_true')
args=parser.parse_args()
out=args.output.resolve()
out.mkdir(parents=True,exist_ok=True)
stage=out/'Engine'
def run(*cmd):
    subprocess.run([str(c) for c in cmd],check=True)
def copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(src,dst)
def copy_tree(src,dst):
    shutil.copytree(src,dst,symlinks=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.pyo','*.log','.DS_Store','direct_url.json','.git','.pytest_cache','*.egg-link','*.tmp'))
if platform.machine()!='arm64' or sys.platform!='darwin':
    raise SystemExit('An Apple Silicon build machine is required')
if not stage.exists():
    temp=out/'Engine.incoming'
    py=(runtime/'pythons/cpython-3.12-macos-aarch64-none').resolve()
    copy(py/'bin/python3.12',temp/'python/bin/python3.12')
    copy_tree(py/'lib',temp/'python/lib')
    dest=temp/'python/lib/python3.12/site-packages'
    if dest.exists():shutil.rmtree(dest)
    copy_tree(support/'ai-sidecar/.venv/lib/python3.12/site-packages',dest)
    for binary in ['bin/ffmpeg','bin/ffprobe','node/bin/node','node/LICENSE']:
        copy(runtime/binary,temp/'runtime'/binary)
    for f in temp.rglob('*'):
        if f.is_symlink() and (os.path.isabs(os.readlink(f)) or not f.resolve().is_relative_to(temp)):
            raise RuntimeError('Non-portable dependency '+str(f))
    (temp/'packages.txt').write_text('\n'.join(sorted(d.name for d in dest.glob('*.dist-info')))+'\n')
    temp.rename(stage)
if args.prepare:sys.exit()
app=out/'ClipForge.app'
if app.exists():raise SystemExit('Choose a fresh destination or move the previous build out first.')
run('ditto',repo/'desktop/src-tauri/target/release/bundle/macos/ClipForge.app',app)
inside=app/'Contents/Resources/Engine'
run('cp','-cR',stage,inside)
run(inside/'python/bin/python3.12','-I','-B',repo/'packaging/notices.py',inside)
service=inside/'ai-sidecar'
for path in [*(repo/'ai-sidecar').glob('*.py'),repo/'ai-sidecar/model_manifest.json']:
    copy(path,service/path.name)
copy_tree(repo/'ai-sidecar/models',service/'models')
copy_tree(repo/'desktop/src/assets/fonts',service/'fonts')
run('codesign','--force','--deep','--sign','-',app)
run('codesign','--verify','--deep','--strict',app)
if args.zip:
    run('ditto','-c','-k','--norsrc','--keepParent',app,out/'ClipForge-Mac-arm64.zip')
print(app)
