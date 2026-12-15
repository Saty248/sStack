import concurrent.futures
from pathlib import Path
import tempfile
import unittest

from remote_maven.store import Store


class DurableQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name))

    def request(self, name, **extra):
        return dict(request_id=name, repository='columbus', check_key='verify', snapshot={'digest':name}, **extra)

    def test_fifo_and_single_claim_across_connections(self):
        jobs = [self.store.submit('alice', self.request(str(i)))[0] for i in range(8)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            claimed = list(pool.map(lambda _: Store(self.store.root).claim(), range(8)))
        self.assertEqual([j['id'] for j in claimed if j], jobs[:1])
        self.store.state(jobs[0], 'passed', {'returncode':0})
        self.assertEqual(Store(self.store.root).claim()['id'], jobs[1])

    def test_claim_respects_two_job_limit(self):
        jobs = [self.store.submit('alice', self.request(str(i)))[0] for i in range(3)]
        self.assertEqual(self.store.claim(max_concurrent_jobs=2)['id'], jobs[0])
        self.assertEqual(self.store.claim(max_concurrent_jobs=2)['id'], jobs[1])
        self.assertIsNone(self.store.claim(max_concurrent_jobs=2))
        self.store.state(jobs[0], 'passed', {'returncode':0})
        self.assertEqual(self.store.claim(max_concurrent_jobs=2)['id'], jobs[2])

    def test_retried_submission_and_payload_conflict(self):
        first, created = self.store.submit('alice', self.request('retry'))
        self.assertTrue(created)
        self.assertEqual(self.store.submit('alice', self.request('retry')), (first, False))
        with self.assertRaises(ValueError):
            self.store.submit('alice', self.request('retry', argv=['different']))

    def test_supersession_never_cancels_running_or_other_checks(self):
        active = self.store.submit('alice', self.request('active', task='task'))[0]
        self.store.claim()
        old = self.store.submit('alice', self.request('old', task='task'))[0]
        other = self.store.submit('bob', self.request('other', task='task'))[0]
        latest = self.store.submit('alice', self.request('latest', task='task'))[0]
        self.assertEqual(self.store.get('alice', old)['state'], 'superseded')
        self.assertEqual(self.store.get('alice', active)['state'], 'preparing')
        self.store.state(active, 'passed')
        self.assertEqual(self.store.claim()['id'], other)
        self.store.state(other, 'passed')
        self.assertEqual(self.store.claim()['id'], latest)

    def test_owner_isolation_queue_expiry_and_restart(self):
        job = self.store.submit('alice', self.request('expired'), queue_seconds=-1)[0]
        with self.assertRaises(ValueError):
            self.store.get('bob', job)
        self.assertIsNone(Store(self.store.root).claim())
        self.assertEqual(self.store.get('alice', job)['state'], 'queue_timed_out')
        job = self.store.submit('alice', self.request('persistent'))[0]
        self.assertEqual(Store(self.store.root).claim()['id'], job)
        self.assertEqual(Store(self.store.root).recover()[0]['id'], job)

    def test_uncertain_cleanup_blocks_next_job(self):
        first = self.store.submit('alice', self.request('first'))[0]
        self.store.submit('alice', self.request('second'))
        self.store.claim()
        self.store.state(first, 'cleanup_blocked')
        self.assertIsNone(self.store.claim())

    def test_repeated_checks_of_unchanged_source_are_not_superseded(self):
        first=self.request('first',task='same')
        second={**first,'request_id':'second'}
        a=self.store.submit('alice',first)[0]
        b=self.store.submit('alice',second)[0]
        self.assertNotEqual(a,b)
        self.assertEqual(self.store.get('alice',a)['state'],'queued')

    def test_waiting_expiry_does_not_wait_for_active_build(self):
        first=self.store.submit('alice',self.request('active'))[0]
        self.store.claim()
        expired=self.store.submit('alice',self.request('waiting'),queue_seconds=-1)[0]
        self.store.expire()
        self.assertEqual(self.store.get('alice',expired)['state'],'queue_timed_out')
        self.assertEqual(self.store.get('alice',first)['state'],'preparing')

    def test_status_reads_are_not_blocked_by_an_uncommitted_writer(self):
        job=self.store.submit('alice',self.request('reader'))[0]
        with self.store.transaction() as db:
            db.execute("UPDATE jobs SET state='preparing' WHERE id=?",(job,))
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                value=pool.submit(self.store.get,'alice',job).result(timeout=2)
                self.assertEqual(value['state'],'queued')

    def test_maintenance_pause_preserves_accepted_retries_and_status(self):
        request=self.request('accepted')
        job=self.store.submit('alice',request)[0]
        with self.store.transaction() as db:
            db.execute("INSERT INTO settings VALUES('accepting','0')")
        self.assertEqual(self.store.submit('alice',request),(job,False))
        with self.assertRaisesRegex(ValueError,'paused'):
            self.store.submit('alice',self.request('new'))
        self.assertEqual(self.store.claim()['id'],job)
