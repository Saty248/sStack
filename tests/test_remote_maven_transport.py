import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from remote_maven.client import call


class TransportTests(unittest.TestCase):
    def test_slow_artifact_uses_transfer_deadline_and_control_remains_bounded(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            server=root/'rpc.py'
            server.write_text('''import sys,json,time,hashlib
request=json.loads(sys.stdin.buffer.readline())
if request['action']=='artifact':
 data=b'payload'*160000
 print(json.dumps({'size':len(data),'sha256':hashlib.sha256(data).hexdigest()}),flush=True)
 time.sleep(.2)
 sys.stdout.buffer.write(data);sys.stdout.buffer.flush()
else:
 time.sleep(.2)
 print(json.dumps({'jobs':[]}),flush=True)
''')
            config={'response_timeout':.05,'transfer_timeout':2}
            destination=root/'artifact'
            with mock.patch('remote_maven.client.ssh',return_value=[sys.executable,str(server)]):
                response=call(config,{'action':'artifact'},download=destination)
                self.assertEqual(destination.read_bytes(),b'payload'*160000)
                self.assertEqual(response['sha256'],hashlib.sha256(destination.read_bytes()).hexdigest())
                with self.assertRaises(ValueError):
                    call(config,{'action':'list'})
