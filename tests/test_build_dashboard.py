import base64
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from build_dashboard.server import Observer, Server, command


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.db = sqlite3.connect(self.root / 'jobs.sqlite3')
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('''CREATE TABLE jobs (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT, owner TEXT,
            state TEXT, created REAL, started REAL, updated REAL,
            deadline REAL, spec TEXT, result TEXT)''')
        self.db.commit()
        self.config = {'root': str(self.root), 'port': 0,
                       'auth_sha256': hashlib.sha256(b'owner:random-test-password').hexdigest()}

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def job(self, number, state='queued', start=None, duration=None, argv=None):
        now = time.time()
        argv = argv or ['mvn', '-T', '2', 'verify', '-pl', 'common,user-app', '-am']
        spec = {'argv': argv, 'snapshot': {'digest': 'abcd'},
                'environment': {'SECRET': 'never-show-this'},
                'callback': {'url': 'https://secret.invalid/private-callback'}}
        result = None if duration is None else {'finished_at': start + duration,
                  'returncode': 0, 'cleanup_verified': True,
                  'test_counts': {'tests': 10, 'failures': 0, 'errors': 0, 'skipped': 0},
                  'artifacts': {'large-private-name': 'not-public'}}
        job = f'{number:032x}'
        self.db.execute('INSERT INTO jobs (id,owner,state,created,started,updated,deadline,spec,result) VALUES(?,?,?,?,?,?,?,?,?)',
                        (job, '1000', state, now - 60, start, now, now + 3600,
                         json.dumps(spec), json.dumps(result) if result else None))
        self.db.commit()
        return job

    def test_queue_order_and_per_command_successful_average(self):
        start = time.time() - 500
        self.job(1, 'passed', start, 100)
        self.job(2, 'passed', start, 200)
        self.job(3, 'failed', start, 2)
        self.job(4, 'passed', start, 900, ['mvn', '-T', '1', 'verify'])
        self.job(5, 'running', start)
        first = self.job(6)
        second = self.job(7)
        data = Observer(self.config).snapshot()
        self.assertEqual([(r['id'], r['position']) for r in data['queued']], [(first, 1), (second, 2)])
        self.assertEqual(data['active'][0]['historical']['mean_seconds'], 150)
        self.assertEqual(data['active'][0]['historical']['count'], 2)
        self.assertEqual(data['overall']['count'], 3)
        self.assertEqual(data['counts']['failed'], 1)

    def test_private_spec_and_arbitrary_maven_properties_are_not_exposed(self):
        self.job(1, argv=['mvn', '-T2', '-Plocal', 'verify', '-Dpassword=never-show-this'])
        data = json.dumps(Observer(self.config).snapshot())
        for private in ['never-show-this', 'private-callback', 'large-private-name', 'password=']:
            self.assertNotIn(private, data)
        self.assertEqual(command(['mvn', '-T2', '-Plocal', 'verify'])['threads'], '2')
        self.assertEqual(command(['mvn', '-T2', '-Plocal', 'verify'])['profiles'], 'local')

    def test_total_waiting_and_execution_times_follow_job_timestamps(self):
        preparing = self.job(10, 'preparing')
        running = self.job(11, 'running', 2000)
        finished = self.job(12, 'passed', 2000, 600)
        cancelled = self.job(13, 'cancelled')
        self.db.execute('UPDATE jobs SET created=1000,updated=2500')
        self.db.commit()
        with patch('build_dashboard.server.time.time', return_value=4000):
            data = Observer(self.config).snapshot()
        rows = {row['id']: row for row in [*data['active'], *data['recent']]}
        self.assertEqual(rows[preparing]['total_elapsed_seconds'], 3000)
        self.assertIsNone(rows[preparing]['elapsed_seconds'])
        self.assertEqual(rows[preparing]['waiting_seconds'], 3000)
        self.assertEqual(rows[running]['total_elapsed_seconds'], 3000)
        self.assertEqual(rows[running]['elapsed_seconds'], 2000)
        self.assertEqual(rows[running]['waiting_seconds'], 1000)
        self.assertEqual(rows[finished]['total_elapsed_seconds'], 1600)
        self.assertEqual(rows[finished]['elapsed_seconds'], 600)
        self.assertEqual(rows[finished]['waiting_seconds'], 1000)
        self.assertEqual(rows[cancelled]['total_elapsed_seconds'], 1500)
        self.assertEqual(rows[cancelled]['waiting_seconds'], 1500)

    def test_observing_wal_database_does_not_write_or_block_writer(self):
        self.job(1)
        observer = Observer(self.config)
        before = self.db.total_changes
        for _ in range(10):
            observer.cached_at = 0
            observer.snapshot()
            self.db.execute('UPDATE jobs SET updated=?', (time.time(),))
            self.db.commit()
        self.assertEqual(self.db.total_changes - before, 10)
        self.assertEqual(self.db.execute('SELECT count(*) FROM jobs').fetchone()[0], 1)
        ro = sqlite3.connect((self.root/'jobs.sqlite3').as_uri()+'?mode=ro', uri=True)
        with self.assertRaises(sqlite3.OperationalError):
            ro.execute("UPDATE jobs SET state='cancelled'")
        ro.close()

    def test_progress_is_bounded_and_only_returns_test_milestones(self):
        job = self.job(1)
        directory = self.root/'jobs'/job
        directory.mkdir(parents=True)
        (directory/'maven.log').write_text('secret='+'x'*70000+'\n'
            '[INFO] Running example.RealTest\n'
            '[INFO] Tests run: 3, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 0.1 s -- in example.RealTest\n'
            'password=do-not-display\n[INFO] arbitrary secret=do-not-display\n')
        data = Observer(self.config).progress(job)
        self.assertEqual(len(data['lines']), 2)
        self.assertNotIn('secret', json.dumps(data))
        self.assertNotIn('do-not-display', json.dumps(data))
        with self.assertRaises(ValueError):
            Observer(self.config).progress('../../etc/passwd')
        (directory/'maven.log').unlink()
        (directory/'maven.log').symlink_to('/etc/passwd')
        with self.assertRaises(OSError):
            Observer(self.config).progress(job)

    def test_authentication_and_read_only_http_boundary(self):
        self.job(1)
        server = Server(self.config)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f'http://127.0.0.1:{server.server_port}'
        auth = 'Basic '+base64.b64encode(b'owner:random-test-password').decode()
        try:
            for path in ['/', '/api/status', '/api/jobs/'+'0'*32+'/progress']:
                with self.assertRaises(HTTPError) as context:
                    urlopen(url+path, timeout=2)
                self.assertEqual(context.exception.code, 401)
                context.exception.close()
            with urlopen(Request(url+'/api/status', headers={'Authorization': auth}), timeout=2) as response:
                data = json.load(response)
                self.assertEqual(data['counts']['queued'], 1)
                self.assertGreaterEqual(data['server_time'], data['observed_at'])
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
            with self.assertRaises(HTTPError) as context:
                urlopen(Request(url+'/api/cancel', data=b'{}', headers={'Authorization': auth}), timeout=2)
            self.assertEqual(context.exception.code, 405)
            context.exception.close()
            with urlopen(url+'/healthz', timeout=2) as response:
                self.assertTrue(json.load(response)['ok'])
            with urlopen(Request(url+'/', headers={'Authorization': auth}), timeout=2) as response:
                self.assertIn(b'Build room', response.read())
            self.assertEqual(self.db.execute('SELECT state FROM jobs').fetchone()[0], 'queued')
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_authentication_and_loopback_are_required(self):
        for extra in [{'host':'0.0.0.0'}, {'auth_sha256':''}]:
            with self.assertRaises(ValueError):
                Server({**self.config, **extra})


if __name__ == '__main__':
    unittest.main()
