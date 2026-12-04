import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from remote_maven.bridge import classify, effective, project, remote_argv, origin

ROOT=Path(__file__).resolve().parents[1]


class BridgeTests(unittest.TestCase):
    def test_command_policy_and_environment_arguments(self):
        self.assertEqual(origin('https://private-user:private-value@github.com/SkyTradeLinks/drones_columbus.git'),
                         'https://github.com/skytradelinks/drones_columbus')
        self.assertEqual(classify(['verify','-pl','common,user-app','-Dtest=*Test','-B']),'remote')
        self.assertEqual(classify(['spotless:apply','-q']),'local')
        self.assertEqual(effective(['test'],{'MAVEN_ARGS':'-Ptest-profile -B'}),['-Ptest-profile','-B','test'])
        self.assertEqual(effective(['test'],{'MAVEN_ARGS':'-P "test profile" -B'}),['-P','"test','profile"','-B','test'])
        self.assertEqual(effective(['test'],{'MAVEN_ARGS':'-Dvalue=$(touch /tmp/unwanted)'}),
                         ['-Dvalue=$(touch','/tmp/unwanted)','test'])
        for command in (['spotless:apply','verify'],['deploy'],['-s','private-settings.xml','test'],['exec:exec'],['-pl']):
            with self.subTest(command=command),self.assertRaises(ValueError):
                classify(command)

    def test_all_registered_worktrees_and_other_repositories(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'repo'; root.mkdir()
            subprocess.run(['git','init','-q',str(root)],check=True)
            subprocess.run(['git','-C',str(root),'remote','add','origin','git@github.com:SkyTradeLinks/drones_columbus.git'],check=True)
            config={'repositories':['https://github.com/SkyTradeLinks/drones_columbus']}
            (root/'module').mkdir()
            self.assertEqual(project(config,root/'module')[0],root)
            self.assertIsNone(project({'repositories':['https://github.com/other/repo']},root))
            with self.assertRaises(ValueError):
                remote_argv(['verify','-f','/outside/pom.xml'],root,root)

    def test_installation_preserves_user_startup_and_is_idempotent(self):
        spec=importlib.util.spec_from_file_location('client_installer',ROOT/'packaging/remote-maven/install_client.py')
        installer=importlib.util.module_from_spec(spec); spec.loader.exec_module(installer)
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)
            original='export EXISTING_MAVEN_PREFERENCE=kept\n'
            (home/'.mavenrc').write_text(original)
            installer.install(home); first=(home/'.mavenrc').read_text()
            installer.install(home)
            self.assertEqual((home/'.mavenrc').read_text(),first)
            self.assertIn(original,first)
            self.assertEqual(first.count(installer.BEGIN),1)
            installer.install(home,remove=True)
            self.assertEqual((home/'.mavenrc').read_text(),original)
