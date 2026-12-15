"""Verify dedicated Docker ownership and aggregate cgroup limits."""
import json
from pathlib import Path
import subprocess
import time


class Runtime:
    def __init__(self,config):
        self.config=config
        self.docker=['docker','--host',config['docker_host']]
        self.peak=None

    def command(self,args,timeout=30):
        return subprocess.check_output(args,text=True,stderr=subprocess.PIPE,timeout=timeout).strip()

    def verify(self):
        if self.config['docker_host']!='unix:///run/sstack-build-docker/docker.sock':
            raise ValueError('worker requires the dedicated sStack Docker endpoint')
        group=self.command(['systemctl','show','sstack-builds.slice','--property=ControlGroup','--value'])
        root=Path('/sys/fs/cgroup')/group.lstrip('/')
        limit=(root/'memory.max').read_text().strip()
        if not group or limit=='max' or int(limit)<=0:
            raise ValueError('aggregate build memory limit is not active')
        info=json.loads(self.command(self.docker+['info','--format','{{json .}}']))
        if info.get('DockerRootDir')!='/var/lib/sstack-build-docker' or info.get('CgroupDriver')!='systemd':
            raise ValueError('dedicated Docker runtime identity mismatch')
        self.group=group
        return group

    def measure(self):
        root=Path('/sys/fs/cgroup')/self.group.lstrip('/')
        available=next(int(line.split()[1])*1024 for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
        self.peak.seek(0)
        return {'build_current_bytes':int((root/'memory.current').read_text()),
                'build_peak_bytes':int(self.peak.read()),
                'build_limit_bytes':int((root/'memory.max').read_text()),
                'host_available_bytes':available}

    def reset_peak(self):
        root=Path('/sys/fs/cgroup')/self.group.lstrip('/')
        self.close_peak()
        # The kernel resets memory.peak for this open descriptor only.
        self.peak=(root/'memory.peak').open('r+')
        self.peak.write('0'); self.peak.flush()

    def open_peak(self):
        root=Path('/sys/fs/cgroup')/self.group.lstrip('/')
        self.close_peak()
        self.peak=(root/'memory.peak').open('r')

    def close_peak(self):
        if self.peak is not None:
            self.peak.close(); self.peak=None

    def clean(self):
        deadline=time.monotonic()+30
        group=self.verify()
        # Callers must ensure the remote worker pool is idle before global
        # cleanup. Never run these operations against the host Docker socket.
        scheduler=self.command(['systemctl','show','maven-scheduler.service','--property=ControlGroup','--value'])
        if not scheduler.startswith(group+'/'):
            raise ValueError('Maven scheduler is outside the capped build slice')
        scheduler_root=Path('/sys/fs/cgroup')/scheduler.lstrip('/')
        for path in scheduler_root.glob('build-*'):
            if 'populated 1' in (path/'cgroup.events').read_text():
                raise ValueError('Maven descendants remain; refusing global container cleanup')
        ids=self.command(self.docker+['ps','-aq']).split()
        for cid in ids:
            if time.monotonic()>=deadline:
                raise ValueError('container cleanup deadline reached; admission stays blocked')
            for command in (['stop','--timeout','10',cid],['rm','--volumes',cid]):
                try:
                    self.command(self.docker+command,timeout=30)
                except subprocess.CalledProcessError:
                    if cid in self.command(self.docker+['ps','-aq']).split():
                        raise ValueError('owned container cleanup failed')
                    break  # Ryuk can remove it between the list and stop calls.
        if self.command(self.docker+['ps','-aq']):
            raise ValueError('owned test containers remain')
        for path in scheduler_root.glob('build-*'):
            if 'populated 1' in (path/'cgroup.events').read_text():
                raise ValueError('Maven descendants remain; admission stays blocked')

    def inspect_containers(self):
        group=self.verify()
        ids=self.command(self.docker+['ps','-q']).split()
        for cid in ids:
            try:
                data=json.loads(self.command(self.docker+['inspect',cid]))[0]
            except subprocess.CalledProcessError:
                if cid not in self.command(self.docker+['ps','-q']).split():
                    continue
                raise
            pid=data['State']['Pid']
            try:
                membership=Path(f'/proc/{pid}/cgroup').read_text() if pid else ''
            except (FileNotFoundError,ProcessLookupError):
                continue  # A container can finish between inspect and /proc.
            paths=[line[3:] for line in membership.splitlines() if line.startswith('0::')]
            if pid and (len(paths)!=1 or not paths[0].startswith(group+'/')):
                raise ValueError('test container is outside aggregate build budget')

    def stop(self,process):
        self.stop_process(process)
        # Socket disconnect asks the scheduler to terminate its actual build.
        deadline=time.monotonic()+30
        while True:
            try:
                self.clean(); return
            except (ValueError,OSError,subprocess.SubprocessError):
                if time.monotonic()>=deadline:
                    raise
                time.sleep(1)

    def stop_process(self,process):
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill(); process.wait(timeout=10)
