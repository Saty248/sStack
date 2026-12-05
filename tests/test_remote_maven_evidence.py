import importlib.util
from pathlib import Path
import tempfile
import json
import subprocess
from unittest import mock
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('remote_evidence_checkpoint',ROOT/'skills/deliver-v2/scripts/checkpoint.py')
checkpoint=importlib.util.module_from_spec(spec); spec.loader.exec_module(checkpoint)


class RemoteEvidenceTests(unittest.TestCase):
    def test_completed_job_does_not_become_stale_during_artifact_download(self):
        with tempfile.TemporaryDirectory() as temp:
            progress=Path(temp)/'progress.json'
            for state in ('queued','running','cleaning','passed','failed','queue_timed_out','interrupted'):
                progress.write_text(json.dumps({'state':state,'observed_at':900}))
                with mock.patch.object(checkpoint.time,'time',return_value=1000):
                    value=checkpoint.scheduler_progress(progress)
                self.assertEqual(value['stale'],state in {'queued','running','cleaning'},state)

    def test_modifying_companion_result_invalidates_the_command_artifact(self):
        with tempfile.TemporaryDirectory() as temp:
            log=Path(temp)/'command.log'; log.write_text('actual command output')
            result=Path(temp)/'command.remote.jsonl'; result.write_text('{"state":"passed"}\n')
            receipt={'artifact':str(log),'artifact_sha256':checkpoint.sha(log.read_bytes()),
                     'remote_artifact':str(result),'remote_artifact_sha256':checkpoint.sha(result.read_bytes())}
            self.assertTrue(checkpoint.artifact_ok(receipt))
            result.write_text('{"state":"different"}\n')
            self.assertFalse(checkpoint.artifact_ok(receipt))

    def test_target_change_invalidates_binding_but_callback_registration_does_not(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); project=root/'project'; project.mkdir()
            subprocess.run(['git','init','-q',str(project)],check=True)
            subprocess.run(['git','-C',str(project),'remote','add','origin','https://github.com/SkyTradeLinks/drones_columbus'],check=True)
            plan=project/'plan.md'; plan.write_text('# Plan\nVerify source.\n')
            subprocess.run(['git','-C',str(project),'add','.'],check=True)
            subprocess.run(['git','-C',str(project),'-c','user.name=Fixture','-c','user.email=fixture@localhost','commit','-qm','fixture'],check=True)
            config=root/'client.json'
            value={'version':1,'repositories':['https://github.com/SkyTradeLinks/drones_columbus'],
                   'toolchain':'java21','ssh':{'host':'first','user':'submit','port':22}}
            config.write_text(json.dumps(value))
            state={'base_ref':'HEAD','plan':str(plan),'models':{'selection':{}},'revision':0,'epoch':0}
            with mock.patch.dict('os.environ',{'SSTACK_MAVEN_CONFIG':str(config)}):
                first=checkpoint.identity(project,state)
                value['thread_callbacks']={'thread':'callback'}; config.write_text(json.dumps(value))
                self.assertEqual(checkpoint.identity(project,state),first)
                value['reactor_threads']=2; config.write_text(json.dumps(value))
                self.assertEqual(checkpoint.identity(project,state),first)
                value['reactor_threads']=1; config.write_text(json.dumps(value))
                serial=checkpoint.identity(project,state)
                self.assertNotEqual(serial,first)
                value['ssh']['host']='second'; config.write_text(json.dumps(value))
                self.assertNotEqual(checkpoint.identity(project,state),serial)
