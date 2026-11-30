import unittest
import signal
from maven_scheduler.coordinator import Coordinator


class Groups:
    def __init__(self):
        self.live = True
        self.removed = []
        self.checked = False
        self.killed = []
        self.signals = []
    def reconcile(self):
        self.checked = True
    def signal_all(self, request, signum):
        self.signals.append((request, signum))
    def kill(self, request):
        self.killed.append(request)
    def populated(self, request):
        return self.live
    def remove_empty(self, request):
        if self.live:
            raise RuntimeError('still populated')
        self.removed.append(request)


class Process:
    def __init__(self):
        self.code = None
        self.signals = []
    def poll(self):
        return self.code
    @property
    def returncode(self):
        return self.code
    def send_signal(self, signum):
        self.signals.append(signum)


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.groups = Groups()
        self.launched = []
        def launcher(groups, request, *args, **kwargs):
            process = Process()
            self.launched.append((request, process))
            return process
        self.coordinator = Coordinator(self.groups, lambda: (True, 'healthy'), 30, 1,
                                       clock=lambda: self.now, launcher=launcher, view_validator=lambda: None)
    def submit(self):
        return self.coordinator.submit('alice', '/project', 1, ['mvn', '-Dpassword=secret'], {}, nice=10, umask=0o077)
    def test_status_reports_memory_only_policy(self):
        coordinator = Coordinator(Groups(), lambda: (True, 'healthy'), 30, 1,
                                  clock=lambda: self.now, view_validator=lambda: None,
                                  cpu_checks=False)
        self.assertFalse(coordinator.status()['cpu_checks'])

    def test_status_identifies_dynamic_estimate(self):
        coordinator = Coordinator(Groups(), lambda: (True, 'healthy'), 30, 1,
                                  clock=lambda: self.now, view_validator=lambda: None,
                                  cpu_checks=False, memory_mode='dynamic',
                                  dynamic_memory_capacity_bytes=16 * 1024**3)
        status = coordinator.status()
        self.assertEqual(status['memory_mode'], 'dynamic')
        self.assertEqual(status['dynamic_memory_capacity_bytes'], 16 * 1024**3)

    def test_unverified_host_view_prevents_startup(self):
        def reject():
            raise RuntimeError('unverified namespace')
        groups = Groups()
        with self.assertRaisesRegex(RuntimeError, 'unverified namespace'):
            Coordinator(groups, lambda: (True, 'healthy'), 30, 1,
                        clock=lambda: self.now, view_validator=reject)
        self.assertFalse(groups.checked)

    def test_descendant_keeps_admission_and_status_redacts_arguments(self):
        first = self.submit()
        second = self.submit()
        self.coordinator.tick()
        self.now = 1
        self.coordinator.tick()
        self.assertEqual(self.launched[0][0], first)
        self.assertNotIn('secret', str(self.coordinator.status()))
        self.launched[0][1].code = 0
        self.now = 3
        self.coordinator.tick()
        self.assertEqual(len(self.launched), 1)
        self.groups.live = False
        self.coordinator.tick()
        self.now = 4
        self.coordinator.tick()
        self.assertEqual(self.launched[1][0], second)
        self.assertEqual(self.groups.removed, [first])
    def test_signal_keeps_admission_until_cgroup_empty(self):
        first = self.submit()
        self.submit()
        self.coordinator.tick()
        self.now = 1
        self.coordinator.tick()
        process = self.launched[0][1]
        self.assertTrue(self.coordinator.terminate(first, signal.SIGTERM))
        self.assertEqual(self.groups.signals, [(first, signal.SIGTERM)])
        process.code = -signal.SIGTERM
        self.now = 4
        self.coordinator.tick()
        self.assertEqual(len(self.launched), 1)
        self.assertFalse(self.coordinator.terminate('missing', signal.SIGTERM))

    def test_forced_stop_does_not_release_admission(self):
        request = self.submit()
        self.submit()
        self.coordinator.tick()
        self.now = 1
        self.coordinator.tick()
        self.assertTrue(self.coordinator.force_stop(request))
        self.assertEqual(self.groups.killed, [request])
        self.launched[0][1].code = -signal.SIGKILL
        self.now = 4
        self.coordinator.tick()
        self.assertEqual(len(self.launched), 1)

    def test_cancel_removes_private_payload(self):
        request = self.submit()
        self.assertTrue(self.coordinator.cancel(request))
        self.assertNotIn(request, self.coordinator.pending)
    def test_override_is_visible_and_can_overlap_ordinary_build(self):
        ordinary = self.submit()
        self.coordinator.tick()
        self.now = 1
        self.coordinator.tick()
        override = self.coordinator.submit('bob', '/project', 1, ['mvn'], {}, nice=10, umask=0o077, override=True)
        self.assertEqual([r for r, _ in self.launched], [ordinary, override])
        running = self.coordinator.status()['running']
        self.assertEqual([r['override'] for r in running], [False, True])
        self.launched[1][1].code = 0
        self.groups.live = False
        self.coordinator.tick()
        self.assertEqual([r['id'] for r in self.coordinator.status()['running']], [ordinary])

    def test_results_are_consumed_after_verified_cleanup(self):
        request = self.submit()
        self.coordinator.tick()
        self.now = 1
        self.coordinator.tick()
        self.launched[0][1].code = 7
        self.coordinator.tick()
        self.assertIsNone(self.coordinator.take_result(request))
        self.groups.live = False
        self.coordinator.tick()
        self.assertEqual(self.coordinator.take_result(request), {'state': 'finished', 'returncode': 7})
        self.assertIsNone(self.coordinator.take_result(request))

    def test_abandoned_result_is_discarded_only_after_cleanup(self):
        request = self.submit()
        self.coordinator.tick()
        self.now = 1
        self.coordinator.tick()
        self.coordinator.abandon(request)
        self.launched[0][1].code = 0
        self.coordinator.tick()
        self.assertIn(request, self.coordinator.abandoned)
        self.groups.live = False
        self.coordinator.tick()
        self.assertIsNone(self.coordinator.take_result(request))
        self.assertNotIn(request, self.coordinator.abandoned)

    def test_timeout_result(self):
        request = self.submit()
        self.now = 30
        self.coordinator.tick()
        self.assertEqual(self.coordinator.take_result(request), {'state': 'timed_out'})

    def test_launcher_failure_blocks_following_builds(self):
        def fail(*args, **kwargs):
            raise RuntimeError('failure')
        self.coordinator.launcher = fail
        self.submit()
        self.submit()
        self.coordinator.tick()
        self.now = 1
        self.coordinator.tick()
        self.now = 5
        self.coordinator.tick()
        self.assertIn('uncertain', self.coordinator.status()['blocked'])
        self.assertEqual(len(self.coordinator.status()['waiting']), 1)


if __name__ == '__main__':
    unittest.main()
