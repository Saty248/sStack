"""Retry notification delivery without retrying a build."""
import json
import time
import urllib.request

from . import VERSION


def deliver(store):
    now=time.time()
    with store.transaction() as db:
        rows=[dict(row) for row in db.execute('''SELECT n.*,j.owner,j.state,j.spec FROM notifications n
            JOIN jobs j ON n.job=j.id WHERE n.delivered=0 AND n.due<=? LIMIT 10''',(now,))]
    for row in rows:
        spec=json.loads(row['spec'])
        callback=spec.get('callback')
        with store.transaction() as db:
            saved=db.execute('SELECT url FROM callbacks WHERE owner=? AND name=?',(row['owner'],callback)).fetchone() if callback else None
        if not saved:
            if callback:
                continue
            with store.transaction() as db:
                db.execute('UPDATE notifications SET delivered=1 WHERE job=?',(row['job'],))
            continue
        payload=json.dumps({'job_id':row['job'],'event_id':row['job']+':'+row['state'],
                            'state':row['state'],'snapshot_digest':spec['snapshot']['digest']}).encode()
        try:
            request=urllib.request.Request(saved['url'],data=payload,
                headers={'Content-Type':'application/json','User-Agent':f'sStack-Remote-Maven/{VERSION}'},method='POST')
            with urllib.request.urlopen(request,timeout=10) as response:
                if not 200<=response.status<300:
                    raise ValueError('callback not accepted')
            with store.transaction() as db:
                db.execute('UPDATE notifications SET delivered=1,attempts=attempts+1 WHERE job=?',(row['job'],))
        except Exception:
            # Never include the bearer URL in diagnostics or retry state.
            with store.transaction() as db:
                db.execute('UPDATE notifications SET attempts=attempts+1,due=? WHERE job=?',
                           (now+min(3600,5*2**min(row['attempts'],10)),row['job']))
