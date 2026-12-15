#!/usr/bin/env python3
"""Create accounts and initial configuration after package installation."""
import grp
import json
import os
from pathlib import Path
import pwd
import subprocess


def configure():
    if any(p.exists() for p in (Path('/etc/sstack/remote-maven.json'),Path('/etc/maven-scheduler/config.json'))):
        raise ValueError('configuration exists; inspect it instead of replacing it')
    for name in ('sstack-build','sstack-submit','maven-build'):
        try: grp.getgrnam(name)
        except KeyError: subprocess.run(['groupadd','--system',name],check=True)
    for name in ('sstack-build','sstack-submit'):
        try: pwd.getpwnam(name)
        except KeyError:
            subprocess.run(['useradd','--system','--create-home','--home-dir','/var/lib/'+name,
                            '--gid',name,'--shell','/bin/sh',name],check=True)
    subprocess.run(['usermod','--append','--groups','maven-build','sstack-build'],check=True)
    config={'version':1,'state_dir':'/var/lib/sstack-remote-maven','socket':'/run/sstack-remote-maven/control.sock',
            'submit_uids':[pwd.getpwnam('sstack-submit').pw_uid],'submit_gid':grp.getgrnam('sstack-submit').gr_gid,
            'build_user':'sstack-build','docker_host':'unix:///run/sstack-build-docker/docker.sock',
            'repositories':['https://github.com/skytradelinks/drones_columbus'],'callback_hosts':[],
            'queue_seconds':21600,'runtime_seconds':5400,'max_concurrent_builds':2,
            'toolchains':{'java21':{'path':'/opt/sstack-maven/bin:/usr/bin:/bin',
                                  'java_home':'/usr/lib/jvm/java-21-openjdk-amd64',
                                  'maven_version':'3.9.12','java_version':'21'}}}
    root=Path('/etc/sstack'); root.mkdir(mode=0o755,exist_ok=True)
    path=root/'remote-maven.json'
    with path.open('x') as output: json.dump(config,output,indent=2); output.write('\n')
    path.chmod(0o600)
    state=Path(config['state_dir']); state.mkdir(mode=0o750,exist_ok=True)
    os.chown(state,0,grp.getgrnam('sstack-build').gr_gid)
    root=Path('/etc/maven-scheduler'); root.mkdir(mode=0o755,exist_ok=True)
    with (root/'config.json').open('x') as output:
        json.dump({'min_available_bytes':8589934592,'cpu_checks':False,'healthy_seconds':5,
                   'max_wait_seconds':21600,'max_concurrent_builds':2},output)
        output.write('\n')
    print('Initial configuration created. The 8 GiB admission threshold is provisional, not a measured build peak.')
    print('No service was started; verify toolchains, network ranges, and the host cgroup view before activation.')


if __name__=='__main__':
    if os.geteuid()!=0: raise SystemExit('configuration requires root')
    configure()
