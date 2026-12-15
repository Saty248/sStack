"""Experimental privileged coordinator entry point; installation not provided."""
import argparse
import grp
import os
from pathlib import Path
import signal
import socket
import stat
import sys
import threading
import time

from .containment import Cgroups, ContainmentError
from .protocol import ProtocolError
from .coordinator import Coordinator
from .resources import parse_config, ResourceMonitor, ResourceError
from .server import bind_socket, RequestHandler, ServerError


def current_cgroup():
    entries = [line[3:] for line in Path('/proc/self/cgroup').read_text().splitlines()
               if line.startswith('0::')]
    if len(entries) != 1 or not entries[0].startswith('/') or '..' in Path(entries[0]).parts:
        raise ContainmentError('cannot identify service cgroup')
    path = Path('/sys/fs/cgroup') / entries[0].lstrip('/')
    if path == Path('/sys/fs/cgroup'):
        raise ContainmentError('service must have its own delegated cgroup')
    return path


def secure_config(path):
    path = Path(path).absolute()
    for parent in (path.parent, *path.parent.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError(f'untrusted configuration directory: {parent}')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, 'r', encoding='utf-8') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('configuration must be a root-owned regular file, not group/world writable')
        content = stream.read(65537)
        if len(content) > 65536:
            raise ValueError('configuration exceeds 65536 characters')
        return parse_config(content, path)


def notify_ready():
    """Tell systemd the socket is ready when started as a notify service."""
    address = os.environ.get('NOTIFY_SOCKET')
    if not address:
        return
    if address.startswith('@'):
        address = '\0' + address[1:]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notify:
        notify.connect(address)
        notify.sendall(b'READY=1')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--socket', default='/run/maven-scheduler/scheduler.sock')
    parser.add_argument('--group', required=True)
    parser.add_argument('--confirm-host-view', action='store_true',
                        help='administrator confirms this service sees all host cgroup ancestors')
    args = parser.parse_args(argv)
    if os.geteuid() != 0 or not args.confirm_host_view:
        parser.error('requires root and explicit --confirm-host-view after host namespace verification')
    try:
        config = secure_config(args.config)
        group = grp.getgrnam(args.group).gr_gid
        coordinator = Coordinator(Cgroups(current_cgroup()), ResourceMonitor(config),
                                  config['max_wait_seconds'], config['healthy_seconds'],
                                  clock=time.monotonic, cpu_checks=config.get('cpu_checks', True),
                                  memory_mode=config.get('memory_mode', 'fixed'),
                                  dynamic_memory_capacity_bytes=config.get('dynamic_memory_capacity_bytes'),
                                  max_concurrent_builds=config.get('max_concurrent_builds', 1))
        listener = bind_socket(args.socket, group)
        if config.get('memory_mode') == 'dynamic':
            print('WARNING: dynamic memory headroom is an estimate; provider expansion is not guaranteed.', file=sys.stderr, flush=True)
    except (OSError, KeyError, ValueError, ResourceError, ContainmentError, ServerError) as exc:
        print(f'scheduler startup failed: {exc}', file=sys.stderr)
        return 1
    socket_identity = os.stat(args.socket, follow_symlinks=False)
    stop = threading.Event()
    errors = []
    def ticker():
        try:
            while not stop.is_set():
                coordinator.tick()
                stop.wait(1)
        except Exception as exc:
            errors.append(exc)
            stop.set()
    def stop_signal(_number, _frame):
        stop.set()
    signal.signal(signal.SIGTERM, stop_signal)
    signal.signal(signal.SIGINT, stop_signal)
    worker = threading.Thread(target=ticker, daemon=True)
    worker.start()
    listener.settimeout(1)
    handler = RequestHandler(coordinator)
    slots = threading.BoundedSemaphore(64)
    def serve(conn):
        try:
            with conn:
                try:
                    conn.settimeout(30)
                    handler.handle(conn)
                except (OSError, ValueError, KeyError, ResourceError, ContainmentError, ProtocolError) as exc:
                    print(f'scheduler connection failed: {exc}', file=sys.stderr)
        finally:
            slots.release()
    try:
        notify_ready()
        while not stop.is_set():
            try:
                conn, _ = listener.accept()
            except socket.timeout:
                continue
            if not slots.acquire(blocking=False):
                conn.close()
                continue
            try:
                threading.Thread(target=serve, args=(conn,), daemon=True).start()
            except Exception:
                slots.release()
                conn.close()
                raise
    finally:
        stop.set()
        listener.close()
        try:
            current = os.stat(args.socket, follow_symlinks=False)
            if (current.st_dev, current.st_ino) == (socket_identity.st_dev, socket_identity.st_ino):
                os.unlink(args.socket)
        except FileNotFoundError:
            pass
        worker.join()
        # A service manager must terminate the entire delegated cgroup when
        # this process exits; no build is declared cleaned up here.
    if errors:
        print(f'scheduler worker failed: {errors[0]}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
