"""Service-free safety checks. No existing Docker resources are changed."""
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

import dev_cleanup as clean
import runtime
import track_usage as tracker
import worktrees

NOW = 2000000000.0
IID = 'sha256:' + 'a' * 64
VID = 'b' * 64
CID = 'c' * 64


def cfg(state='/tmp/unused'):
    return {'version': 1, 'hostname': socket.gethostname(),
            'docker_socket': 'unix:///var/run/docker.sock', 'docker_daemon_id': 'test-daemon',
            't3_environment_id': 'test-environment', 'state_dir': state, 'apply_enabled': False,
            'eligible_compose_projects': [], 'protected_containers': [],
            'protected_volumes': [], 'protected_images': [],
            'approved_anonymous_test_volumes': [], 'repositories': []}


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def container():
    return {'Id': CID, 'Name': '/test-db', 'Image': IID, 'Labels': {'org.testcontainers': 'true'},
            'RestartPolicy': {'Name': 'no'},
            'State': {'Status': 'exited', 'Running': False, 'Paused': False, 'Restarting': False,
                      'FinishedAt': iso(NOW - 2 * runtime.DAY)},
            'Mounts': [{'Type': 'volume', 'Name': VID}]}


def history(c):
    h = tracker.fresh_history(c, NOW - 20 * runtime.DAY)
    h['heartbeat'] = NOW
    h['images'][IID] = {'first_seen': h['since'], 'last_use': h['since']}
    return h


class RetentionTests(unittest.TestCase):
    def test_only_old_stopped_opted_in_containers_are_eligible(self):
        c, x = cfg(), container()
        self.assertIsNone(clean.container_reason(x, c, NOW))
        for mutation in [lambda y: y['Labels'].clear(),
                         lambda y: y['Labels'].update({'dev-cleanup.keep': 'true'}),
                         lambda y: y['State'].update(Status='running', Running=True),
                         lambda y: y['State'].update(Status='created', FinishedAt='0001-01-01T00:00:00Z'),
                         lambda y: y['State'].update(FinishedAt=iso(NOW - runtime.DAY)),
                         lambda y: y['State'].update(FinishedAt=iso(NOW + 10)),
                         lambda y: y['RestartPolicy'].update(Name='unless-stopped')]:
            with self.subTest(mutation=mutation):
                candidate = copy.deepcopy(x)
                mutation(candidate)
                self.assertIsNotNone(clean.container_reason(candidate, c, NOW))

    def test_named_shared_recent_unknown_and_protected_volumes_are_preserved(self):
        c = cfg()
        x = {'Name': VID, 'Labels': {'com.docker.volume.anonymous': ''}}
        old = {VID: NOW - 2 * runtime.DAY}
        self.assertIsNone(clean.volume_reason(x, set(), {VID}, old, c, NOW))
        self.assertIsNotNone(clean.volume_reason({'Name': VID, 'Labels': {}}, set(), {VID}, old, c, NOW))
        self.assertIsNotNone(clean.volume_reason(x, {VID}, {VID}, old, c, NOW))
        self.assertIsNotNone(clean.volume_reason(x, set(), set(), old, c, NOW))
        self.assertIsNotNone(clean.volume_reason(x, set(), {VID}, {VID: NOW - runtime.DAY}, c, NOW))
        c['protected_volumes'] = [VID]
        self.assertIsNotNone(clean.volume_reason(x, set(), {VID}, old, c, NOW))

    def test_volume_reattachment_and_tracker_gaps_restart_grace(self):
        c, h = cfg(), history(cfg())
        self.assertIsNone(clean.volume_history_reason(VID, h, c, NOW))
        h['volume_touched'][VID] = NOW - 10
        self.assertIsNotNone(clean.volume_history_reason(VID, h, c, NOW))
        self.assertIsNotNone(clean.volume_history_reason(VID, tracker.fresh_history(c, NOW), c, NOW))

    def test_images_need_complete_inactivity_and_no_container_references(self):
        c = cfg()
        h = history(c)
        image = {'Id': IID, 'Labels': {}, 'RepoTags': ['example:test']}
        self.assertIsNone(clean.image_reason(image, set(), h, c, NOW))
        self.assertIsNotNone(clean.image_reason(image, {IID}, h, c, NOW))
        for changed in [dict(h, heartbeat=NOW - 31), dict(h, heartbeat=NOW + 1),
                        dict(h, since=NOW - 10), dict(h, daemon_id='other'), dict(h, images={})]:
            self.assertIsNotNone(clean.image_reason(image, set(), changed, c, NOW))
        h['images'][IID]['last_use'] = NOW - 15 * runtime.DAY
        self.assertIsNotNone(clean.image_reason(image, set(), h, c, NOW))
        h = history(c)
        c['protected_images'] = ['example:test']
        self.assertIsNotNone(clean.image_reason(image, set(), h, c, NOW))


class TrackerTests(unittest.TestCase):
    def test_short_lived_container_use_is_recorded_from_events(self):
        c, h = cfg(), history(cfg())
        event = {'Type': 'container', 'time': NOW,
                 'Actor': {'Attributes': {'image': 'example:test'}}}
        tracker.record_event(h, event, {'example:test': {IID}}, NOW)
        self.assertEqual(h['images'][IID]['last_use'], NOW)
        with self.assertRaises(runtime.SafetyError):
            tracker.record_event(h, event, {}, NOW)
        event['time'] = NOW - 31
        with self.assertRaises(runtime.SafetyError):
            tracker.record_event(h, event, {'example:test': {IID}}, NOW)

    def test_tag_reassignment_preserves_both_possible_image_associations(self):
        c, h = cfg(), history(cfg())
        other = 'sha256:' + 'd' * 64
        aliases = tracker.observe(h, [{'Id': IID, 'RepoTags': ['example:test']},
                                      {'Id': other, 'RepoTags': []}], [], c, NOW)
        aliases = tracker.observe(h, [{'Id': IID, 'RepoTags': []},
                                      {'Id': other, 'RepoTags': ['example:test']}], [], c, NOW, aliases)
        self.assertEqual(aliases['example:test'], {IID, other})

    def test_restart_discards_old_image_history_and_volume_events_record_activity(self):
        c = cfg()
        self.assertEqual(tracker.fresh_history(c, NOW)['images'], {})
        h = history(c)
        tracker.record_event(h, {'Type': 'volume', 'time': NOW, 'Actor': {'ID': VID}}, {}, NOW)
        self.assertEqual(h['volume_touched'][VID], NOW)
        tracker.observe(h, [{'Id': IID}], [container()], c, NOW)
        self.assertIn(VID, h['test_volumes'])


class WorktreeTests(unittest.TestCase):
    def snapshot(self, path):
        return {'complete': True, 'environment_id': 'test-environment', 'generated_at': NOW,
                'threads': [{'worktree_path': str(path), 'status': 'completed', 'settled': True,
                             'active_run_id': None, 'pending_requests': 0}]}

    def test_incomplete_stale_unknown_and_active_threads_are_preserved(self):
        p, c = Path('/tmp/fixture-tree'), cfg()
        snap = self.snapshot(p)
        self.assertIsNone(worktrees.snapshot_reason(snap, c, p, NOW))
        for change in [{'complete': False}, {'generated_at': NOW - 121}, {'generated_at': NOW + 1},
                       {'environment_id': 'elsewhere'}, {'threads': []}]:
            self.assertIsNotNone(worktrees.snapshot_reason(dict(snap, **change), c, p, NOW))
        for change in [{'settled': False}, {'status': 'running'}, {'active_run_id': 'run'},
                       {'pending_requests': 1}]:
            modified = copy.deepcopy(snap)
            modified['threads'][0].update(change)
            self.assertIsNotNone(worktrees.snapshot_reason(modified, c, p, NOW))

    def test_git_inventory_and_dirty_worktree_use_real_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'repo'
            trees = Path(tmp) / 'trees'
            trees.mkdir()
            root.mkdir()
            runtime.run(['git', 'init', '-q', str(root)])
            runtime.run(['git', '-C', str(root), '-c', 'user.name=Fixture',
                         '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture', '--allow-empty'])
            path = trees / 'feature'
            runtime.run(['git', '-C', str(root), 'worktree', 'add', '-qb', 'feature', str(path)])
            repo = {'root': str(root), 'worktree_root': str(trees), 'github_repo': 'owner/repo'}
            entry = worktrees.inventory(root)[1]
            self.assertEqual(entry['worktree'], str(path))
            with patch.object(worktrees, 'local_process_reason', return_value=None), \
                    patch.object(worktrees, 'container_mount_reason', return_value=None), \
                    patch.object(worktrees, 'merged_pr', return_value=(42, None)):
                self.assertIsNone(worktrees.check(repo, entry, self.snapshot(path), cfg(), NOW))
                (path / 'draft.txt').write_text('unfinished')
                self.assertIn('modified', worktrees.check(repo, entry, self.snapshot(path), cfg(), NOW))
                (path / 'draft.txt').unlink()
                # Use Git's shared exclude file so the fixture remains clean.
                (root / '.git/info/exclude').write_text('.env\ntarget/\n')
                (path / '.env').write_text('local settings')
                self.assertIn('ignored local data', worktrees.check(repo, entry, self.snapshot(path), cfg(), NOW))
                (path / '.env').unlink()
                (path / 'target').mkdir()
                (path / 'target/build.txt').write_text('compiled output')
                self.assertIsNone(worktrees.check(repo, entry, self.snapshot(path), cfg(), NOW))
            runtime.run(['git', '-C', str(root), 'worktree', 'lock', str(path)])
            self.assertIn('locked', worktrees.inventory(root)[1])

    def test_exact_pr_head_handles_squash_and_rejects_later_commits(self):
        repo = {'github_repo': 'owner/repo'}
        pr = {'number': 42, 'merged_at': iso(NOW - 2 * runtime.DAY),
              'head': {'repo': {'full_name': 'owner/repo'}, 'ref': 'feature', 'sha': 'original-head'}}
        with patch.object(worktrees, 'run', return_value=json.dumps(pr) + '\n'):
            self.assertEqual(worktrees.merged_pr(repo, 'feature', 'original-head', NOW), (42, None))
            self.assertIsNotNone(worktrees.merged_pr(repo, 'feature', 'new-unpublished-head', NOW)[1])
            self.assertIsNotNone(worktrees.merged_pr(repo, 'feature', 'original-head', NOW - 2 * runtime.DAY)[1])

    def test_safe_worktree_is_removed_but_its_branch_is_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, trees = Path(tmp) / 'repo', Path(tmp) / 'trees'
            root.mkdir(); trees.mkdir()
            runtime.run(['git', 'init', '-q', str(root)])
            runtime.run(['git', '-C', str(root), '-c', 'user.name=Fixture',
                         '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture', '--allow-empty'])
            path = trees / 'feature'
            runtime.run(['git', '-C', str(root), 'worktree', 'add', '-qb', 'feature', str(path)])
            repo = {'root': str(root), 'worktree_root': str(trees), 'github_repo': 'owner/repo'}
            c = cfg(tmp)
            c['repositories'] = [repo]
            snapshot_path = Path(tmp) / 'snapshot.json'
            runtime.write_json(snapshot_path, self.snapshot(path))
            decisions = []
            with patch.object(worktrees.time, 'time', return_value=NOW), \
                    patch.object(worktrees, 'local_process_reason', return_value=None), \
                    patch.object(worktrees, 'container_mount_reason', return_value=None), \
                    patch.object(worktrees, 'merged_pr', return_value=(42, None)):
                worktrees.sweep(c, snapshot_path, True, lambda *row: decisions.append(row))
            self.assertFalse(path.exists())
            runtime.run(['git', '-C', str(root), 'show-ref', '--verify', 'refs/heads/feature'])
            self.assertTrue(any(row[0]=='worktree' and row[1]==str(path)
                                and row[2]=='deleted' for row in decisions))

    def test_container_bind_mounts_preserve_worktrees(self):
        p = Path('/home/fixture/trees/feature')
        for source in (str(p), str(p / 'subdir'), '/home/fixture'):
            with patch.object(worktrees, 'Docker') as docker:
                docker.return_value.containers.return_value = [
                    {'Mounts': [{'Type':'bind','Source':source}]}]
                self.assertIsNotNone(worktrees.container_mount_reason(p, cfg()))


class FakeDocker:
    def __init__(self):
        self.items = [container()]
        self.calls = []
        self.restarted = False

    def verify(self):
        pass

    def containers(self):
        return copy.deepcopy(self.items)

    def images(self):
        return [{'Id': IID, 'Labels': {}}]

    def volumes(self):
        return [{'Name': VID, 'Labels': {'com.docker.volume.anonymous': ''}}]

    def inspect(self, kind, ids):
        if kind == 'container':
            x = container()
            if self.restarted:
                x['State'].update(Status='running', Running=True)
            return [x]
        return self.volumes() if kind == 'volume' else self.images()

    def call(self, *args):
        self.calls.append(args)
        if args[:2] == ('container', 'rm'):
            self.items = []
        return ''


class ExecutionTests(unittest.TestCase):
    def test_dry_run_never_sends_deletion_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            c, d = cfg(tmp), FakeDocker()
            runtime.write_json(Path(tmp) / 'usage.json', history(c))
            decisions = []
            with patch.object(clean.time, 'time', return_value=NOW):
                clean.docker_sweep(d, c, {}, False, lambda *row: decisions.append(row))
            self.assertFalse(d.calls)
            self.assertIn(('container', CID, 'would_delete',
                           'Eligible test container stopped for over 24h'), decisions)
            self.assertTrue(any(row[0] == 'volume' and row[2] == 'skip' for row in decisions))

    def test_container_and_volume_deletion_are_separate_and_non_forced(self):
        with tempfile.TemporaryDirectory() as tmp:
            c, d = cfg(tmp), FakeDocker()
            runtime.write_json(Path(tmp) / 'usage.json', history(c))
            with patch.object(clean.time, 'time', return_value=NOW):
                state = {}
                clean.docker_sweep(d, c, state, True, lambda *row: None)
                self.assertEqual(d.calls, [('container', 'rm', CID)])
                clean.docker_sweep(d, c, state, True, lambda *row: None)
                self.assertNotIn(('volume', 'rm', VID), d.calls)

    def test_reattachment_and_restart_are_rechecked_before_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            c, d = cfg(tmp), FakeDocker()
            d.restarted = True
            runtime.write_json(Path(tmp) / 'usage.json', history(c))
            with patch.object(clean.time, 'time', return_value=NOW):
                clean.docker_sweep(d, c, {}, True, lambda *row: None)
            self.assertEqual(d.calls, [])

    def test_only_old_unattached_known_volume_and_idle_image_are_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            c, d = cfg(tmp), FakeDocker()
            d.items = []
            runtime.write_json(Path(tmp) / 'usage.json', history(c))
            state = {'test_volumes': {VID: NOW - 2 * runtime.DAY},
                     'detached_since': {VID: NOW - 2 * runtime.DAY}}
            with patch.object(clean.time, 'time', return_value=NOW):
                clean.docker_sweep(d, c, state, True, lambda *row: None)
            self.assertEqual(d.calls, [('volume', 'rm', VID), ('image', 'rm', IID)])

    def test_failed_deletion_is_reported_as_skip(self):
        with tempfile.TemporaryDirectory() as tmp:
            c, d = cfg(tmp), FakeDocker()
            runtime.write_json(Path(tmp) / 'usage.json', history(c))
            decisions = []
            with patch.object(clean.time, 'time', return_value=NOW), \
                    patch.object(d, 'call', side_effect=runtime.SafetyError('Docker rejected deletion')):
                clean.docker_sweep(d, c, {}, True, lambda *row: decisions.append(row))
            self.assertTrue(any(row[0] == 'container' and row[2] == 'skip'
                                and row[3] == 'Docker rejected deletion' for row in decisions))
            self.assertFalse(any(row[2] == 'deleted' for row in decisions))

    def test_apply_gate_and_invalid_config_block_before_docker(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.chmod(tmp, 0o700)
            p = Path(tmp) / 'config.json'
            runtime.write_json(p, cfg(tmp))
            with patch('sys.argv', ['dev_cleanup.py', '--config', str(p), '--apply']), \
                    patch.object(clean, 'Docker') as docker:
                with self.assertRaises(runtime.SafetyError):
                    clean.main()
                docker.assert_not_called()
            changed = cfg(tmp)
            changed['apply_enabled'] = 'false'
            runtime.write_json(p, changed)
            with self.assertRaises(runtime.SafetyError):
                runtime.config(p)

    def test_file_lock_and_state_corruption_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'state.json'
            p.write_text('bad JSON')
            with self.assertRaises(runtime.SafetyError):
                runtime.read_json(p, {})
            with runtime.lock(Path(tmp) / 'lock'):
                with self.assertRaises(runtime.SafetyError):
                    with runtime.lock(Path(tmp) / 'lock'):
                        self.fail('overlapping lock acquired')


if __name__ == '__main__':
    unittest.main()
