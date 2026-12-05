"""Explicit local and server configuration."""
import hashlib
import json
import os
from pathlib import Path
import re
from contextlib import contextmanager


@contextmanager
def snapshot_lock(root):
    import fcntl
    with (Path(root)/'snapshot.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield

CLIENT_PATH = Path.home() / '.config/sstack/remote-maven.json'
SERVER_PATH = Path('/etc/sstack/remote-maven.json')
DEFAULT_REACTOR_THREADS = 2


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def load(path):
    value = json.loads(Path(path).read_text())
    if not isinstance(value, dict) or value.get('version') != 1:
        raise ValueError('configuration requires version 1')
    return value


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9_.:-]{1,160}', value):
        raise ValueError('invalid identifier')
    return value


def atomic_json(path, value):
    import tempfile
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as output:
            json.dump(value, output, sort_keys=True, indent=2, allow_nan=False)
            output.write('\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def child(root, relative):
    path = Path(relative)
    if path.is_absolute() or '..' in path.parts or not relative or '\x00' in relative:
        raise ValueError('unsafe relative path')
    destination = Path(root) / path
    if not destination.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError('path escapes workspace')
    return destination
