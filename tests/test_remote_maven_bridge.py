import importlib.util
import contextlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from remote_maven.bridge import classify, effective, project, reactor_argv, remote_argv, origin

ROOT=Path(__file__).resolve().parents[1]


class BridgeTests(unittest.TestCase):
    def test_parallel_policy_is_in_saved_submission_and_formatting_is_not_submitted(self):
        from remote_maven.client import run
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'repo'; root.mkdir()
            home=Path(temp)/'account'; home.mkdir()
            subprocess.run(['git','init','-q',str(root)],check=True)
            subprocess.run(['git','-C',str(root),'remote','add','origin','https://github.com/SkyTradeLinks/drones_columbus'],check=True)
            (root/'pom.xml').write_text('<project/>')
            subprocess.run(['git','-C',str(root),'add','.'],check=True)
            subprocess.run(['git','-C',str(root),'-c','user.name=Fixture','-c','user.email=fixture@localhost','commit','-qm','fixture'],check=True)
            config={'repositories':['https://github.com/SkyTradeLinks/drones_columbus'],
                    'toolchain':'java21'}
            submitted=[]
            def accept(config,request,upload=None):
                self.assertTrue(upload.is_file())
                submitted.append(request['spec'])
                return {'job':'a'*32,'created':True}
            previous=Path.cwd()
            try:
                os.chdir(root)
                with mock.patch.dict(os.environ,{'PATH':os.environ['PATH']},clear=True), \
                     mock.patch('remote_maven.client.Path.home',return_value=home), \
                     mock.patch('remote_maven.client.call',side_effect=accept), \
                     contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    for threads in (None,1,2,3):
                        if threads is None:
                            config.pop('reactor_threads',None)
                        else:
                            config['reactor_threads']=threads
                        self.assertEqual(run(config,['verify'],None,detach=True),0)
                    with self.assertRaises(ValueError):
                        run(config,['spotless:apply'],None,detach=True)
            finally:
                os.chdir(previous)
            self.assertEqual(len(submitted),4)
            expected=[['mvn','-T','2','verify'],['mvn','verify'],
                      ['mvn','-T','2','verify'],['mvn','-T','3','verify']]
            import json
            for spec,argv in zip(submitted,expected):
                self.assertEqual(spec['argv'],argv)
                request=home/'.local/state/sstack/remote-maven/submissions'/spec['request_id']/'request.json'
                self.assertEqual(json.loads(request.read_text())['spec'],spec)

    def test_bounded_reactor_threads_preserve_explicit_requests(self):
        self.assertEqual(reactor_argv(['verify']),['-T','2','verify'])
        self.assertEqual(reactor_argv(['verify'],1),['verify'])
        self.assertEqual(reactor_argv(['verify'],2),['-T','2','verify'])
        self.assertEqual(reactor_argv(['verify'],3),['-T','3','verify'])
        for flags in (['-T','3'],['-T3'],['--threads','3'],['--threads=3']):
            with self.subTest(flags=flags):
                self.assertEqual(reactor_argv([*flags,'verify'],3),[*flags,'verify'])
                with self.assertRaises(ValueError):
                    reactor_argv([*flags,'verify'],2)
        for flags in (['-T','1'],['-T1'],['--threads','1'],['--threads=1'],
                      ['-T','2'],['-T2'],['--threads','2'],['--threads=2']):
            with self.subTest(flags=flags):
                self.assertEqual(reactor_argv([*flags,'verify'],2),[*flags,'verify'])
        self.assertEqual(reactor_argv(['-D','-T8','test'],2),['-T','2','-D','-T8','test'])
        self.assertEqual(reactor_argv(['-Dtitle=-T8','test'],2),['-T','2','-Dtitle=-T8','test'])
        for flags in (['-T','8'],['-T1C'],['--threads=0.5C'],['-T0'],['-T'],
                      ['--threads='],['-T2','--threads=1']):
            with self.subTest(flags=flags),self.assertRaises(ValueError):
                reactor_argv(flags)
        for value in (0,4,True,'2',1.5,None):
            with self.subTest(value=value),self.assertRaises(ValueError):
                reactor_argv(['test'],value)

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
