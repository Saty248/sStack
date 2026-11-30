"""Test offline bundle integrity, safe refreshes, and installed resource access."""
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("bundled_pstack", ROOT / "skills/deliver/scripts/pstack.py")
PSTACK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PSTACK)
REF = "a" * 40


class PstackTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="pstack test ' ")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.vendor = self.directory / "vendor"

    def archive(self, ref=REF, extra=None, omit=None):
        archive = self.directory / (ref + ".tar.gz")
        files = {name: b"upstream contents\n" for name in PSTACK.REQUIRED if name != omit}
        files["skills/poteto-mode/scripts/tool"] = b"#!/bin/sh\nexit 0\n"
        files.update(extra or {})
        with tarfile.open(archive, "w:gz") as bundle:
            for name, content in files.items():
                member = tarfile.TarInfo("plugins-" + ref + "/pstack/" + name)
                member.size = len(content)
                member.mode = 0o755 if name.endswith("/tool") else 0o644
                bundle.addfile(member, io.BytesIO(content))
        return archive

    def test_real_bundle_matches_manifest(self):
        manifest = PSTACK.check()
        self.assertEqual(manifest["license"], "MIT")
        self.assertIn("skills/interrogate/SKILL.md", manifest["files"])

    def test_import_preserves_bytes_modes_and_supports_explicit_refresh(self):
        archive = self.archive()
        PSTACK.refresh(REF, archive, self.vendor)
        self.assertEqual(PSTACK.check(self.vendor)["ref"], REF)
        upstream = self.vendor / "pstack/skills/poteto-mode/scripts/tool"
        self.assertEqual(upstream.read_bytes(), b"#!/bin/sh\nexit 0\n")
        self.assertEqual(upstream.stat().st_mode & 0o777, 0o755)
        replacement = "b" * 40
        PSTACK.refresh(replacement, self.archive(replacement), self.vendor)
        self.assertEqual(PSTACK.check(self.vendor)["ref"], replacement)

    def test_integrity_detects_modified_added_and_missing_files(self):
        PSTACK.refresh(REF, self.archive(), self.vendor)
        upstream = self.vendor / "pstack/LICENSE"
        original = upstream.read_bytes()
        upstream.write_bytes(b"local edits")
        with self.assertRaises(ValueError):
            PSTACK.check(self.vendor)
        upstream.write_bytes(original)
        extra = self.vendor / "pstack/unexpected"
        extra.write_text("extra")
        with self.assertRaises(ValueError):
            PSTACK.check(self.vendor)
        extra.unlink()
        upstream.unlink()
        with self.assertRaises(ValueError):
            PSTACK.check(self.vendor)

    def test_refresh_preserves_local_changes_and_prior_manifest(self):
        PSTACK.refresh(REF, self.archive(), self.vendor)
        upstream = self.vendor / "pstack/LICENSE"
        upstream.write_text("local change")
        previous = (self.vendor / "pstack-source.json").read_bytes()
        with self.assertRaises(ValueError):
            PSTACK.refresh("b" * 40, self.archive("b" * 40), self.vendor)
        self.assertEqual(upstream.read_text(), "local change")
        self.assertEqual((self.vendor / "pstack-source.json").read_bytes(), previous)

    def test_malformed_or_incomplete_import_keeps_installed_bundle(self):
        PSTACK.refresh(REF, self.archive(), self.vendor)
        bad_ref = "b" * 40
        for ref, archive in [(bad_ref, self.archive(bad_ref, {"../escape": b"escape"})),
                             ("c" * 40, self.archive("c" * 40, omit="LICENSE"))]:
            with self.assertRaises(ValueError):
                PSTACK.refresh(ref, archive, self.vendor)
            self.assertEqual(PSTACK.check(self.vendor)["ref"], REF)
        self.assertFalse((self.vendor / "escape").exists())

    def test_moving_refs_and_symlinks_are_rejected(self):
        with self.assertRaises(ValueError):
            PSTACK.refresh("main", self.archive(), self.vendor)
        PSTACK.refresh(REF, self.archive(), self.vendor)
        (self.vendor / "pstack/link").symlink_to(self.vendor / "pstack/LICENSE")
        with self.assertRaises(ValueError):
            PSTACK.check(self.vendor)

    def test_install_keeps_pstack_private_and_checks_resources_through_global_link(self):
        home = self.directory / "home"
        command = [sys.executable, str(ROOT / "install.py"), "--home", str(home),
                   "--targets", "shared,cursor,claude"]
        subprocess.run(command, check=True, capture_output=True, text=True)
        subprocess.run(command + ["--check"], check=True, capture_output=True, text=True)
        for provider in [".agents", ".cursor", ".claude"]:
            skills = home / provider / "skills"
            self.assertFalse((skills / "swarm").exists())
            self.assertFalse((skills / "poteto-mode").exists())
            deliver = skills / "deliver"
            manifest = json.loads((deliver / "vendor/pstack-source.json").read_text())
            self.assertEqual(manifest["files"], PSTACK.hashes(deliver / "vendor/pstack"))
            subprocess.run([sys.executable, str(deliver / "scripts/pstack.py"), "--check"],
                           check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
