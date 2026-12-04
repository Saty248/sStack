#!/usr/bin/env python3
"""Stage a root-owned remote runner. Activation is an explicit separate step."""
import argparse
import os
from pathlib import Path
import shutil

SOURCE=Path(__file__).resolve().parents[2]


def install(root,source=SOURCE):
    root=Path(root).resolve()
    unit_names=('sstack-builds.slice','remote-maven-docker.service','maven-scheduler.service','remote-maven.service')
    targets=[root/'opt/sstack-remote-maven',*(root/'usr/local/bin'/v for v in ('sstack-maven-rpc','maven-schedule')),*(root/'etc/systemd/system'/v for v in unit_names)]
    if any(p.exists() or p.is_symlink() for p in targets):
        raise ValueError('an installation target exists; preserve it and use the documented upgrade procedure')
    if root==Path('/'):
        for name in ('remote_maven','maven_scheduler'):
            for path in (source/name).rglob('*.py'):
                for current in (path,*path.parents):
                    info=current.lstat()
                    if current.is_symlink() or info.st_uid!=0 or info.st_mode & 0o022:
                        raise ValueError('host installation requires a trusted root-owned source tree')
    package=root/'opt/sstack-remote-maven'
    if package.exists():
        raise ValueError('installation exists; drain and back it up before an upgrade')
    package.mkdir(parents=True,mode=0o755)
    for name in ('remote_maven','maven_scheduler'):
        shutil.copytree(source/name,package/name,ignore=shutil.ignore_patterns('__pycache__'))
    scripts={'sstack-maven-rpc':'remote_maven/entry.py rpc','maven-schedule':'maven_scheduler/client_entry.py'}
    (package/'maven_scheduler/client_entry.py').write_text('import sys\nsys.path.insert(0,"/opt/sstack-remote-maven")\nfrom maven_scheduler.client import main\nraise SystemExit(main())\n')
    daemon_entry=package/'daemon_entry.py'
    daemon_entry.write_text('import sys\nsys.path.insert(0,"/opt/sstack-remote-maven")\nfrom remote_maven.daemon import main\nmain()\n')
    scheduler_entry=package/'scheduler_entry.py'
    scheduler_entry.write_text('import sys\nsys.path.insert(0,"/opt/sstack-remote-maven")\nfrom maven_scheduler.daemon import main\nraise SystemExit(main())\n')
    for name,target in scripts.items():
        destination=root/'usr/local/bin'/name
        if destination.exists():
            raise ValueError('refusing to replace existing command: '+name)
        destination.parent.mkdir(parents=True,exist_ok=True)
        destination.write_text('#!/bin/sh\nexec /usr/bin/python3 -I /opt/sstack-remote-maven/'+target+' "$@"\n')
        destination.chmod(0o755)
    units=root/'etc/systemd/system'; units.mkdir(parents=True,exist_ok=True)
    definitions={
        'sstack-builds.slice':'''[Unit]
Description=sStack aggregate build budget
[Slice]
MemoryAccounting=yes
MemoryHigh=70%
MemoryMax=75%
MemorySwapMax=0
TasksMax=4096
''',
        'remote-maven-docker.service':'''[Unit]
Description=Dedicated sStack build Docker daemon
After=network-online.target sstack-builds.slice
[Service]
Type=notify
Slice=sstack-builds.slice
Delegate=yes
RuntimeDirectory=sstack-build-docker
Environment=DOCKER_MIN_API_VERSION=1.32
ExecStartPre=-/usr/sbin/ip link add sstack0 type bridge
ExecStartPre=/usr/sbin/ip address replace 172.29.0.1/24 dev sstack0
ExecStartPre=/usr/sbin/ip link set sstack0 up
ExecStart=/usr/bin/dockerd --host=unix:///run/sstack-build-docker/docker.sock --group=sstack-build --data-root=/var/lib/sstack-build-docker --exec-root=/run/sstack-build-docker/exec --pidfile=/run/sstack-build-docker/docker.pid --bridge=sstack0 --ip=127.0.0.1 --default-address-pool=base=172.30.0.0/16,size=24 --exec-opt=native.cgroupdriver=systemd --cgroup-parent=sstack-builds.slice --containerd-namespace=sstack-build --containerd-plugins-namespace=sstack-build-plugins
KillMode=process
TimeoutStartSec=120
TimeoutStopSec=90
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
''',
        'maven-scheduler.service':'''[Unit]
Description=sStack contained Maven scheduler
After=local-fs.target sstack-builds.slice
[Service]
Type=notify
Slice=sstack-builds.slice
Delegate=yes
KillMode=control-group
RuntimeDirectory=maven-scheduler
ExecStart=/usr/bin/python3 -I /opt/sstack-remote-maven/scheduler_entry.py --config /etc/maven-scheduler/config.json --group maven-build --confirm-host-view
TimeoutStopSec=30
Restart=no
[Install]
WantedBy=multi-user.target
''',
        'remote-maven.service':'''[Unit]
Description=sStack persistent remote Maven queue
After=maven-scheduler.service remote-maven-docker.service
Requires=maven-scheduler.service remote-maven-docker.service
[Service]
Type=simple
RuntimeDirectory=sstack-remote-maven sstack-remote-progress
RuntimeDirectoryMode=0750
ExecStartPre=/usr/bin/rm -f /run/sstack-remote-maven/control.sock
ExecStart=/usr/bin/python3 -I /opt/sstack-remote-maven/daemon_entry.py
KillMode=control-group
TimeoutStopSec=30
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
'''}
    for name,data in definitions.items():
        destination=units/name
        if destination.exists():
            raise ValueError('refusing to replace existing unit: '+name)
        destination.write_text(data)
    print('Staged package and units. No account, configuration, or service activation was performed.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destdir',type=Path,default=Path('/'))
    args=parser.parse_args()
    if args.destdir==Path('/') and os.geteuid()!=0:
        parser.error('host installation requires root')
    install(args.destdir)
