"""One-shot macOS update for a private build. Run with Python OUTSIDE either bundle.

Wait for natural exit, never stop or launch anything. The previous app replaces
the staging copy on success. No persistent installer, login item or network.
"""
import argparse
import ctypes
import os
from pathlib import Path
import plistlib
import re
import sqlite3
import subprocess
import time
from contextlib import closing


def identity(path):
    identifiers={'ClipForge.app':'com.clipforge.desktop',
                 'ClipForge Account.app':'com.clipforge.desktop.account'}
    if path.is_symlink() or path.name not in identifiers or path.stat().st_uid!=os.getuid():
        raise RuntimeError('Expected a user-owned ClipForge app')
    info=plistlib.loads((path/'Contents/Info.plist').read_bytes())
    if info['CFBundleIdentifier']!=identifiers[path.name]:
        raise RuntimeError('Unexpected bundle identity')
    details=subprocess.check_output(['/usr/bin/codesign','-dvvv',path],stderr=subprocess.STDOUT,text=True)
    signature=re.search(r'^CDHash=([a-f0-9]+)$',details,re.M)
    if signature is None:raise RuntimeError('Missing signature')
    version=tuple(map(int,info['CFBundleShortVersionString'].split('.')))
    return path.stat().st_ino,signature.group(1),version


def running(*apps):
    commands=subprocess.check_output(['/bin/ps','-axo','comm='],text=True,errors='replace').splitlines()
    paths=tuple(str(app)+'/Contents/' for app in apps)
    return any(command.strip().startswith(paths) for command in commands)


def busy(database, *, allow_paused=False):
    with closing(sqlite3.connect(database.absolute().as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        # For an explicit checkpoint update, leave queued rows in place. A
        # running source still owns its slot until the scheduler saves it.
        db.execute('BEGIN')
        paused=allow_paused and db.execute('SELECT 1 FROM night_control WHERE id=1 AND deadline=0').fetchone()
        for table,states in [('night_sources',('running','waiting') if paused else ('running','waiting','queued')),
                             ('pipeline_jobs',('queued','running','retrying')),
                             ('social_deliveries',('sending','checking','uploading','processing',
                                                   'ig_sending','ig_processing','ig_polling','ig_publishing'))]:
            if db.execute(f"SELECT 1 FROM {table} WHERE state IN ({','.join('?' for _ in states)}) LIMIT 1",states).fetchone():
                return True
        # A future scheduled delivery stays in SQLite across an idle update.
        columns={r[1] for r in db.execute('PRAGMA table_info(social_deliveries)')}
        pending="SELECT 1 FROM social_deliveries WHERE state IN ('queued','ig_queued')"
        if 'due' in columns:
            return bool(db.execute(pending+' AND coalesce(due,0)<=? LIMIT 1',(time.time(),)).fetchone())
        return bool(db.execute(pending+' LIMIT 1').fetchone())


def install(current,incoming,database,seconds,*,allow_paused=False):
    if current.name!=incoming.name:
        raise RuntimeError('Cannot switch ClipForge editions during an update')
    apps=(current,incoming)
    before=tuple(map(identity,apps))
    if before[0][2]>=before[1][2] or current.stat().st_dev!=incoming.stat().st_dev:
        raise RuntimeError('Need a newer signed build on the same volume')
    deadline=time.monotonic()+seconds
    print('Prepared',before[1][2], 'waiting for idle and natural exit',flush=True)
    while True:
        while running(*apps) or busy(database,allow_paused=allow_paused):
            if time.monotonic()>=deadline:raise RuntimeError('Still busy. Both apps unchanged.')
            time.sleep(min(5,seconds))
        if seconds:time.sleep(2)
        for app in apps:
            subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',app],check=True)
        if tuple(map(identity,apps))!=before:
            raise RuntimeError('Application changed. Both apps unchanged.')
        if not busy(database,allow_paused=allow_paused) and not running(*apps):break
        if time.monotonic()>=deadline:raise RuntimeError('Work restarted. Both apps unchanged.')
    # Same-volume atomic exchange. There is never a missing application path.
    swap=ctypes.CDLL(None,use_errno=True).renamex_np
    swap.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint]
    swap.restype=ctypes.c_int
    if swap(os.fsencode(current),os.fsencode(incoming),0x00000002):
        err=ctypes.get_errno()
        raise OSError(err,os.strerror(err))
    if tuple(map(identity,apps))!=before[::-1]:raise RuntimeError('Verify app identities manually')
    print('Installed',current,'previous build retained at',incoming,flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ('installed','staged','database'):
        cli.add_argument(name,type=Path)
    cli.add_argument('--wait',type=int,default=0,help='Maximum seconds to wait for idle and natural exit')
    cli.add_argument('--allow-paused',action='store_true',help='Permit a saved, paused source queue after all workers stop')
    args=cli.parse_args()
    if not 0<=args.wait<=86400:cli.error('Use 0 to 86400 seconds.')
    install(args.installed.absolute(),args.staged.absolute(),args.database,args.wait,allow_paused=args.allow_paused)
