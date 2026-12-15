import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from maven_scheduler.queue import AdmissionQueue


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.q = AdmissionQueue(20, 2, lambda: self.now)
        self.healthy = lambda: (True, 'healthy')

    def test_fifo_health_interval_and_release(self):
        a = self.q.submit('alice', '/a')
        b = self.q.submit('bob', '/b')
        self.assertEqual(self.q.advance(self.healthy)[0], None)
        self.now = 2
        self.assertEqual(self.q.advance(self.healthy)[0], a)
        self.now = 5
        self.assertIsNone(self.q.advance(self.healthy)[0])
        self.q.release(a, True)
        self.q.advance(self.healthy)
        self.now = 7
        self.assertEqual(self.q.advance(self.healthy)[0], b)

    def test_unhealthy_resets_and_timeout(self):
        a = self.q.submit('alice', '/a')
        self.q.advance(self.healthy)
        self.now = 1
        self.q.advance(lambda: (False, 'low memory'))
        self.now = 2
        self.assertIsNone(self.q.advance(self.healthy)[0])
        self.now = 20
        self.assertEqual(self.q.advance(self.healthy), (None, [a]))

    def test_override_cancel_and_uncertain_cleanup(self):
        a = self.q.submit('alice', '/a')
        b = self.q.submit('bob', '/b', override=True)
        self.assertTrue(self.q.status()['running'][0]['override'])
        self.assertTrue(self.q.cancel(a))
        self.q.release(b, False)
        self.q.submit('alice', '/c')
        self.now = 3
        self.assertIsNone(self.q.advance(self.healthy)[0])
        self.assertIn('uncertain', self.q.status()['blocked'])

    def test_concurrent_submissions_are_unique_and_admit_one(self):
        barrier = Barrier(12)
        def submit(index):
            barrier.wait()
            return self.q.submit(str(index), '/project')
        with ThreadPoolExecutor(max_workers=12) as pool:
            ids = list(pool.map(submit, range(12)))
        status = self.q.status()
        order = [item['id'] for item in status['waiting']]
        self.assertEqual(set(order), set(ids))
        self.assertEqual(len(order), len(set(order)))
        self.q.advance(self.healthy)
        self.now = 2
        with ThreadPoolExecutor(max_workers=12) as pool:
            admitted = list(pool.map(lambda _: self.q.advance(self.healthy)[0], range(12)))
        self.assertEqual([item for item in admitted if item], [order[0]])
        self.assertEqual(len(self.q.status()['running']), 1)

    def test_status_does_not_include_command_arguments(self):
        self.q.submit('alice', '/project')
        status = self.q.status()['waiting'][0]
        self.assertEqual(status['command'], 'Maven')
        self.assertNotIn('args', status)

    def test_measurement_cannot_admit_after_deadline(self):
        request = self.q.submit('alice', '/a')
        self.q.advance(self.healthy)
        self.now = 19
        def slow():
            self.now = 21
            return True, 'healthy'
        self.assertEqual(self.q.advance(slow), (None, [request]))
        self.assertEqual(self.q.status()['running'], [])

    def test_invalid_measurement_fails_closed(self):
        self.q.submit('alice', '/a')
        self.q.advance(lambda: ('yes', 'healthy'))
        self.now = 3
        self.assertIsNone(self.q.advance(lambda: ('yes', 'healthy'))[0])

    def test_configured_two_build_limit_and_exclusive_request(self):
        queue = AdmissionQueue(20, 1, lambda: self.now, max_concurrent_builds=2)
        first = queue.submit('alice', '/a')
        second = queue.submit('bob', '/b')
        third = queue.submit('carol', '/c')
        exclusive = queue.submit('dave', '/d', exclusive=True)
        healthy = lambda: (True, 'healthy')
        queue.advance(healthy)
        self.now = 1
        self.assertEqual(queue.advance(healthy)[0], first)
        queue.advance(healthy)
        self.now = 2
        self.assertEqual(queue.advance(healthy)[0], second)
        self.assertEqual(len(queue.status()['running']), 2)
        self.assertIsNone(queue.advance(healthy)[0])
        queue.release(first, True)
        queue.advance(healthy)
        self.now = 3
        self.assertEqual(queue.advance(healthy)[0], third)
        self.assertIsNone(queue.advance(healthy)[0])
        queue.release(second, True)
        queue.release(third, True)
        queue.advance(healthy)
        self.now = 3
        self.assertIsNone(queue.advance(healthy)[0])
        self.now = 4
        self.assertEqual(queue.advance(healthy)[0], exclusive)

    def test_measurement_exception_fails_closed(self):
        self.q.submit('alice', '/a')
        def fail():
            raise OSError('unavailable')
        self.q.advance(fail)
        self.assertIn('unavailable', self.q.status()['waiting'][0]['reason'])


if __name__ == '__main__':
    unittest.main()
