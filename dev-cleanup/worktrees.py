"""Read-only eligibility checks followed by non-forced Git worktree removal."""
from datetime import datetime
import os
from pathlib import Path
import time
from urllib.parse import urlencode

from runtime import DAY, Docker, SafetyError, read_json, run


def timestamp(value):
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (ValueError, AttributeError, OverflowError):
        return None


def inventory(root):
    output = run(['git', '-C', str(root), 'worktree', 'list', '--porcelain', '-z'])
    result = []
    entry = {}
    for field in output.split('\0'):
        if not field:
            if entry:
                result.append(entry)
                entry = {}
        else:
            k, _, v = field.partition(' ')
            entry[k] = v
    if entry:
        result.append(entry)
    return result


def snapshot_reason(snapshot, c, path, now):
    if (not isinstance(snapshot, dict) or snapshot.get('complete') is not True
            or snapshot.get('environment_id') != c['t3_environment_id']):
        return 'T3 metadata missing, incomplete or from another machine'
    age = now - snapshot.get('generated_at', 0)
    if age < 0 or age > 120:
        return 'T3 metadata expired'
    threads = snapshot.get('threads')
    if not isinstance(threads, list):
        return 'T3 thread inventory invalid'
    matches = []
    for t in threads:
        if not isinstance(t, dict) or 'worktree_path' not in t:
            return 'T3 thread inventory invalid'
        p = t['worktree_path']
        if p is not None and Path(p).resolve() == path:
            matches.append(t)
    if not matches:
        return 'No verified T3 thread association'
    safe_status = {'idle', 'completed', 'interrupted', 'failed', 'cancelled', 'rolled_back'}
    if any(t.get('settled') is not True or t.get('active_run_id') is not None
           or t.get('pending_requests') != 0 or t.get('status') not in safe_status for t in matches):
        return 'T3 thread is active, unsettled or awaiting input'
    return None


def local_process_reason(path):
    # Inspect only same-user metadata. Never persist command lines or file contents.
    prefix = str(path) + '/'
    def contains(target):
        return target == str(path) or target.startswith(prefix)

    for proc in Path('/proc').iterdir():
        if not proc.name.isdecimal():
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            if contains(os.readlink(proc / 'cwd')):
                return 'Local process has its working directory in this worktree'
            for fd in (proc / 'fd').iterdir():
                try:
                    if contains(os.readlink(fd)):
                        return 'Local process has an open file in this worktree'
                except FileNotFoundError:
                    pass
            arguments = (proc / 'cmdline').read_bytes().decode(errors='replace').split('\0')
            if any(str(path) in arg for arg in arguments):
                return 'Local process references this worktree'
        except (FileNotFoundError, ProcessLookupError):
            continue
        except OSError:
            return 'Local process usage cannot be verified'
    return None


def container_mount_reason(path, c):
    for container in Docker(c).containers():
        for mount in container['Mounts']:
            if mount['Type'] != 'bind':
                continue
            source = Path(mount['Source']).resolve()
            if source == path or source in path.parents or path in source.parents:
                return 'A Docker container references this worktree through a bind mount'
    return None


def merged_pr(repo, branch, head, now):
    import json
    query = urlencode({'state': 'closed', 'head': repo['github_repo'].split('/')[0] + ':' + branch,
                       'per_page': 100})
    query_fields = ('.[] | {number,merged_at,head:{ref:.head.ref,sha:.head.sha,'
                    'repo:{full_name:.head.repo.full_name}}} | @json')
    rows = run(['gh', 'api', '--hostname', 'github.com', '--paginate', '--jq', query_fields,
                f'repos/{repo["github_repo"]}/pulls?{query}'])
    for line in rows.splitlines():
        pr = json.loads(line)
        remote = (pr.get('head', {}).get('repo') or {}).get('full_name') or ''
        merged = timestamp(pr.get('merged_at'))
        if (merged is not None and remote.lower() == repo['github_repo'].lower()
                and pr['head'].get('ref') == branch and pr['head'].get('sha') == head):
            if now - merged <= DAY:
                return None, 'Merged PR is still inside its 24-hour grace period'
            return pr['number'], None
    return None, 'No merged GitHub PR matches the current branch and exact HEAD'


def check(repo, entry, snapshot, c, now):
    path = Path(entry['worktree'])
    if path.resolve() == Path(repo['root']).resolve():
        return 'Primary checkout is preserved'
    allowed = Path(repo['worktree_root']).resolve()
    if path.is_symlink() or not path.is_dir() or path.resolve().parent != allowed:
        return 'Outside the configured worktree directory or path is unavailable'
    path = path.resolve()
    if 'locked' in entry or 'prunable' in entry:
        return 'Locked or prunable worktree'
    branch = entry.get('branch', '')
    if not branch.startswith('refs/heads/') or branch[11:] in {
            'dev', 'main', 'production', 'staging', 'release', 'live', 'master'}:
        return 'Detached or protected branch'
    reason = snapshot_reason(snapshot, c, path, now)
    if reason:
        return reason
    if run(['git', '-C', str(path), '-c', 'core.fsmonitor=false', 'status', '--porcelain',
            '--untracked-files=all', '--ignore-submodules=none']).strip():
        return 'Worktree has modified or untracked files'
    ignored = run(['git', '-C', str(path), 'ls-files', '--others', '--ignored',
                   '--exclude-standard', '--directory', '-z']).split('\0')
    build_dirs = {'target', 'node_modules', '.turbo', '.vite', '__pycache__', '.pytest_cache'}
    if any(p and not (p.endswith('/') and Path(p).name in build_dirs) for p in ignored):
        return 'Worktree contains ignored local data beyond recognized build directories'
    reason = local_process_reason(path)
    if reason:
        return reason
    reason = container_mount_reason(path, c)
    if reason:
        return reason
    pr, reason = merged_pr(repo, branch[11:], entry['HEAD'], now)
    return reason


def sweep(c, snapshot_path, apply, emit):
    try:
        snapshot = read_json(snapshot_path) if snapshot_path else {}
    except SafetyError:
        snapshot = {}
    for repo in c['repositories']:
        try:
            entries = inventory(repo['root'])
        except SafetyError as e:
            emit('worktree', repo['root'], 'skip', str(e))
            continue
        for entry in entries:
            path = entry['worktree']
            try:
                reason = check(repo, entry, snapshot, c, time.time())
                if reason:
                    emit('worktree', path, 'skip', reason)
                    continue
                if apply:
                    current = next((e for e in inventory(repo['root']) if e['worktree'] == path), None)
                    if current != entry:
                        raise SafetyError('Worktree registration changed during the sweep')
                    reason = check(repo, entry, snapshot, c, time.time())
                    if reason:
                        raise SafetyError(reason)
                    run(['git', '-C', repo['root'], 'worktree', 'remove', path], timeout=120)
                emit('worktree', path, 'deleted' if apply else 'would_delete',
                     'Clean, inactive worktree with an exact merged PR head older than 24h')
            except (SafetyError, ValueError, KeyError, TypeError, OSError) as e:
                emit('worktree', path, 'skip', str(e) if isinstance(e, SafetyError)
                     else f'Safety check failed ({type(e).__name__})')
