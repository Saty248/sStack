"""Host-bound commands and private, atomic state for development cleanup."""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile

DAY = 86400
DEFAULT_CONFIG = Path.home() / '.config/dev-cleanup/config.json'
KEEP = 'dev-cleanup.keep'
ELIGIBLE = 'dev-cleanup.eligible'


class SafetyError(Exception):
    pass


def run(args, timeout=45):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, check=True)
        return p.stdout
    except (OSError, subprocess.SubprocessError) as e:
        raise SafetyError(f'{Path(args[0]).name} command failed ({type(e).__name__})') from None


def read_json(path, default=None):
    try:
        if Path(path).is_symlink():
            raise SafetyError('Refusing symbolic state/config file')
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        if default is not None:
            return default
        raise SafetyError('Required JSON file is missing') from None
    except (OSError, ValueError):
        raise SafetyError('JSON file is unreadable or invalid') from None


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink():
        raise SafetyError('Refusing symbolic output file')
    fd, name = tempfile.mkstemp(prefix='.write-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(value, f, indent=2, ensure_ascii=True)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextlib.contextmanager
def lock(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SafetyError('Another instance is running') from None
        yield
    finally:
        os.close(fd)


def config(path=DEFAULT_CONFIG):
    c = read_json(path)
    keys = {'version', 'hostname', 'docker_socket', 'docker_daemon_id',
            't3_environment_id', 'state_dir', 'apply_enabled', 'eligible_compose_projects',
            'protected_containers', 'protected_volumes', 'protected_images',
            'approved_anonymous_test_volumes', 'repositories'}
    if (not isinstance(c, dict) or set(c) != keys
            or type(c['version']) is not int or c['version'] != 1):
        raise SafetyError('Invalid configuration schema')
    if c['hostname'] != socket.gethostname() or type(c['apply_enabled']) is not bool:
        raise SafetyError('Host mismatch or invalid apply switch')
    if not re.fullmatch(r'unix:///[^\s]+', c['docker_socket']):
        raise SafetyError('Only an explicit local Docker socket is supported')
    if not isinstance(c['docker_daemon_id'], str) or not c['docker_daemon_id']:
        raise SafetyError('Docker daemon identity is required')
    for key in ('eligible_compose_projects', 'protected_containers', 'protected_volumes',
                'protected_images', 'approved_anonymous_test_volumes'):
        if not isinstance(c[key], list) or any(not isinstance(v, str) or not v for v in c[key]):
            raise SafetyError(f'Invalid list: {key}')
    if not isinstance(c['repositories'], list):
        raise SafetyError('Repositories must be a list')
    for repo in c['repositories']:
        if set(repo) != {'root', 'worktree_root', 'github_repo'}:
            raise SafetyError('Invalid repository configuration')
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo['github_repo']):
            raise SafetyError('Invalid GitHub repository name')
        for k in ('root', 'worktree_root'):
            if not Path(repo[k]).is_absolute() or Path(repo[k]).resolve() == Path('/'):
                raise SafetyError('Repository paths must be absolute and specific')
    state = Path(c['state_dir'])
    if not state.is_absolute() or state == Path('/') or state.is_symlink():
        raise SafetyError('State directory must be an explicit private path')
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    if state.stat().st_uid != os.getuid() or state.stat().st_mode & 0o077:
        raise SafetyError('State directory must be private and owned by this user')
    return c


def opted_in(container, c):
    labels = container.get('Labels') or {}
    project = labels.get('com.docker.compose.project')
    return (labels.get('org.testcontainers') == 'true' or labels.get(ELIGIBLE) == 'true'
            or (project is not None and project in c['eligible_compose_projects']))


class Docker:
    def __init__(self, c):
        self.c = c
        self.prefix = ['docker', '--host', c['docker_socket']]
        self.verify()

    def call(self, *args):
        return run([*self.prefix, *args])

    def verify(self):
        if self.call('info', '--format', '{{.ID}}').strip() != self.c['docker_daemon_id']:
            raise SafetyError('Docker daemon identity mismatch')

    def containers(self):
        ids = self.call('container', 'ls', '-aq', '--no-trunc').split()
        return self.inspect('container', ids)

    def images(self):
        ids = sorted(set(self.call('image', 'ls', '-aq', '--no-trunc').split()))
        return self.inspect('image', ids)

    def volumes(self):
        return self.inspect('volume', self.call('volume', 'ls', '-q').split())

    def inspect(self, kind, ids):
        if not ids:
            return []
        fields = {
            'container': {'Id': '.Id', 'Name': '.Name', 'Image': '.Image',
                          'Labels': '.Config.Labels', 'State': '.State',
                          'RestartPolicy': '.HostConfig.RestartPolicy', 'Mounts': '.Mounts'},
            'image': {'Id': '.Id', 'Labels': '(index .Config "Labels")', 'RepoTags': '.RepoTags',
                      'RepoDigests': '.RepoDigests', 'Size': '.Size'},
            'volume': {'Name': '.Name', 'Labels': '.Labels', 'Driver': '.Driver',
                       'CreatedAt': '.CreatedAt'},
        }[kind]
        template = '{' + ','.join('"' + k + '":{{json ' + v + '}}' for k, v in fields.items()) + '}'
        rows = []
        for start in range(0, len(ids), 100):
            rows.extend(json.loads(line) for line in self.call(
                kind, 'inspect', '--format', template, *ids[start:start + 100]).splitlines())
        return rows
