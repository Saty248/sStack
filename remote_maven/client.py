"""SSH transport, global Maven routing and reconnectable observation."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import threading
import uuid

from . import protocol
from .bridge import classify, effective, project, reactor_argv, remote_argv, supported_launcher
from .config import CLIENT_PATH, DEFAULT_REACTOR_THREADS, atomic_json, digest, load
from .frontend import ARTIFACT, restore
from .snapshot import capture, git, manifest, source_names
from .store import TERMINAL
from .config import identifier
from maven_scheduler.client import current_umask


def ssh(config):
    target=config['ssh']
    return ['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=15','-o','ServerAliveInterval=15',
            '-o','ServerAliveCountMax=3','-i',str(Path(target['identity_file']).expanduser()),
            '-p',str(target.get('port',22)),target['user']+'@'+target['host'],
            '/usr/local/bin/sstack-maven-rpc']


class TransportError(ValueError):
    """An interrupted SSH exchange, whose remote outcome may be unknown."""


def call(config, request, upload=None, download=None):
    # The remote command is fixed. Request values travel only over standard input.
    with tempfile.TemporaryFile() as errors:
        proc=subprocess.Popen(ssh(config),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors)
        deadline=config.get('transfer_timeout',180) if upload or download else config.get('response_timeout',30)
        timer=threading.Timer(deadline,proc.kill)
        timer.daemon=True; timer.start()
        try:
            protocol.send(proc.stdin,request)
            if upload:
                with Path(upload).open('rb') as source:
                    protocol.copy_exact(source,proc.stdin,request['size'])
            proc.stdin.close()
            try:
                value=protocol.receive(proc.stdout)
            except (ValueError, OSError) as exc:
                raise TransportError('SSH response interrupted or invalid') from exc
            if 'error' in value:
                raise ValueError(value['error'])
            if download:
                fd,name=tempfile.mkstemp(dir=Path(download).parent)
                try:
                    with os.fdopen(fd,'wb') as out:
                        try:
                            protocol.copy_exact(proc.stdout,out,value['size'])
                        except (ValueError, OSError) as exc:
                            raise TransportError('SSH artifact transfer interrupted') from exc
                        out.flush(); os.fsync(out.fileno())
                    if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=value['sha256']:
                        raise ValueError('downloaded artifact hash mismatch')
                    os.replace(name,download)
                finally:
                    if os.path.exists(name): os.unlink(name)
            if proc.wait(timeout=30):
                raise TransportError('SSH RPC failed; reconnect using the same request/job identity')
            return value
        except (BrokenPipeError, ConnectionError, subprocess.TimeoutExpired) as exc:
            proc.kill(); proc.wait()
            raise TransportError('SSH transport interrupted') from exc
        except BaseException:
            proc.kill(); proc.wait()
            raise
        finally:
            timer.cancel()
            for stream in (proc.stdin,proc.stdout):
                try:
                    stream.close()
                except OSError:
                    pass


def rpc():
    request=protocol.receive(sys.stdin.buffer)
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
        sock.settimeout(180)
        sock.connect('/run/sstack-remote-maven/control.sock')
        with sock.makefile('rwb') as stream:
            protocol.send(stream,request)
            if request.get('action')=='submit':
                protocol.copy_exact(sys.stdin.buffer,stream,request['size']); stream.flush()
            response=protocol.receive(stream)
            protocol.send(sys.stdout.buffer,response)
            if request.get('action')=='artifact' and 'error' not in response:
                protocol.copy_exact(stream,sys.stdout.buffer,response['size'])
                sys.stdout.buffer.flush()


def progress(config, job, status):
    state=status['state']
    value={'state':state,'request_id':job,'observed_at':time.time(),
           'elapsed_seconds':max(0,time.time()-status['created'])}
    if state=='queued':
        value['wait_reason']='another_build'
    if status.get('wait_reason'):
        value['wait_reason']=status['wait_reason']
    if status.get('remaining_seconds') is not None:
        value['remaining_seconds']=status['remaining_seconds']
    for variable in ('SSTACK_MAVEN_PROGRESS_FILE','MAVEN_SCHEDULER_PROGRESS_FILE'):
        if os.environ.get(variable):
            atomic_json(Path(os.environ[variable]),value)
    print(f"remote Maven: {job[:12]} {state}; position={status.get('position')}; elapsed={value['elapsed_seconds']:.0f}s",file=sys.stderr,flush=True)
    try:
        with open('/dev/tty','w') as terminal:
            if not sys.stderr.isatty():
                terminal.write(f"remote Maven: {job[:12]} {state}; elapsed={value['elapsed_seconds']:.0f}s\n")
    except OSError:
        pass


def retry_call(config, request, *, upload=None, download=None):
    delay = 1
    while True:
        try:
            kwargs = {}
            if upload is not None:
                kwargs['upload'] = upload
            if download is not None:
                kwargs['download'] = download
            return call(config, request, **kwargs)
        except TransportError:
            job = request.get('job') or request.get('spec', {}).get('request_id', '')
            print(f'remote Maven: connection interrupted for {job[:12]}; retrying in {delay}s',
                  file=sys.stderr, flush=True)
            for variable in ('SSTACK_MAVEN_PROGRESS_FILE', 'MAVEN_SCHEDULER_PROGRESS_FILE'):
                if os.environ.get(variable):
                    atomic_json(Path(os.environ[variable]), {'state':'unresponsive',
                                'request_id':job, 'observed_at':time.time()})
            time.sleep(delay)
            delay = min(delay * 2, 30)


@contextmanager
def observer_lock(config, job):
    identifier(job)
    host = config['ssh']
    key = digest({'host':host['host'], 'port':host.get('port',22), 'user':host['user'], 'job':job})
    directory = Path.home()/'.local/state/sstack/remote-maven/observers'
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (directory/(key+'.lock')).open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('another observer is already watching this remote job') from exc
        yield


def wait(config,job,root=None,snapshot=None):
    with observer_lock(config, job):
        return _wait(config, job, root, snapshot)


def _wait(config,job,root=None,snapshot=None):
    cursor=0
    while True:
        status=retry_call(config,{'action':'status','job':job})
        if snapshot is not None and status.get('snapshot') != snapshot['digest']:
            raise ValueError('remote job snapshot does not match the saved submission')
        logs=retry_call(config,{'action':'logs','job':job,'position':cursor})
        sys.stdout.write(logs['text']); sys.stdout.flush(); cursor=logs['position']
        progress(config,job,status)
        if status['state'] in TERMINAL | {'cleanup_blocked'}:
            directory=Path.home()/'.local/state/sstack/remote-maven'/job
            atomic_json(directory/'result.json',status)
            result=status.get('result') or {}
            if 'maven.log' in result.get('artifacts',{}):
                # Download the final log on one SSH stream instead of opening
                # one connection for each chunk of a verbose test suite.
                path=directory/'maven.log'
                retry_call(config,{'action':'artifact','job':job,'name':'maven.log'},download=path)
                with path.open('rb') as full_log:
                    full_log.seek(cursor)
                    while part:=full_log.read(65536):
                        sys.stdout.write(part.decode(errors='replace'))
                sys.stdout.flush()
            else:
                while logs['text']:
                    logs=retry_call(config,{'action':'logs','job':job,'position':cursor})
                    sys.stdout.write(logs['text']); sys.stdout.flush(); cursor=logs['position']
            receipts=os.environ.get('SSTACK_MAVEN_RECEIPTS_FILE')
            if receipts:
                with open(receipts,'a') as output:
                    output.write(json.dumps(status)+'\n'); output.flush(); os.fsync(output.fileno())
            if root and manifest(root,source_names(root))!=snapshot:
                print('Source changed since submission; remote result cannot approve the current workspace.',file=sys.stderr)
                return 1
            if result.get('source_changes'):
                retry_call(config,{'action':'artifact','job':job,'name':'source.patch'},download=directory/'source.patch')
                print('Review returned source changes at '+str(directory/'source.patch'),file=sys.stderr)
            if status['state']=='passed':
                if os.environ.get('SSTACK_MAVEN_RESTORE_VAADIN') == '1':
                    if root is None or snapshot is None:
                        raise ValueError('Vaadin restoration requires the original attached submission')
                    expected = result.get('artifacts', {}).get(ARTIFACT)
                    if not expected:
                        raise ValueError('successful build did not provide generated Vaadin frontend artifacts')
                    path = directory / ARTIFACT
                    retry_call(config, {'action':'artifact','job':job,'name':ARTIFACT}, download=path)
                    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                        raise ValueError('generated frontend artifact differs from result manifest')
                    restore(root, path, snapshot)
                return 0
            code=result.get('returncode')
            return code if type(code) is int and 0<code<=255 else 124 if 'timed_out' in status['state'] else 1
        time.sleep(config.get('observe_seconds',5))


def run(config,argv,launcher,detach=False):
    match=project(config,Path.cwd())
    if not match:
        raise ValueError('current repository is not registered for remote Maven')
    root,repository=match
    supported_launcher(launcher,root,config.get('maven_version','3.9.12'))
    args=effective(argv,os.environ)
    if classify(args)!='remote':
        raise ValueError('this invocation is local formatting or diagnostics')
    args=reactor_argv(remote_argv(args,root,Path.cwd()),config.get('reactor_threads',DEFAULT_REACTOR_THREADS))
    allowed=set(config.get('forward_environment',[]))
    known={'MAVEN_OPTS','JAVA_TOOL_OPTIONS','JDK_JAVA_OPTIONS','TZ'}
    if allowed-known:
        raise ValueError('only approved JVM option variables and TZ can be forwarded')
    if any(os.environ.get(k) and k not in allowed for k in known-{'TZ'}):
        raise ValueError('local JVM options require an explicit forwarding rule or remote toolchain profile')
    environment={k:os.environ[k] for k in allowed if k in os.environ}
    request_id=uuid.uuid4().hex
    directory=Path.home()/'.local/state/sstack/remote-maven/submissions'/request_id
    directory.mkdir(parents=True,mode=0o700)
    archive=directory/'source.tar.gz'
    snap=capture(root,archive)
    spec={'version':1,'request_id':request_id,'repository':repository,
          'check_key':digest({'argv':args,'cwd':str(Path.cwd().relative_to(root))}),'snapshot':snap,'argv':['mvn',*args],
          'cwd':str(Path.cwd().relative_to(root)) or '.',
          'toolchain':config['toolchain'],'head':os.fsdecode(git(root,'rev-parse','HEAD')).strip(),
          'task':os.environ.get('SSTACK_MAVEN_TASK') or (digest({'thread':os.environ['T3CODE_THREAD_ID'],'workspace':str(root)}) if os.environ.get('T3CODE_THREAD_ID') else None),
          'nice':os.getpriority(os.PRIO_PROCESS,0), 'umask':current_umask(),
          'callback':os.environ.get('SSTACK_MAVEN_CALLBACK') or None,
          'launcher':hashlib.sha256(Path(launcher).resolve().read_bytes()).hexdigest() if launcher else 'explicit-client'}
    if environment:
        spec['environment']=environment
    request={'action':'submit','spec':spec,'size':archive.stat().st_size}
    atomic_json(directory/'request.json',request)
    atomic_json(directory/'observer.json', {'root':str(root), 'snapshot':snap,
                'restore_vaadin':os.environ.get('SSTACK_MAVEN_RESTORE_VAADIN') == '1'})
    # Preserve the request and archive until acceptance is known. A failed
    # transport is retried through `resubmit` with this exact request ID.
    print('Submission recovery directory: '+str(directory),file=sys.stderr,flush=True)
    result=retry_call(config,request,upload=archive)
    atomic_json(directory/'accepted.json',result)
    print('Remote Maven job: '+result['job'],file=sys.stderr,flush=True)
    archive.unlink()
    if detach:
        print(json.dumps(result)); return 0
    return wait(config,result['job'],root,snap)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=Path(os.environ.get('SSTACK_MAVEN_CONFIG',CLIENT_PATH)))
    commands=parser.add_subparsers(dest='command',required=True)
    for name in ('classify','run','submit'):
        p=commands.add_parser(name); p.add_argument('--launcher'); p.add_argument('argv',nargs=argparse.REMAINDER)
    commands.add_parser('rpc'); commands.add_parser('list'); commands.add_parser('doctor')
    p=commands.add_parser('bind'); p.add_argument('--thread',required=True); p.add_argument('--url-file',required=True,type=Path)
    p=commands.add_parser('resubmit'); p.add_argument('directory',type=Path)
    for name in ('status','result','logs','wait','cancel'):
        p=commands.add_parser(name); p.add_argument('job')
        if name == 'wait':
            p.add_argument('--submission', type=Path, help='original submission recovery directory')
    p=commands.add_parser('artifact'); p.add_argument('job'); p.add_argument('name'); p.add_argument('destination',type=Path)
    args=parser.parse_args(argv)
    try:
        if args.command=='rpc':
            rpc(); return 0
        config=load(args.config)
        if args.command in {'classify','run','submit'}:
            values=args.argv[1:] if args.argv[:1]==['--'] else args.argv
            if args.command=='classify':
                print(classify(effective(values,os.environ)) if project(config,Path.cwd()) else 'local'); return 0
            return run(config,values,args.launcher,args.command=='submit')
        if args.command=='doctor':
            if os.environ.get('MAVEN_SKIP_RC'):
                raise ValueError('MAVEN_SKIP_RC bypasses the global bridge')
            print(json.dumps(call(config,{'action':'list'}),indent=2)); return 0
        if args.command=='bind':
            url=args.url_file.read_text().strip()
            result=call(config,{'action':'callback','name':args.thread,'url':url})
            config.setdefault('thread_callbacks',{})[args.thread]=args.thread
            atomic_json(args.config,config)
            print('Callback bound to the originating T3 thread.'); return 0
        if args.command=='wait':
            if args.submission:
                saved=json.loads((args.submission/'observer.json').read_text())
                accepted=json.loads((args.submission/'accepted.json').read_text())
                if accepted['job'] != args.job:
                    raise ValueError('submission does not match the requested job')
                if saved['restore_vaadin']:
                    os.environ['SSTACK_MAVEN_RESTORE_VAADIN']='1'
                else:
                    os.environ.pop('SSTACK_MAVEN_RESTORE_VAADIN', None)
                return wait(config,args.job,Path(saved['root']),saved['snapshot'])
            return wait(config,args.job)
        if args.command=='resubmit':
            request=json.loads((args.directory/'request.json').read_text())
            result=retry_call(config,request,upload=args.directory/'source.tar.gz')
            atomic_json(args.directory/'accepted.json',result)
        else:
            request={'action':args.command}
            if hasattr(args,'job'): request['job']=args.job
            if args.command=='artifact': request['name']=args.name
            result=call(config,request,download=args.destination if args.command=='artifact' else None)
        print(json.dumps(result,indent=2)); return 0
    except KeyboardInterrupt:
        print('Observer detached. Accepted remote jobs continue; use explicit cancel to stop one.',file=sys.stderr); return 130
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as exc:
        print('remote Maven: '+str(exc),file=sys.stderr); return 1


if __name__=='__main__':
    raise SystemExit(main())
