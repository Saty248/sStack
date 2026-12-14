import io
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from remote_maven.frontend import ARTIFACT, collect, restore
from remote_maven import client
from remote_maven.snapshot import capture


class FrontendArtifactTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project = self.root / 'project'
        self.project.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.project)], check=True)
        (self.project / '.gitignore').write_text('user-app/src/main/frontend/generated/\n')
        (self.project / 'pom.xml').write_text('<project/>')
        self.snapshot = capture(self.project, self.root / 'snapshot.tar.gz')
        self.build = self.root / 'build'
        generated = self.build / 'user-app/src/main/frontend/generated'
        (generated / 'flow').mkdir(parents=True)
        (generated / 'routes.tsx').write_text("import './flow/Flow'\n")
        (generated / 'flow/Flow.ts').write_text('export const routes = []\n')
        self.artifact = self.root / ARTIFACT
        self.assertTrue(collect(self.build, self.artifact))

    def test_restore_complete_generated_tree(self):
        restore(self.project, self.artifact, self.snapshot)
        self.assertTrue((self.project / 'user-app/src/main/frontend/generated/routes.tsx').is_file())
        self.assertTrue((self.project / 'user-app/src/main/frontend/generated/flow/Flow.ts').is_file())
        restore(self.project, self.artifact, self.snapshot)

    def test_reject_stale_source_and_existing_different_generated_file(self):
        (self.project / 'pom.xml').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'source changed'):
            restore(self.project, self.artifact, self.snapshot)
        (self.project / 'pom.xml').write_text('<project/>')
        route = self.project / 'user-app/src/main/frontend/generated/routes.tsx'
        route.parent.mkdir(parents=True)
        route.write_text('local data')
        with self.assertRaisesRegex(ValueError, 'conflicts'):
            restore(self.project, self.artifact, self.snapshot)
        self.assertEqual(route.read_text(), 'local data')

    def test_reject_unsafe_or_incomplete_archives(self):
        with tarfile.open(self.artifact, 'w:gz') as out:
            item = tarfile.TarInfo('user-app/src/main/frontend/generated/../../../../escape')
            item.size = 1
            out.addfile(item, io.BytesIO(b'x'))
        with self.assertRaises(ValueError):
            restore(self.project, self.artifact, self.snapshot)

    def test_tracked_generated_file_is_never_replaced(self):
        route = self.project / 'user-app/src/main/frontend/generated/routes.tsx'
        route.parent.mkdir(parents=True)
        route.write_text("import './flow/Flow'\n")
        subprocess.run(['git', '-C', str(self.project), 'add', '-f', str(route)], check=True)
        snapshot = capture(self.project, self.root / 'tracked.tar.gz')
        with self.assertRaisesRegex(ValueError, 'source files'):
            restore(self.project, self.artifact, snapshot)

    def test_attached_client_downloads_and_restores_manifest_artifact(self):
        payload = self.artifact.read_bytes()
        status = {'state': 'passed', 'created': 0, 'snapshot': self.snapshot['digest'], 'result': {'artifacts': {
            ARTIFACT: hashlib.sha256(payload).hexdigest()}}}
        def call(_config, request, download=None):
            if request['action'] == 'status':
                return status
            if request['action'] == 'logs':
                return {'text': '', 'position': 0}
            self.assertEqual(request['name'], ARTIFACT)
            Path(download).write_bytes(payload)
            return {}
        with patch.object(client, 'call', side_effect=call), \
             patch.object(client, 'progress'), \
             patch.object(Path, 'home', return_value=self.root), \
             patch.dict(os.environ, {'SSTACK_MAVEN_RESTORE_VAADIN': '1'}):
            self.assertEqual(client.wait({'ssh': {'host': 'test', 'user': 'test'}}, 'job', self.project, self.snapshot), 0)
        self.assertTrue((self.project / 'user-app/src/main/frontend/generated/flow/Flow.ts').exists())
