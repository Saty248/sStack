#!/usr/bin/env python3
"""Install scheduler files without configuring or starting the service."""
import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import sys

SOURCE = Path(__file__).resolve().parents[1]


def require_trusted(path, directory):
    """Reject symlinks and paths writable by non-root users."""
    path = Path(path).absolute()
    for current in reversed((path, *path.parents)):
        info = current.lstat()
        expected_dir = current != path or directory
        if (stat.S_ISLNK(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022
                or (expected_dir and not stat.S_ISDIR(info.st_mode))
                or (not expected_dir and not stat.S_ISREG(info.st_mode))):
            raise ValueError(f'untrusted installation path: {current}')


def dynamic_configuration(source, environ):
    mode = environ.get('MAVEN_SCHEDULER_MEMORY_MODE')
    capacity = environ.get('MAVEN_SCHEDULER_MEMORY_CAPACITY_GIB')
    if mode is None and capacity is None:
        return None
    if mode != 'dynamic' or capacity is None or not capacity.isascii() or not capacity.isdecimal():
        raise ValueError('set MAVEN_SCHEDULER_MEMORY_MODE=dynamic and a positive integer MAVEN_SCHEDULER_MEMORY_CAPACITY_GIB')
    capacity_bytes = int(capacity) * 1024**3
    if capacity_bytes <= 0 or capacity_bytes > 2**63 - 1:
        raise ValueError('dynamic memory capacity is outside the supported range')
    config = json.loads((source / 'packaging/config.template.json').read_text())
    if not isinstance(config, dict):
        raise ValueError('configuration template must be an object')
    config.update(memory_mode='dynamic', dynamic_memory_capacity_bytes=capacity_bytes)
    return (json.dumps(config, indent=2) + '\n').encode()


def install(root, source=SOURCE, environ=None):
    root = Path(root).resolve()
    environ = os.environ if environ is None else environ
    if root == Path('/'):
        require_trusted(source, directory=True)
        if (environ.get('MAVEN_SCHEDULER_MEMORY_MODE') is not None or
                environ.get('MAVEN_SCHEDULER_MEMORY_CAPACITY_GIB') is not None):
            require_trusted(source / 'packaging/config.template.json', directory=False)
    dynamic_config = dynamic_configuration(source, environ)
    required = ('maven_scheduler/daemon.py', 'maven_scheduler/client.py',
                'packaging/daemon_entry.py', 'packaging/shell-integration.sh', 'packaging/maven-schedule',
                'packaging/maven-scheduler.service')
    for name in required:
        if not (source / name).is_file():
            raise ValueError(f'incomplete scheduler bundle: {name}')
    if dynamic_config is not None:
        required += ('packaging/config.template.json',)
    if root == Path('/'):
        require_trusted(source, directory=True)
        for file in (source / 'maven_scheduler').glob('*.py'):
            require_trusted(file, directory=False)
        for name in required:
            require_trusted(source / name, directory=False)
    destination = root / 'opt/maven-scheduler'
    client = root / 'usr/local/bin/maven-schedule'
    unit = root / 'etc/systemd/system/maven-scheduler.service'
    config_path = root / 'etc/maven-scheduler/config.json'
    targets = (destination, client, unit) + ((config_path,) if dynamic_config is not None else ())
    for target in targets:
        if target.exists() or target.is_symlink():
            raise FileExistsError(f'refusing to replace existing path: {target}')
    # Existing parent paths and systemd configuration are left untouched.
    for target in targets:
        if root == Path('/'):
            existing = target.parent
            while not existing.exists() and not existing.is_symlink():
                existing = existing.parent
            require_trusted(existing, directory=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        if root == Path('/'):
            require_trusted(target.parent, directory=True)
    created = []
    try:
        destination.mkdir(mode=0o755)
        created.append(destination)
        package = destination / 'maven_scheduler'
        package.mkdir(mode=0o755)
        for file in (source / 'maven_scheduler').glob('*.py'):
            shutil.copyfile(file, package / file.name)
            (package / file.name).chmod(0o644)
        shutil.copyfile(source / 'packaging/daemon_entry.py', destination / 'daemon_entry.py')
        (destination / 'daemon_entry.py').chmod(0o644)
        shutil.copyfile(source / 'packaging/shell-integration.sh', destination / 'shell-integration.sh')
        (destination / 'shell-integration.sh').chmod(0o644)
        for src, target, mode in ((source / 'packaging/maven-schedule', client, 0o755),
                                  (source / 'packaging/maven-scheduler.service', unit, 0o644)):
            # Exclusive creation prevents clobbering a concurrent installation.
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
            created.append(target)
            with os.fdopen(fd, 'wb') as output, src.open('rb') as input_file:
                shutil.copyfileobj(input_file, output)
            target.chmod(mode)
        if dynamic_config is not None:
            fd = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
            created.append(config_path)
            with os.fdopen(fd, 'wb') as output:
                output.write(dynamic_config)
    except Exception:
        for target in reversed(created):
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            else:
                target.unlink(missing_ok=True)
        raise
    return targets


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destdir', type=Path, default=Path('/'), help='staging root; default /')
    args = parser.parse_args(argv)
    if args.destdir.resolve() == Path('/') and os.geteuid() != 0:
        parser.error('host installation requires root')
    try:
        paths = install(args.destdir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f'installation failed: {exc}\n')
    for path in paths:
        print('installed:', path)
    print('No group, service enablement, or service start was performed.')
    if len(paths) == 3:
        print('No configuration was created.')
    else:
        print('WARNING: dynamic memory headroom is an estimate; provider expansion is not guaranteed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
