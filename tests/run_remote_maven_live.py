#!/usr/bin/env python3
"""Opt-in restart, timeout and source-patch tests on an idle build VPS.

Temporarily pauses ordinary admission. Uses root SSH only for configuration and
service control; every Maven command still runs as the isolated build account.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from remote_maven.client import call
from remote_maven.config import atomic_json, load
from remote_maven.store import TERMINAL


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True,type=Path)
    parser.add_argument('--admin-key',required=True,type=Path)
    parser.add_argument('--fixture',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--allow-disruptive-tests',action='store_true')
    args=parser.parse_args()
    if not args.allow_disruptive_tests or not (args.fixture/'.sstack-live-fixture').exists():
        parser.error('requires an explicitly marked disposable fixture and --allow-disruptive-tests')
    normal=load(args.config)
    config={**normal,'thread_callbacks':{},'ssh':{**normal['ssh'],'user':'root','identity_file':str(args.admin_key)}}
    target='root@'+normal['ssh']['host']
    def admin(code):
        result=subprocess.run(['ssh','-T','-i',str(args.admin_key),'-p',str(normal['ssh'].get('port',22)),
                               '-o','BatchMode=yes',target,'python3 -'],input=code,text=True,
                              capture_output=True,timeout=120)
        if result.returncode:
            raise RuntimeError('VPS administration failed: '+result.stderr[-1500:])
        return result.stdout

    def wait_for(job,states,seconds=120):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            value=call(config,{'action':'status','job':job})
            if value['state'] in states: return value
            if value['state'] in TERMINAL | {'cleanup_blocked'}:
                raise AssertionError('Unexpected job state '+value['state'])
            time.sleep(1)
        raise TimeoutError('Job did not reach '+str(states))

    backup='/etc/sstack/remote-maven.validation-backup.json'
    saved=False; jobs=[]; evidence={}
    with tempfile.TemporaryDirectory(prefix='sstack-live-') as temp:
        temp=Path(temp)
        private=temp/'client.json'; atomic_json(private,config)
        slow=temp/'slow'; shutil.copytree(args.fixture,slow)
        test=slow/'src/test/java/ProofTest.java'
        test.write_text(test.read_text().replace('Thread.sleep(15000)','Thread.sleep(60000)'))
        def submit(folder,goal='test'):
            env=dict(os.environ); env.pop('SSTACK_MAVEN_CALLBACK',None)
            process=subprocess.run([sys.executable,str(ROOT/'remote_maven/entry.py'),'--config',str(private),
                                    'submit','--',goal,'-B','-ntp'],cwd=folder,env=env,
                                   capture_output=True,text=True,timeout=180)
            if process.returncode: raise RuntimeError(process.stderr[-1000:])
            job=json.loads(process.stdout)['job']; jobs.append(job); return job
        try:
            print('Pausing ordinary submissions and verifying an idle queue.',flush=True)
            admin('''from pathlib import Path
import json,sqlite3,subprocess
p=Path('/etc/sstack/remote-maven.json'); backup=Path('''+repr(backup)+''')
if backup.exists(): raise SystemExit('Validation backup exists; recover it first')
c=sqlite3.connect('/var/lib/sstack-remote-maven/jobs.sqlite3')
c.execute("INSERT INTO settings VALUES('accepting','0') ON CONFLICT(key) DO UPDATE SET value='0'"); c.commit()
if c.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','preparing','running','cleaning','cleanup_blocked')").fetchone()[0]:
 c.execute("UPDATE settings SET value='1' WHERE key='accepting'"); c.commit(); raise SystemExit('Queue must be idle')
backup.write_bytes(p.read_bytes()); backup.chmod(0o600)
config=json.loads(p.read_text()); config['submit_uids']=[0]
p.write_text(json.dumps(config)); p.chmod(0o600)
subprocess.run(['systemctl','restart','remote-maven.service'],check=True,timeout=60)
''')
            saved=True
            first=submit(slow)
            second=submit(args.fixture,'compile')
            wait_for(first,{'running'})
            print('Restarting control service during an owned active test.',flush=True)
            admin("import subprocess; subprocess.run(['systemctl','restart','remote-maven.service'],check=True,timeout=60)")
            evidence['interruption']=wait_for(first,{'interrupted'})
            evidence['queued_after_restart']=wait_for(second,{'passed'})

            def limits(runtime,queue):
                admin('''from pathlib import Path
import json,subprocess,sqlite3
c=sqlite3.connect('/var/lib/sstack-remote-maven/jobs.sqlite3')
if c.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','preparing','running','cleaning','cleanup_blocked')").fetchone()[0]: raise SystemExit('Not idle')
p=Path('/etc/sstack/remote-maven.json'); value=json.loads(p.read_text())
value.update(runtime_seconds='''+str(runtime)+''',queue_seconds='''+str(queue)+''')
p.write_text(json.dumps(value)); p.chmod(0o600)
subprocess.run(['systemctl','restart','remote-maven.service'],check=True,timeout=60)
''')
            limits(2,120)
            job=submit(slow)
            evidence['runtime_timeout']=wait_for(job,{'runtime_timed_out'})
            limits(120,2)
            job=submit(slow)
            evidence['queue_timeout']=wait_for(job,{'queue_timed_out'})
            limits(120,120)
            patch=temp/'patch'; shutil.copytree(args.fixture,patch)
            test=patch/'src/test/java/ProofTest.java'
            test.write_text(test.read_text().replace('Thread.sleep(15000);',
                'java.nio.file.Files.writeString(java.nio.file.Path.of("src/main/java/Proof.java"), "class Proof { int answer() { return 43; } }\\n");'))
            job=submit(patch)
            evidence['source_patch']=wait_for(job,{'source_changes_required'})
            assert evidence['source_patch']['result']['returncode']==0
            assert 'src/main/java/Proof.java' in evidence['source_patch']['result']['source_changes']
        finally:
            if saved:
                for job in jobs:
                    try:
                        value=call(config,{'action':'status','job':job})
                        if value['state'] not in TERMINAL:
                            call(config,{'action':'cancel','job':job})
                            wait_for(job,TERMINAL,seconds=90)
                    except Exception:
                        pass
                admin('''from pathlib import Path
import subprocess,sqlite3
p=Path('/etc/sstack/remote-maven.json'); backup=Path('''+repr(backup)+''')
p.write_bytes(backup.read_bytes()); p.chmod(0o600)
c=sqlite3.connect('/var/lib/sstack-remote-maven/jobs.sqlite3')
c.execute("UPDATE settings SET value='1' WHERE key='accepting'"); c.commit()
subprocess.run(['systemctl','restart','remote-maven.service'],check=True,timeout=60)
backup.unlink()
''')
            atomic_json(args.output,evidence)
    call(normal,{'action':'list'})
    print('Live restart, queue survival, runtime timeout, queue timeout and source-patch gates passed.',flush=True)


if __name__=='__main__':
    main()
