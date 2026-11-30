import json
from pathlib import Path
import tempfile
import unittest

from maven_scheduler.resources import ResourceError, ResourceMonitor, load_config, sample


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.proc = self.root / 'proc'
        self.cg = self.root / 'cg'
        self.config = {'min_available_bytes': 1000, 'max_cpu_pressure_percent': 5, 'min_cpu_idle_percent': 0,
                       'healthy_seconds': 10, 'max_wait_seconds': 60}
        self.put(self.proc / 'meminfo', 'MemAvailable: 100 kB\n')
        self.put(self.proc / 'self/cgroup', '0::/child\n')
        self.put(self.proc / 'pressure/cpu', 'some avg10=1.00 avg60=0 avg300=0 total=1\n')
        for path in (self.cg, self.cg / 'child'):
            self.put(path / 'memory.max', 'max\n')
            self.put(path / 'memory.high', 'max\n')
            self.put(path / 'memory.current', '0\n')
            self.put(path / 'cpu.max', 'max 100000\n')
            self.put(path / 'cpu.pressure', 'some avg10=0.00 avg60=0 avg300=0 total=0\n')

    def put(self, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def read(self):
        return sample(self.config, self.proc, self.cg)

    def test_healthy_and_ancestor_memory_limit(self):
        self.assertTrue(self.read()[0])
        self.put(self.cg / 'child' / 'memory.max', '1000')
        self.put(self.cg / 'child' / 'memory.current', '1')
        self.assertIn('memory', self.read()[1])
        self.assertFalse(self.read()[0])

    def test_memory_high_limits_admission_and_missing_data_fails_closed(self):
        self.put(self.cg / 'child' / 'memory.high', '1200')
        self.put(self.cg / 'child' / 'memory.current', '201')
        self.assertFalse(self.read()[0])
        self.put(self.cg / 'child' / 'memory.current', '200')
        self.assertTrue(self.read()[0])
        (self.cg / 'child' / 'memory.high').unlink()
        with self.assertRaises(ResourceError):
            self.read()

    def test_ancestor_cpu_pressure(self):
        self.put(self.cg / 'cpu.pressure', 'some avg10=5.01 avg60=0 avg300=0 total=0\n')
        self.assertFalse(self.read()[0])
        self.assertIn('CPU pressure', self.read()[1])

    def test_missing_and_invalid_measurements_fail_closed(self):
        (self.cg / 'child' / 'cpu.max').unlink()
        with self.assertRaises(ResourceError):
            self.read()
        self.put(self.cg / 'child' / 'cpu.max', 'max 100000')
        self.put(self.cg / 'cpu.pressure', 'some avg10=nan\n')
        with self.assertRaises(ResourceError):
            self.read()

    def test_finite_cpu_quota_fails_closed(self):
        self.put(self.cg / 'child' / 'cpu.max', '50000 100000')
        with self.assertRaisesRegex(ResourceError, 'finite CPU quota'):
            self.read()

    def test_cpu_idle_requires_baseline_and_checks_allowed_cpus(self):
        self.config['min_cpu_idle_percent'] = 30
        self.put(self.cg / 'child' / 'cpuset.cpus.effective', '0-1')
        self.put(self.proc / 'stat', 'cpu 100 0 0 100\ncpu0 50 0 0 50\ncpu1 50 0 0 50\n')
        monitor = ResourceMonitor(self.config, self.proc, self.cg)
        self.assertIn('baseline', monitor()[1])
        self.put(self.proc / 'stat', 'cpu 180 0 0 120\ncpu0 100 0 0 50\ncpu1 80 0 0 70\n')
        healthy, reason = monitor()
        self.assertFalse(healthy)
        self.assertIn('CPU idle', reason)
        self.put(self.proc / 'stat', 'cpu 200 0 0 200\ncpu0 110 0 0 90\ncpu1 90 0 0 110\n')
        self.assertTrue(monitor()[0])
        self.put(self.cg / 'child' / 'cpuset.cpus.effective', '0')
        self.assertIn('baseline', monitor()[1])
        (self.proc / 'stat').unlink()
        with self.assertRaises(ResourceError):
            monitor()

    def test_wait_must_exceed_healthy_interval(self):
        path = self.root / 'config.json'
        self.config['healthy_seconds'] = self.config['max_wait_seconds']
        path.write_text(json.dumps(self.config))
        with self.assertRaisesRegex(ResourceError, 'healthy_seconds'):
            load_config(path)

    def test_dynamic_capacity_estimates_headroom_and_respects_cgroup(self):
        config = {'min_available_bytes': 10 * 1024**3, 'cpu_checks': False,
                  'healthy_seconds': 1, 'max_wait_seconds': 10,
                  'memory_mode': 'dynamic', 'dynamic_memory_capacity_bytes': 16 * 1024**3}
        self.put(self.proc / 'meminfo', f'MemTotal: {2 * 1024**2} kB\nMemAvailable: {1024**2} kB\n')
        healthy, reason = sample(config, self.proc, self.cg)
        self.assertTrue(healthy)
        self.assertIn('dynamic memory estimate', reason)
        self.put(self.cg / 'child' / 'memory.max', str(2 * 1024**3))
        self.put(self.cg / 'child' / 'memory.current', str(1024**3))
        healthy, reason = sample(config, self.proc, self.cg)
        self.assertFalse(healthy)
        self.assertIn('estimated dynamic memory headroom', reason)

    def test_dynamic_capacity_requires_valid_observed_memory(self):
        config = {'min_available_bytes': 1, 'cpu_checks': False, 'memory_mode': 'dynamic',
                  'dynamic_memory_capacity_bytes': 16 * 1024**3}
        with self.assertRaises(ResourceError):
            sample(config, self.proc, self.cg)
        self.put(self.proc / 'meminfo', 'MemTotal: 1 kB\nMemAvailable: 2 kB\n')
        with self.assertRaises(ResourceError):
            sample(config, self.proc, self.cg)
        self.put(self.proc / 'meminfo', 'MemTotal: 2 kB\nMemAvailable: 1 kB\n')
        config['dynamic_memory_capacity_bytes'] = -1
        with self.assertRaises(ResourceError):
            sample(config, self.proc, self.cg)

    def test_dynamic_config_requires_explicit_positive_integer_capacity(self):
        path = self.root / 'config.json'
        config = {'min_available_bytes': 1, 'cpu_checks': False, 'memory_mode': 'dynamic',
                  'healthy_seconds': 1, 'max_wait_seconds': 10}
        for capacity in (None, True, 0, 1.5):
            config['dynamic_memory_capacity_bytes'] = capacity
            path.write_text(json.dumps(config))
            with self.assertRaises(ResourceError):
                load_config(path)
        config['dynamic_memory_capacity_bytes'] = 16 * 1024**3
        path.write_text(json.dumps(config))
        self.assertEqual(load_config(path), config)

    def test_packaged_memory_only_configuration(self):
        template = Path(__file__).resolve().parents[1] / 'packaging/config.template.json'
        config = load_config(template)
        self.assertEqual(config['min_available_bytes'], 10 * 1024**3)
        self.assertFalse(config['cpu_checks'])
        self.assertEqual(config['healthy_seconds'], 30)
        self.assertEqual(config['max_wait_seconds'], 3600)

    def test_memory_only_does_not_require_cpu_data_and_still_checks_memory(self):
        config = {'min_available_bytes': 1000, 'cpu_checks': False,
                  'healthy_seconds': 1, 'max_wait_seconds': 10}
        (self.proc / 'pressure/cpu').unlink()
        (self.cg / 'child' / 'cpu.max').unlink()
        (self.cg / 'child' / 'cpu.pressure').unlink()
        self.assertTrue(ResourceMonitor(config, self.proc, self.cg)()[0])
        self.put(self.cg / 'child' / 'memory.high', '999')
        self.assertFalse(ResourceMonitor(config, self.proc, self.cg)()[0])
        (self.cg / 'child' / 'memory.high').unlink()
        with self.assertRaises(ResourceError):
            ResourceMonitor(config, self.proc, self.cg)()

    def test_cpu_checks_must_be_explicit_boolean(self):
        path = self.root / 'config.json'
        config = {'min_available_bytes': 1, 'cpu_checks': 'false',
                  'healthy_seconds': 1, 'max_wait_seconds': 10}
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ResourceError, 'cpu_checks'):
            load_config(path)

    def test_config_requires_explicit_valid_values(self):
        path = self.root / 'config.json'
        path.write_text(json.dumps(self.config))
        self.assertEqual(load_config(path), self.config)
        del self.config['healthy_seconds']
        path.write_text(json.dumps(self.config))
        with self.assertRaises(ResourceError):
            load_config(path)
        with self.assertRaises(ResourceError):
            load_config(self.root / 'missing')


if __name__ == '__main__':
    unittest.main()
