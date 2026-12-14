"""Replay the approval/continue/repair contract with explicitly synthetic reports."""
import json
from pathlib import Path
import sys
import unittest
import test_deliver_v2 as fixtures


class DeliveryContinuationTests(unittest.TestCase):
    def setUp(self):
        self.task = fixtures.DeliverV2Tests()
        self.task.setUp()
        self.addCleanup(self.task.doCleanups)

    def test_profile_label_does_not_authorize_execution_without_bootstrap(self):
        self.task.init()
        self.task.models()
        self.task.cp("approve", "--user-ref", "fixture-yes-confirm")
        self.assertFalse(self.task.cp("profile")["execution_loaded"])
        self.assertEqual(self.task.cp("next")["action"], "bootstrap")
        self.task.cp("run", "--key", "check:verify", "--", sys.executable, "-c", "pass", ok=False)
        self.task.cp("agent-ready", "--role", "investigator", "--provider", "fixture",
                     "--model", "fixture-main", ok=False)
        self.task.cp("local-complete", ok=False)
        self.assertFalse(self.task.cp("handoff", ok=False)["may_end_turn"])
        packet = self.task.cp("bootstrap", "--playbook", "feature").stdout
        for path in (fixtures.ROOT / "skills/deliver-v2/references/poteto-execution.md",
                     fixtures.ROOT / "skills/deliver/vendor/pstack/skills/poteto-mode/SKILL.md",
                     fixtures.ROOT / "skills/deliver/vendor/pstack/skills/poteto-mode/playbooks/feature.md"):
            self.assertIn(path.read_text(), packet)
        self.assertTrue(self.task.cp("profile")["execution_loaded"])

    def test_yes_confirm_continues_through_workers_checks_reviews_and_completion(self):
        self.task.start(tier="S1")
        self.assertEqual(self.task.cp("next")["action"], "work:implementation")
        # The original failure: focused commands pass, then an attempted final answer.
        for key in ("check:verify", "proof:behavior"):
            self.task.cp("run", "--key", key, "--", sys.executable, "-c", "pass")
        self.assertEqual(self.task.cp("handoff", ok=False)["action"], "work:implementation")
        self.task.work("implementation")
        self.assertEqual(self.task.cp("next")["action"], "work:author-cleanup")
        self.task.work("author-cleanup")
        self.task.work("verification")
        self.assertFalse(self.task.cp("handoff", ok=False)["may_end_turn"])
        self.task.reviews()
        self.assertEqual(self.task.cp("handoff", ok=False)["action"], "local-complete")
        self.task.cp("local-complete")
        self.assertTrue(self.task.cp("handoff")["may_end_turn"])

    def test_repair_requires_current_bootstrap_and_new_artifact_evidence(self):
        self.task.start(tier="S2")
        self.task.checks()
        self.task.reviews(security=True)
        self.task.cp("finding", "--id", "edge-case", "--severity", "blocking",
                     "--summary", "Alternate input fails", "--source-ref", "fixture-review")
        self.assertEqual(self.task.cp("next")["action"], "repair-findings")
        self.task.cp("amend", "--within-scope", "--reason", "Cover the original input family")
        self.assertEqual(self.task.cp("next")["action"], "bootstrap")
        packet = self.task.cp("bootstrap", "--playbook", "bug-fix", "--incremental").stdout
        self.assertIn("Changed playbook", packet)
        self.assertNotIn("# DeliverV2 execution bootstrap", packet)
        self.task.source.write_text("count = 2\n")
        self.task.cp("resolve", "--id", "edge-case", "--disposition", "fixed", "--evidence-ref", "fixture-fix")
        self.assertEqual(self.task.cp("handoff", ok=False)["action"], "work:implementation")
        self.task.checks()
        self.task.cp("handoff", ok=False)
        self.task.reviews("repaired", security=True)
        self.task.cp("local-complete")

    def test_incremental_bootstrap_requires_prior_current_policy(self):
        self.task.init()
        self.task.models()
        self.task.cp("bootstrap", "--playbook", "feature", "--incremental", ok=False)
        self.task.cp("bootstrap", "--playbook", "feature")
        packet = self.task.cp("bootstrap", "--playbook", "feature", "--incremental").stdout
        self.assertIn("Current task context", packet)
        self.assertNotIn("Changed playbook", packet)
        self.assertNotIn("# DeliverV2 execution bootstrap", packet)
        state_path = Path(self.task.cp("path").stdout.strip()) / "checkpoint.json"
        state = json.loads(state_path.read_text())
        state["execution"]["policy_sha256"] = "old-policy"
        state_path.write_text(json.dumps(state))
        self.task.cp("bootstrap", "--playbook", "feature", "--incremental", ok=False)
        self.task.cp("bootstrap", "--playbook", "feature")

    def test_parallel_reports_can_be_collected_before_repair_round(self):
        self.task.start(tier="S2")
        self.task.checks()
        self.task.begin_review("adversarial")
        self.task.begin_review("security", role="security")
        self.task.review("adversarial", "adversarial", verdict="blocking")
        self.task.review("complexity", "adversarial")
        self.task.review("security", "security")
        self.task.cp("finding", "--id", "issue", "--severity", "blocking",
                     "--summary", "A defect", "--source-ref", "review")
        self.assertEqual(self.task.cp("next")["action"], "repair-findings")
        state = self.task.cp("status")
        self.assertTrue(any(r["key"] == "review:security" for r in state["receipts"]))
        self.task.cp("gate", ok=False)

    def test_plan_only_and_evidenced_blocker_are_valid_distinct_stops(self):
        self.task.cp("init", "--plan", str(self.task.plan), "--base", self.task.base,
                     "--tier", "S0", "--policy-ref", "fixture-policy", "--thread-ref", "fixture-thread",
                     "--intent", "plan-only")
        self.task.models()
        self.task.cp("bootstrap", "--playbook", "investigation")
        self.task.cp("approve", "--user-ref", "fixture-plan-approval")
        self.assertEqual(self.task.cp("handoff")["action"], "present-plan-only")
        self.task.cp("run", "--key", "check:verify", "--", sys.executable, "-c", "pass", ok=False)
        self.task.cp("block", "--reason", "Scheduler unavailable", ok=False)
        self.task.cp("block", "--reason", "Scheduler unavailable", "--evidence-ref", "fixture-tool-error")
        handoff = self.task.cp("handoff")
        self.assertEqual(handoff["blocker"]["evidence_ref"], "fixture-tool-error")
        self.task.cp("resume")
        self.assertEqual(self.task.cp("next")["action"], "present-plan-only")

    def test_work_kinds_models_reuse_and_verifier_artifact_are_checked(self):
        self.task.start()
        self.task.cp("work-start", "--kind", "verification", "--run-id", "wrong-model",
                     "--provider", "other", "--model", "fixture-judge", ok=False)
        self.task.cp("work-start", "--kind", "verification", "--run-id", "stale-verifier",
                     "--provider", "fixture", "--model", "fixture-main")
        self.task.source.write_text("count = 2\n")
        self.task.cp("work", "--kind", "verification", "--run-id", "stale-verifier",
                     "--report", str(self.task.report), "--verdict", "pass", "--source-ref", "fixture-host", ok=False)
        self.task.work("implementation")
        run = next(r for r in reversed(self.task.cp("status")["receipts"]) if r["key"] == "work:implementation")
        self.task.cp("work", "--kind", "implementation", "--run-id", run["run_id"],
                     "--report", str(self.task.report), "--verdict", "pass", "--source-ref", "fixture-host", ok=False)

    def test_pr_wait_handoff_requires_a_watch_reference_and_current_local_gate(self):
        self.task.start(endpoint="pr")
        self.task.checks()
        self.task.impact()
        self.task.cp("track-pr", "--url", "https://github.com/example/fixture/pull/7")
        self.assertFalse(self.task.cp("handoff", ok=False)["may_end_turn"])
        self.assertTrue(self.task.cp("handoff", "--watch-ref", "fixture-watch-call")["may_end_turn"])
        self.task.source.write_text("count = 2\n")
        self.task.cp("handoff", "--watch-ref", "fixture-watch-call", ok=False)

    def test_pending_delegate_handoff_requires_a_current_unfinished_kickoff(self):
        self.task.start()
        self.task.cp("work-start", "--kind", "implementation", "--run-id", "pending-worker",
                     "--provider", "fixture", "--model", "fixture-main")
        handoff = self.task.cp("handoff", "--agent-wait-ref", "fixture-running-child",
                               "--run-id", "pending-worker")
        self.assertEqual(handoff["action"], "wait-agent")
        self.task.cp("work", "--kind", "implementation", "--run-id", "pending-worker",
                     "--report", str(self.task.report), "--verdict", "pass", "--source-ref", "fixture-child")
        self.task.cp("handoff", "--agent-wait-ref", "fixture-running-child", "--run-id", "pending-worker", ok=False)


if __name__ == "__main__":
    unittest.main()
