import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from maven_scheduler.launcher import LaunchError, launch


class FakeGroups:
    def __init__(self, root, fail=False):
        self.root = root
        self.fail = fail
        self.attached = False
        self.cleaned = False

    def create(self, request_id):
        pass

    def attach(self, request_id, pid):
        # The helper cannot execute the requested program until this returns.
        if (self.root / 'ran').exists():
            raise AssertionError('program ran before attachment')
        if self.fail:
            raise OSError('attachment failed')
        self.attached = True

    def remove_empty(self, request_id):
        self.cleaned = True


class LaunchTests(unittest.TestCase):
    def test_program_runs_after_attachment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            groups = FakeGroups(root)
            p = launch(groups, 'a' * 32, os.getuid(), tmp,
                       ['/bin/sh', '-c', 'touch ran'], {'PATH': '/usr/bin:/bin'},
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            _, err = p.communicate(timeout=10)
            self.assertEqual(p.returncode, 0, err)
            self.assertTrue(groups.attached)
            self.assertTrue((root / 'ran').exists())

    def test_failed_attach_never_executes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            groups = FakeGroups(root, fail=True)
            with self.assertRaises(LaunchError):
                launch(groups, 'a' * 32, os.getuid(), tmp,
                       ['/bin/sh', '-c', 'touch ran'], {'PATH': '/usr/bin:/bin'},
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.assertFalse((root / 'ran').exists())
            self.assertTrue(groups.cleaned)


if __name__ == '__main__':
    unittest.main()
