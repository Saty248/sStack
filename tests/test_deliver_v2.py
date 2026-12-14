"""Black-box workflow tests in isolated Git projects; review IDs are fixtures."""
from datetime import datetime, timedelta, timezone
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = ROOT / "skills/deliver-v2/scripts/checkpoint.py"
ROUTER = ROOT / "skills/deliver-v2/scripts/route.py"


class DeliverV2Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="v2 test's spaces ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "V2 Tests")
        self.source = self.project / "app.py"
        self.source.write_text("count = 1\n")
        self.plan = self.project / "plan.md"
        self.plan.write_text("# Plan\n\n## Context\nFix count.\n\n## Steps\n- [ ] Fix app.py\n")
        self.git("add", ".")
        self.git("commit", "-qm", "test: fixture")
        self.base = self.git("rev-parse", "HEAD")
        self.catalog = self.root / "catalog.json"
        self.catalog.write_text(json.dumps({"models": [
            {"provider": "fixture", "model": "fixture-main", "efforts": ["high"]},
            {"provider": "other", "model": "fixture-judge", "efforts": ["high"]}],
            "max_parallel": 3, "parent_provider": "fixture"}))
        self.selection = self.root / "selection.json"
        self.choices = {"budget": "medium", "max_parallel": 2, "roles": {
            name: [{"provider": "fixture", "model": "fixture-main", "effort": "high"}]
            for name in ("investigator", "implementer", "verifier", "adversarial", "security")}}
        self.selection.write_text(json.dumps(self.choices))
        self.report = self.root / "review.txt"
        self.report.write_text("Reviewer: fixture / fresh-test / fixture-main\nVerdict: pass\n")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.project), *args], check=True,
                              text=True, capture_output=True).stdout.strip()

    def cp(self, *args, ok=True):
        result = subprocess.run([sys.executable, str(CHECKPOINT), "--project", str(self.project),
                                 "--task", "count-fix", "--state-root", str(self.root / "state"), *args],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)
        if result.stdout and args[0] not in {"path", "bootstrap"}:
            return json.loads(result.stdout)
        return result

    def init(self, tier="S0", endpoint="local"):
        return self.cp("init", "--plan", str(self.plan), "--base", self.base,
                       "--tier", tier, "--policy-ref", "fixture-classification", "--thread-ref", "fixture-thread",
                       "--endpoint", endpoint)

    def models(self, ok=True):
        return self.cp("models", "--catalog", str(self.catalog), "--selection", str(self.selection),
                       "--user-ref", "fixture-user-model-choice", ok=ok)

    def start(self, tier="S0", endpoint="local"):
        self.init(tier, endpoint)
        self.models()
        self.cp("bootstrap", "--playbook", "feature")
        self.cp("approve", "--user-ref", "fixture-user-plan-approval")

    def work(self, kind):
        """Synthetic host reports for helper tests, never claims of LLM execution."""
        run = "fixture-" + uuid.uuid4().hex
        self.cp("work-start", "--kind", kind, "--run-id", run,
                "--provider", "fixture", "--model", "fixture-main")
        self.cp("work", "--kind", kind, "--run-id", run, "--report", str(self.report),
                "--verdict", "pass", "--source-ref", "fixture-host-" + run)

    def checks(self):
        self.work("implementation")
        self.work("author-cleanup")
        for key in ("check:verify", "proof:behavior"):
            self.cp("run", "--key", key, "--", sys.executable, "-c",
                    "from pathlib import Path; assert 'count' in Path('app.py').read_text()")
        self.work("verification")

    def begin_review(self, run="fresh-1", role="adversarial", ok=True):
        return self.cp("review-start", "--role", role, "--run-id", run,
                       "--provider", "fixture", "--model", "fixture-main", ok=ok)

    def review(self, kind, run="fresh-1", verdict="pass", ok=True):
        return self.cp("review", "--kind", kind, "--run-id", run, "--report", str(self.report),
                       "--verdict", verdict, "--source-ref", "fixture-host-" + run, ok=ok)

    def reviews(self, suffix="1", security=False):
        run = "fresh-adversarial-" + suffix
        self.begin_review(run)
        self.review("adversarial", run)
        self.review("complexity", run)
        if security:
            run = "fresh-security-" + suffix
            self.begin_review(run, "security")
            self.review("security", run)

    def impact(self):
        self.cp("impact", "--report", str(self.report), "--source-ref", "fixture-impact-tool-result")

    def observation(self, **changes):
        value = {"url": "https://github.com/example/fixture/pull/7", "head": self.git("rev-parse", "HEAD"),
                 "base": self.base, "state": "OPEN", "mergeable": True, "reviews_satisfied": True,
                 "unresolved_threads": 0, "required_checks": [
                     {"name": "fixture-ci", "status": "completed", "conclusion": "success"}],
                 "observed_at": datetime.now(timezone.utc).isoformat(), "source_ref": "fixture-github-read"}
        value.update(changes)
        path = self.root / "observation.json"
        path.write_text(json.dumps(value))
        return str(path)

    def test_models_gate_precedes_workers_and_implementation(self):
        self.init()
        self.cp("agent-ready", "--role", "investigator", "--provider", "fixture", "--model", "fixture-main", ok=False)
        self.cp("approve", "--user-ref", "plan-only", ok=False)
        self.models()
        self.cp("bootstrap", "--playbook", "investigation")
        self.cp("agent-ready", "--role", "investigator", "--provider", "fixture", "--model", "fixture-main")
        self.cp("agent-ready", "--role", "implementer", "--provider", "fixture", "--model", "fixture-main", ok=False)
        self.cp("approve", "--user-ref", "actual-approval-fixture")
        self.cp("agent-ready", "--role", "implementer", "--provider", "fixture", "--model", "fixture-main")

    def test_runtime_profile_preserves_job_models_and_current_approval(self):
        self.init(tier="S2", endpoint="pr")
        self.cp("profile", ok=False)
        verifier = {"provider": "other", "model": "fixture-judge", "effort": "high"}
        self.choices["roles"]["verifier"] = [verifier]
        self.selection.write_text(json.dumps(self.choices))
        self.models()
        state_path = Path(self.cp("path").stdout.strip()) / "checkpoint.json"
        before_profile = state_path.read_bytes()
        profile = self.cp("profile")
        self.assertEqual(state_path.read_bytes(), before_profile)
        self.assertEqual(profile["engine"], "poteto-mode")
        self.assertEqual(profile["run_owner"], "current-main-agent")
        self.assertFalse(profile["approval_current"])
        self.assertEqual(profile["execution_models"]["behavior_verification"], [verifier])
        self.assertEqual(profile["execution_models"]["author_cleanup"], self.choices["roles"]["implementer"])
        self.assertEqual(profile["execution_models"]["arena_candidates"], [])
        self.assertEqual(profile["execution_models"]["interrogate"], [])
        self.assertEqual(profile["confirmed_selection"]["max_parallel"], 2)
        self.assertEqual(profile["canonical_review_models"]["complexity"], self.choices["roles"]["adversarial"])
        self.assertEqual(profile["canonical_review_models"]["security"], self.choices["roles"]["security"])
        self.assertIn("review:security", profile["required_evidence"])
        self.assertIn("impact:e2e", profile["required_evidence"])
        for key in ("engine_skill", "worker_instructions", "adapter"):
            self.assertTrue(Path(profile[key]).is_file())
        self.cp("approve", "--user-ref", "fixture-approved-scope")
        self.assertTrue(self.cp("profile")["approval_current"])
        self.plan.write_text(self.plan.read_text() + "\n## New scope\nChange another behavior.\n")
        self.assertFalse(self.cp("profile")["approval_current"])
        self.cp("agent-ready", "--role", "implementer", "--provider", "fixture", "--model", "fixture-main", ok=False)
        self.cp("resume")
        self.assertFalse(self.cp("profile")["execution_loaded"])

    def copied_checkpoint(self):
        skills = self.root / "copied skills"
        shutil.copytree(ROOT / "skills", skills, ignore=shutil.ignore_patterns("__pycache__"))
        for package in ('remote_maven', 'maven_scheduler'):
            shutil.copytree(ROOT / package, self.root / package,
                            ignore=shutil.ignore_patterns('__pycache__'))
        return skills / "deliver-v2/scripts/checkpoint.py"

    def test_profile_rejects_modified_upstream_bundle(self):
        self.start()
        checkpoint = self.copied_checkpoint()
        with patch(__name__ + ".CHECKPOINT", checkpoint):
            profile = self.cp("profile")
            Path(profile["engine_skill"]).write_text("unverified mode replacement\n")
            result = self.cp("profile", ok=False)
            self.assertIn("differ from the pinned manifest", result.stderr)

    def test_policy_change_invalidates_receipts_but_package_relocation_does_not(self):
        self.start(tier="S1")
        self.checks()
        self.reviews()
        before = self.cp("gate")["binding"]
        checkpoint = self.copied_checkpoint()
        with patch(__name__ + ".CHECKPOINT", checkpoint):
            self.assertEqual(self.cp("gate")["binding"], before)
            profile = self.cp("profile")
            adapter = Path(profile["adapter"])
            adapter.write_text(adapter.read_text() + "\nChanged execution contract.\n")
            self.cp("gate", ok=False)
            self.cp("bootstrap", "--playbook", "feature")
            self.checks()
            result = self.cp("gate", ok=False)
            self.assertIn("review:adversarial: missing or stale", result["failures"])
            self.reviews("new-policy")
            after = self.cp("gate")
            self.assertTrue(after["passed"])
            self.assertNotEqual(after["binding"], before)

    def test_unavailable_models_effort_capacity_and_panel_are_rejected(self):
        self.init()
        for field, value in (("model", "unavailable"), ("effort", "ultra")):
            saved = self.choices["roles"]["investigator"][0][field]
            self.choices["roles"]["investigator"][0][field] = value
            self.selection.write_text(json.dumps(self.choices))
            self.models(ok=False)
            self.choices["roles"]["investigator"][0][field] = saved
        self.choices["max_parallel"] = 4
        self.selection.write_text(json.dumps(self.choices))
        self.models(ok=False)
        self.choices["max_parallel"] = 2
        self.choices["roles"]["arena_candidates"] = self.choices["roles"]["investigator"] * 2
        self.choices["roles"]["arena_judge"] = self.choices["roles"]["investigator"]
        self.selection.write_text(json.dumps(self.choices))
        self.models(ok=False)
        self.choices["roles"]["arena_judge"] = [{"provider": "other", "model": "fixture-judge", "effort": "high"}]
        self.selection.write_text(json.dumps(self.choices))
        self.models()

    def test_a_gate_cannot_be_passed_by_skipping_or_failing_commands(self):
        self.start()
        result = self.cp("gate", ok=False)
        self.assertIn("check:verify: missing or stale", result["failures"])
        self.cp("local-complete", ok=False)
        result = self.cp("run", "--key", "check:verify", "--", sys.executable, "-c", "raise SystemExit(9)", ok=False)
        self.assertEqual(result["receipts"][-1]["exit_code"], 9)
        self.checks()
        self.assertTrue(self.cp("gate")["passed"])
        result = self.cp("run", "--key", "check:verify", "--", sys.executable, "-c", "raise SystemExit(1)", ok=False)
        self.cp("gate", ok=False)

    def test_direct_maven_uses_scheduler_and_preserves_arguments(self):
        self.start()
        bindir = self.root / 'bin'
        bindir.mkdir()
        scheduler = bindir / 'maven-schedule'
        scheduler.write_text("#!/usr/bin/python3\nimport json, os, pathlib, sys, time\n"
                             "pathlib.Path(os.environ['V2_TRACE']).write_text(json.dumps(sys.argv[1:]))\n"
                             "print('waiting for memory')\n"
                             "time.sleep(float(os.environ.get('V2_DELAY', '0')))\n"
                             "sys.exit(int(os.environ.get('V2_EXIT', '0')))\n")
        scheduler.chmod(0o755)
        trace = self.root / 'trace.json'
        env = {'PATH': str(bindir) + ':/usr/bin:/bin', 'V2_TRACE': str(trace)}
        with patch.dict(os.environ, env):
            result = self.cp('run', '--key', 'check:verify', '--', './mvnw', 'clean', 'verify', '-B')
            self.assertEqual(json.loads(trace.read_text()), ['run', '--', './mvnw', 'clean', 'verify', '-B'])
            receipt = result['receipts'][-1]
            self.assertTrue(receipt['passed'])
            self.assertEqual(receipt['argv'][:3], ['maven-schedule', 'run', '--'])
            self.assertIn('waiting for memory', Path(receipt['artifact']).read_text())
            os.environ['V2_EXIT'] = '3'
            result = self.cp('run', '--key', 'check:verify', '--', 'mvn', 'test', ok=False)
            self.assertEqual(result['receipts'][-1]['exit_code'], 3)
            self.assertEqual(json.loads(trace.read_text()), ['run', '--', 'mvn', 'test'])
            os.environ['V2_EXIT'] = '0'
            os.environ['V2_DELAY'] = '2'
            result = self.cp('run', '--key', 'check:verify', '--timeout', '1', '--', 'mvn', 'test', ok=False)
            self.assertTrue(result['receipts'][-1]['timed_out'])
            self.assertEqual(result['receipts'][-1]['exit_code'], 124)

    def test_timeout_policy_recognizes_only_direct_scheduler_runs(self):
        spec = importlib.util.spec_from_file_location('checkpoint_v2_test', CHECKPOINT)
        checkpoint = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checkpoint)
        for argv in (['maven-schedule', 'run', '--', './mvnw', 'verify'],
                     ['/usr/local/bin/maven-schedule', '--socket', '/tmp/queue.sock', 'run', '--', 'mvn', 'test'],
                     ['maven-schedule', '--socket=/tmp/queue.sock', 'run', '--', 'mvn', 'verify'],
                     ['maven-schedule', '--heartbeat-timeout', '30', 'run', '--', 'mvn', 'verify'],
                     ['maven-schedule', '--heartbeat-timeout=30', '--socket', '/tmp/queue.sock',
                      'run', '--', 'mvn', 'verify']):
            with self.subTest(argv=argv):
                command, scheduled = checkpoint.scheduled_command(argv)
                self.assertEqual(command, argv)
                self.assertTrue(scheduled)
                self.assertIsNone(checkpoint.command_timeout(scheduled, None))
                self.assertEqual(checkpoint.command_timeout(scheduled, 120), 120)
        self.assertEqual(checkpoint.command_timeout(False, None), 600)

    def test_unrelated_arguments_do_not_disable_timeout(self):
        spec = importlib.util.spec_from_file_location('checkpoint_v2_test', CHECKPOINT)
        checkpoint = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checkpoint)
        for argv in ([sys.executable, 'inspect_args.py', 'maven-schedule', 'run'],
                     ['./wrapper', '--', 'maven-schedule', 'run', '--', './mvnw', 'verify'],
                     ['maven-schedule', '--socket', 'run', 'status']):
            with self.subTest(argv=argv):
                command, scheduled = checkpoint.scheduled_command(argv)
                self.assertEqual(command, argv)
                self.assertFalse(scheduled)
                self.assertEqual(checkpoint.command_timeout(scheduled, None), 600)

    def test_scheduler_wrapper_timeout_requires_explicit_flag(self):
        self.start()
        result = self.cp('run', '--key', 'check:verify', '--', sys.executable, '-c', 'pass',
                         'maven-schedule', 'run')
        self.assertEqual(result['receipts'][-1]['timeout_seconds'], 600)
        result = self.cp('run', '--key', 'check:verify', '--scheduler-wrapper', '--',
                         sys.executable, '-c', 'pass', 'maven-schedule', 'run')
        self.assertIsNone(result['receipts'][-1]['timeout_seconds'])
        result = self.cp('run', '--key', 'check:verify', '--scheduler-wrapper', '--timeout', '1', '--',
                         sys.executable, '-c', 'import time; time.sleep(2)', ok=False)
        self.assertEqual(result['receipts'][-1]['timeout_seconds'], 1)
        self.assertTrue(result['receipts'][-1]['timed_out'])

    def test_missing_scheduler_fails_without_running_maven(self):
        self.start()
        bindir = self.root / 'bin'
        bindir.mkdir()
        marker = self.root / 'maven-ran'
        maven = bindir / 'mvn'
        maven.write_text('#!/bin/sh\ntouch "' + str(marker) + '"\n')
        maven.chmod(0o755)
        with patch.dict(os.environ, {'PATH': str(bindir) + ':/usr/bin:/bin'}):
            result = self.cp('run', '--key', 'check:verify', '--', 'mvn', 'verify', ok=False)
        self.assertEqual(result['receipts'][-1]['exit_code'], 127)
        self.assertFalse(marker.exists())

    def test_absolute_maven_is_rejected(self):
        self.start()
        result = subprocess.run([sys.executable, str(CHECKPOINT), '--project', str(self.project),
                                 '--task', 'count-fix', '--state-root', str(self.root / 'state'),
                                 'run', '--key', 'check:verify', '--', '/usr/bin/mvn', 'verify'],
                                text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('host scheduler', result.stderr)

    def test_artifact_tampering_and_command_mutation_invalidate_receipts(self):
        self.start()
        self.checks()
        state = self.cp("status")
        Path(state["receipts"][-1]["artifact"]).write_text("edited output")
        self.cp("gate", ok=False)
        self.cp("run", "--key", "check:verify", "--", sys.executable, "-c",
                "from pathlib import Path; Path('app.py').write_text('count = 9\\n')", ok=False)
        self.assertFalse(self.cp("status")["receipts"][-1]["content_unchanged"])

    def test_dirty_untracked_and_partially_staged_code_are_included(self):
        self.start()
        self.checks()
        original = self.cp("gate")["binding"]
        self.source.write_text("count = 2\n")
        self.cp("gate", ok=False)
        self.git("add", "app.py")
        self.source.write_text("count = 3\n")
        partial = self.cp("status")["current_binding"]
        self.git("reset", "-q", "HEAD", "app.py")
        self.assertNotEqual(partial, self.cp("status")["current_binding"])
        self.source.write_text("count = 1\n")
        self.assertEqual(original, self.cp("gate")["binding"])
        (self.project / "new.py").write_text("count = 4\n")
        self.cp("gate", ok=False)

    def test_plan_evidence_and_checkbox_updates_do_not_invalidate_scope(self):
        self.start()
        self.checks()
        before = self.cp("gate")["binding"]
        self.plan.write_text(self.plan.read_text().replace("[ ]", "[x]") +
                             "\n## Review packet\nActual report.\n\n## Verification Results\nPassed.\n")
        self.assertEqual(before, self.cp("gate")["binding"])
        self.plan.write_text(self.plan.read_text() + "\n## New scope\nChange the API.\n")
        self.cp("gate", ok=False)
        self.cp("amend", "--reason", "New scope requires approval")
        self.cp("run", "--key", "check:verify", "--", sys.executable, "-c", "pass", ok=False)
        self.cp("approve", "--user-ref", "new-scope-approved")
        self.cp("gate", ok=False)

    def test_staging_and_committing_the_same_reviewed_content_keeps_receipts(self):
        self.start()
        self.source.write_text("count = 2\n")
        self.checks()
        before = self.cp("gate")["binding"]
        self.git("add", ".")
        self.assertEqual(before, self.cp("gate")["binding"])
        self.git("commit", "-qm", "fix: count")
        self.assertEqual(before, self.cp("gate")["binding"])

    def test_partially_staged_plan_scope_invalidates_evidence_but_reports_do_not(self):
        self.start()
        self.checks()
        before = self.cp("gate")["binding"]
        approved = self.plan.read_text()
        self.plan.write_text(approved.replace("Fix count.", "Change an unrelated API."))
        self.git("add", "plan.md")
        self.plan.write_text(approved)
        self.cp("gate", ok=False)
        self.git("reset", "-q", "HEAD", "plan.md")
        self.plan.write_text(approved + "\n## Review packet\nFirst report.\n")
        self.git("add", "plan.md")
        self.plan.write_text(approved + "\n## Review packet\nUpdated report.\n")
        self.assertEqual(before, self.cp("gate")["binding"])

    def test_review_requires_confirmed_model_new_context_and_current_content(self):
        self.start("S1")
        self.checks()
        self.begin_review()
        self.begin_review(ok=False)
        self.source.write_text("count = 2\n")
        self.review("adversarial", ok=False)
        self.checks()
        self.reviews()
        self.assertTrue(self.cp("gate")["passed"])
        self.cp("review-start", "--role", "security", "--run-id", "wrong-model",
                "--provider", "fixture", "--model", "unavailable", ok=False)

    def test_required_security_is_separate_and_complexity_uses_adversarial_run(self):
        self.start("S2")
        self.checks()
        self.reviews()
        self.cp("gate", ok=False)
        self.begin_review("security-1", "security")
        self.review("security", "security-1")
        self.assertTrue(self.cp("gate")["passed"])
        self.begin_review("other-adversarial")
        self.review("complexity", "other-adversarial")
        self.cp("gate", ok=False)

    def test_structured_review_verdict_is_not_guessed_from_prose(self):
        self.start("S1")
        self.checks()
        self.report.write_text("Verdict: pass\nNo new blocking correctness findings.\n")
        self.reviews()
        self.assertTrue(self.cp("gate")["passed"])

    def test_blocking_findings_require_disposition_and_renewed_evidence(self):
        self.start("S1")
        self.checks()
        self.reviews()
        self.cp("finding", "--id", "retry-1", "--severity", "blocking", "--summary", "Missing retry guard",
                "--source-ref", "fixture-review")
        self.cp("gate", ok=False)
        self.cp("resolve", "--id", "retry-1", "--disposition", "accepted", "--evidence-ref", "self-accept", ok=False)
        self.plan.write_text(self.plan.read_text() + "\n## Amendments\nFix the reported retry guard.\n")
        self.cp("amend", "--within-scope", "--reason", "Retry repair")
        self.cp("bootstrap", "--playbook", "bug-fix")
        self.source.write_text("count = 2\n")
        self.cp("resolve", "--id", "retry-1", "--disposition", "fixed", "--evidence-ref", "fixture-fix")
        self.cp("gate", ok=False)
        self.checks()
        self.reviews("2")
        self.assertTrue(self.cp("gate")["passed"])

    def test_finding_bookkeeping_preserves_checks_and_post_finding_reviews(self):
        self.start("S1")
        self.checks()
        self.reviews()
        self.cp("finding", "--id", "f1", "--severity", "blocking", "--summary", "Issue",
                "--source-ref", "fixture-review")
        self.reviews("after-finding")
        self.cp("resolve", "--id", "f1", "--disposition", "not-reproduced", "--evidence-ref", "fixture-proof")
        self.assertTrue(self.cp("gate")["passed"])
        self.cp("finding", "--id", "f2", "--severity", "blocking", "--summary", "New issue",
                "--source-ref", "fixture-review")
        self.cp("resolve", "--id", "f2", "--disposition", "not-reproduced", "--evidence-ref", "fixture-proof")
        failures = self.cp("gate", ok=False)["failures"]
        self.assertTrue(any("review:adversarial" in f for f in failures))
        self.assertFalse(any("check:verify" in f for f in failures))

    def test_module_cwd_is_recorded_and_cannot_escape_checkout(self):
        self.start()
        (self.project / "module").mkdir()
        result = self.cp("run", "--key", "check:verify", "--cwd", "module", "--", sys.executable,
                         "-c", "from pathlib import Path; assert Path.cwd().name == 'module'")
        self.assertEqual(result["receipts"][-1]["cwd"], str(self.project / "module"))
        self.cp("run", "--key", "check:verify", "--cwd", "..", "--", sys.executable, "-c", "pass", ok=False)

    def test_default_pr_and_local_promotion(self):
        self.git("update-ref", "refs/remotes/origin/trunk", self.base)
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        state = self.cp("init", "--plan", str(self.plan), "--tier", "S0",
                        "--policy-ref", "fixture-policy", "--thread-ref", "fixture-thread")
        self.assertEqual(state["endpoint"], "pr")
        self.assertEqual(state["base_ref"], "origin/trunk")

    def test_missing_default_base_requires_explicit_base(self):
        self.cp("init", "--plan", str(self.plan), "--tier", "S0",
                "--policy-ref", "fixture-policy", "--thread-ref", "fixture-thread", ok=False)
        state = self.init()
        self.assertEqual(state["base_ref"], self.base)

    def test_completed_local_delivery_can_be_promoted_with_current_evidence(self):
        self.start()
        self.checks()
        self.cp("local-complete")
        self.cp("promote-pr", "--user-ref", "fixture-user-request")
        self.assertEqual(self.cp("next")["action"], "impact:e2e")
        self.impact()
        self.assertEqual(self.cp("next")["action"], "publish-through-columbus")

    def test_resume_reasks_models_and_private_state_is_outside_checkout(self):
        self.start()
        self.checks()
        self.cp("block", "--reason", "Waiting for service", "--evidence-ref", "fixture-service-failure")
        self.cp("resume")
        self.assertTrue(self.cp("gate")["passed"])
        path = Path(self.cp("path").stdout.strip())
        self.assertEqual(path.stat().st_mode & 0o777, 0o700)
        self.assertEqual((path / "checkpoint.json").stat().st_mode & 0o777, 0o600)

    def test_local_endpoint_never_tracks_pr_and_terminal_task_rejects_edits(self):
        self.start()
        self.checks()
        self.cp("track-pr", "--url", "https://github.com/example/fixture/pull/7", ok=False)
        self.assertEqual(self.cp("local-complete")["phase"], "local-complete")
        self.cp("resume", ok=False)
        self.cp("approve", "--user-ref", "late", ok=False)

    def test_pr_readiness_needs_impact_and_fresh_current_remote_evidence(self):
        self.start(endpoint="pr")
        self.checks()
        self.cp("gate", ok=False)
        self.impact()
        self.cp("local-complete", ok=False)
        self.cp("track-pr", "--url", "https://github.com/example/fixture/pull/7")
        old = (datetime.now(timezone.utc) - timedelta(minutes=6)).isoformat()
        for change in ({"observed_at": old}, {"head": "0" * 40}, {"required_checks": []},
                       {"reviews_satisfied": False}, {"unresolved_threads": 1}, {"base": "0" * 40}):
            self.cp("ready", "--observation", self.observation(**change), ok=False)
        self.assertEqual(self.cp("ready", "--observation", self.observation())["phase"], "ready")
        self.source.write_text("count = 2\n")
        self.cp("gate", ok=False)

    def test_skipped_check_needs_policy_and_scope_evidence(self):
        self.start(endpoint="pr")
        self.checks()
        self.impact()
        self.cp("track-pr", "--url", "https://github.com/example/fixture/pull/7")
        check = {"name": "java", "status": "completed", "conclusion": "skipped"}
        for extra in ({}, {"skip_policy_ref": "policy"},
                      {"skip_policy_ref": "policy", "skip_scope_ref": " "},
                      {"skip_policy_ref": "policy", "skip_scope_ref": "scope", "status": "in_progress"},
                      {"skip_policy_ref": "policy", "skip_scope_ref": "scope", "conclusion": "failure"},
                      {"skip_policy_ref": "policy", "skip_scope_ref": "scope", "conclusion": "neutral"}):
            self.cp("ready", "--observation", self.observation(required_checks=[check | extra]), ok=False)
        result = self.cp("ready", "--observation", self.observation(required_checks=[
            check | {"skip_policy_ref": "policy", "skip_scope_ref": "current-head-scope"}]))
        self.assertEqual(result["phase"], "ready")

    def test_explicit_no_checks_preserves_proof_and_can_be_reclassified(self):
        self.start()
        self.cp("requirements", "--tier", "S0", "--policy-ref", "risk-selection", "--no-checks")
        self.work("implementation")
        self.work("author-cleanup")
        self.work("verification")
        self.cp("gate", ok=False)
        self.cp("run", "--key", "proof:behavior", "--", sys.executable, "-c", "pass")
        self.assertTrue(self.cp("gate")["passed"])
        self.cp("requirements", "--tier", "S0", "--policy-ref", "updated-selection", "--check", "lint")
        self.cp("gate", ok=False)
        self.cp("run", "--key", "check:lint", "--", sys.executable, "-c", "pass")
        self.cp("run", "--key", "proof:behavior", "--", sys.executable, "-c", "pass")
        self.work("implementation")
        self.work("author-cleanup")
        self.work("verification")
        self.assertTrue(self.cp("gate")["passed"])

    def test_closed_pr_can_complete_while_blocked_with_stale_local_code(self):
        self.start(endpoint="pr")
        self.checks()
        self.impact()
        self.cp("track-pr", "--url", "https://github.com/example/fixture/pull/7")
        self.cp("block", "--reason", "Need decision", "--evidence-ref", "fixture-decision")
        self.source.write_text("count = 2\n")
        result = self.cp("complete", "--observation", self.observation(state="CLOSED", head="a" * 40))
        self.assertEqual(result["phase"], "closed")
        self.cp("resume", ok=False)

    def test_unchanged_policy_classification_does_not_revoke_valid_evidence(self):
        self.start()
        self.checks()
        before = self.cp("gate")["binding"]
        self.cp("requirements", "--tier", "S0", "--policy-ref", "fresh-classification")
        self.assertEqual(before, self.cp("gate")["binding"])
        self.cp("requirements", "--tier", "S1", "--policy-ref", "changed-classification")
        self.cp("gate", ok=False)


class RoutingTests(unittest.TestCase):
    def test_both_incident_links_are_scoped_deduplicated_and_sanitized(self):
        spec = importlib.util.spec_from_file_location("router", ROUTER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        result = module.routes("Fix https://jam.dev/c/recording?token=hidden and "
                               "https://skytrade-hq.sentry.io/issues/123/?eventId=abcdef&secret=hidden "
                               "using Coolify logs and read-only DB. https://jam.dev/c/recording?x=1")
        self.assertEqual(result["evidence_skills"], ["jam", "sentry", "coolify-logs", "digitalocean-db-readonly"])
        self.assertEqual(len(result["targets"]), 2)
        self.assertNotIn("hidden", json.dumps(result))
        self.assertEqual(result["targets"][1]["identifiers"]["eventId"], "abcdef")

    def test_docs_other_orgs_credentials_and_lookalike_hosts_do_not_activate(self):
        spec = importlib.util.spec_from_file_location("router", ROUTER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        result = module.routes("https://jam.dev/docs/jam-mcp https://jam.dev.attacker.invalid/c/id "
                               "https://other.sentry.io/issues/1 https://secret@jam.dev/c/1 "
                               "https://jam.dev:444/c/2 https://skytrade-hq.sentry.io/settings/mcp-cli/ "
                               "https://sentry.io/organizations/skytrade-hq/settings/mcp-cli/ https://jam.dev/c/ "
                               "https://jam.dev/c/../docs")
        self.assertEqual(result["targets"], [])


if __name__ == "__main__":
    unittest.main()
