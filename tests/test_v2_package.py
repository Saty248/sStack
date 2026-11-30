"""Validate installed V2 resource resolution and reviewable package references."""
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("installer", ROOT / "install.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class V2PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="v2 install's spaces ")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home"

    def install(self, *args, ok=True):
        result = subprocess.run([sys.executable, str(ROOT / "install.py"), "--home", str(self.home),
                                 "--targets", "shared,cursor,claude", *args], text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result

    def test_v2_installs_idempotently_and_sibling_helpers_resolve_through_links(self):
        self.install()
        self.install()
        self.install("--check")
        for target in (".agents", ".cursor", ".claude"):
            root = self.home / target / "skills"
            for skill in ("deliver-v2", "coolify-logs", "digitalocean-db-readonly", "deliver", "jam", "sentry"):
                self.assertEqual((root / skill).resolve(), ROOT / "skills" / skill)
            result = subprocess.run([sys.executable, str(root / "deliver-v2/scripts/checkpoint.py"), "--help"],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.install("--uninstall")
        self.assertFalse((self.home / ".agents/skills/deliver-v2").exists())

    def test_v2_conflict_prevents_partial_install(self):
        existing = self.home / ".claude/skills/deliver-v2"
        existing.mkdir(parents=True)
        (existing / "SKILL.md").write_text("User's separate coordinator")
        self.install(ok=False)
        self.assertFalse((self.home / ".agents").exists())
        self.assertEqual((existing / "SKILL.md").read_text(), "User's separate coordinator")

    def test_missing_v2_dependency_preflights_before_links(self):
        source = Path(self.temp.name) / "incomplete"
        (source / "deliver-v2").mkdir(parents=True)
        (source / "deliver").mkdir()
        (source / "deliver/SKILL.md").write_text("fixture")
        original = installer.BUNDLE
        try:
            installer.BUNDLE = source
            with self.assertRaisesRegex(ValueError, "Incomplete DeliverV2 dependencies"):
                installer.install(self.home, ["shared"], "install")
        finally:
            installer.BUNDLE = original
        self.assertFalse(self.home.exists())

    def test_non_vendor_markdown_links_resolve(self):
        files = [ROOT / "README.md", ROOT / "README-deliver-v2.md", ROOT / "DEPENDENCIES.md"]
        files += list((ROOT / "docs").glob("deliver-v2-*.md"))
        for skill in ("deliver-v2", "coolify-logs", "digitalocean-db-readonly"):
            files += list((ROOT / "skills" / skill).rglob("*.md"))
        for path in files:
            for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", path.read_text()):
                if re.match(r"[a-z]+:", target) or target.startswith("#"):
                    continue
                target = unquote(target.split("#", 1)[0])
                with self.subTest(path=str(path.relative_to(ROOT)), target=target):
                    self.assertTrue((path.parent / target).exists(), str(path.parent / target))

    def test_routing_catalog_covers_actual_pstack_skills(self):
        catalog = (ROOT / "skills/deliver-v2/references/routing.md").read_text()
        skills = ROOT / "skills/deliver/vendor/pstack/skills"
        for path in skills.iterdir():
            if (path / "SKILL.md").is_file():
                self.assertIn("`" + path.name + "`", catalog)


if __name__ == "__main__":
    unittest.main()
