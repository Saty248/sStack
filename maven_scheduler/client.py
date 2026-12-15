"""Command-line client for the experimental local Maven scheduler."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import time

from . import protocol

PROGRESS_FILE_ENV = 'MAVEN_SCHEDULER_PROGRESS_FILE'


def positive_seconds(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError('timeout must be a finite positive number')
    return seconds


def publish_progress(path, state, request_id=None, item=None):
    """Publish advisory status without command arguments or raw service text."""
    if not path:
        return
    value = {'state': state, 'observed_at': time.time()}
    if isinstance(request_id, str) and re.fullmatch(r'[a-f0-9]{32}', request_id):
        value['request_id'] = request_id
    if item is not None:
        reason = item.get('reason', '')
        if reason in ('another build is running', 'build concurrency limit reached',
                      'waiting for exclusive build slot'):
            value['wait_reason'] = 'another_build'
        elif reason == 'waiting for sustained healthy resources':
            value['wait_reason'] = 'healthy_interval'
        elif isinstance(reason, str) and reason.startswith('cleanup uncertain'):
            value['wait_reason'] = 'cleanup'
        elif isinstance(reason, str) and reason.startswith('resource measurement unavailable'):
            value['wait_reason'] = 'measurement_unavailable'
        elif isinstance(reason, str) and reason.startswith(('available memory ', 'estimated dynamic memory headroom ', 'CPU ')):
            value['wait_reason'] = 'resources'
        for key in ('elapsed_seconds', 'remaining_seconds'):
            number = item.get(key)
            if type(number) in (int, float) and math.isfinite(number) and number >= 0:
                value[key] = number
    temporary = None
    try:
        target = Path(path)
        fd, temporary = tempfile.mkstemp(prefix='.scheduler-progress-', dir=target.parent)
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream)
        os.replace(temporary, target)
    except OSError:
        print('scheduler: progress file unavailable; service monitoring continues', file=sys.stderr, flush=True)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


def current_umask():
    """Read Linux's process mask without briefly changing a process-wide setting."""
    with open('/proc/self/status', encoding='ascii') as stream:
        for line in stream:
            if line.startswith('Umask:'):
                value = int(line.split(':', 1)[1].strip(), 8)
                if 0 <= value <= 0o777:
                    return value
                break
    raise ValueError('cannot read the client umask from /proc/self/status')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--socket', default='/run/maven-scheduler/scheduler.sock')
    parser.add_argument('--heartbeat-timeout', type=positive_seconds, default=30,
                        help='fail after this many seconds without a service response (default: 30)')
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('status', help='show participating builds')
    run = commands.add_parser('run', help='run a Maven command')
    run.add_argument('--override', action='store_true', help='bypass queue and resource checks')
    run.add_argument('command', nargs=argparse.REMAINDER, help='mvn or ./mvnw followed by arguments')
    args = parser.parse_args(argv)
    command = getattr(args, 'command', [])
    if command and command[0] == '--':
        command = command[1:]
    if args.action == 'run' and (not command or command[0] not in ('mvn', './mvnw')):
        parser.error('run requires mvn or ./mvnw followed by arguments')
    if args.action == 'run' and args.override:
        print('WARNING: emergency override bypasses the queue and resource checks; builds may overlap.', file=sys.stderr)
    progress_file = os.environ.get(PROGRESS_FILE_ENV) if args.action == 'run' else None
    request_id = None
    try:
        publish_progress(progress_file, 'connecting')
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(args.heartbeat_timeout)
            sock.connect(args.socket)
            if args.action == 'status':
                protocol.send(sock, {'action': 'status'})
                response = protocol.receive(sock)
                print(json.dumps(response['status'], indent=2))
                return 0
            protocol.send(sock, {'action': 'run', 'cwd': os.getcwd(), 'argv': command,
                                 'env': {key: value for key, value in os.environ.items()
                                         if key != PROGRESS_FILE_ENV}, 'override': args.override,
                                 'nice': os.getpriority(os.PRIO_PROCESS, 0), 'umask': current_umask()})
            protocol.send_streams(sock, (0, 1, 2))
            response = protocol.receive(sock)
            if 'id' not in response:
                raise protocol.ProtocolError('missing request id')
            request_id = response['id']
            publish_progress(progress_file, 'submitted', request_id)
            while True:
                response = protocol.receive(sock)
                if 'update' in response:
                    item = response['update']
                    remaining = item.get('remaining_seconds')
                    publish_progress(progress_file, 'queued' if remaining is not None else 'running',
                                     request_id, item)
                    suffix = f', {remaining:.0f}s remaining' if remaining is not None else ''
                    print(f"scheduler: {item['reason']}{suffix}", file=sys.stderr, flush=True)
                elif 'result' in response:
                    result = response['result']
                    state = result.get('state')
                    publish_progress(progress_file, state if state in
                                     {'finished', 'failed', 'cancelled', 'timed_out'} else 'failed', request_id)
                    if state == 'finished':
                        code = result['returncode']
                        return min(255, 128 - code) if code < 0 else min(255, code)
                    print(f'scheduler: {state}', file=sys.stderr)
                    return 1
                else:
                    raise protocol.ProtocolError('invalid service response')
    except KeyboardInterrupt:
        publish_progress(progress_file, 'cancelled', request_id)
        print('scheduler: cancellation requested; waiting build is removed and running build is terminated', file=sys.stderr)
        return 130
    except protocol.ProtocolError as exc:
        # Protocol framing wraps socket errors; preserve a useful liveness failure.
        if isinstance(exc.__cause__, TimeoutError):
            publish_progress(progress_file, 'unresponsive', request_id)
            print(f'scheduler: no service response within {args.heartbeat_timeout:g}s; '
                  'connection closed; check service status and cleanup before retrying', file=sys.stderr, flush=True)
        else:
            publish_progress(progress_file, 'failed', request_id)
            print(f'scheduler: {exc}', file=sys.stderr)
        return 1
    except TimeoutError:
        publish_progress(progress_file, 'unresponsive', request_id)
        print(f'scheduler: no service response within {args.heartbeat_timeout:g}s; '
              'connection closed; check service status and cleanup before retrying', file=sys.stderr, flush=True)
        return 1
    except (OSError, KeyError, ValueError) as exc:
        publish_progress(progress_file, 'failed', request_id)
        print(f'scheduler: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
