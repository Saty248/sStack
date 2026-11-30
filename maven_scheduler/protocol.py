"""Bounded local socket messages and authenticated peer identity."""
import json
import socket
import struct

MAX_MESSAGE = 1024 * 1024


class ProtocolError(Exception):
    pass


def peer_credentials(sock):
    """Return kernel-provided (pid, uid, gid); never trust a claimed identity."""
    try:
        raw = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i'))
        pid, uid, gid = struct.unpack('3i', raw)
        if pid <= 0 or uid < 0 or gid < 0:
            raise ValueError('invalid peer credentials')
        return pid, uid, gid
    except (OSError, ValueError, struct.error) as exc:
        raise ProtocolError(f'cannot authenticate local peer: {exc}') from exc


def _read_exact(sock, count):
    chunks = []
    while count:
        chunk = sock.recv(count)
        if not chunk:
            raise ProtocolError('connection closed during message')
        chunks.append(chunk)
        count -= len(chunk)
    return b''.join(chunks)


def receive(sock):
    try:
        size = struct.unpack('!I', _read_exact(sock, 4))[0]
        if not 0 < size <= MAX_MESSAGE:
            raise ProtocolError('invalid message size')
        message = json.loads(_read_exact(sock, size))
        if not isinstance(message, dict):
            raise ProtocolError('message must be an object')
        return message
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, struct.error) as exc:
        raise ProtocolError(f'invalid message: {exc}') from exc


def send(sock, message):
    try:
        data = json.dumps(message, allow_nan=False, separators=(',', ':')).encode('utf-8')
        if not 0 < len(data) <= MAX_MESSAGE:
            raise ProtocolError('invalid message size')
        sock.sendall(struct.pack('!I', len(data)) + data)
    except (OSError, TypeError, ValueError) as exc:
        raise ProtocolError(f'cannot send message: {exc}') from exc


def send_streams(sock, fds):
    """Send exactly stdin, stdout and stderr descriptors over a Unix socket."""
    import array
    if len(fds) != 3 or any(type(fd) is not int or fd < 0 for fd in fds):
        raise ProtocolError('expected three valid stream descriptors')
    try:
        sent = sock.sendmsg([b'S'], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', fds))])
        if sent != 1:
            raise ProtocolError('failed to send stream descriptors')
    except OSError as exc:
        raise ProtocolError(f'cannot send stream descriptors: {exc}') from exc


def receive_streams(sock):
    """Receive three close-on-exec descriptors, closing all on invalid input."""
    import array
    import os
    size = array.array('i').itemsize
    received = []
    try:
        data, ancillary, flags, _ = sock.recvmsg(1, socket.CMSG_SPACE(3 * size), socket.MSG_CMSG_CLOEXEC)
        unexpected = False
        for level, kind, payload in ancillary:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                values = array.array('i')
                values.frombytes(payload[:len(payload) - len(payload) % size])
                received.extend(values)
                unexpected |= bool(len(payload) % size)
            else:
                unexpected = True
        if unexpected or data != b'S' or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC) or len(received) != 3:
            raise ProtocolError('expected exactly three stream descriptors')
        return tuple(received)
    except Exception as exc:
        for fd in received:
            os.close(fd)
        if isinstance(exc, ProtocolError):
            raise
        raise ProtocolError(f'cannot receive stream descriptors: {exc}') from exc
