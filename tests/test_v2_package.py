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
LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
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

    def test_v2_installs_idempotently_and_its_links_resolve_from_the_installed_path(self):
        self.install()
        self.install()
        self.install("--check")
        for target in (".agents", ".cursor", ".claude"):
            root = self.home / target / "skills"
            for skill in ("deliver-v2", "coolify-logs", "digitalocean-db-readonly", "deliver", "jam", "sentry"):
                self.assertEqual((root / skill).resolve(), ROOT / "skills" / skill)
            text = (root / "deliver-v2/SKILL.md").read_text()
            for target in LINK.findall(text):
                self.assertTrue(((root / "deliver-v2").resolve() / target).exists(), target)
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

    def test_staleness_command_tracks_the_change_and_not_the_base(self):
        text = (ROOT / "skills/deliver-v2/SKILL.md").read_text()
        command = re.search(r"```bash\n(git diff .*?)```", text, re.S)[1].replace("<base>", "dev")
        repo = Path(self.temp.name) / "repo"
        repo.mkdir()

        def git(*args):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args],
                           cwd=repo, check=True, capture_output=True)

        def write(name, value):
            path = repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value)
            git("add", "-A")
            git("commit", "-qm", "step")

        def change_id():
            result = subprocess.run(["bash", "-c", "set -o pipefail; " + command], cwd=repo,
                                    check=True, text=True, capture_output=True)
            return result.stdout.split()[0]

        code = [str(n) + "\n" for n in range(40)]
        shared = ("docs/staging-release/open.md", "coverage-baseline.json",
                  "common/src/main/resources/vaadin-i18n/translate.properties")
        git("init", "-qb", "dev")
        write("src/A.java", "".join(code))
        git("switch", "-qc", "feature")
        write("src/A.java", "".join(code[:20] + ["feature\n"] + code[20:]))
        git("update-ref", "refs/remotes/origin/dev", "dev")
        reviewed = change_id()
        for name in (".ai/specs/plan-x.md", *shared):
            write(name, "recorded after review\n")
            self.assertEqual(change_id(), reviewed, name)
        git("switch", "-q", "dev")
        write("src/A.java", "".join(["base\n"] + code))
        write("src/B.java", "unrelated\n")
        git("update-ref", "refs/remotes/origin/dev", "dev")
        git("switch", "-q", "feature")
        self.assertEqual(change_id(), reviewed, "base moved")
        git("merge", "-q", "--no-edit", "origin/dev")
        self.assertEqual(change_id(), reviewed, "base merged")
        write("src/A.java", "".join(code[:20] + ["changed\n"] + code[20:]))
        self.assertNotEqual(change_id(), reviewed)

    def test_non_vendor_markdown_links_resolve(self):
        vendor = ROOT / "skills/deliver/vendor"
        files = [path for path in ROOT.rglob("*.md")
                 if vendor not in path.parents and ".git" not in path.parts]
        for path in files:
            for target in LINK.findall(path.read_text()):
                if re.match(r"[a-z]+:", target) or target.startswith("#"):
                    continue
                target = unquote(target.split("#", 1)[0])
                with self.subTest(path=str(path.relative_to(ROOT)), target=target):
                    self.assertTrue((path.parent / target).exists(), str(path.parent / target))


if __name__ == "__main__":
    unittest.main()
