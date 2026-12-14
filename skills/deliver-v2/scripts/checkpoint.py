#!/usr/bin/env python3
"""Record DeliverV2 model choices, content-bound evidence and task outcomes.

Approval and external observations are operator attestations. Commands are run
by this helper; reviewer execution and policy classification remain host duties.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
import uuid

SKILLS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILLS.parent))
V2 = SKILLS / "deliver-v2"
PSTACK = SKILLS / "deliver/vendor/pstack"
MANIFEST = PSTACK.parent / "pstack-source.json"
COMMON = SKILLS / "deliver/scripts/checkpoint.py"
spec = importlib.util.spec_from_file_location("deliver_common", COMMON)
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)

ROLES = {"investigator", "implementer", "verifier", "adversarial", "security"}
PANELS = {"arena_candidates", "arena_judge", "interrogate"}
REPORT_ROLE = {"complexity": "adversarial", "adversarial": "adversarial",
               "security": "security", "interrogate": "interrogate"}
WORK_ROLE = {"implementation": "implementer", "author-cleanup": "implementer",
             "verification": "verifier"}
PLAYBOOKS = PSTACK / "skills/poteto-mode/playbooks"
REPORT_SECTIONS = {"review packet", "fresh-context review", "security review",
                   "complexity and technical debt", "verification results", "lessons"}
TERMINAL = {"local-complete", "merged", "closed"}
EFFORTS = {"low", "medium", "high", "xhigh"}
EXECUTION_ROLES = {
    "investigation": "investigator", "read_only_design": "investigator",
    "implementation": "implementer", "author_cleanup": "implementer",
    "behavior_verification": "verifier", "arena_candidates": "arena_candidates",
    "arena_cross_judge": "arena_judge", "interrogate": "interrogate",
}
PROGRESS_INTERVAL = 5
PROGRESS_FILE_ENV = "MAVEN_SCHEDULER_PROGRESS_FILE"
PROGRESS_STATES = {"connecting", "submitted", "queued", "running", "finished",
                   "failed", "cancelled", "timed_out", "unresponsive", "preparing",
                   "cleaning", "passed", "source_changes_required", "superseded",
                   "queue_timed_out", "runtime_timed_out", "interrupted", "cleanup_blocked"}
WAIT_REASONS = {"another_build", "healthy_interval", "cleanup", "measurement_unavailable", "resources"}


def now():
    return datetime.now(timezone.utc).isoformat()


def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text())


def execution_policy():
    paths = [V2 / "SKILL.md", Path(__file__).resolve(), COMMON, *sorted((V2 / "references").glob("*.md")),
             PSTACK / "skills/poteto-mode/SKILL.md", PSTACK / "skills/poteto-mode/worker.md", MANIFEST]
    paths += [SKILLS / 'deliver/references/remote-maven.md']
    policy = {str(path.relative_to(SKILLS)): sha(path.read_bytes()) for path in paths}
    policy.update({'../remote_maven/' + path.name: sha(path.read_bytes())
                   for path in sorted((SKILLS.parent / 'remote_maven').glob('*.py'))})
    return sha(packed(policy))


def runtime_profile(project, state):
    require_models(state)
    spec = importlib.util.spec_from_file_location("deliver_pstack", SKILLS / "deliver/scripts/pstack.py")
    bundle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bundle)
    manifest = bundle.check()
    roles = state["models"]["selection"]["roles"]
    return {
        "engine": "poteto-mode", "run_owner": "current-main-agent",
        "execution_loaded": execution_current(project, state),
        "upstream_ref": manifest["ref"], "execution_policy_sha256": execution_policy(),
        "engine_skill": str(PSTACK / "skills/poteto-mode/SKILL.md"),
        "worker_instructions": str(PSTACK / "skills/poteto-mode/worker.md"),
        "adapter": str(V2 / "references/poteto-execution.md"),
        "project": str(project), "task": state["task"], "plan": state["plan"],
        "base_ref": state["base_ref"], "endpoint": state["endpoint"], "phase": state["phase"],
        "approval_current": bool(state["approval"]) and
                            sha(plan_scope(state["plan"])) == state["scope_sha256"],
        "approval_ref": state["approval"]["user_ref"] if state["approval"] else None,
        "model_confirmation_ref": state["models"]["user_ref"],
        "confirmed_selection": state["models"]["selection"], "role_bindings": EXECUTION_ROLES,
        "execution_models": {job: roles.get(role, []) for job, role in EXECUTION_ROLES.items()},
        "canonical_review_models": {kind: roles[role] for kind, role in REPORT_ROLE.items()
                                    if kind != "interrogate"},
        "required_evidence": sorted(required_keys(state)),
        "project_workflow": str(project / ".ai/workflow/SKILL.md"),
        "hook_bindings": {"before_commit": "columbus-author-checks",
                          "behavior_control": "approved-project-test-plan",
                          "publication": str(project / ".agents/skills/create-pr/SKILL.md")},
    }


def plan_scope(path):
    return scope_text(Path(path).read_text())


def scope_text(text):
    """Ignore execution-only sections and checkbox progress, not scope changes."""
    lines, excluded, fence = [], False, None
    for line in text.splitlines():
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            char = marker[1][0]
            if fence is None:
                fence = (char, len(marker[1]))
            elif char == fence[0] and len(marker[1]) >= fence[1]:
                fence = None
        heading = re.match(r"^##\s+(.+?)\s*#*\s*$", line) if fence is None else None
        if heading:
            excluded = heading[1].strip().casefold() in REPORT_SECTIONS
        if not excluded:
            lines.append(re.sub(r"^(\s*[-*+]\s+)\[[xX]\]", r"\1[ ]", line).rstrip())
    value = "\n".join(lines).strip().encode()
    if not value:
        raise ValueError("The executable plan scope must be nonempty")
    return value


def git_bytes(project, *args):
    return subprocess.run(["git", "-C", str(project), *args], check=True,
                          capture_output=True).stdout


def default_base(project):
    try:
        ref = common.git(project, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
        if not ref.startswith("refs/remotes/origin/"):
            raise ValueError("Invalid origin default branch reference")
        common.git(project, "rev-parse", "--verify", ref + "^{commit}")
    except subprocess.CalledProcessError as exc:
        raise ValueError("Cannot resolve origin's default branch; refresh origin/HEAD or pass --base") from exc
    return ref.removeprefix("refs/remotes/")


def file_value(project, name):
    path = project / os.fsdecode(name)
    if not path.parent.resolve().is_relative_to(project):
        raise ValueError("A task file traverses a symlink outside the checkout")
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(mode):
        return "120000", os.fsencode(os.readlink(path))
    if stat.S_ISREG(mode):
        return ("100755" if mode & stat.S_IXUSR else "100644"), path.read_bytes()
    raise ValueError("Unsupported task artifact (including submodules): " + os.fsdecode(name))


def fingerprint(project, state):
    base = common.git(project, "rev-parse", state["base_ref"] + "^{commit}")
    index = {}
    for entry in git_bytes(project, "ls-files", "--stage", "-z").split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, blob, stage = meta.split()
        if stage != b"0":
            raise ValueError("Resolve index conflicts before recording evidence")
        index[name] = (mode.decode(), blob.decode())
    names = set(git_bytes(project, "ls-files", "--cached", "--others",
                          "--exclude-standard", "-z").split(b"\0")) - {b""}
    staged = set(git_bytes(project, "diff", "--cached", "--name-only", "-z").split(b"\0")) - {b""}
    result = hashlib.sha256()
    count = 0
    plan = Path(state["plan"])
    for name in sorted(names | staged):
        value = file_value(project, name)
        if name in index and index[name][0] == "160000":
            raise ValueError("Use a separate checkpoint for submodule changes")
        if value is not None:
            mode, data = value
            if project / os.fsdecode(name) == plan:
                data = plan_scope(plan)
                value = mode, data
            result.update(packed([os.fsdecode(name), mode, sha(data)]))
            count += 1
        # A partially staged version is a distinct artifact. Ordinary staging
        # and committing identical reviewed bytes do not invalidate evidence.
        if name in staged:
            staged_value = None
            if name in index:
                mode, blob = index[name]
                data = git_bytes(project, "cat-file", "blob", blob)
                if project / os.fsdecode(name) == plan:
                    data = scope_text(data.decode())
                staged_value = (mode, data)
            if staged_value != value:
                result.update(packed([os.fsdecode(name), "index",
                                      None if staged_value is None else
                                      [staged_value[0], sha(staged_value[1])]]))
    return {"base_sha": base, "content_sha256": result.hexdigest(), "files": count}


def identity(project, state):
    value = fingerprint(project, state)
    value.update(plan_scope_sha256=sha(plan_scope(state["plan"])),
                 revision=state["revision"], epoch=state["epoch"],
                 models_sha256=sha(packed(state.get("models", {}).get("selection"))),
                 execution_policy_sha256=execution_policy())
    from remote_maven.config import CLIENT_PATH, DEFAULT_REACTOR_THREADS, load
    from remote_maven.bridge import project as registered
    configuration = Path(os.environ.get('SSTACK_MAVEN_CONFIG', CLIENT_PATH))
    if configuration.exists():
        config = load(configuration)
        if registered(config, project):
            value['remote_profile_sha256'] = sha(packed({
                'target': {k: config['ssh'].get(k) for k in ('host', 'user', 'port')},
                'toolchain': config['toolchain'], 'maven_version': config.get('maven_version'),
                'reactor_threads': config.get('reactor_threads', DEFAULT_REACTOR_THREADS),
                'environment': {k: os.environ.get(k) for k in config.get('forward_environment', [])}}))
    return sha(packed(value))


def review_identity(project, state):
    return sha(packed([identity(project, state), state.get("review_round", 0)]))


def validate_models(catalog, selection):
    if not isinstance(catalog, dict) or not isinstance(selection, dict):
        raise ValueError("Catalog and selection must be JSON objects")
    if (not isinstance(catalog.get("models"), list) or
            type(catalog.get("max_parallel")) is not int or catalog["max_parallel"] < 1 or
            not isinstance(catalog.get("parent_provider"), str) or not catalog["parent_provider"].strip() or
            not isinstance(selection.get("roles"), dict)):
        raise ValueError("Catalog needs models/capacity/parent provider; selection needs a role map")
    available = {}
    for model in catalog["models"]:
        if not isinstance(model, dict) or not isinstance(model.get("efforts"), list):
            raise ValueError("Each observed model needs provider, model and supported efforts")
        available[(model["provider"], model["model"])] = set(model["efforts"])
    maximum = selection["max_parallel"]
    if type(maximum) is not int or not 1 <= maximum <= catalog["max_parallel"]:
        raise ValueError("max_parallel exceeds observed host capacity or is invalid")
    if selection["budget"] not in {"small", "medium", "large"}:
        raise ValueError("Choose a small, medium or large reasoning budget")
    roles = selection["roles"]
    if not ROLES <= roles.keys() or roles.keys() - (ROLES | PANELS):
        raise ValueError("Select every required role; unknown roles are not accepted")
    for role, choices in roles.items():
        if not isinstance(choices, list) or (role in ROLES and len(choices) != 1):
            raise ValueError("Each ordinary role needs exactly one model")
        if role == "arena_candidates" and choices and len(choices) < 2:
            raise ValueError("Arena needs at least two candidates")
        if role == "arena_judge" and len(choices) > 1:
            raise ValueError("Select one available Arena cross-judge")
        for choice in choices:
            pair = choice["provider"], choice["model"]
            effort = choice["effort"]
            if pair not in available or effort not in available[pair] or effort not in EFFORTS:
                raise ValueError("Unavailable model/effort for role " + role)
            if role == "arena_judge" and choice["provider"] == catalog["parent_provider"]:
                raise ValueError("Arena cross-judge must use another provider")
    if bool(roles.get("arena_candidates")) != bool(roles.get("arena_judge")):
        raise ValueError("Configure Arena candidates and cross-judge together")


def require_models(state):
    if not state.get("models_confirmed"):
        raise ValueError("Ask the user for models and record confirmation before agent work")


def require_approval(state):
    require_models(state)
    if not state.get("approval"):
        raise ValueError("Actual user approval of this scope is required")
    if sha(plan_scope(state["plan"])) != state["scope_sha256"]:
        raise ValueError("Plan scope changed; record an amendment or obtain approval")
    if state["phase"] == "blocked":
        raise ValueError("Resume the blocked task before proceeding")
    if state.get("intent", "deliver") != "deliver":
        raise ValueError("Planning-only scope does not authorize implementation; start a delivery task")
    require_execution(Path(state["project"]), state)


def execution_context(project, state, playbook):
    return sha(packed({"policy": execution_policy(), "playbook": playbook,
                       "models": state.get("models", {}).get("selection"),
                       "scope": sha(plan_scope(state["plan"])), "revision": state["revision"],
                       "base": common.git(project, "rev-parse", state["base_ref"] + "^{commit}")}))


def execution_current(project, state):
    execution = state.get("execution", {})
    return bool(execution.get("loaded") and execution.get("context") ==
                execution_context(project, state, execution.get("playbook")))


def require_execution(project, state):
    require_models(state)
    if not execution_current(project, state):
        raise ValueError("Read the current full-mode bootstrap before execution: bootstrap --playbook <name>")


def bootstrap_packet(project, state, playbook):
    profile = runtime_profile(project, state)
    files = [V2 / "references/poteto-execution.md", PSTACK / "skills/poteto-mode/SKILL.md",
             PLAYBOOKS / (playbook + ".md")]
    sections = ["# DeliverV2 execution bootstrap\n\nRead every section below in full. "
                "Do not redirect these instructions to files or /dev/null. If tool output "
                "is truncated, read the missing ranges before proceeding."]
    for path in files:
        sections.append("## " + str(path) + "\n\n" + path.read_text())
    sections.append("## Confirmed task context\n\n```json\n" + json.dumps(profile, indent=2) + "\n```")
    sections.append("## Continue through the requested endpoint\n\n"
                    "After actual scope/model approval, perform the next required phase without "
                    "another finish request. Follow the playbook's delegation requirements. "
                    "Register work-start before implementation, author-cleanup and verifier launches; "
                    "record unchanged reports with work. Canonical reviewers remain outside worker.md. "
                    "Use next after each phase and handoff before ending. Outstanding runnable checks "
                    "are next actions, not a blocker or a completed delivery. Only a required human "
                    "decision, planning-only endpoint, recorded evidenced blocker, completed local "
                    "endpoint or attached PR watch permits handoff.")
    return "\n\n".join(sections)


def incremental_packet(project, state, playbook, previous_playbook):
    sections = ["# DeliverV2 incremental bootstrap\n\n"
                "The operator attests that the complete adapter and mode are still in the current "
                "model context. In a fresh or compacted context, run full bootstrap instead."]
    if playbook != previous_playbook:
        path = PLAYBOOKS / (playbook + ".md")
        sections.append("## Changed playbook: " + str(path) + "\n\n" + path.read_text())
    sections.append("## Current task context\n\n```json\n" +
                    json.dumps(runtime_profile(project, state), indent=2) + "\n```")
    sections.append("## Continue\n\nUse the current plan, scope, base and model choices; "
                    "follow the loaded policy and `next`. A digest does not prove comprehension.")
    return "\n\n".join(sections)


def required_keys(state):
    keys = {"check:" + value for value in state["checks"]}
    keys |= {"proof:" + value for value in state["proofs"]}
    keys |= {"work:" + kind for kind in WORK_ROLE}
    if state["tier"] != "S0":
        keys |= {"review:adversarial", "review:complexity"}
    if state["tier"] in {"S2", "S3"}:
        keys.add("review:security")
    if state["endpoint"] == "pr":
        keys.add("impact:e2e")
    return keys


def artifact_ok(receipt):
    try:
        valid = sha(Path(receipt["artifact"]).read_bytes()) == receipt["artifact_sha256"]
        if receipt.get('remote_artifact'):
            valid = valid and sha(Path(receipt['remote_artifact']).read_bytes()) == receipt['remote_artifact_sha256']
        return valid
    except OSError:
        return False


def gate(project, state):
    require_approval(state)
    binding = identity(project, state)
    review_binding = review_identity(project, state)
    latest = {}
    for receipt in state["receipts"]:
        matches = receipt["binding"] == (review_binding if receipt["key"].startswith("review:") else binding)
        if receipt["key"] == "work:implementation":
            matches = receipt.get("execution_context") == state["execution"]["context"]
        if matches:
            latest[receipt["key"]] = receipt
    failures = []
    for key in sorted(required_keys(state)):
        receipt = latest.get(key)
        if not receipt:
            failures.append(key + ": missing or stale")
        elif not receipt["passed"] or not artifact_ok(receipt):
            failures.append(key + ": failed or artifact changed")
    for finding in state["findings"].values():
        if finding["severity"] == "blocking" and finding["status"] == "open":
            failures.append("open finding: " + finding["id"])
    adversarial, complexity = latest.get("review:adversarial"), latest.get("review:complexity")
    security = latest.get("review:security")
    if adversarial and complexity and adversarial["run_id"] != complexity["run_id"]:
        failures.append("Complexity report must come from the current adversarial run")
    if adversarial and security and adversarial["run_id"] == security["run_id"]:
        failures.append("Security requires a separate fresh run")
    return {"passed": not failures, "binding": binding, "failures": failures}


def continuation(project, state, watch_ref=None, agent_wait_ref=None, run_id=None, active=None):
    result = {"task": state["task"], "phase": state["phase"], "may_end_turn": False,
              "action": None, "checklist": []}
    if state["phase"] in TERMINAL:
        result.update(action="complete", may_end_turn=True)
    elif state["phase"] == "blocked":
        blocker = state.get("blocker")
        result.update(action="blocked", may_end_turn=bool(blocker and blocker.get("evidence_ref")), blocker=blocker)
    elif active:
        result.update(action="reconcile-interrupted-command" if active.get("stale") else "monitor-command")
    elif not state.get("models_confirmed"):
        result.update(action="ask-models", may_end_turn=True)
    elif not execution_current(project, state):
        result.update(action="bootstrap")
    elif state.get("intent", "deliver") == "plan-only":
        result.update(action="present-plan-only", may_end_turn=True)
    elif not state.get("approval") or sha(plan_scope(state["plan"])) != state["scope_sha256"]:
        result.update(action="ask-plan-approval", may_end_turn=True)
    else:
        outcome = gate(project, state)
        missing = {item.split(": missing or stale")[0].split(": failed or artifact changed")[0]
                   for item in outcome["failures"]}
        order = ["work:implementation", "work:author-cleanup", "work:verification"]
        order += sorted(required_keys(state) - set(order))
        result["checklist"] = [{"key": key, "passed": key not in missing} for key in order]
        result["failures"] = outcome["failures"]
        if any(f["severity"] == "blocking" and f["status"] == "open" for f in state["findings"].values()):
            result["action"] = "repair-findings"
        elif missing:
            result["action"] = next(key for key in order if key in missing)
        elif state["endpoint"] == "local":
            result["action"] = "local-complete"
        elif not state.get("pr"):
            result["action"] = "publish-through-columbus"
        else:
            result.update(action="maintain-pr", may_end_turn=bool(watch_ref), watch_ref=watch_ref)
        if agent_wait_ref:
            run = state["runs"].get(run_id, {})
            keys = (["work:" + run["kind"]] if run.get("kind") else
                    ["review:adversarial", "review:complexity"] if run.get("role") == "adversarial" else
                    ["review:" + run["role"]] if run.get("role") in {"security", "interrogate"} else [])
            completed = {r["key"] for r in state["receipts"] if r.get("run_id") == run_id}
            current = (run.get("execution_context") == state["execution"]["context"] if run.get("kind") else
                       run.get("binding") == review_identity(project, state))
            if not keys or set(keys) <= completed or not current:
                raise ValueError("Agent wait requires a current registered kickoff with reports still pending")
            result.update(action="wait-agent", may_end_turn=True, agent_wait_ref=agent_wait_ref, run_id=run_id)
    return result


def receipt(state, directory, key, binding, artifact, passed, **extra):
    path = directory / ("receipt-" + uuid.uuid4().hex + ".txt")
    common.atomic_write(path, artifact)
    item = {"key": key, "binding": binding, "passed": passed, "at": now(),
            "artifact": str(path), "artifact_sha256": sha(path.read_bytes()), **extra}
    state["receipts"].append(item)
    return item


def observation(path, state):
    value = read_json(path)
    if value["url"] != state["pr"]:
        raise ValueError("Observed PR does not match the tracked task")
    stamp = datetime.fromisoformat(value["observed_at"].replace("Z", "+00:00"))
    age = (datetime.now(timezone.utc) - stamp).total_seconds()
    if not -60 <= age <= 300:
        raise ValueError("Read fresh PR state: observation is older than five minutes or in the future")
    common.nonblank(value["source_ref"])
    if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", value["head"]):
        raise ValueError("Observation needs a full PR head SHA")
    return value


def scheduler_progress(path):
    """Read only bounded telemetry fields; raw logs remain private."""
    try:
        with path.open() as stream:
            value = json.loads(stream.read(4097))
        if not isinstance(value, dict) or value.get("state") not in PROGRESS_STATES:
            return None
        result = {"state": value["state"]}
        for key in ("observed_at", "elapsed_seconds", "remaining_seconds"):
            number = value.get(key)
            if type(number) in (int, float) and math.isfinite(number) and number >= 0:
                result[key] = number
        request_id = value.get("request_id")
        if isinstance(request_id, str) and re.fullmatch(r"[a-f0-9]{32}", request_id):
            result["request_id"] = request_id
        if value.get("wait_reason") in WAIT_REASONS:
            result["wait_reason"] = value["wait_reason"]
        if 'observed_at' in result:
            live = result['state'] in {'connecting', 'submitted', 'queued', 'preparing',
                                      'running', 'cleaning', 'unresponsive'}
            result['stale'] = live and time.time() - result['observed_at'] > 30
        return result
    except (OSError, ValueError, TypeError):
        return None


def active_command(directory):
    try:
        value = read_json(directory / "active-command.json")
        value["stale"] = time.time() - value["heartbeat_at"] > 30
        return value
    except (OSError, ValueError, KeyError, TypeError):
        return None


def execute_command(command, project, directory, log, timeout, key, scheduled, task=None, cwd=None):
    started = time.monotonic()
    progress_path = log.with_suffix(".progress.json")
    active_path = directory / "active-command.json"
    env = dict(os.environ)
    # Each command owns its telemetry file; never reuse a caller's progress target.
    env.pop(PROGRESS_FILE_ENV, None)
    env['SSTACK_MAVEN_PROGRESS_FILE'] = str(progress_path)
    env['SSTACK_MAVEN_RECEIPTS_FILE'] = str(log.with_suffix('.remote.jsonl'))
    if task:
        env['SSTACK_MAVEN_TASK'] = sha((str(project) + ':' + task).encode())
    if scheduled:
        env[PROGRESS_FILE_ENV] = str(progress_path)
    process = None
    timed_out = False

    def heartbeat():
        elapsed = time.monotonic() - started
        backend = "remote-maven" if str(SKILLS.parent / 'remote_maven/entry.py') in command else ("local-scheduler" if scheduled else "local")
        value = {"pid": os.getpid(), "key": key, "backend": backend, "cwd": str(cwd or project), "elapsed_seconds": elapsed,
                 "heartbeat_at": time.time(), "log": str(log), "scheduled": scheduled}
        progress = scheduler_progress(progress_path)
        message = f"deliver-v2: command active; elapsed={elapsed:.0f}s"
        if progress:
            value["scheduler"] = progress
            message += "; scheduler=" + progress["state"]
            if progress.get('stale'):
                message += '; scheduler telemetry stale; inspect the observer connection'
            if "wait_reason" in progress:
                message += "; wait=" + progress["wait_reason"]
            if "request_id" in progress:
                message += "; request=" + progress["request_id"]
            if "remaining_seconds" in progress:
                message += f"; queue remaining={progress['remaining_seconds']:.0f}s"
        elif scheduled:
            message += "; awaiting scheduler status"
        common.atomic_write(active_path, json.dumps(value) + "\n")
        print(message, file=sys.stderr, flush=True)

    try:
        with log.open("w") as stream:
            try:
                process = subprocess.Popen(command, cwd=cwd or project, stdin=subprocess.DEVNULL,
                                           stdout=stream, stderr=subprocess.STDOUT, env=env)
                while True:
                    heartbeat()
                    remaining = None if timeout is None else timeout - (time.monotonic() - started)
                    try:
                        code = process.wait(timeout=PROGRESS_INTERVAL if remaining is None else
                                            max(0, min(PROGRESS_INTERVAL, remaining)))
                        break
                    except subprocess.TimeoutExpired:
                        if remaining is not None and time.monotonic() - started >= timeout:
                            process.kill()
                            process.wait()
                            code, timed_out = 124, True
                            break
                heartbeat()
            except OSError as exc:
                stream.write(f"Unable to execute command: {exc}\n")
                code = 127
        return code, timed_out
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        active_path.unlink(missing_ok=True)
        progress_path.unlink(missing_ok=True)


def operate(args, project, directory):
    path = directory / "checkpoint.json"
    if args.command == "init":
        if path.exists():
            raise ValueError("Task exists; inspect status and resume it")
        plan = args.plan.expanduser().resolve()
        if plan.is_relative_to(directory):
            raise ValueError("Keep the plan separate from generated checkpoint state")
        state = {"version": 2, "project": str(project), "task": args.task,
                 "intent": args.intent,
                 "plan": str(plan), "thread_ref": args.thread_ref,
                 "base_ref": args.base or default_base(project), "endpoint": args.endpoint, "tier": args.tier,
                 "policy_ref": args.policy_ref, "checks": [] if args.no_checks else args.check or ["verify"],
                 "proofs": args.proof or ["behavior"], "revision": 1, "epoch": 1,
                 "phase": "awaiting-models", "models_confirmed": False,
                 "approval": None, "models": {}, "receipts": [], "runs": {},
                 "findings": {}, "history": [], "pr": None}
        state["scope_sha256"] = sha(plan_scope(plan))
        fingerprint(project, state)
    else:
        state = read_json(path)
        if state["version"] != 2 or state["project"] != str(project) or state["task"] != args.task:
            raise ValueError("Checkpoint identity/version mismatch")
    if args.command == "status":
        result = dict(state)
        result["active_command"] = active_command(directory)
        try:
            result["continuation"] = continuation(project, state, active=result["active_command"])
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
            result["continuation"] = {"action": "reconcile", "may_end_turn": False, "error": str(exc)}
        try:
            result["current_binding"] = identity(project, state)
            result["scope_matches"] = sha(plan_scope(state["plan"])) == state["scope_sha256"]
        except (OSError, ValueError, subprocess.CalledProcessError):
            result["current_binding"], result["scope_matches"] = None, False
        return result
    if args.command in {"next", "handoff"}:
        return continuation(project, state, getattr(args, "watch_ref", None),
                            getattr(args, "agent_wait_ref", None), getattr(args, "run_id", None),
                            active=active_command(directory))
    if args.command == "promote-pr":
        if state["phase"] != "local-complete" or state["endpoint"] != "local":
            raise ValueError("Only a completed local delivery can be promoted to PR delivery")
        state["endpoint"], state["phase"] = "pr", "validating"
        state["history"].append({"at": now(), "action": "promote-pr", "phase": state["phase"],
                                 "reference": args.user_ref})
        common.atomic_write(path, json.dumps(state, indent=2) + "\n")
        return state
    if state["phase"] in TERMINAL:
        raise ValueError("Task is complete; start a new task for additional work")
    if args.command == "profile":
        return runtime_profile(project, state)
    packet = None
    if args.command == "models":
        catalog, selection = read_json(args.catalog), read_json(args.selection)
        validate_models(catalog, selection)
        state["models"] = {"selection": selection, "catalog_sha256": sha(packed(catalog)),
                           "user_ref": args.user_ref, "confirmed_at": now()}
        state["models_confirmed"] = True
        if state["phase"] == "awaiting-models":
            state["phase"] = "implementing" if state["approval"] else "awaiting-approval"
    elif args.command == "bootstrap":
        require_models(state)
        previous = state.get("execution", {})
        if args.incremental and (not previous.get("loaded") or
                                 previous.get("policy_sha256") != execution_policy()):
            raise ValueError("Incremental bootstrap requires a prior full bootstrap under the current policy")
        context = execution_context(project, state, args.playbook)
        state["execution"] = {"loaded": True, "context": context, "playbook": args.playbook,
                              "policy_sha256": execution_policy(), "loaded_at": now()}
        packet = (incremental_packet(project, state, args.playbook, previous.get("playbook"))
                  if args.incremental else bootstrap_packet(project, state, args.playbook))
    elif args.command == "agent-ready":
        require_execution(project, state)
        if args.role not in {"investigator", "arena_candidates", "arena_judge"}:
            require_approval(state)
        choices = state["models"]["selection"]["roles"].get(args.role, [])
        if not any(v["provider"] == args.provider and v["model"] == args.model for v in choices):
            raise ValueError("Agent model is outside the confirmed role selection")
        if state["phase"] == "blocked":
            raise ValueError("Resume the blocked task before starting agents")
    elif args.command == "approve":
        require_models(state)
        state["scope_sha256"] = sha(plan_scope(state["plan"]))
        state["approval"] = {"user_ref": args.user_ref, "at": now(),
                             "scope_sha256": state["scope_sha256"]}
        common.atomic_write(directory / ("approved-plan-" + str(state["revision"]) + ".md"),
                            Path(state["plan"]).read_text())
        state["phase"] = "implementing"
    elif args.command == "amend":
        if args.within_scope and not state["approval"]:
            raise ValueError("A scoped amendment requires prior user approval")
        state["scope_sha256"] = sha(plan_scope(state["plan"]))
        state["revision"] += 1
        state["epoch"] += 1
        if not args.within_scope:
            state["approval"] = None
        state["phase"] = "implementing" if state["approval"] else "awaiting-approval"
    elif args.command == "requirements":
        require_approval(state)
        update = dict(tier=args.tier, checks=[] if args.no_checks else args.check or ["verify"],
                      proofs=args.proof or ["behavior"])
        if any(state[key] != value for key, value in update.items()):
            state["epoch"] += 1
        state.update(**update, policy_ref=args.policy_ref)
    elif args.command == "run":
        require_approval(state)
        if args.key not in required_keys(state) or not args.key.startswith(("check:", "proof:")):
            raise ValueError("Run only a declared check: or proof: requirement")
        command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        if not command:
            raise ValueError("Supply the actual command after --")
        cwd = (project / args.cwd).resolve()
        if not cwd.is_relative_to(project) or not cwd.is_dir():
            raise ValueError("Command working directory must be an existing directory within the checkout")
        command, scheduled = scheduled_command(command, cwd)
        timeout = command_timeout(scheduled or args.scheduler_wrapper, args.timeout)
        binding = identity(project, state)
        log = directory / ("command-" + uuid.uuid4().hex + ".log")
        fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        item = {"key": args.key, "binding": binding, "passed": False, "at": now(),
                "exit_code": None, "timed_out": False, "timeout_seconds": timeout,
                "argv": command, "cwd": str(cwd),
                "backend": "remote-maven" if str(SKILLS.parent / 'remote_maven/entry.py') in command else
                           ("local-scheduler" if scheduled or args.scheduler_wrapper else "local"),
                "artifact": str(log), "artifact_sha256": None}
        state["receipts"].append(item)
        state["phase"] = "validating"
        # An interrupted check must not leave an older passing receipt current.
        common.atomic_write(path, json.dumps(state, indent=2) + "\n")
        code, timed_out = execute_command(command, project, directory, log, timeout, args.key,
                                         scheduled or args.scheduler_wrapper, task=state['task'], cwd=cwd)
        unchanged = binding == identity(project, state)
        item.update(passed=code == 0 and unchanged, exit_code=code, timed_out=timed_out,
                    content_unchanged=unchanged, at=now(), artifact_sha256=sha(log.read_bytes()))
        remote_path = log.with_suffix('.remote.jsonl')
        if remote_path.exists():
            if remote_path.stat().st_size > 16 * 1024 * 1024:
                raise ValueError('Remote command receipts exceed the evidence limit')
            remote = [json.loads(line) for line in remote_path.read_text().splitlines() if line]
            item['remote_results'] = remote
            item['remote_artifact'] = str(remote_path)
            item['remote_artifact_sha256'] = sha(remote_path.read_bytes())
            item['passed'] = item['passed'] and bool(remote) and all(
                r.get('state') == 'passed' and (r.get('result') or {}).get('cleanup_verified')
                for r in remote)
        elif str(SKILLS.parent / 'remote_maven/entry.py') in command:
            item['passed'] = False
            item['remote_error'] = 'remote execution did not produce an authenticated result manifest'
        state["phase"] = "validating"
    elif args.command == "work-start":
        require_approval(state)
        role = WORK_ROLE[args.kind]
        choices = state["models"]["selection"]["roles"][role]
        if not any(v["provider"] == args.provider and v["model"] == args.model for v in choices):
            raise ValueError("Work model is outside the confirmed role selection")
        if args.run_id in state["runs"]:
            raise ValueError("Use a new kickoff ID for each work run")
        state["runs"][args.run_id] = {"kind": args.kind, "role": role, "provider": args.provider,
                                     "model": args.model, "binding": identity(project, state),
                                     "execution_context": state["execution"]["context"], "at": now()}
    elif args.command == "work":
        require_approval(state)
        run = state["runs"][args.run_id]
        if run.get("kind") != args.kind or run.get("execution_context") != state["execution"]["context"]:
            raise ValueError("Work run has the wrong kind or a stale execution context")
        if any(r.get("run_id") == args.run_id and r["key"] == "work:" + args.kind for r in state["receipts"]):
            raise ValueError("Work run already reported; launch a new run for a new work pass")
        binding = identity(project, state)
        if args.kind == "verification" and run["binding"] != binding:
            raise ValueError("Verifier must cover the unchanged current artifact")
        report = args.report.read_text()
        if not report.strip():
            raise ValueError("Work report must be nonempty")
        receipt(state, directory, "work:" + args.kind, binding, report, args.verdict == "pass",
                execution_context=run["execution_context"], run_id=args.run_id,
                provider=run["provider"], model=run["model"], source_ref=args.source_ref)
    elif args.command == "review-start":
        require_approval(state)
        choices = state["models"]["selection"]["roles"].get(args.role, [])
        if not any(v["provider"] == args.provider and v["model"] == args.model for v in choices):
            raise ValueError("Review model is outside the confirmed role selection")
        if args.run_id in state["runs"]:
            raise ValueError("Start each fresh review with a new host run ID")
        state["runs"][args.run_id] = {"role": args.role, "provider": args.provider,
                                      "model": args.model, "binding": review_identity(project, state), "at": now()}
        state["phase"] = "reviewing"
    elif args.command == "review":
        require_approval(state)
        run = state["runs"][args.run_id]
        binding = review_identity(project, state)
        if run["role"] != REPORT_ROLE[args.kind] or run["binding"] != binding:
            raise ValueError("Review run has the wrong role or covered a stale artifact")
        report = args.report.read_text()
        if not report.strip():
            raise ValueError("Reviewer report must be nonempty")
        receipt(state, directory, "review:" + args.kind, binding, report, args.verdict == "pass",
                run_id=args.run_id, provider=run["provider"], model=run["model"], source_ref=args.source_ref)
    elif args.command == "impact":
        require_approval(state)
        text = args.report.read_text()
        if not text.strip():
            raise ValueError("E2E impact report must be nonempty")
        receipt(state, directory, "impact:e2e", identity(project, state), text, True,
                source_ref=args.source_ref)
    elif args.command == "finding":
        require_approval(state)
        if args.id in state["findings"]:
            raise ValueError("Finding ID exists; preserve its history and use a new ID for recurrence")
        state["findings"][args.id] = {"id": args.id, "severity": args.severity, "status": "open",
                                       "summary": args.summary, "source_ref": args.source_ref, "at": now()}
        if args.severity == "blocking":
            state["review_round"] = state.get("review_round", 0) + 1
        state["phase"] = "implementing"
    elif args.command == "resolve":
        require_approval(state)
        finding = state["findings"][args.id]
        if args.disposition == "accepted" and not args.authority_ref:
            raise ValueError("Risk acceptance requires the policy-authorized decision reference")
        finding.update(status=args.disposition, evidence_ref=args.evidence_ref,
                       authority_ref=args.authority_ref, resolved_at=now())
    elif args.command in {"gate", "local-complete", "track-pr", "ready"}:
        result = gate(project, state)
        if args.command == "gate":
            return result
        if not result["passed"]:
            raise ValueError("Evidence gate failed: " + "; ".join(result["failures"]))
        if args.command == "local-complete":
            if state["endpoint"] != "local":
                raise ValueError("This task requested PR delivery")
            state["phase"] = "local-complete"
        elif args.command == "track-pr":
            if state["endpoint"] != "pr":
                raise ValueError("Local-only task cannot publish or track a PR")
            if not re.fullmatch(r"https://[^/\s\\]+/[^/\s\\]+/[^/\s\\]+/pull/[1-9][0-9]*", args.url):
                raise ValueError("Use a full HTTPS PR URL")
            if state["pr"] and state["pr"] != args.url:
                raise ValueError("Task already tracks a different PR")
            state["pr"], state["phase"] = args.url, "watching"
        else:
            remote = observation(args.observation, state)
            if remote["state"] != "OPEN" or remote["head"] != common.git(project, "rev-parse", "HEAD"):
                raise ValueError("Ready requires the current open PR head in the checkout")
            if remote["base"] != fingerprint(project, state)["base_sha"]:
                raise ValueError("Refresh the observed PR base and revalidate evidence")
            if common.git(project, "status", "--porcelain"):
                raise ValueError("PR readiness requires a clean checkout")
            checks = remote["required_checks"]
            def accepted_check(check):
                if check.get("status") != "completed":
                    return False
                if check.get("conclusion") == "success":
                    return True
                return (check.get("conclusion") == "skipped" and
                        all(isinstance(check.get(key), str) and check[key].strip()
                            for key in ("skip_policy_ref", "skip_scope_ref")))

            if (remote["mergeable"] is not True or remote["reviews_satisfied"] is not True or
                    remote["unresolved_threads"] != 0 or not checks or
                    any(not accepted_check(c) for c in checks)):
                raise ValueError("PR has missing/failing/pending checks, reviews, threads or mergeability")
            state["remote"] = remote
            state["phase"] = "ready"
    elif args.command == "complete":
        remote = observation(args.observation, state)
        if remote["state"] not in {"MERGED", "CLOSED"}:
            raise ValueError("Only an observed merge or closure completes PR maintenance")
        state["phase"] = remote["state"].lower()
        state["remote"] = remote
    elif args.command == "block":
        state["blocker"] = {"reason": args.reason, "evidence_ref": args.evidence_ref, "at": now()}
        state["phase"] = "blocked"
    elif args.command == "resume":
        state["phase"] = "implementing" if state.get("approval") else "awaiting-approval"
        state.pop("blocker", None)
    state["history"].append({"at": now(), "action": args.command, "phase": state["phase"],
                              "reference": getattr(args, "user_ref", None) or
                              getattr(args, "reason", None) or getattr(args, "source_ref", None)})
    common.atomic_write(path, json.dumps(state, indent=2) + "\n")
    return packet if packet is not None else state


def scheduled_command(command, project=None):
    """Route direct Maven commands through the shared host scheduler."""
    executable = command[0]
    if executable in ('mvn', './mvnw'):
        if project is not None:
            from remote_maven.config import CLIENT_PATH, load
            from remote_maven.bridge import project as registered, classify, effective
            configuration = Path(os.environ.get('SSTACK_MAVEN_CONFIG', CLIENT_PATH))
            if configuration.exists() and registered(load(configuration), project):
                if classify(effective(command[1:], os.environ)) == 'local':
                    return command, False
                return [sys.executable, str(SKILLS.parent / 'remote_maven/entry.py'),
                        'run', '--', *command[1:]], True
        return ['maven-schedule', 'run', '--', *command], True
    if Path(executable).name in ('mvn', 'mvnw'):
        raise ValueError('Use mvn or ./mvnw so the host scheduler can coordinate it')
    if Path(executable).name == 'maven-schedule':
        arguments = iter(command[1:])
        for value in arguments:
            if value in ('--socket', '--heartbeat-timeout'):
                if next(arguments, None) is None:
                    break
            elif value.startswith(('--socket=', '--heartbeat-timeout=')):
                continue
            else:
                return command, value == 'run'
    return command, False


def command_timeout(scheduled, requested):
    return requested if requested is not None else (None if scheduled else 600)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--task", required=True)
    parser.add_argument("--state-root", type=Path,
                        default=Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state"))) /
                        "agent-workflows-v2")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("path")
    init = commands.add_parser("init")
    init.add_argument("--plan", type=Path, required=True)
    init.add_argument("--base", type=common.nonblank,
                      help="Comparison base (defaults to origin's default branch)")
    init.add_argument("--thread-ref", type=common.nonblank, required=True)
    init.add_argument("--endpoint", choices=["local", "pr"], default="pr")
    init.add_argument("--intent", choices=["deliver", "plan-only"], default="deliver")
    requirements = commands.add_parser("requirements")
    for target in (init, requirements):
        target.add_argument("--tier", choices=["S0", "S1", "S2", "S3"], required=True)
        target.add_argument("--policy-ref", type=common.nonblank, required=True)
        check_group = target.add_mutually_exclusive_group()
        check_group.add_argument("--check", action="append", type=common.nonblank)
        check_group.add_argument("--no-checks", action="store_true",
                                 help="Explicitly declare no separate local checks")
        target.add_argument("--proof", action="append", type=common.nonblank)
    models = commands.add_parser("models")
    models.add_argument("--catalog", type=Path, required=True)
    models.add_argument("--selection", type=Path, required=True)
    bootstrap = commands.add_parser("bootstrap")
    bootstrap.add_argument("--playbook", required=True,
                           choices=sorted(path.stem for path in PLAYBOOKS.glob("*.md")))
    bootstrap.add_argument("--incremental", action="store_true",
                           help="Attest full policy remains in this model context; load only updated context and changed playbook")
    for target in (models, commands.add_parser("approve")):
        target.add_argument("--user-ref", type=common.nonblank, required=True)
    commands.add_parser("promote-pr").add_argument("--user-ref", type=common.nonblank, required=True)
    amend = commands.add_parser("amend")
    amend.add_argument("--within-scope", action="store_true")
    amend.add_argument("--reason", type=common.nonblank, required=True)
    run = commands.add_parser("run")
    run.add_argument("--key", required=True)
    run.add_argument("--timeout", type=int, default=None)
    run.add_argument("--cwd", default=".", help="Working directory relative to the checkout")
    run.add_argument("--scheduler-wrapper", action="store_true",
                     help="Wrapper invokes maven-schedule; omit the default checkpoint timeout (does not wrap Maven)")
    run.add_argument("argv", nargs=argparse.REMAINDER)
    start = commands.add_parser("review-start")
    start.add_argument("--role", choices=["adversarial", "security", "interrogate"], required=True)
    start.add_argument("--provider", required=True)
    start.add_argument("--model", required=True)
    for target in (start, commands.add_parser("review")):
        target.add_argument("--run-id", type=common.nonblank, required=True)
    review = commands.choices["review"]
    review.add_argument("--kind", choices=sorted(REPORT_ROLE), required=True)
    review.add_argument("--report", type=Path, required=True)
    review.add_argument("--verdict", choices=["pass", "blocking"], required=True)
    review.add_argument("--source-ref", type=common.nonblank, required=True)
    work_start = commands.add_parser("work-start")
    work_start.add_argument("--provider", required=True)
    work_start.add_argument("--model", required=True)
    work = commands.add_parser("work")
    for target in (work_start, work):
        target.add_argument("--kind", choices=sorted(WORK_ROLE), required=True)
        target.add_argument("--run-id", type=common.nonblank, required=True)
    work.add_argument("--report", type=Path, required=True)
    work.add_argument("--source-ref", type=common.nonblank, required=True)
    work.add_argument("--verdict", choices=["pass", "blocking"], required=True)
    eligible = commands.add_parser("agent-ready")
    eligible.add_argument("--role", choices=sorted(ROLES | PANELS), required=True)
    eligible.add_argument("--provider", required=True)
    eligible.add_argument("--model", required=True)
    impact = commands.add_parser("impact")
    impact.add_argument("--report", type=Path, required=True)
    impact.add_argument("--source-ref", type=common.nonblank, required=True)
    finding = commands.add_parser("finding")
    finding.add_argument("--id", type=common.nonblank, required=True)
    finding.add_argument("--severity", choices=["blocking", "advisory"], required=True)
    finding.add_argument("--summary", type=common.nonblank, required=True)
    finding.add_argument("--source-ref", type=common.nonblank, required=True)
    resolve = commands.add_parser("resolve")
    resolve.add_argument("--id", required=True)
    resolve.add_argument("--disposition", choices=["fixed", "mitigated", "accepted", "not-reproduced"], required=True)
    resolve.add_argument("--evidence-ref", type=common.nonblank, required=True)
    resolve.add_argument("--authority-ref", type=common.nonblank)
    for name in ("status", "profile", "gate", "local-complete", "resume", "next"):
        commands.add_parser(name)
    handoff = commands.add_parser("handoff")
    handoff.add_argument("--watch-ref", type=common.nonblank)
    handoff.add_argument("--agent-wait-ref", type=common.nonblank)
    handoff.add_argument("--run-id", type=common.nonblank)
    track = commands.add_parser("track-pr")
    track.add_argument("--url", required=True)
    for name in ("ready", "complete"):
        commands.add_parser(name).add_argument("--observation", type=Path, required=True)
    block = commands.add_parser("block")
    block.add_argument("--reason", type=common.nonblank, required=True)
    block.add_argument("--evidence-ref", type=common.nonblank, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.task) or len(args.task) > 64:
        parser.error("Task must be a lowercase slug of at most 64 characters")
    if args.command == "run" and args.timeout is not None and not 1 <= args.timeout <= 3600:
        parser.error("Command timeout must be between 1 and 3600 seconds")
    try:
        project = Path(common.git(args.project.resolve(), "rev-parse", "--show-toplevel")).resolve()
        directory = args.state_root.expanduser().resolve() / sha(str(project).encode())[:16] / args.task
        if directory.is_relative_to(project):
            raise ValueError("Checkpoint state and command logs must stay outside the checkout")
        if args.command == "path":
            print(directory)
            return
        if args.command in {"status", "next", "handoff"}:
            result = operate(args, project, directory)
        else:
            with common.locked(directory, blocking=False):
                result = operate(args, project, directory)
        print(result if args.command == "bootstrap" else json.dumps(result, indent=2))
        if args.command == "handoff" and not result["may_end_turn"]:
            return 1
        if args.command == "gate" and not result["passed"]:
            return 1
        if args.command == "run" and not result["receipts"][-1]["passed"]:
            return 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, str(exc) + "\n")
    except KeyboardInterrupt:
        print("DeliverV2 command interrupted; check status before retrying", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
