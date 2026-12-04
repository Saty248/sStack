"""Authenticated host-local control plane reached through a fixed SSH entry."""
import os
from pathlib import Path
import shutil
import socket
import socketserver
import struct
import tempfile
import threading
import time
import json
from urllib.parse import urlsplit

from . import protocol
from .config import child, digest, identifier, snapshot_lock
from .snapshot import extract
from .store import Store


def validate(spec):
    required={'version','request_id','repository','check_key','snapshot','argv','cwd','toolchain','head','task','nice','umask','callback','launcher'}
    if not required <= set(spec) or set(spec)-required-{'environment'} or spec['version'] != 1:
        raise ValueError('unsupported job specification')
    environment=spec.get('environment',{})
    if not isinstance(environment,dict) or set(environment)-{'MAVEN_OPTS','JAVA_TOOL_OPTIONS','JDK_JAVA_OPTIONS','TZ'} or any(not isinstance(v,str) or '\0' in v or len(v)>16384 for v in environment.values()):
        raise ValueError('unsupported forwarded environment')
    identifier(spec['request_id'])
    if spec['task'] is not None:
        identifier(spec['task'])
    identifier(spec['toolchain'])
    if not isinstance(spec['repository'],str) or len(spec['repository']) > 512:
        raise ValueError('invalid repository identity')
    if not isinstance(spec['check_key'],str) or len(spec['check_key']) > 128:
        raise ValueError('invalid check identity')
    if (not isinstance(spec['argv'],list) or not spec['argv'] or spec['argv'][0] != 'mvn'
            or any(not isinstance(v,str) or '\0' in v for v in spec['argv'])):
        raise ValueError('invalid Maven argv')
    if type(spec['nice']) is not int or not -20 <= spec['nice'] <= 19 or type(spec['umask']) is not int or not 0 <= spec['umask'] <= 0o777:
        raise ValueError('invalid process settings')
    if not isinstance(spec['snapshot'],dict) or digest(spec['snapshot']['files']) != spec['snapshot']['digest']:
        raise ValueError('invalid snapshot manifest')
    child('/snapshot',spec['cwd'])


class Control:
    def __init__(self, config):
        self.config=config
        self.root=Path(config['state_dir'])
        self.store=Store(self.root)
        (self.root/'snapshots').mkdir(exist_ok=True)

    def handle(self, owner, request, stream, output):
        action=request.get('action')
        if action=='submit':
            if shutil.disk_usage(self.root).free < self.config.get('minimum_free_bytes',10*1024**3):
                raise ValueError('build storage reserve reached; no job was accepted')
            spec=request['spec']
            validate(spec)
            if spec['repository'] not in self.config['repositories'] or spec['toolchain'] not in self.config['toolchains']:
                raise ValueError('repository or toolchain is not registered on this host')
            if spec['callback'] is not None:
                with self.store.transaction() as db:
                    if not db.execute('SELECT 1 FROM callbacks WHERE owner=? AND name=?',(owner,spec['callback'])).fetchone():
                        raise ValueError('callback association not registered')
            with tempfile.TemporaryDirectory(dir=self.root,prefix='upload-') as tmp:
                archive=Path(tmp)/'source.tar.gz'
                with archive.open('wb') as file:
                    protocol.copy_exact(stream,file,request['size'])
                    file.flush(); os.fsync(file.fileno())
                source=Path(tmp)/'source'
                extract(archive,source,spec['snapshot'])
                destination=self.root/'snapshots'/spec['snapshot']['digest']
                with snapshot_lock(self.root):
                    if not destination.exists():
                        source.rename(destination)
                        fd=os.open(destination.parent,os.O_RDONLY|os.O_DIRECTORY)
                        try: os.fsync(fd)
                        finally: os.close(fd)
                    job,created=self.store.submit(owner,spec,self.config.get('queue_seconds',21600))
                protocol.send(output,{'job':job,'created':created})
        elif action=='callback':
            identifier(request['name'])
            url=request['url']
            parsed=urlsplit(url)
            if parsed.scheme!='https' or parsed.username or parsed.password or parsed.hostname not in self.config.get('callback_hosts',[]):
                raise ValueError('callback requires an administrator-approved HTTPS host')
            with self.store.transaction() as db:
                db.execute('INSERT INTO callbacks(owner,name,url) VALUES(?,?,?) ON CONFLICT(owner,name) DO UPDATE SET url=excluded.url',
                           (owner,request['name'],url))
            protocol.send(output,{'registered':True})
        elif action=='list':
            protocol.send(output,{'jobs':self.store.list(owner)})
        elif action in {'status','result','cancel','logs','artifact'}:
            identifier(request['job'])
            row=self.store.get(owner,request['job'])
            directory=self.root/'jobs'/row['id']
            if action=='cancel':
                self.store.cancel(owner,row['id'])
                protocol.send(output,{'cancel_requested':True})
            elif action=='logs':
                position=request.get('position',0)
                if type(position) is not int or position<0:
                    raise ValueError('invalid log cursor')
                path=directory/'maven.log'
                data=b''
                if path.exists():
                    with path.open('rb') as file:
                        file.seek(position); data=file.read(1024*1024)
                protocol.send(output,{'text':data.decode(errors='replace'),'position':position+len(data)})
            elif action=='artifact':
                name=request['name']
                result=row['result'] or {}
                if name not in result.get('artifacts',{}):
                    raise ValueError('artifact not present in final manifest')
                file=child(directory,name)
                protocol.send(output,{'size':file.stat().st_size,'sha256':result['artifacts'][name]})
                with file.open('rb') as inp:
                    shutil.copyfileobj(inp,output,65536)
                output.flush()
            else:
                summary={k:row[k] for k in ('id','state','position','created','started','updated','deadline','result')}
                summary['snapshot']=row['spec']['snapshot']['digest']
                summary['request_id']=row['spec']['request_id']
                summary['remaining_seconds']=max(0,row['deadline']-time.time()) if row['state'] in {'queued','preparing'} else None
                summary['wait_reason']='another_build' if row['state']=='queued' else None
                progress=Path('/run/sstack-remote-progress')/row['id']/'progress.json'
                try:
                    with progress.open() as inp: telemetry=json.loads(inp.read(4097))
                    if isinstance(telemetry,dict) and telemetry.get('wait_reason') in {'another_build','healthy_interval','cleanup','measurement_unavailable','resources'}:
                        summary['wait_reason']=telemetry['wait_reason']
                except (OSError,ValueError):
                    pass
                protocol.send(output,summary)
        else:
            raise ValueError('unknown operation')


def serve(config):
    control=Control(config)
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            _,uid,_=struct.unpack('3i',self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            self.request.settimeout(120)
            try:
                if uid not in config['submit_uids']:
                    raise ValueError('submission account is not authorized')
                request=protocol.receive(self.rfile)
                control.handle(str(uid),request,self.rfile,self.wfile)
            except (BrokenPipeError,ConnectionResetError):
                pass  # A detached observer never owns the accepted build.
            except (ValueError,KeyError,OSError) as exc:
                try:
                    protocol.send(self.wfile,{'error':str(exc)[:500]})
                except OSError:
                    pass  # The peer can disconnect while an error is sent.
    class Server(socketserver.ThreadingUnixStreamServer):
        daemon_threads=True
        request_queue_size=16
        slots=threading.BoundedSemaphore(8)

        def process_request(self,request,address):
            if not self.slots.acquire(blocking=False):
                request.close(); return
            try:
                super().process_request(request,address)
            except BaseException:
                self.slots.release(); raise

        def process_request_thread(self,request,address):
            try:
                super().process_request_thread(request,address)
            finally:
                self.slots.release()
    path=Path(config['socket'])
    if path.exists():
        raise ValueError('control socket exists; verify the old service stopped before removal')
    path.parent.mkdir(mode=0o750,parents=True,exist_ok=True)
    os.chown(path.parent,0,config['submit_gid']); path.parent.chmod(0o750)
    server=Server(str(path),Handler)
    os.chown(path,0,config['submit_gid']); path.chmod(0o660)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close(); path.unlink(missing_ok=True)
