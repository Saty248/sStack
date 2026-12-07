"""Create a fresh private dashboard login. Never starts services or edits DNS."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat


def configure(root, hostname, username='admin'):
    label = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
    if len(hostname) > 253 or not re.fullmatch(rf'(?:{label}\.)+{label}', hostname.lower()):
        raise ValueError('provide a DNS hostname without scheme, port or path')
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', username):
        raise ValueError('invalid dashboard username')
    root = Path(root).resolve()
    settings = root/'etc/sstack/build-dashboard.json'
    directory = root/'var/lib/sstack-build-dashboard'
    credentials = directory/'login.json'
    for path in (settings, credentials):
        if path.exists() or path.is_symlink():
            raise ValueError('existing dashboard configuration or login must be preserved')
        if root == Path('/'):
            for parent in path.parents:
                if parent.exists() or parent.is_symlink():
                    info = parent.lstat()
                    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
                        raise ValueError('untrusted dashboard configuration directory')
    password = secrets.token_urlsafe(32)
    config = {'root':'/var/lib/sstack-remote-maven', 'host':'127.0.0.1', 'port':9186,
              'auth_sha256':hashlib.sha256((username+':'+password).encode()).hexdigest(),
              'cgroup_path':'/sys/fs/cgroup/sstack.slice/sstack-builds.slice',
              'runtime_seconds':5400}
    remote = root/'etc/sstack/remote-maven.json'
    if remote.is_file():
        config['runtime_seconds'] = json.loads(remote.read_text()).get('runtime_seconds',5400)
    settings.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise ValueError('login directory must be private (mode 0700)')
    login = {'url':'https://'+hostname.lower(), 'username':username, 'password':password}
    for path, value in ((settings,config),(credentials,login)):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd,'w') as output:
            json.dump(value,output,indent=2)
            output.write('\n')
        path.chmod(0o600)
    return settings, credentials


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destdir', type=Path, default=Path('/'))
    parser.add_argument('--hostname', required=True)
    parser.add_argument('--username', default='admin')
    args = parser.parse_args()
    if args.destdir == Path('/') and os.geteuid() != 0:
        parser.error('host configuration requires root')
    settings, credentials = configure(args.destdir,args.hostname,args.username)
    print(f'Dashboard configuration: {settings}')
    print(f'Private login details: {credentials}')
    print('No service, Cloudflare tunnel or DNS route was activated.')
