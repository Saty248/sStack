import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest

from maven_scheduler.server import RequestHandler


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
