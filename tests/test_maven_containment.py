import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from maven_scheduler.containment import Cgroups, ContainmentError


class ContainmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.groups = Cgroups(self.root)
        self.ident = 'a' * 32
        self.path = self.groups.create(self.ident)

    def test_live_or_unknown_groups_block_recovery(self):
        (self.path / 'cgroup.events').write_text('populated 1\nfrozen 0\n')
        with self.assertRaisesRegex(ContainmentError, 'still contains'):
            self.groups.reconcile()
        (self.path / 'cgroup.events').write_text('populated 0\n')
        with patch.object(Path, 'rmdir') as remove:
            self.groups.reconcile()
            remove.assert_called_once()
        (self.root / 'unexpected').mkdir()
        with patch.object(Path, 'rmdir'):
            with self.assertRaisesRegex(ContainmentError, 'unexpected cgroup'):
                self.groups.reconcile()

    def test_missing_or_malformed_events_fail_closed(self):
        with self.assertRaises(ContainmentError):
            self.groups.populated(self.ident)
        (self.path / 'cgroup.events').write_text('populated 0\npopulated 1\n')
        with self.assertRaises(ContainmentError):
            self.groups.remove_empty(self.ident)

    def test_kill_requires_kernel_control_file(self):
        with self.assertRaises(ContainmentError):
            self.groups.kill(self.ident)
        control = self.path / 'cgroup.kill'
        control.write_text('0')
        self.groups.kill(self.ident)
        self.assertEqual(control.read_text(), '1')

    def test_invalid_ids_and_pid_rejected(self):
        with self.assertRaises(ContainmentError):
            self.groups.create('../escape')
        with self.assertRaises(ContainmentError):
            self.groups.attach(self.ident, 0)


if __name__ == '__main__':
    unittest.main()
