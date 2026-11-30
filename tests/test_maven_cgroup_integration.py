"""Opt-in real kernel integration: requires root and a running systemd host."""
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest
import uuid


@unittest.skipUnless(os.environ.get('MAVEN_SCHEDULER_CGROUP_TEST') == '1',
                     'requires opt-in root systemd cgroup delegation')
class CgroupIntegrationTests(unittest.TestCase):
    def _probe(self, properties, script):
        result = subprocess.run(
            ['systemd-run', '--quiet', '--wait', '--collect', '--pipe',
             '--unit=maven-scheduler-limit-' + uuid.uuid4().hex,
             *[item for prop in properties for item in ('-p', prop)],
             '/usr/bin/python3', '-c', script, str(Path(__file__).resolve().parents[1])],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_finite_cpu_quota_fails_closed(self):
        script = """import sys
sys.path.insert(0, sys.argv[1])
from maven_scheduler.resources import sample, ResourceError
try:
 sample({'min_available_bytes': 1, 'max_cpu_pressure_percent': 100})
except ResourceError as exc:
 assert 'finite CPU quota' in str(exc), str(exc)
else:
 raise AssertionError('finite quota unexpectedly admitted')
"""
        self._probe(['CPUQuota=50%'], script)

    def test_memory_high_limits_admission(self):
        script = """import sys
sys.path.insert(0, sys.argv[1])
from maven_scheduler.resources import sample
healthy, reason = sample({'min_available_bytes': 2 * 1024**3, 'max_cpu_pressure_percent': 100})
assert not healthy and 'memory' in reason, (healthy, reason)
"""
        self._probe(['MemoryHigh=1G'], script)

    def test_dynamic_estimate_cannot_bypass_real_memory_limit(self):
        script = """import sys
sys.path.insert(0, sys.argv[1])
from maven_scheduler.resources import sample
healthy, reason = sample({'min_available_bytes': 512 * 1024**2, 'cpu_checks': False,
                          'memory_mode': 'dynamic', 'dynamic_memory_capacity_bytes': 16 * 1024**3})
assert not healthy and 'estimated dynamic memory headroom' in reason, (healthy, reason)
"""
        self._probe(['MemoryMax=256M'], script)

    def test_detached_child_is_held_and_signalled(self):
        script = textwrap.dedent('''
            import os, pathlib, signal, sys, time
            sys.path.insert(0, sys.argv[1])
            from maven_scheduler.containment import Cgroups
            from maven_scheduler.launcher import launch
            root = pathlib.Path('/sys/fs/cgroup') / pathlib.Path(
                open('/proc/self/cgroup').read().strip().split('::', 1)[1].lstrip('/'))
            groups = Cgroups(root)
            request = 'f' * 32
            process = launch(groups, request, os.getuid(), '/tmp',
                             ['/bin/sh', '-c', 'setsid sleep 30 >/dev/null 2>&1 & exit 0'],
                             {'PATH': '/usr/bin:/bin'}, nice=os.getpriority(os.PRIO_PROCESS, 0), umask=0o077)
            try:
                assert process.wait(timeout=5) == 0
                assert groups.populated(request), 'detached child escaped tracking'
                groups.signal_all(request, signal.SIGTERM)
                deadline = time.monotonic() + 5
                while groups.populated(request) and time.monotonic() < deadline:
                    time.sleep(.05)
                assert not groups.populated(request), 'child did not terminate'
            finally:
                if groups.populated(request):
                    groups.kill(request)
                    deadline = time.monotonic() + 5
                    while groups.populated(request) and time.monotonic() < deadline:
                        time.sleep(.05)
                groups.remove_empty(request)
        ''')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'probe.py'
            path.write_text(script)
            result = subprocess.run(
                ['systemd-run', '--quiet', '--wait', '--collect', '--pipe',
                 '--unit=maven-scheduler-test-' + uuid.uuid4().hex, '-p', 'Delegate=yes',
                 '/usr/bin/python3', str(path), str(Path(__file__).resolve().parents[1])],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
