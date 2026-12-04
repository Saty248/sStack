import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

from remote_maven.config import digest
from remote_maven.snapshot import capture, extract, manifest, source_patch


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source with spaces'
        self.source.mkdir()
        subprocess.run(['git','init','-q',str(self.source)],check=True)

    def test_actual_dirty_bytes_modes_symlinks_and_private_exclusion(self):
        (self.source/'app.java').write_text('original')
        subprocess.run(['git','-C',str(self.source),'add','.'],check=True)
        (self.source/'app.java').write_text('dirty')
        (self.source/'test.java').write_text('untracked')
        (self.source/'run').write_text('executable')
        (self.source/'run').chmod(0o755)
        (self.source/'alias').symlink_to('app.java')
        (self.source/'.env').write_text('NOT_UPLOADABLE')
        archive = self.root/'source.tar.gz'
        spec = capture(self.source,archive)
        self.assertNotIn('.env',spec['files'])
        target = self.root/'extracted'
        extract(archive,target,spec)
        self.assertEqual((target/'app.java').read_text(),'dirty')
        self.assertEqual((target/'test.java').read_text(),'untracked')
        self.assertTrue((target/'run').stat().st_mode & 0o111)
        self.assertEqual((target/'alias').readlink(),Path('app.java'))

    def test_traversal_and_manifest_tampering_rejected(self):
        archive = self.root/'evil.tar.gz'
        with tarfile.open(archive,'w:gz') as out:
            entry=tarfile.TarInfo('../escaped'); entry.size=1
            out.addfile(entry,io.BytesIO(b'x'))
        with self.assertRaises(ValueError):
            extract(archive,self.root/'out',{'files':{},'digest':digest({})})
        (self.source/'a').write_text('a')
        expected=capture(self.source,archive)
        expected['digest']='bad'
        with self.assertRaises(ValueError):
            extract(archive,self.root/'out2',expected)

    def test_changed_source_returns_reviewable_patch(self):
        (self.source/'a.java').write_text('before\n')
        archive=self.root/'source.tar.gz'
        expected=capture(self.source,archive)
        target=self.root/'after'
        extract(archive,target,expected)
        (target/'a.java').write_text('after\n')
        changed,patch=source_patch(self.source,target,expected)
        self.assertEqual(changed,['a.java'])
        self.assertIn('-before\n+after',patch)

    def test_ignored_build_outputs_do_not_hide_tracked_or_new_source_changes(self):
        (self.source/'.gitignore').write_text('generated/\n')
        (self.source/'generated').mkdir()
        (self.source/'generated/baseline.txt').write_text('tracked baseline\n')
        subprocess.run(['git','-C',str(self.source),'add','-f','generated/baseline.txt'],check=True)
        archive=self.root/'source.tar.gz'; expected=capture(self.source,archive)
        before=self.root/'immutable'; target=self.root/'after'
        extract(archive,before,expected); extract(archive,target,expected)
        (target/'generated/vaadin.ts').write_text('generated output\n')
        self.assertEqual(source_patch(before,target,expected),([],''))
        (target/'generated/baseline.txt').write_text('changed baseline\n')
        (target/'new.java').write_text('new source\n')
        changed,patch=source_patch(before,target,expected)
        self.assertEqual(set(changed),{'generated/baseline.txt','new.java'})
        self.assertIn('changed baseline',patch)
        (target/'.gitignore').write_text('*\n')
        self.assertIn('new.java',source_patch(before,target,expected)[0])
