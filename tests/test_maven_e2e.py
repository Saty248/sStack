"""Opt-in systemd/cgroup and cross-user integration test; requires root."""
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid


@unittest.skipUnless(os.environ.get('MAVEN_SCHEDULER_CGROUP_TEST') == '1', 'requires root and systemd')
class SchedulerE2E(unittest.TestCase):
    def test_unprivileged_client_runs_in_delegated_service(self):
        account = pwd.getpwnam('nobody')
        repo = Path(__file__).resolve().parents[1]
        unit = 'maven-scheduler-e2e-' + uuid.uuid4().hex
        with tempfile.TemporaryDirectory(prefix='scheduler-e2e-', dir='/run') as tmp:
            root = Path(tmp)
            root.chmod(0o755)
            shutil.copytree(repo / 'maven_scheduler', root / 'maven_scheduler',
                            ignore=shutil.ignore_patterns('__pycache__'))
            binpath = root / 'bin'
            binpath.mkdir(mode=0o755)
            mvn = binpath / 'mvn'
            mvn.write_text('#!/bin/sh\nid -u\necho start-$1 >> "$TRACE_PATH"\nif [ "$1" = long ]; then sleep 30; else sleep 1; fi\necho end-$1 >> "$TRACE_PATH"\n')
            mvn.chmod(0o755)
            config = root / 'config.json'
            config.write_text(json.dumps({'min_available_bytes': 1, 'cpu_checks': False,
                                          'healthy_seconds': 1, 'max_wait_seconds': 15}))
            config.chmod(0o644)
            sock = root / 'scheduler.sock'
            start_command = ['systemd-run', '--quiet', '--unit', unit,
                             '-p', 'Delegate=yes', '-p', 'KillMode=control-group',
                             '-p', 'Environment=PYTHONPATH=' + tmp,
                             '/usr/bin/python3', '-m', 'maven_scheduler.daemon',
                             '--config', str(config), '--socket', str(sock),
                             '--group', 'nogroup', '--confirm-host-view']
            start = subprocess.run(start_command, capture_output=True, text=True, timeout=15)
            self.assertEqual(start.returncode, 0, start.stderr)
            try:
                deadline = time.monotonic() + 10
                while not sock.exists() and time.monotonic() < deadline:
                    time.sleep(.1)
                self.assertTrue(sock.exists(), 'service did not create its socket')
                denied = subprocess.run(['/usr/sbin/runuser', '-u', 'daemon', '--', '/usr/bin/python3',
                                         '-m', 'maven_scheduler.client', '--socket', str(sock), 'status'],
                                        cwd=tmp, env={'PATH': '/usr/bin:/bin', 'PYTHONPATH': tmp},
                                        capture_output=True, text=True, timeout=10)
                self.assertNotEqual(denied.returncode, 0)
                self.assertIn('Permission denied', denied.stderr)
                trace = root / 'trace'
                trace.touch(mode=0o666)
                trace.chmod(0o666)
                env = {'PATH': str(binpath) + ':/usr/bin:/bin', 'PYTHONPATH': tmp, 'TRACE_PATH': str(trace)}
                result = subprocess.run(['/usr/sbin/runuser', '-u', 'nobody', '--', '/usr/bin/python3', '-m',
                                         'maven_scheduler.client', '--socket', str(sock),
                                         'run', '--', 'mvn', 'verify'], cwd=tmp, env=env,
                                        capture_output=True, text=True, timeout=25)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), str(account.pw_uid))
                trace.write_text('')
                command = ['/usr/sbin/runuser', '-u', 'nobody', '--', '/usr/bin/python3', '-m',
                           'maven_scheduler.client', '--socket', str(sock), 'run', '--', 'mvn']
                first = subprocess.Popen(command + ['first'], cwd=tmp, env=env,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                second = None
                try:
                    deadline = time.monotonic() + 15
                    while 'start-first' not in trace.read_text() and time.monotonic() < deadline:
                        time.sleep(.05)
                    self.assertIn('start-first', trace.read_text())
                    second = subprocess.Popen(command + ['second'], cwd=tmp, env=env,
                                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    _, err1 = first.communicate(timeout=25)
                    _, err2 = second.communicate(timeout=25)
                    self.assertEqual(first.returncode, 0, err1)
                    self.assertEqual(second.returncode, 0, err2)
                    self.assertEqual(trace.read_text().splitlines(),
                                     ['start-first', 'end-first', 'start-second', 'end-second'])
                finally:
                    if first.poll() is None:
                        first.kill()
                        first.wait()
                    if second is not None and second.poll() is None:
                        second.kill()
                        second.wait()
                # Distinct users share the same queue; status redacts arguments.
                trace.write_text('')
                direct = ['/usr/bin/python3', '-m', 'maven_scheduler.client',
                          '--socket', str(sock), 'run', '--', 'mvn']
                first_user = subprocess.Popen(direct + ['long', '-Dpassword=hidden-secret'], cwd=tmp, env=env,
                                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL, user=account.pw_uid,
                                              group=account.pw_gid, extra_groups=[])
                second_user = None
                try:
                    deadline = time.monotonic() + 15
                    while 'start-long' not in trace.read_text() and time.monotonic() < deadline:
                        time.sleep(.05)
                    self.assertIn('start-long', trace.read_text())
                    second_user = subprocess.Popen(direct + ['root'], cwd=tmp, env=env,
                                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                   stderr=subprocess.DEVNULL)
                    status_cmd = ['/usr/bin/python3', '-m', 'maven_scheduler.client',
                                  '--socket', str(sock), 'status']
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        status_result = subprocess.run(status_cmd, cwd=tmp, env=env,
                                                       capture_output=True, text=True, timeout=5)
                        status_data = json.loads(status_result.stdout)
                        if status_data['waiting']:
                            break
                        time.sleep(.05)
                    else:
                        self.fail('root request did not enter queue')
                    self.assertFalse(status_data['cpu_checks'])
                    self.assertEqual(status_data['running'][0]['owner'], 'nobody')
                    self.assertEqual(status_data['waiting'][0]['owner'], 'root')
                    self.assertNotIn('hidden-secret', status_result.stdout)
                    first_user.kill()
                    first_user.wait(timeout=5)
                    self.assertEqual(second_user.wait(timeout=20), 0)
                    self.assertEqual(trace.read_text().splitlines(), ['start-long', 'start-root', 'end-root'])
                finally:
                    for proc in (first_user, second_user):
                        if proc is not None and proc.poll() is None:
                            proc.kill()
                            proc.wait()
                # Kill only the client: the service must terminate its build
                # before allowing a subsequent request to start.
                trace.write_text('')
                direct = ['/usr/bin/python3', '-m', 'maven_scheduler.client',
                          '--socket', str(sock), 'run', '--', 'mvn']
                client = subprocess.Popen(direct + ['long'], cwd=tmp, env=env,
                                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL, user=account.pw_uid,
                                          group=account.pw_gid, extra_groups=[])
                try:
                    deadline = time.monotonic() + 15
                    while 'start-long' not in trace.read_text() and time.monotonic() < deadline:
                        time.sleep(.05)
                    self.assertIn('start-long', trace.read_text())
                    client.kill()
                    client.wait(timeout=5)
                    following = subprocess.run(direct + ['after'], cwd=tmp, env=env,
                                               stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                               user=account.pw_uid, group=account.pw_gid, extra_groups=[], timeout=25)
                    self.assertEqual(following.returncode, 0, following.stderr)
                    self.assertEqual(trace.read_text().splitlines(), ['start-long', 'start-after', 'end-after'])
                finally:
                    if client.poll() is None:
                        client.kill()
                        client.wait()
                trace.write_text('')
                crashed = subprocess.Popen(direct + ['long'], cwd=tmp, env=env,
                                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL, user=account.pw_uid,
                                           group=account.pw_gid, extra_groups=[])
                try:
                    deadline = time.monotonic() + 15
                    while 'start-long' not in trace.read_text() and time.monotonic() < deadline:
                        time.sleep(.05)
                    self.assertIn('start-long', trace.read_text())
                    queued = subprocess.Popen(direct + ['queued'], cwd=tmp, env=env,
                                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL, user=account.pw_uid,
                                              group=account.pw_gid, extra_groups=[])
                    deadline = time.monotonic() + 10
                    status_command = ['/usr/bin/python3', '-m', 'maven_scheduler.client',
                                      '--socket', str(sock), 'status']
                    while time.monotonic() < deadline:
                        status = subprocess.run(status_command, cwd=tmp, env=env, user=account.pw_uid,
                                                group=account.pw_gid, extra_groups=[], capture_output=True,
                                                text=True, timeout=5)
                        if status.returncode == 0 and json.loads(status.stdout)['waiting']:
                            break
                        time.sleep(.1)
                    else:
                        self.fail('second request did not enter queue')
                    cg = subprocess.check_output(['systemctl', 'show', '--value', '-p', 'ControlGroup', unit],
                                                 text=True, timeout=5).strip()
                    self.assertTrue(cg.startswith('/'))
                    killed = subprocess.run(['systemctl', 'kill', '--kill-whom=main', '-s', 'SIGKILL', unit],
                                            capture_output=True, text=True, timeout=5)
                    self.assertEqual(killed.returncode, 0, killed.stderr)
                    self.assertNotEqual(crashed.wait(timeout=10), 0)
                    self.assertNotEqual(queued.wait(timeout=10), 0)
                    events = Path('/sys/fs/cgroup') / cg.lstrip('/') / 'cgroup.events'
                    deadline = time.monotonic() + 10
                    while events.exists() and 'populated 1' in events.read_text() and time.monotonic() < deadline:
                        time.sleep(.05)
                    if events.exists():
                        self.assertIn('populated 0', events.read_text())
                    self.assertNotIn('end-long', trace.read_text())
                    self.assertNotIn('start-queued', trace.read_text())
                    # This test uses a temporary socket rather than systemd's
                    # RuntimeDirectory, so remove it only after verifying the
                    # crashed service cgroup is empty.
                    sock.unlink(missing_ok=True)
                    subprocess.run(['systemctl', 'reset-failed', unit], check=True, timeout=5)
                    restarted = subprocess.run(start_command, capture_output=True, text=True, timeout=15)
                    self.assertEqual(restarted.returncode, 0, restarted.stderr)
                    deadline = time.monotonic() + 10
                    while not sock.exists() and time.monotonic() < deadline:
                        time.sleep(.1)
                    status = subprocess.run(status_command, cwd=tmp, env=env, user=account.pw_uid,
                                            group=account.pw_gid, extra_groups=[], capture_output=True,
                                            text=True, timeout=5)
                    self.assertEqual(status.returncode, 0, status.stderr)
                    self.assertEqual(json.loads(status.stdout)['waiting'], [])
                    self.assertNotIn('start-queued', trace.read_text())
                finally:
                    if crashed.poll() is None:
                        crashed.kill()
                        crashed.wait()
                    if 'queued' in locals() and queued.poll() is None:
                        queued.kill()
                        queued.wait()
            finally:
                subprocess.run(['systemctl', 'stop', unit], capture_output=True, timeout=20)


if __name__ == '__main__':
    unittest.main()
