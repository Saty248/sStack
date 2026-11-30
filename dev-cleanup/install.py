#!/usr/bin/env python3
"""Install this directory as a local utility; never enables cleanup deletion."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start-tracker', action='store_true')
    parser.add_argument('--docker-socket', default='unix:///var/run/docker.sock')
    args = parser.parse_args()
    if not args.docker_socket.startswith('unix:///'):
        parser.error('Use an explicit local Unix Docker socket')
    home = Path.home()
    target = home / '.local/share/dev-cleanup'
    state = home / '.local/state/dev-cleanup'
    config_dir = home / '.config/dev-cleanup'
    for directory in (target, state, state / 'reports', config_dir):
        if directory.is_symlink():
            parser.error('Installation directories must not be symlinks')
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(directory, 0o700)
    source = Path(__file__).resolve().parent
    if source != target.resolve():
        for pattern in ('*.py', '*.js', '*.mjs', '*.md', '*.service'):
            for path in source.glob(pattern):
                dest = target / path.name
                if dest.is_symlink():
                    parser.error('Installation files must not be symlinks')
                shutil.copyfile(path, dest)
    config_path = config_dir / 'config.json'
    if config_path.is_symlink():
        parser.error('Configuration must not be a symlink')
    if not config_path.exists():
        daemon = subprocess.check_output(['docker', '--host', args.docker_socket,
                                          'info', '--format', '{{.ID}}'], text=True).strip()
        c = {'version': 1, 'hostname': socket.gethostname(), 'docker_socket': args.docker_socket,
             'docker_daemon_id': daemon, 't3_environment_id': 'SET-FROM-T3-ENVIRONMENT',
             'state_dir': str(state), 'apply_enabled': False, 'eligible_compose_projects': [],
             'protected_containers': [], 'protected_volumes': [], 'protected_images': [],
             'approved_anonymous_test_volumes': [], 'repositories': []}
        config_path.write_text(json.dumps(c, indent=2) + '\n')
    os.chmod(config_path, 0o600)
    service_dir = home / '.config/systemd/user'
    service_dir.mkdir(parents=True, exist_ok=True)
    dest = service_dir / 'dev-cleanup-tracker.service'
    if dest.is_symlink():
        parser.error('Service file must not be a symlink')
    shutil.copyfile(target / dest.name, dest)
    subprocess.run(['systemctl', '--user', 'daemon-reload'], check=True)
    if args.start_tracker:
        subprocess.run(['systemctl', '--user', 'enable', '--now', dest.name], check=True)
    print(f'Installed: {target}. Deletion configuration was not changed.')


if __name__ == '__main__':
    main()
