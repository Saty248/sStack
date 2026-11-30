import os
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from maven_scheduler.launcher import LaunchError, launch, prepare_payload
from maven_scheduler import launch_helper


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
    def test_invalid_process_settings_rejected_before_launch(self):
        for nice, mask in ((-21, 0o077), (20, 0o077), (True, 0o077), ('19', 0o077),
                           (0, -1), (0, 0o1000), (0, False), (0, '077')):
            with self.subTest(nice=nice, mask=mask), self.assertRaises(LaunchError):
                prepare_payload(os.getuid(), '/project', ['mvn'], {}, nice=nice, umask=mask)

    def test_priority_is_applied_after_uid_drop_and_denial_prevents_exec(self):
        account = SimpleNamespace(pw_name='fixture-user', pw_gid=1234, pw_uid=1234)
        payload = {'uid': account.pw_uid, 'cwd': '/project', 'argv': ['mvn'],
                   'env': {}, 'nice': -20, 'umask': 0o077}
        with tempfile.TemporaryFile() as data:
            data.write(json.dumps(payload).encode())
            data.seek(0)
            descriptor = os.dup(data.fileno())
            with patch.object(launch_helper.sys, 'argv', ['helper', str(descriptor)]), \
                    patch.object(launch_helper.pwd, 'getpwuid', return_value=account), \
                    patch.object(launch_helper.os, 'geteuid', return_value=0), \
                    patch.object(launch_helper.os, 'initgroups'), \
                    patch.object(launch_helper.os, 'setgid'), \
                    patch.object(launch_helper.os, 'setuid') as drop_uid, \
                    patch.object(launch_helper.os, 'setpriority') as priority, \
                    patch.object(launch_helper.os, 'execvpe') as execute:
                def deny_priority(*args):
                    drop_uid.assert_called_once_with(account.pw_uid)
                    raise PermissionError('priority denied after dropping privileges')
                priority.side_effect = deny_priority
                with self.assertRaises(PermissionError):
                    launch_helper.main()
                execute.assert_not_called()

    def test_program_runs_after_attachment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            groups = FakeGroups(root)
            p = launch(groups, 'a' * 32, os.getuid(), tmp,
                       ['/bin/sh', '-c', 'touch ran'], {'PATH': '/usr/bin:/bin'},
                       nice=os.getpriority(os.PRIO_PROCESS, 0), umask=0o077,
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
                       nice=os.getpriority(os.PRIO_PROCESS, 0), umask=0o077,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.assertFalse((root / 'ran').exists())
            self.assertTrue(groups.cleaned)


if __name__ == '__main__':
    unittest.main()
