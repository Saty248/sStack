import json
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from remote_maven import client


class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.config = {'ssh': {'host': 'builder', 'user': 'submit'}, 'observe_seconds': 0}
        self.home_patch = mock.patch.object(Path, 'home', return_value=self.home)
        self.home_patch.start()
        self.addCleanup(self.home_patch.stop)

    def test_uncertain_submission_retries_same_request_and_archive(self):
        request = {'action': 'submit', 'spec': {'request_id': 'same'}}
        calls = []
        def exchange(_config, value, **kwargs):
            calls.append((value, kwargs))
            if len(calls) == 1:
                raise client.TransportError('lost acceptance')
            return {'job': 'job1', 'created': False}
        with mock.patch.object(client, 'call', side_effect=exchange), mock.patch.object(client.time, 'sleep'):
            self.assertEqual(client.retry_call(self.config, request, upload='archive')['job'], 'job1')
        self.assertEqual(calls, [(request, {'upload': 'archive'})] * 2)

    def test_reconnects_status_logs_and_artifact_without_losing_cursor(self):
        attempts = []
        status = {'state': 'passed', 'created': 0, 'position': None,
                  'result': {'returncode': 0, 'artifacts': {'maven.log': 'hash'}}}
        failures = {'status': 1, 'logs': 1, 'artifact': 1}
        def exchange(_config, request, **kwargs):
            action = request['action']
            attempts.append(dict(request))
            if failures[action]:
                failures[action] -= 1
                raise client.TransportError('disconnected')
            if action == 'status': return status
            if action == 'logs': return {'text': 'abc', 'position': 3}
            Path(kwargs['download']).write_text('abcdef')
            return {}
        progress = self.home / 'progress.json'
        with mock.patch.object(client, 'call', side_effect=exchange), \
             mock.patch.object(client.time, 'sleep'), mock.patch.object(client, 'progress'), \
             mock.patch.dict(os.environ, {'SSTACK_MAVEN_PROGRESS_FILE':str(progress)}):
            self.assertEqual(client.wait(self.config, 'job'), 0)
        self.assertEqual([r.get('position') for r in attempts if r['action'] == 'logs'], [0, 0])
        self.assertEqual(json.loads(progress.read_text())['state'], 'unresponsive')
        self.assertEqual(json.loads((self.home/'.local/state/sstack/remote-maven/job/result.json').read_text())['state'], 'passed')

    def test_second_observer_is_rejected_and_lock_released(self):
        with client.observer_lock(self.config, 'job'):
            with self.assertRaisesRegex(ValueError, 'already watching'):
                with client.observer_lock(self.config, 'job'):
                    pass
        with client.observer_lock(self.config, 'job'):
            pass

    def test_server_rejection_is_not_retried(self):
        with mock.patch.object(client, 'call', side_effect=ValueError('job not found')) as call, \
             mock.patch.object(client.time, 'sleep') as sleep:
            with self.assertRaisesRegex(ValueError, 'job not found'):
                client.retry_call(self.config, {'action': 'status', 'job': 'job'})
        self.assertEqual(call.call_count, 1)
        sleep.assert_not_called()

    def test_recovery_rejects_a_job_from_another_snapshot(self):
        status = {'state': 'passed', 'snapshot': 'different', 'created': 0, 'result': {}}
        with mock.patch.object(client, 'call', return_value=status), \
             mock.patch.object(client, 'progress'):
            with self.assertRaisesRegex(ValueError, 'snapshot does not match'):
                client.wait(self.config, 'job', self.home, {'digest': 'expected'})

    def test_observer_has_no_one_hour_deadline(self):
        polls = 0
        def exchange(_config, request, **kwargs):
            nonlocal polls
            if request['action'] == 'logs':
                return {'text': '', 'position': 0}
            polls += 1
            return {'state': 'running' if polls <= 720 else 'passed', 'created': 0,
                    'result': {'returncode': 0, 'artifacts': {}}}
        with mock.patch.object(client, 'call', side_effect=exchange), \
             mock.patch.object(client.time, 'sleep') as sleep, \
             mock.patch.object(client, 'progress'), mock.patch('sys.stdout', new_callable=io.StringIO):
            self.assertEqual(client.wait(self.config | {'observe_seconds': 5}, 'job'), 0)
        self.assertEqual(polls, 721)
        self.assertEqual(sleep.call_count, 720)
