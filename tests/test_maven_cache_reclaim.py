import errno
from pathlib import Path
import tempfile
import unittest

from maven_scheduler.cache_reclaim import reclaim_once, read_budget
from maven_scheduler.resources import sample


GIB = 1024**3


class CacheReclaimTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.proc, self.cgroups = root/'proc', root/'cgroup'
        self.target = self.cgroups/'builds'
        self.target.mkdir(parents=True)
        self.proc.mkdir()
        (self.proc/'meminfo').write_text(f'MemAvailable: {29*1024**2} kB\n')
        (self.proc/'self').mkdir()
        (self.proc/'self/cgroup').write_text('0::/builds\n')
        (self.target/'memory.current').write_text(str(18*GIB + 100*1024**2))
        (self.target/'memory.high').write_text(str(26*GIB))
        (self.target/'memory.max').write_text(str(28*GIB))
        (self.target/'memory.stat').write_text(f'inactive_file {14*GIB}\nfile_dirty 0\nfile_writeback 0\n')
        (self.target/'memory.reclaim').touch()
        self.config = {'min_available_bytes': 8*GIB, 'healthy_seconds': 5, 'cpu_checks': False}
        self.status = {'running': [], 'waiting': [{'reason': f'available memory {8*GIB-100*1024**2} bytes below {8*GIB}'}], 'blocked': None}
        self.writes = []

    def status_reader(self):
        return self.status

    def run_reclaim(self, **options):
        return reclaim_once(self.config, self.target, self.status_reader,
                            proc=self.proc, cgroup=self.cgroups, **options)

    def writer(self, path, request):
        self.writes.append((path, request))
        amount = int(request.split()[0])
        used = int((self.target/'memory.current').read_text())
        (self.target/'memory.current').write_text(str(used-amount))

    def test_cached_memory_block_is_reclaimed_then_real_budget_is_healthy(self):
        self.assertLess(read_budget(self.target, self.proc, self.cgroups)['headroom_bytes'], 8*GIB)
        self.assertFalse(sample(self.config, self.proc, self.cgroups)[0])
        result = self.run_reclaim(apply=True, writer=self.writer)
        self.assertEqual(result['state'], 'reclaimed')
        self.assertGreaterEqual(result['after_headroom_bytes'], 8*GIB)
        self.assertTrue(sample(self.config, self.proc, self.cgroups)[0])
        self.assertLessEqual(result['requested_bytes'], 512*1024**2)
        self.assertEqual(self.writes[0][0], self.target/'memory.reclaim')
        self.assertTrue(self.writes[0][1].endswith(' swappiness=0\n'))
        self.assertEqual((self.target/'memory.high').read_text(), str(26*GIB))
        self.assertEqual((self.target/'memory.max').read_text(), str(28*GIB))
        again = self.run_reclaim(apply=True, writer=self.writer)
        self.assertEqual(again['state'], 'skipped')
        self.assertEqual(len(self.writes), 1)

    def test_dry_run_never_changes_memory(self):
        before = (self.target/'memory.current').read_text()
        result = self.run_reclaim(writer=self.writer)
        self.assertEqual(result['state'], 'would_reclaim')
        self.assertEqual(self.writes, [])
        self.assertEqual((self.target/'memory.current').read_text(), before)

    def test_running_empty_cleanup_and_non_memory_waits_never_reclaim(self):
        for status in [
            {**self.status, 'running': [{'id':'active'}]},
            {**self.status, 'waiting': []},
            {**self.status, 'blocked': 'cleanup uncertain'},
            {**self.status, 'waiting': [{'reason':'waiting for sustained healthy resources'}]},
            {**self.status, 'waiting': [{'reason':'CPU pressure high'}]},
        ]:
            self.status = status
            self.assertEqual(self.run_reclaim(apply=True, writer=self.writer)['state'], 'skipped')
        self.assertEqual(self.writes, [])

    def test_real_host_pressure_and_insufficient_clean_cache_do_not_reclaim(self):
        (self.proc/'meminfo').write_text(f'MemAvailable: {7*1024**2} kB\n')
        self.assertEqual(self.run_reclaim(apply=True, writer=self.writer)['state'], 'skipped')
        (self.proc/'meminfo').write_text(f'MemAvailable: {29*1024**2} kB\n')
        (self.target/'memory.stat').write_text('inactive_file 1000\nfile_dirty 500\nfile_writeback 500\n')
        self.assertEqual(self.run_reclaim(apply=True, writer=self.writer)['state'], 'skipped')
        self.assertEqual(self.writes, [])

    def test_new_running_job_on_second_status_check_prevents_write(self):
        count = 0
        def status():
            nonlocal count
            count += 1
            return self.status if count == 1 else {**self.status, 'running':[{'id':'new'}]}
        result = reclaim_once(self.config, self.target, status, proc=self.proc,
                              cgroup=self.cgroups, apply=True, writer=self.writer)
        self.assertEqual(result['state'], 'skipped')
        self.assertEqual(self.writes, [])

    def test_missing_or_invalid_measurements_fail_closed(self):
        for content in ['inactive_file 1000\nfile_dirty 0\n',
                        'inactive_file -1\nfile_dirty 0\nfile_writeback 0\n']:
            (self.target/'memory.stat').write_text(content)
            with self.assertRaises(ValueError):
                self.run_reclaim(apply=True, writer=self.writer)
        self.assertEqual(self.writes, [])

    def test_partial_kernel_reclaim_is_measured_and_unsupported_flags_do_not_fallback(self):
        def partial(path, request):
            self.writer(path, request)
            raise OSError(errno.EAGAIN, 'partial reclaim')
        result = self.run_reclaim(apply=True, writer=partial)
        self.assertEqual(result['state'], 'partial_reclaim')
        self.assertGreaterEqual(result['after_headroom_bytes'], 8*GIB)
        (self.target/'memory.current').write_text(str(19*GIB))
        def unsupported(path, request):
            raise OSError(errno.EINVAL, 'unsupported swappiness')
        with self.assertRaises(OSError):
            self.run_reclaim(apply=True, writer=unsupported)

    def test_config_and_daemon_threshold_mismatch_is_not_applied(self):
        self.status['waiting'][0]['reason'] = 'available memory 1 bytes below 10'
        self.assertEqual(self.run_reclaim(apply=True, writer=self.writer)['state'], 'skipped')
        self.assertEqual(self.writes, [])

    def test_dynamic_policy_and_root_or_outside_cgroups_are_refused(self):
        self.config['memory_mode'] = 'dynamic'
        self.assertEqual(self.run_reclaim(apply=True, writer=self.writer)['state'], 'skipped')
        self.assertEqual(self.writes, [])
        for target in [self.cgroups, self.cgroups.parent]:
            with self.assertRaises(ValueError):
                read_budget(target, self.proc, self.cgroups)

    def test_invalid_admission_numbers_do_not_write(self):
        for field, value in [('min_available_bytes', True), ('min_available_bytes', -1),
                             ('healthy_seconds', float('nan')), ('healthy_seconds', 0)]:
            config = {**self.config, field:value}
            with self.assertRaises(ValueError):
                reclaim_once(config, self.target, self.status_reader, proc=self.proc,
                             cgroup=self.cgroups, apply=True, writer=self.writer)
        self.assertEqual(self.writes, [])


if __name__ == '__main__':
    unittest.main()
