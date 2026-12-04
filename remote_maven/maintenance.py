"""Remove expired, unreferenced job artifacts. Dry-run unless --apply is given."""
import argparse
import json
import os
from pathlib import Path
import shutil
import time

from .config import SERVER_PATH, load, snapshot_lock
from .store import Store, TERMINAL


def collect(store,days=14,apply=False):
    cutoff=time.time()-days*86400
    removed=[]
    with snapshot_lock(store.root):
        with store.transaction() as db:
            rows=db.execute('''SELECT j.* FROM jobs j LEFT JOIN notifications n ON n.job=j.id
                WHERE j.updated<? AND COALESCE(n.delivered,1)=1''',(cutoff,)).fetchall()
            for row in rows:
                result=json.loads(row['result']) if row['result'] else {}
                if row['state'] not in TERMINAL:
                    continue
                if result.get('artifacts_expired') and not (store.root/'jobs'/row['id']).exists():
                    continue
                removed.append(row['id'])
                if apply:
                    result['artifacts_expired']=True
                    db.execute('UPDATE jobs SET result=? WHERE id=?',(json.dumps(result),row['id']))
            referenced={json.loads(row['spec'])['snapshot']['digest'] for row in db.execute('SELECT spec,result,state FROM jobs')
                        if row['state'] not in TERMINAL or not (json.loads(row['result']).get('artifacts_expired') if row['result'] else False)}
        if apply:
            for job in removed:
                directory=store.root/'jobs'/job
                if directory.exists(): shutil.rmtree(directory)
            for path in (store.root/'snapshots').iterdir():
                if path.is_dir() and path.name not in referenced:
                    shutil.rmtree(path)
    return removed


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=SERVER_PATH)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--apply',action='store_true')
    mode.add_argument('--pause',action='store_true')
    mode.add_argument('--resume',action='store_true')
    args=parser.parse_args()
    config=load(args.config)
    store=Store(config['state_dir'])
    if args.pause or args.resume:
        if os.geteuid()!=0: raise SystemExit('maintenance admission changes require root')
        with store.transaction() as db:
            db.execute("INSERT INTO settings VALUES('accepting',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",('1' if args.resume else '0',))
        print(json.dumps({'accepting':not args.pause}))
    else:
        print(json.dumps({'apply':args.apply,'expired_jobs':collect(store,apply=args.apply)},indent=2))
