"""Experimental Unix-socket request handler; not an installation entry point."""
import os
import pwd
import select
import socket
import stat
from pathlib import Path
import threading
import time

from . import protocol
from .launcher import LaunchError, prepare_payload


class ServerError(Exception):
    pass


def bind_socket(path, group):
    """Create a group-accessible socket in an administrator-owned directory."""
    parent = Path(path).absolute().parent
    for directory in (parent, *parent.parents):
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ServerError(f'untrusted socket directory: {directory}')
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        # Never unlink an existing path: it may belong to a live service.
        # Bind with no permissions so there is no world-accessible window
        # before ownership and mode are set. The service binds before threads.
        old_umask = os.umask(0o777)
        try:
            sock.bind(path)
        finally:
            os.umask(old_umask)
        os.chown(path, 0, group, follow_symlinks=False)
        os.chmod(path, 0o660, follow_symlinks=False)
        sock.listen(32)
        return sock
    except Exception:
        sock.close()
        raise


class RequestHandler:
    """Handle one authenticated connection; a separate worker must call tick()."""
    def __init__(self, coordinator):
        self.coordinator = coordinator

    def handle(self, conn):
        streams = ()
        request_id = None
        finished = False
        try:
            _, uid, _ = protocol.peer_credentials(conn)
            owner = pwd.getpwuid(uid).pw_name
            request = protocol.receive(conn)
            if request.get('action') == 'status' and set(request) == {'action'}:
                protocol.send(conn, {'status': self.coordinator.status()})
                return
            required = {'action', 'cwd', 'argv', 'env', 'override', 'nice', 'umask'}
            if set(request) != required or request.get('action') != 'run':
                raise protocol.ProtocolError('invalid request')
            cwd, argv, env, override = (request[k] for k in ('cwd', 'argv', 'env', 'override'))
            nice, umask = request['nice'], request['umask']
            if (not isinstance(cwd, str) or not os.path.isabs(cwd) or '\0' in cwd
                    or not isinstance(argv, list) or not argv
                    or any(not isinstance(a, str) or '\0' in a for a in argv)
                    or argv[0] not in ('mvn', './mvnw') or not isinstance(env, dict)
                    or any(not isinstance(k, str) or not isinstance(v, str) or not k
                           or '=' in k or '\0' in k or '\0' in v for k, v in env.items())
                    or type(override) is not bool):
                raise protocol.ProtocolError('invalid build request')
            try:
                prepare_payload(uid, cwd, argv, env, nice=nice, umask=umask)
            except LaunchError as exc:
                raise protocol.ProtocolError(str(exc)) from exc
            streams = protocol.receive_streams(conn)
            request_id = self.coordinator.submit(owner, cwd, uid, argv, env,
                                                 nice=nice, umask=umask,
                                                 stdin=streams[0], stdout=streams[1],
                                                 stderr=streams[2], override=override)
            protocol.send(conn, {'id': request_id, 'override': override})
            disconnected = False
            stopped_at = None
            last_update = 0.0
            while True:
                result = self.coordinator.take_result(request_id)
                if result is not None:
                    finished = True
                    if not disconnected:
                        protocol.send(conn, {'result': result})
                    return
                if not disconnected:
                    now = time.monotonic()
                    if now - last_update >= 5:
                        status = self.coordinator.status()
                        item = next((item for item in status['waiting'] + status['running']
                                     if item['id'] == request_id), None)
                        if item is not None:
                            protocol.send(conn, {'update': item})
                        last_update = now
                    ready, _, _ = select.select([conn], [], [], 1)
                    if ready:
                        # The run connection has no incoming messages after submission.
                        # Any incoming bytes or EOF cancel it, avoiding ambiguous state.
                        disconnected = True
                else:
                    time.sleep(1)
                if disconnected:
                    if self.coordinator.cancel(request_id):
                        self.coordinator.take_result(request_id)
                        finished = True
                        return
                    if stopped_at is None:
                        stopped_at = time.monotonic()
                    if time.monotonic() - stopped_at >= 5:
                        self.coordinator.force_stop(request_id)
                    else:
                        self.coordinator.terminate(request_id, 15)
        finally:
            try:
                if request_id is not None and not finished:
                    try:
                        if not self.coordinator.cancel(request_id):
                            # The ticker holds admission until containment is empty.
                            self.coordinator.force_stop(request_id)
                    finally:
                        self.coordinator.abandon(request_id)
            finally:
                for fd in streams:
                    os.close(fd)



def tick_forever(coordinator, stop, interval=1):
    while not stop.is_set():
        coordinator.tick()
        stop.wait(interval)
