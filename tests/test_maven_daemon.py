import json
import os
import socket
from unittest.mock import patch
from pathlib import Path
import tempfile
import unittest

from maven_scheduler.daemon import notify_ready, secure_config


class DaemonTests(unittest.TestCase):
    def test_notify_ready_signals_systemd(self):
        with tempfile.TemporaryDirectory() as directory:
            address = str(Path(directory) / 'notify')
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
                receiver.bind(address)
                receiver.settimeout(1)
                with patch.dict(os.environ, {'NOTIFY_SOCKET': address}):
                    notify_ready()
                self.assertEqual(receiver.recv(100), b'READY=1')

    @unittest.skipUnless(os.geteuid() == 0, 'requires root-owned test configuration')
    def test_config_permissions_and_symlinks(self):
        with tempfile.TemporaryDirectory(dir="/run") as directory:
            path = Path(directory) / 'config.json'
            path.write_text(json.dumps({'min_available_bytes': 1, 'max_cpu_pressure_percent': 10, 'min_cpu_idle_percent': 0,
                                        'healthy_seconds': 1, 'max_wait_seconds': 5}))
            path.chmod(0o644)
            self.assertEqual(secure_config(path)['healthy_seconds'], 1)
            path.chmod(0o664)
            with self.assertRaises(ValueError):
                secure_config(path)
            path.chmod(0o644)
            original = path.read_text()
            path.write_text(original + ' ' * 65537)
            with self.assertRaisesRegex(ValueError, 'exceeds'):
                secure_config(path)
            path.write_text(original)
            link = Path(directory) / 'link'
            link.symlink_to(path)
            with self.assertRaises(OSError):
                secure_config(link)


if __name__ == '__main__':
    unittest.main()
