import os
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from maven_scheduler.server import RequestHandler
from maven_scheduler.coordinator import Coordinator
from maven_scheduler import protocol


class FakeGroups:
    """Exercise the real launcher without changing kernel cgroups."""
    def reconcile(self): pass
    def create(self, request): pass
    def attach(self, request, pid): pass
    def populated(self, request): return False
    def remove_empty(self, request): pass


class FinishedCoordinator:
    def __init__(self):
        self.submitted = None
    def submit(self, owner, cwd, uid, argv, env, **kwargs):
        self.submitted = (owner, uid, argv, kwargs['override'])
        return 'test-id'
    def take_result(self, request):
        return {'state': 'finished', 'returncode': 7}
    def status(self):
        return {'waiting': [], 'running': []}


class ClientTests(unittest.TestCase):
    def scripted_client(self, action, respond, *, progress=True):
        with tempfile.TemporaryDirectory(prefix='maven-heartbeat-') as tmp:
            root = Path(tmp)
            path = str(root / 'socket')
            progress_path = root / 'progress.json'
            if progress == 'unwritable':
                progress_path = root / 'missing/progress.json'
            with socket.socket(socket.AF_UNIX) as listener:
                listener.bind(path)
                listener.listen(1)
                errors = []
                def serve():
                    streams = ()
                    try:
                        conn, _ = listener.accept()
                        with conn:
                            conn.settimeout(3)
                            request = protocol.receive(conn)
                            if action == 'run':
                                streams = protocol.receive_streams(conn)
                                self.assertNotIn('MAVEN_SCHEDULER_PROGRESS_FILE', request['env'])
                            respond(conn)
                    except Exception as exc:
                        errors.append(exc)
                    finally:
                        for fd in streams:
                            os.close(fd)
                worker = threading.Thread(target=serve, daemon=True)
                worker.start()
                command = [sys.executable, '-m', 'maven_scheduler.client', '--socket', path,
                           '--heartbeat-timeout', '.2', action]
                if action == 'run':
                    command += ['--', 'mvn', 'verify']
                env = dict(os.environ)
                env.pop('MAVEN_SCHEDULER_PROGRESS_FILE', None)
                if progress:
                    env['MAVEN_SCHEDULER_PROGRESS_FILE'] = str(progress_path)
                try:
                    result = subprocess.run(command, env=env, stdin=subprocess.DEVNULL,
                                            text=True, capture_output=True, timeout=4)
                finally:
                    worker.join(4)
                self.assertFalse(worker.is_alive())
                self.assertEqual(errors, [])
                value = json.loads(progress_path.read_text()) if progress_path.exists() else None
                mode = progress_path.stat().st_mode & 0o777 if progress_path.exists() else None
                return result, value, mode

    def test_missing_service_responses_and_partial_frames_fail_promptly(self):
        for action, partial, ack in (('status', False, False), ('status', True, False),
                                     ('run', False, False), ('run', False, True)):
            with self.subTest(action=action, partial=partial, ack=ack):
                def stall(conn):
                    if ack:
                        protocol.send(conn, {'id': 'a' * 32})
                    elif partial:
                        conn.sendall(struct.pack('!I', 20) + b'{')
                    self.assertEqual(conn.recv(1), b'')
                result, progress, _ = self.scripted_client(action, stall)
                self.assertEqual(result.returncode, 1)
                self.assertIn('no service response', result.stderr)
                if action == 'run':
                    self.assertEqual(progress['state'], 'unresponsive')

    def test_heartbeats_keep_long_queue_and_build_alive_and_status_is_private(self):
        def respond(conn):
            protocol.send(conn, {'id': 'b' * 32})
            for index in range(8):
                protocol.send(conn, {'update': {'reason': 'available memory secret-output',
                                               'elapsed_seconds': index,
                                               'remaining_seconds': 20 - index if index < 4 else None}})
                time.sleep(.05)
            protocol.send(conn, {'result': {'state': 'finished', 'returncode': 0}})
        result, progress, mode = self.scripted_client('run', respond)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(progress['state'], 'finished')
        self.assertEqual(progress['request_id'], 'b' * 32)
        self.assertEqual(mode, 0o600)
        self.assertNotIn('secret-output', json.dumps(progress))

    def test_unavailable_telemetry_file_does_not_abort_a_responsive_build(self):
        def respond(conn):
            protocol.send(conn, {'id': 'c' * 32})
            protocol.send(conn, {'result': {'state': 'finished', 'returncode': 0}})
        result, progress, _ = self.scripted_client('run', respond, progress='unwritable')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(progress)
        self.assertIn('progress file unavailable', result.stderr)

    def test_invalid_heartbeat_timeouts_are_rejected(self):
        for value in ('0', '-1', 'nan', 'inf'):
            result = subprocess.run([sys.executable, '-m', 'maven_scheduler.client',
                                     '--heartbeat-timeout', value, 'status'],
                                    text=True, capture_output=True, timeout=3)
            self.assertEqual(result.returncode, 2)

    def test_build_preserves_client_priority_and_private_file_permissions(self):
        with tempfile.TemporaryDirectory(prefix='maven-context-') as tmp:
            root = Path(tmp)
            executable = root / 'mvn'
            executable.write_text('#!' + sys.executable + '\n'
                                  'import json,os,stat\n'
                                  'with open("artifact", "w") as stream: stream.write("private")\n'
                                  'print(json.dumps({"nice":os.getpriority(os.PRIO_PROCESS,0),'
                                  '"mode":stat.S_IMODE(os.stat("artifact").st_mode)}))\n')
            executable.chmod(0o700)
            path = str(root / 'socket')
            listener = socket.socket(socket.AF_UNIX)
            listener.bind(path)
            listener.listen(1)
            coordinator = Coordinator(FakeGroups(), lambda: (True, 'healthy'), 10, .01,
                                      clock=time.monotonic, view_validator=lambda: None)
            stop = threading.Event()
            errors = []
            def serve():
                try:
                    conn, _ = listener.accept()
                    with conn:
                        RequestHandler(coordinator).handle(conn)
                except Exception as exc:
                    errors.append(exc)
            def tick():
                while not stop.is_set():
                    coordinator.tick()
                    stop.wait(.01)
            handler = threading.Thread(target=serve)
            worker = threading.Thread(target=tick)
            handler.start()
            worker.start()
            try:
                code = ('import os; os.nice(19); os.umask(0o077); '
                        'from maven_scheduler.client import main; raise SystemExit(main())')
                result = subprocess.run([sys.executable, '-c', code, '--socket', path, 'run', '--', 'mvn'],
                                        cwd=tmp, env=dict(os.environ,
                                            PYTHONPATH=str(Path(__file__).resolve().parents[1]),
                                            PATH=tmp + ':/usr/bin:/bin'),
                                        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
            finally:
                stop.set()
                listener.close()
                handler.join(5)
                worker.join(5)
            self.assertFalse(handler.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {'nice': 19, 'mode': 0o600})

    def test_client_sends_build_and_returns_build_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / 'socket')
            listener = socket.socket(socket.AF_UNIX)
            listener.bind(path)
            listener.listen(1)
            coordinator = FinishedCoordinator()
            def serve():
                conn, _ = listener.accept()
                with conn:
                    RequestHandler(coordinator).handle(conn)
            thread = threading.Thread(target=serve)
            thread.start()
            try:
                result = subprocess.run([sys.executable, '-m', 'maven_scheduler.client',
                                         '--socket', path, 'run', '--override', '--',
                                         'mvn', '-Dpassword=secret', 'verify'],
                                        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
            finally:
                thread.join(5)
                listener.close()
            self.assertFalse(thread.is_alive())
            self.assertEqual(result.returncode, 7, result.stderr)
            self.assertIn('WARNING', result.stderr)
            self.assertNotIn('secret', result.stderr)
            self.assertEqual(coordinator.submitted[1:],
                             (os.getuid(), ['mvn', '-Dpassword=secret', 'verify'], True))


if __name__ == '__main__':
    unittest.main()
