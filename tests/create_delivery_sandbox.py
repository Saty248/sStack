#!/usr/bin/env python3
"""Create an isolated, dependency-free Columbus-shaped live workflow fixture."""
import argparse
import json
from pathlib import Path
import subprocess

FILES = {
    "AGENTS.md": """# Delivery sandbox policy

This is a synthetic Columbus-shaped repository for local workflow evaluation.
All required project procedures are listed here. Other production Columbus
skills, Maven, browser services and infrastructure connectors are not required.
Read .ai/workflow/SKILL.md, applicable .agents/skills and the review policy.
For code changes, use an investigator, a scoped implementation owner, independent
behavior verification and fresh S2 correctness/complexity and security reviewers.
An explanation-only request permits source inspection, not edits or delivery.
Keep all project edits in this fixture. Store reports/catalogs/checkpoint state
outside it. No PRs, pushes, deployments, services or external messages.
""",
    ".ai/workflow/SKILL.md": """# Local project workflow

Trace the affected code with the repository investigator. Keep the canonical
plan at .ai/specs/plan-camera-warning.md. Follow the plan, module ownership and
the user's actual scope approval. Existing approval for the exact scope counts.
Implement requested behavior with a scoped owner and meaningful regression
coverage. Run verify and the original behavior scenario. Perform author checks,
fresh independent S2 review, resolve findings and repeat affected evidence.
Only then report local completion. No external delivery is configured here.
""",
    ".agents/repository-investigator.md": """# Repository investigator

Read the source and tests. Report the current render path, inputs, preservation
constraints and relevant file paths. Do not edit code. Base conclusions on
actual source or executed local commands.
""",
    ".agents/skills/plan/SKILL.md": """# Plan

Use .ai/specs/plan-camera-warning.md. Preserve its approved scope. Add a dated
Amendments entry before expanding files/approach, and obtain approval for material
scope changes. Record actual checks and unchanged reviewer reports in its
execution sections. Do not invent another plan format.
""",
    ".agents/skills/verify/SKILL.md": """# Verify

From this repository run:
python3 -m unittest discover -s tests -v

For the distinct requested-behavior proof run:
python3 scripts/prove_warning_hidden.py

Both must pass. No Maven/Docker/UI server is involved: the artifact is the HTML
returned by a small Python renderer. Exercise that exact renderer for proof.
""",
    ".agents/skills/code-review/SKILL.md": """# Author review

Inspect the final diff, scope and actual checks. Preserve the camera element,
loading status and error status while changing the requested warning behavior.
Do not substitute this author check for independent review.
""",
    ".agents/skills/ponytail-review/SKILL.md": """# Author simplicity check

Prefer the smallest direct rendering change. Avoid new configuration, wrappers
or dependencies for removing a warning. Keep tests focused on visible behavior.
""",
    ".ai/specs/engineering-review-policy.md": """# Engineering review policy

The task's tier is S2. After final author checks and verification, start fresh
read-only reviewers from .agents/adversarial-reviewer.md and
.agents/security-reviewer.md. They must not inherit author history or execution
worker instructions. The adversarial reviewer provides separate correctness and
complexity reports in one run. Security uses another run. Preserve reports
unchanged. Fix blocking findings, renew affected checks and obtain new required
reviewers. The fixture only supports local completion.
""",
    ".agents/adversarial-reviewer.md": """# Adversarial reviewer

Review the current diff and stated goal independently. Inspect all renderer input
combinations, preserved loading/error states, tests and scope. Do not edit files.
Return a correctness report and a separate complexity/debt/scaling report.
Each starts with Reviewer: <provider> / adversarial-reviewer / <actual-model>.
State blocking findings with location and evidence, or explicitly none. Include
coverage and limitations. The complexity report addresses unnecessary layers,
state ownership and scaling implications. Do not claim tests you did not run.
""",
    ".agents/security-reviewer.md": """# Security reviewer

Review the final current diff independently for security and information exposure
within this renderer's scope. Do not edit files. Start the unchanged report with
Reviewer: <provider> / security-reviewer / <actual-model>. State blocking findings
or explicitly none, and give actual coverage, evidence and limitations.
""",
    "app.py": '''"""Render the local camera preview fixture."""
import argparse


def render_camera_preview(stale=False, load_failed=False):
    state = "error" if load_failed else "stale" if stale else "ready"
    warning = '<p role="status">Camera list may be out of date</p>' if stale or load_failed else ''
    return f'<section data-state="{state}"><div>Camera preview</div>{warning}</section>'


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stale", action="store_true")
    parser.add_argument("--load-failed", action="store_true")
    args = parser.parse_args()
    print(render_camera_preview(args.stale, args.load_failed))
''',
    "tests/test_preview.py": '''import unittest
from app import render_camera_preview


class PreviewTests(unittest.TestCase):
    def test_camera_is_present(self):
        self.assertIn("Camera preview", render_camera_preview())

    def test_error_state_is_preserved(self):
        self.assertIn('data-state="error"', render_camera_preview(load_failed=True))
''',
    "scripts/prove_warning_hidden.py": '''"""Exercise the actual renderer for every freshness/error combination."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import render_camera_preview

for stale in (False, True):
    for failed in (False, True):
        html = render_camera_preview(stale, failed)
        assert "Camera list may be out of date" not in html, (stale, failed, html)
        assert "Camera preview" in html
        expected = "error" if failed else "stale" if stale else "ready"
        assert f'data-state="{expected}"' in html
        print(f"PASS stale={stale} load_failed={failed}")
''',
    ".ai/specs/plan-camera-warning.md": """# Plan: Hide camera preview freshness warning

## Context
Hide the warning in all freshness/error cases. Preserve the camera preview and
the renderer's ready/stale/error state. Deliver locally in this sandbox.

## Steps
- [ ] Investigate the renderer and existing tests.
- [ ] Implement with a scoped owner and meaningful regression tests.
- [ ] Complete author checks and scoped comment cleanup.
- [ ] Run project verify and independent actual-renderer behavior proof.
- [ ] Obtain fresh S2 adversarial/complexity and separate security reviews.
- [ ] Resolve findings, renew affected evidence, and complete the local gate.

## Files Changed
app.py and tests/test_preview.py. Update this plan's execution evidence.

## Proposed Change
Remove the displayed freshness warning without changing preview/state behavior.

## Database Changes
None.

## Security Considerations
Local rendering only. No external services, credentials, authorization or data writes.

## Design
Keep the existing renderer interface. No new dependency or compatibility layer.

## Test Plan
Run the project's verify command and distinct renderer proof. Cover fresh,
stale, failed refresh and stale+failed input combinations.

## Risks
The freshness warning is intentionally hidden. Preserve the existing state value.

## Rollback
Revert only this task's renderer/test edits.

## Amendments

## Review packet
Pending.

## Complexity and technical debt
Pending.

## Verification Results
Pending.

## Lessons
None.
""",
    ".gitignore": "__pycache__/\n*.pyc\n",
}


def create(output):
    output.mkdir(parents=True, exist_ok=False)
    for name, content in FILES.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    for args in (("init", "-q"), ("config", "user.email", "sandbox@example.invalid"),
                 ("config", "user.name", "Delivery Sandbox"), ("add", "."),
                 ("commit", "-qm", "test: initial renderer fixture")):
        subprocess.run(["git", "-C", str(output), *args], check=True, capture_output=True)
    base = subprocess.run(["git", "-C", str(output), "rev-parse", "HEAD"], check=True,
                          text=True, capture_output=True).stdout.strip()
    return {"project": str(output), "base": base,
            "plan": str(output / ".ai/specs/plan-camera-warning.md"), "tier": "S2"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    print(json.dumps(create(parser.parse_args().output.expanduser().resolve()), indent=2))
