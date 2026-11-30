import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class ShellIntegrationTests(unittest.TestCase):
    def test_functions_forward_arguments_and_fail_without_scheduler(self):
        integration = Path(__file__).resolve().parents[1] / 'packaging/shell-integration.sh'
        with tempfile.TemporaryDirectory() as tmp:
            command = Path(tmp) / 'maven-schedule'
            command.write_text('#!/bin/sh\nprintf "<%s>\\n" "$@"\n')
            command.chmod(0o755)
            env = dict(os.environ, PATH=tmp + ':/usr/bin:/bin')
            result = subprocess.run(['/bin/bash', '--noprofile', '--norc', '-c',
                                     'source "$1"; mvn "a b" "*"; mvnw verify',
                                     'test', str(integration)], env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(),
                             ['<run>', '<-->', '<mvn>', '<a b>', '<*>',
                              '<run>', '<-->', '<./mvnw>', '<verify>'])
            command.unlink()
            failed = subprocess.run(['/bin/bash', '--noprofile', '--norc', '-c',
                                     'source "$1"; mvn verify', 'test', str(integration)],
                                    env=env, capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)


if __name__ == '__main__':
    unittest.main()
