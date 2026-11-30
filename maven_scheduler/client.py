"""Command-line client for the experimental local Maven scheduler."""
import argparse
import json
import os
import socket
import sys

from . import protocol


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
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.connect(args.socket)
            if args.action == 'status':
                protocol.send(sock, {'action': 'status'})
                response = protocol.receive(sock)
                print(json.dumps(response['status'], indent=2))
                return 0
            protocol.send(sock, {'action': 'run', 'cwd': os.getcwd(), 'argv': command,
                                 'env': dict(os.environ), 'override': args.override,
                                 'nice': os.getpriority(os.PRIO_PROCESS, 0), 'umask': current_umask()})
            protocol.send_streams(sock, (0, 1, 2))
            response = protocol.receive(sock)
            if 'id' not in response:
                raise protocol.ProtocolError('missing request id')
            while True:
                response = protocol.receive(sock)
                if 'update' in response:
                    item = response['update']
                    remaining = item.get('remaining_seconds')
                    suffix = f', {remaining:.0f}s remaining' if remaining is not None else ''
                    print(f"scheduler: {item['reason']}{suffix}", file=sys.stderr)
                elif 'result' in response:
                    result = response['result']
                    state = result.get('state')
                    if state == 'finished':
                        code = result['returncode']
                        return min(255, 128 - code) if code < 0 else min(255, code)
                    print(f'scheduler: {state}', file=sys.stderr)
                    return 1
                else:
                    raise protocol.ProtocolError('invalid service response')
    except KeyboardInterrupt:
        print('scheduler: cancellation requested; waiting build is removed and running build is terminated', file=sys.stderr)
        return 130
    except (OSError, KeyError, ValueError, protocol.ProtocolError) as exc:
        print(f'scheduler: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
