import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest

path = Path(__file__).resolve().parents[1] / 'packaging/install_scheduler.py'
spec = importlib.util.spec_from_file_location('scheduler_installer', path)
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InstallerTests(unittest.TestCase):
    def test_stages_expected_files_without_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination, client, unit = installer.install(tmp)
            self.assertTrue((destination / 'maven_scheduler/daemon.py').is_file())
            self.assertTrue(client.is_file())
            self.assertTrue(unit.is_file())
            self.assertFalse((Path(tmp) / 'etc/maven-scheduler/config.json').exists())
            with self.assertRaises(FileExistsError):
                installer.install(tmp)
            self.assertTrue(client.is_file())

    def test_dynamic_environment_persists_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            targets = installer.install(tmp, environ={'MAVEN_SCHEDULER_MEMORY_MODE': 'dynamic',
                                                     'MAVEN_SCHEDULER_MEMORY_CAPACITY_GIB': '16'})
            config = json.loads(targets[3].read_text())
            self.assertEqual(config['memory_mode'], 'dynamic')
            self.assertEqual(config['dynamic_memory_capacity_bytes'], 16 * 1024**3)
            self.assertEqual(config['min_available_bytes'], 10 * 1024**3)

    def test_installer_cli_carries_dynamic_environment_into_valid_config(self):
        from maven_scheduler.resources import load_config
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, MAVEN_SCHEDULER_MEMORY_MODE='dynamic',
                       MAVEN_SCHEDULER_MEMORY_CAPACITY_GIB='16')
            result = subprocess.run([sys.executable, str(path), '--destdir', tmp],
                                    env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('WARNING', result.stdout)
            config = load_config(Path(tmp) / 'etc/maven-scheduler/config.json')
            self.assertEqual(config['memory_mode'], 'dynamic')
            self.assertEqual(config['dynamic_memory_capacity_bytes'], 16 * 1024**3)

    def test_dynamic_environment_and_existing_config_fail_before_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            for env in ({'MAVEN_SCHEDULER_MEMORY_MODE': 'dynamic'},
                        {'MAVEN_SCHEDULER_MEMORY_CAPACITY_GIB': '16'},
                        {'MAVEN_SCHEDULER_MEMORY_MODE': 'dynamic',
                         'MAVEN_SCHEDULER_MEMORY_CAPACITY_GIB': '0'}):
                with self.assertRaises(ValueError):
                    installer.install(tmp, environ=env)
                self.assertFalse((Path(tmp) / 'opt/maven-scheduler').exists())
            config = Path(tmp) / 'etc/maven-scheduler/config.json'
            config.parent.mkdir(parents=True)
            config.write_text('preserve')
            with self.assertRaises(FileExistsError):
                installer.install(tmp, environ={'MAVEN_SCHEDULER_MEMORY_MODE': 'dynamic',
                                                'MAVEN_SCHEDULER_MEMORY_CAPACITY_GIB': '16'})
            self.assertEqual(config.read_text(), 'preserve')
            self.assertFalse((Path(tmp) / 'opt/maven-scheduler').exists())

    @unittest.skipUnless(__import__('os').geteuid() == 0, 'requires root-owned paths')
    def test_rejects_symlink_and_writable_source(self):
        with tempfile.TemporaryDirectory(dir='/root') as tmp:
            directory = Path(tmp)
            script = directory / 'script.py'
            script.write_text('pass')
            script.chmod(0o644)
            installer.require_trusted(script, directory=False)
            link = directory / 'link'
            link.symlink_to(script)
            with self.assertRaises(ValueError):
                installer.require_trusted(link, directory=False)
            script.chmod(0o666)
            with self.assertRaises(ValueError):
                installer.require_trusted(script, directory=False)

    def test_existing_client_preserved_and_no_package_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = Path(tmp) / 'usr/local/bin/maven-schedule'
            client.parent.mkdir(parents=True)
            client.write_text('existing')
            with self.assertRaises(FileExistsError):
                installer.install(tmp)
            self.assertEqual(client.read_text(), 'existing')
            self.assertFalse((Path(tmp) / 'opt/maven-scheduler').exists())


if __name__ == '__main__':
    unittest.main()
