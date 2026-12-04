import io
from pathlib import Path
import tempfile
import unittest

from remote_maven import protocol
from remote_maven.service import Control
from remote_maven.snapshot import capture
import subprocess


class ControlTests(unittest.TestCase):
    def test_submission_status_logs_artifacts_and_callback_ownership(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            source=root/'source'; source.mkdir()
            subprocess.run(['git','init','-q',str(source)],check=True)
            (source/'pom.xml').write_text('<project/>')
            archive=root/'source.tar.gz'; snapshot=capture(source,archive)
            config={'state_dir':str(root/'state'),'repositories':['columbus'],
                    'toolchains':{'java21':{}},'callback_hosts':['example.com']}
            control=Control(config)
            spec={'version':1,'request_id':'retry','repository':'columbus','check_key':'verify',
                  'snapshot':snapshot,'argv':['mvn','verify'],'cwd':'.','toolchain':'java21',
                  'head':'source-head','task':None,'nice':10,'umask':0o077,'callback':None,'launcher':'test'}
            request={'action':'submit','spec':spec,'size':archive.stat().st_size}
            out=io.BytesIO()
            control.handle('alice',request,io.BytesIO(archive.read_bytes()),out)
            out.seek(0); job=protocol.receive(out)['job']
            out=io.BytesIO(); control.handle('alice',{'action':'status','job':job},io.BytesIO(),out)
            out.seek(0); self.assertEqual(protocol.receive(out)['state'],'queued')
            with self.assertRaises(ValueError):
                control.handle('bob',{'action':'status','job':job},io.BytesIO(),io.BytesIO())
            with self.assertRaises(ValueError):
                control.handle('alice',{'action':'callback','name':'thread','url':'http://example.com/unsafe'},io.BytesIO(),io.BytesIO())
            control.handle('alice',{'action':'callback','name':'thread','url':'https://example.com/private'},io.BytesIO(),io.BytesIO())
            out=io.BytesIO(); control.handle('alice',request,io.BytesIO(archive.read_bytes()),out)
            out.seek(0); self.assertFalse(protocol.receive(out)['created'])
