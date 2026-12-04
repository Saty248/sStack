"""Bounded JSON messages and streamed payloads. No remote shell evaluation."""
import json

MAX_HEADER = 8 * 1024 * 1024
MAX_UPLOAD = 128 * 1024 * 1024


def send(stream, value):
    data = json.dumps(value, separators=(',', ':'), allow_nan=False).encode() + b'\n'
    if len(data) > MAX_HEADER:
        raise ValueError('protocol message too large')
    stream.write(data)
    stream.flush()


def receive(stream):
    line = stream.readline(MAX_HEADER + 1)
    if not line.endswith(b'\n') or len(line) > MAX_HEADER:
        raise ValueError('invalid or oversized protocol message')
    value = json.loads(line)
    if not isinstance(value, dict) or value.get('version', 1) != 1:
        raise ValueError('unsupported protocol version')
    return value


def copy_exact(source, target, size):
    if type(size) is not int or not 0 <= size <= MAX_UPLOAD:
        raise ValueError('invalid payload size')
    while size:
        part = source.read(min(size, 65536))
        if not part:
            raise ValueError('incomplete payload')
        target.write(part)
        size -= len(part)
