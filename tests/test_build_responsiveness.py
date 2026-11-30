"""Queue responsiveness through real checkpoint/client/server, without Maven."""
import json
import os
from pathlib import Path
import select
import signal
import socket
import subprocess
import sys
import threading
import time
import unittest

from maven_scheduler.coordinator import Coordinator
from maven_scheduler.server import RequestHandler
import test_deliver_v2 as fixtures


class NoBuildGroups:
    def reconcile(self):
        pass


class BuildResponsivenessTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.DeliverV2Tests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.start()
        self.directory = Path(self.fixture.cp('path').stdout.strip())
        self.prefix = [sys.executable, str(fixtures.CHECKPOINT), '--project', str(self.fixture.project),
                       '--task', 'count-fix', '--state-root', str(self.fixture.root / 'state')]

    def start_command(self, *args, env=None):
        process = subprocess.Popen([*self.prefix, 'run', '--key', 'check:verify', '--', *args],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, env=env)
        def cleanup():
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
            process.communicate(timeout=5)
        self.addCleanup(cleanup)
        return process

    def test_real_queue_exposes_safe_progress_and_status_without_releasing_write_lock(self):
        path = str(self.fixture.root / 'socket')
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(path)
        listener.listen(4)
        listener.settimeout(.1)
        coordinator = Coordinator(NoBuildGroups(),
                                  lambda: (False, 'available memory 1 bytes below 10 private-secret'),
                                  30, .01, clock=time.monotonic, view_validator=lambda: None)
        stop = threading.Event()
        workers, errors = [], []
        def handle(conn):
            try:
                with conn:
                    conn.settimeout(3)
                    RequestHandler(coordinator).handle(conn)
            except Exception as exc:
                errors.append(exc)
        def serve():
            while not stop.is_set():
                try:
                    conn, _ = listener.accept()
                except socket.timeout:
                    continue
                worker = threading.Thread(target=handle, args=(conn,), daemon=True)
                workers.append(worker)
                worker.start()
        def tick():
            while not stop.is_set():
                coordinator.tick()
                stop.wait(.02)
        for target in (serve, tick):
            worker = threading.Thread(target=target, daemon=True)
            workers.append(worker)
            worker.start()
        def close_server():
            stop.set()
            for worker in workers:
                worker.join(3)
            listener.close()
        self.addCleanup(close_server)
        bindir = self.fixture.root / 'bin'
        bindir.mkdir()
        executable = bindir / 'maven-schedule'
        executable.write_text('#!' + sys.executable + '\nimport sys\n'
                              'sys.path.insert(0, ' + repr(str(fixtures.ROOT)) + ')\n'
                              'from maven_scheduler.client import main\n'
                              'raise SystemExit(main(["--socket", ' + repr(path) + ', *sys.argv[1:]]))\n')
        executable.chmod(0o700)
        env = {'PATH': str(bindir) + ':/usr/bin:/bin', 'PYTHONPATH': str(fixtures.ROOT)}
        process = self.start_command('mvn', 'verify', env=env)
        visible = []
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            ready, _, _ = select.select([process.stderr], [], [], .2)
            if ready:
                line = process.stderr.readline()
                visible.append(line)
                if 'scheduler=queued' in line and 'wait=resources' in line:
                    break
        else:
            self.fail('Queued status did not reach live stderr')
        self.assertIsNone(process.poll(), 'Build request ended before status inspection')
        status = subprocess.run([*self.prefix, 'status'], capture_output=True, text=True, timeout=2)
        self.assertEqual(status.returncode, 0, status.stderr)
        state = json.loads(status.stdout)
        active = state['active_command']
        self.assertFalse(active['stale'])
        self.assertEqual(active['scheduler']['state'], 'queued')
        self.assertEqual(active['scheduler']['wait_reason'], 'resources')
        self.assertIn('remaining_seconds', active['scheduler'])
        self.assertFalse(state['receipts'][-1]['passed'])
        self.assertIsNone(state['receipts'][-1]['exit_code'])
        mutation = subprocess.run([*self.prefix, 'approve', '--user-ref', 'concurrent-fixture'],
                                  capture_output=True, text=True, timeout=2)
        self.assertNotEqual(mutation.returncode, 0)
        self.assertIn('Another checkpoint operation is active', mutation.stderr)
        direct = subprocess.run([sys.executable, '-m', 'maven_scheduler.client', '--socket', path, 'status'],
                                env=env, capture_output=True, text=True, timeout=2)
        self.assertEqual(direct.returncode, 0, direct.stderr)
        self.assertTrue(json.loads(direct.stdout)['waiting'])
        self.assertEqual((self.directory / 'active-command.json').stat().st_mode & 0o777, 0o600)
        self.assertNotIn('private-secret', status.stdout + ''.join(visible))
        self.assertTrue(coordinator.cancel(active['scheduler']['request_id']))
        stdout, stderr = process.communicate(timeout=6)
        self.assertNotIn('private-secret', stdout + stderr)
        self.assertEqual(process.returncode, 1)
        receipt = json.loads(stdout)['receipts'][-1]
        self.assertIsNone(receipt['timeout_seconds'])
        self.assertIn('private-secret', Path(receipt['artifact']).read_text())
        self.assertIn('cancelled', Path(receipt['artifact']).read_text())
        self.assertIsNone(self.fixture.cp('status')['active_command'])
        self.assertFalse(coordinator.processes)
        self.assertEqual(errors, [])

    def test_interrupted_recheck_cannot_reuse_an_older_pass(self):
        self.fixture.checks()
        self.assertTrue(self.fixture.cp('gate')['passed'])
        process = self.start_command(sys.executable, '-c', 'import time; time.sleep(30)')
        ready, _, _ = select.select([process.stderr], [], [], 3)
        self.assertTrue(ready)
        self.assertIn('command active', process.stderr.readline())
        status = subprocess.run([*self.prefix, 'status'], capture_output=True, text=True, timeout=2)
        self.assertFalse(json.loads(status.stdout)['receipts'][-1]['passed'])
        process.send_signal(signal.SIGINT)
        process.communicate(timeout=3)
        self.assertNotEqual(process.returncode, 0)
        self.fixture.cp('gate', ok=False)
        self.assertIsNone(self.fixture.cp('status')['active_command'])

    def test_status_marks_abandoned_progress_stale(self):
        (self.directory / 'active-command.json').write_text(json.dumps({
            'heartbeat_at': time.time() - 60, 'key': 'check:verify'}))
        self.assertTrue(self.fixture.cp('status')['active_command']['stale'])


if __name__ == '__main__':
    unittest.main()
