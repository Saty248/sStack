import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


installer = load('remote_server_installer', ROOT/'packaging/remote-maven/install_server.py')


class RemoteServerInstallerTests(unittest.TestCase):
    def test_fresh_setup_cli_stages_components_and_generates_private_dashboard_login(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            staged = subprocess.run([sys.executable, str(ROOT/'packaging/remote-maven/install_server.py'),
                                     '--destdir', str(root), '--with-dashboard'],
                                    text=True, capture_output=True)
            self.assertEqual(staged.returncode, 0, staged.stderr)
            configured = subprocess.run([sys.executable, str(root/'opt/sstack-build-dashboard/configure.py'),
                                         '--destdir', str(root), '--hostname', 'builds.example.com'],
                                        text=True, capture_output=True)
            self.assertEqual(configured.returncode, 0, configured.stderr)
            credentials = root/'var/lib/sstack-build-dashboard/login.json'
            login = json.loads(credentials.read_text())
            self.assertNotIn(login['password'], configured.stdout + configured.stderr)
            self.assertTrue((root/'opt/sstack-cache-reclaim/cache_reclaim.py').exists())
            self.assertFalse((root/'etc/systemd/system/timers.target.wants').exists())

    def test_fresh_install_includes_cache_fix_and_scheduler_start_wiring(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            installer.install(root)
            helper = root/'opt/sstack-cache-reclaim/cache_reclaim.py'
            self.assertEqual(helper.read_bytes(), (ROOT/'maven_scheduler/cache_reclaim.py').read_bytes())
            units = root/'etc/systemd/system'
            self.assertTrue((units/'sstack-cache-reclaim.service').is_file())
            self.assertTrue((units/'sstack-cache-reclaim.timer').is_file())
            self.assertIn('Wants=sstack-cache-reclaim.timer', (units/'maven-scheduler.service').read_text())
            self.assertIn('After=maven-scheduler.service', (units/'sstack-cache-reclaim.timer').read_text())
            self.assertFalse((units/'timers.target.wants').exists())
            self.assertFalse((root/'etc/sstack/remote-maven.json').exists())

    def test_existing_maintenance_targets_are_preserved_before_any_staging(self):
        for relative in ['opt/sstack-cache-reclaim', 'etc/systemd/system/sstack-cache-reclaim.timer']:
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                existing = root/relative
                existing.parent.mkdir(parents=True)
                existing.write_text('preserve')
                with self.assertRaises(ValueError):
                    installer.install(root)
                self.assertEqual(existing.read_text(), 'preserve')
                self.assertFalse((root/'opt/sstack-remote-maven').exists())

    def test_dashboard_is_staged_only_when_requested_and_contains_no_login(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            installer.install(root, with_dashboard=True)
            for name in ['server.py', 'index.html', 'configure.py']:
                self.assertEqual((root/'opt/sstack-build-dashboard'/name).read_bytes(),
                                 (ROOT/'build_dashboard'/name).read_bytes())
            units = root/'etc/systemd/system'
            self.assertTrue((units/'sstack-build-dashboard.service').is_file())
            self.assertTrue((units/'cloudflared-build-dashboard.service').is_file())
            self.assertFalse((root/'etc/sstack/build-dashboard.json').exists())
            self.assertFalse((root/'var/lib/sstack-build-dashboard/login.json').exists())
            self.assertFalse((root/'usr/local/bin/cloudflared').exists())


class DashboardConfigurationTests(unittest.TestCase):
    def configure(self):
        return load('dashboard_configurer', ROOT/'build_dashboard/configure.py').configure

    def test_configuration_generates_separate_private_login_and_unique_password(self):
        configure = self.configure()
        passwords = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                config, credentials = configure(root, 'builds.example.com')
                settings, login = json.loads(config.read_text()), json.loads(credentials.read_text())
                expected = hashlib.sha256((login['username']+':'+login['password']).encode()).hexdigest()
                self.assertEqual(settings['auth_sha256'], expected)
                self.assertEqual(settings['host'], '127.0.0.1')
                self.assertEqual(login['url'], 'https://builds.example.com')
                self.assertGreaterEqual(len(login['password']), 43)
                self.assertNotIn(login['password'], config.read_text())
                self.assertEqual(config.stat().st_mode & 0o777, 0o600)
                self.assertEqual(credentials.stat().st_mode & 0o777, 0o600)
                passwords.append(login['password'])
                with self.assertRaises(ValueError):
                    configure(root, 'another.example.com')
                self.assertEqual(json.loads(credentials.read_text()), login)
        self.assertNotEqual(passwords[0], passwords[1])

    def test_invalid_hostname_or_existing_login_does_not_create_configuration(self):
        configure = self.configure()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for hostname in ['https://builds.example.com', 'example.com/path', 'a\nb.example.com']:
                with self.assertRaises(ValueError):
                    configure(root, hostname)
                self.assertFalse((root/'etc/sstack/build-dashboard.json').exists())
            login = root/'var/lib/sstack-build-dashboard/login.json'
            login.parent.mkdir(parents=True)
            login.write_text('preserve')
            with self.assertRaises(ValueError):
                configure(root, 'builds.example.com')
            self.assertEqual(login.read_text(), 'preserve')
            self.assertFalse((root/'etc/sstack/build-dashboard.json').exists())


if __name__ == '__main__':
    unittest.main()
