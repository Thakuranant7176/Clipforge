"""Inventory the actual packaged dependencies. Run with the staged Python interpreter."""
import importlib.metadata as meta
import json,os,shutil,subprocess,sys,tomllib
from pathlib import Path
from hashlib import sha256

root=Path(__file__).resolve().parents[1]
engine=Path(sys.argv[1]).resolve()
out=engine/'Notices'
out.mkdir(exist_ok=True)
items=[]
def record(kind,name,version,license,paths=()):
    files=[]
    for path in paths:
        if not path.is_file() or path.is_symlink():continue
        dest=out/'licenses'/(sha256(path.read_bytes()).hexdigest()+'.txt')
        dest.parent.mkdir(exist_ok=True)
        if not dest.exists():shutil.copyfile(path,dest)
        files.append(str(dest.relative_to(out)))
    items.append(dict(kind=kind,name=name,version=version,license=license or 'Check upstream',files=files))

for d in sorted(meta.distributions(path=[str(engine/'python/lib/python3.12/site-packages')]),key=lambda x:x.name.lower()):
    field=d.metadata.get('License-Expression') or d.metadata.get('License')
    if not field:field=' / '.join(c.split(' :: ')[-1] for c in d.metadata.get_all('Classifier',[]) if c.startswith('License'))
    record('Python',d.name,d.version,field if len(field)<300 else 'See installed license file',
           (d.locate_file(p) for p in d.files or () if '.dist-info' in str(p) and p.name.lower().startswith(('license','copying','notice'))))
desktop=root/'desktop'
for name in json.loads((desktop/'package.json').read_text())['dependencies']:
    folder=desktop/'node_modules'/name
    d=json.loads((folder/'package.json').read_text())
    record('JavaScript',name,d.get('version'),d.get('license'),folder.glob('LICENSE*'))
for path in (desktop/'node_modules/.pnpm').glob('scheduler@*/node_modules/scheduler'):
    d=json.loads((path/'package.json').read_text())
    record('JavaScript','scheduler',d['version'],d['license'],path.glob('LICENSE*'))
cargo=Path(os.environ.get('CARGO_HOME',Path.home()/'.cargo'))
if not (cargo/'registry/src').is_dir():cargo=Path.home()/'Library/Application Support/ClipForge/runtime/cargo'
for package in tomllib.loads((desktop/'src-tauri/Cargo.lock').read_text())['package']:
    if 'source' not in package:continue
    name,version=package['name'],package['version']
    crate=next((cargo/'registry/src').glob('*/'+name+'-'+version),None)
    if not crate:
        record('Cargo lockfile',name,version,None)
        continue
    d=tomllib.loads((crate/'Cargo.toml').read_text())['package']
    record('Cargo lockfile',name,version,d.get('license'),[p for p in crate.iterdir() if p.name.upper().startswith(('LICENSE','COPYING','NOTICE'))])
for binary in ['ffmpeg','ffprobe']:
    p=engine/'runtime/bin'/binary
    info=subprocess.check_output([str(p),'-L'],stderr=subprocess.STDOUT)
    (out/(binary+'.txt')).write_bytes(info)
record('Native','node',subprocess.check_output([str(engine/'runtime/node/bin/node'),'-v'],text=True).strip(),'See Node LICENSE',[engine/'runtime/node/LICENSE'])
(out/'inventory.json').write_text(json.dumps(items,indent=2))
shutil.copyfile(root/'packaging/THIRD_PARTY.md',out/'README.md')
print('Dependency inventory:',len(items),'entries,',sum(1 for x in items if not x['files']),'without extracted license files')
