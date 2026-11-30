import os
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from maven_scheduler.server import RequestHandler
from maven_scheduler.coordinator import Coordinator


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
