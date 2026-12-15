"""Durable build workers; the local scheduler owns Maven containment."""
import fcntl
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import hashlib
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import threading
import time
import xml.etree.ElementTree as ET

from .config import atomic_json, child, digest
from .frontend import ARTIFACT, collect
from .notify import deliver
from .runtime import Runtime
from .snapshot import source_patch
from .store import Store


def own_tree(path,uid,gid):
    os.chown(path,uid,gid,follow_symlinks=False)
    for directory, subdirs, files in os.walk(path,followlinks=False):
        for name in subdirs+files:
            os.chown(Path(directory)/name,uid,gid,follow_symlinks=False)


class Worker:
    def __init__(self,config):
        self.config=config
        self.max_concurrent_builds=config.get('max_concurrent_builds',1)
        if type(self.max_concurrent_builds) is not int or not 1 <= self.max_concurrent_builds <= 2:
            raise ValueError('max_concurrent_builds must be 1 or 2')
        self.store=Store(config['state_dir'])
        self.root=Path(config['state_dir'])
        self.runtime=Runtime(config)

    def execute(self,row):
        runtime=Runtime(self.config)
        job=row['id']; spec=json.loads(row['spec'])
        directory=self.root/'jobs'/job
        directory.mkdir(parents=True,exist_ok=True,mode=0o750)
        workspace=directory/'workspace'
        source=self.root/'snapshots'/spec['snapshot']['digest']
        account=pwd.getpwnam(self.config['build_user'])
        telemetry_parent=Path('/run/sstack-remote-progress')
        telemetry_parent.mkdir(mode=0o750,exist_ok=True)
        os.chown(telemetry_parent,0,account.pw_gid)
        os.chown(directory,0,account.pw_gid)
        shutil.copytree(source,workspace,symlinks=True)
        own_tree(workspace,account.pw_uid,account.pw_gid)
        # Repository-root discovery must work in the isolated snapshot. Never
        # copy the caller's Git history, remotes, hooks, or credentials.
        subprocess.run(['/usr/bin/git','-c','init.templateDir=','init','--quiet',str(workspace)],
                       env={'PATH':'/usr/bin:/bin','HOME':account.pw_dir,
                            'GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_NOSYSTEM':'1'},
                       user=account.pw_uid,group=account.pw_gid,umask=0o077,
                       stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
        telemetry=Path('/run/sstack-remote-progress')/job
        telemetry.mkdir(mode=0o700,parents=True)
        os.chown(telemetry,account.pw_uid,account.pw_gid)
        profile=self.config['toolchains'][spec['toolchain']]
        env={'PATH':profile['path'],'HOME':account.pw_dir,'LANG':'C.UTF-8',
             'JAVA_HOME':profile['java_home'],'DOCKER_HOST':self.config['docker_host'],
             'TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE':'/run/sstack-build-docker/docker.sock',
             'SSTACK_MAVEN_WORKER':'1','MAVEN_SKIP_RC':'1',
             'MAVEN_SCHEDULER_PROGRESS_FILE':str(telemetry/'progress.json'),
             **profile.get('environment',{}),**spec.get('environment',{}),
             'TESTCONTAINERS_RYUK_DISABLED':'false'}
        argv=['/usr/bin/nice','-n',str(spec['nice']),'/usr/local/bin/maven-schedule','run','--',*spec['argv']]
        log=directory/'maven.log'
        fd=os.open(log,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600); os.close(fd)
        started=None; reason=None; process=None
        metrics={}
        try:
            runtime.verify()
            runtime.open_peak()
            with log.open('wb') as output:
                process=subprocess.Popen(argv,cwd=child(workspace,spec['cwd']),env=env,
                                         stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,
                                         user=account.pw_uid,group=account.pw_gid,
                                         extra_groups=os.getgrouplist(account.pw_name,account.pw_gid),
                                         umask=spec['umask'])
                while process.poll() is None:
                    status=self.store.get(row['owner'],job)
                    try:
                        active=json.loads((telemetry/'progress.json').read_text()).get('state')=='running'
                    except (OSError,ValueError):
                        active=False
                    if active and started is None:
                        started=time.monotonic()
                        self.store.state(job,'running')
                    with self.store.transaction() as db:
                        db.execute('UPDATE jobs SET updated=? WHERE id=?',(time.time(),job))
                    if status['cancelled']:
                        reason='cancelled'
                    elif started is None and time.time()>=row['deadline']:
                        reason='queue_timed_out'
                    elif started is not None and time.monotonic()-started>=self.config.get('runtime_seconds',5400):
                        reason='runtime_timed_out'
                    elif log.stat().st_size>64*1024*1024:
                        reason='failed'
                    elif shutil.disk_usage(self.root).free < self.config.get('runtime_free_bytes',4*1024**3):
                        reason='failed'
                    if reason:
                        runtime.stop_process(process); break
                    runtime.inspect_containers()
                    sample=runtime.measure()
                    metrics['build_peak_bytes']=max(metrics.get('build_peak_bytes',0),sample['build_peak_bytes'])
                    metrics['build_limit_bytes']=sample['build_limit_bytes']
                    metrics['host_minimum_available_bytes']=min(metrics.get('host_minimum_available_bytes',sample['host_available_bytes']),sample['host_available_bytes'])
                    if sample['host_available_bytes']<2*1024**3:
                        reason='failed'; runtime.stop_process(process); break
                    time.sleep(1)
                code=process.wait()
            self.store.state(job,'cleaning')
            sample=runtime.measure()
            metrics['build_peak_bytes']=max(metrics.get('build_peak_bytes',0),sample['build_peak_bytes'])
            metrics['build_limit_bytes']=sample['build_limit_bytes']
            if self.store.get(row['owner'],job)['cancelled']:
                reason='cancelled'
            changed,patch=source_patch(source,workspace,spec['snapshot'])
            (directory/'source.patch').write_text(patch)
            (directory/'source.patch').chmod(0o600)
            artifacts={'maven.log':hashlib.sha256(log.read_bytes()).hexdigest(),
                       'source.patch':hashlib.sha256((directory/'source.patch').read_bytes()).hexdigest()}
            counts={'tests':0,'failures':0,'errors':0,'skipped':0}
            for pattern in ('**/target/surefire-reports/*.xml','**/target/failsafe-reports/*.xml','**/target/site/jacoco*/jacoco.xml'):
                for path in workspace.glob(pattern):
                    relative=str(path.relative_to(workspace))
                    path=child(workspace,relative)
                    if path.is_symlink() or not path.is_file() or path.stat().st_size>16*1024*1024:
                        raise ValueError('unsafe or oversized report')
                    target=child(directory,'reports/'+relative)
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(path,target)
                    target.chmod(0o600)
                    artifacts[str(target.relative_to(directory))]=hashlib.sha256(target.read_bytes()).hexdigest()
                    if 'surefire-reports' in relative or 'failsafe-reports' in relative:
                        for suite in ET.parse(target).getroot().iter('testsuite'):
                            for key in counts:
                                counts[key]+=int(suite.get(key,'0'))
            outcome=reason or ('failed' if code else 'source_changes_required' if changed else 'passed')
            if outcome == 'passed' and collect(workspace, directory / ARTIFACT):
                artifacts[ARTIFACT] = hashlib.sha256((directory / ARTIFACT).read_bytes()).hexdigest()
            release=Path(profile['java_home'])/'release'
            toolchain={'profile':profile,'java_release_sha256':hashlib.sha256(release.read_bytes()).hexdigest(),
                       'maven_launcher_sha256':hashlib.sha256(Path(shutil.which('mvn',path=profile['path'])).read_bytes()).hexdigest()}
            result={'returncode':code,'source_changes':changed,'snapshot':spec['snapshot']['digest'],
                    'command_sha256':digest({'argv':spec['argv'],'environment':spec.get('environment',{})}),'toolchain_sha256':digest(toolchain),
                    'cleanup_verified':False,'artifacts':artifacts,'resources':metrics,'test_counts':counts,'finished_at':time.time()}
            return outcome,result
        except Exception as exc:
            if process is not None and process.poll() is None:
                try: runtime.stop_process(process)
                except Exception: pass
            # Do not expose exception contents that can contain environment data.
            return 'failed', {'error_type':type(exc).__name__,
                              'reason':str(exc)[:200] if isinstance(exc,ValueError) else 'execution or artifact processing failed',
                              'cleanup_verified':False,'returncode':None,
                              'artifacts':{'maven.log':hashlib.sha256(log.read_bytes()).hexdigest()} if log.exists() else {}}
        finally:
            runtime.close_peak()
            shutil.rmtree(telemetry,ignore_errors=True)

    def _execute_safely(self,row):
        try:
            return self.execute(row)
        except Exception as exc:
            return 'failed', {'error_type':type(exc).__name__,
                              'reason':'execution setup failed','cleanup_verified':False,
                              'returncode':None,'artifacts':{}}

    def _finish_batch(self,completed):
        cleaned=True
        try:
            deadline=time.monotonic()+30
            while True:
                try:
                    self.runtime.clean()
                    break
                except (ValueError,OSError,subprocess.SubprocessError):
                    if time.monotonic()>=deadline: raise
                    time.sleep(1)
        except Exception:
            cleaned=False
        for row,state,result in completed:
            result['cleanup_verified']=cleaned
            if not cleaned:
                state='cleanup_blocked'
            if result.get('artifacts'):
                atomic_json(self.root/'jobs'/row['id']/'result.json',result)
            self.store.state(row['id'],state,result)
        if not cleaned:
            raise RuntimeError('idle worker cleanup could not be verified; refusing more jobs')

    def run(self,stop=None):
        stop=stop or threading.Event()
        with (self.root/'worker.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            recovered=self.store.recover()
            try:
                deadline=time.monotonic()+30
                while True:
                    try:
                        self.runtime.clean(); break
                    except (ValueError,OSError,subprocess.SubprocessError):
                        if time.monotonic()>=deadline: raise
                        time.sleep(1)
            except Exception:
                for row in recovered:
                    self.store.state(row['id'],'cleanup_blocked',{'cleanup_verified':False,'returncode':None})
                raise RuntimeError('startup cleanup could not be verified; refusing jobs')
            else:
                for row in recovered:
                    self.store.state(row['id'],'interrupted',{'cleanup_verified':True,'returncode':None})
            completed=[]
            with ThreadPoolExecutor(max_workers=self.max_concurrent_builds) as pool:
                active={}
                while not stop.is_set() or active:
                    while not stop.is_set() and len(active)<self.max_concurrent_builds:
                        row=self.store.claim(self.max_concurrent_builds)
                        if not row: break
                        if not active and not completed:
                            self.runtime.verify()
                            self.runtime.reset_peak()
                        active[pool.submit(self._execute_safely,row)]=row
                    if active:
                        done,_=wait(active,timeout=1,return_when=FIRST_COMPLETED)
                        for future in done:
                            row=active.pop(future)
                            state,result=future.result()
                            completed.append((row,state,result))
                        continue
                    if completed:
                        self._finish_batch(completed)
                        completed=[]
                        continue
                    stop.wait(1)
            if completed:
                self._finish_batch(completed)
