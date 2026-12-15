import errno
import json
from pathlib import Path
import subprocess
from unittest import mock
import unittest

from remote_maven.runtime import Runtime


class DockerContainmentTests(unittest.TestCase):
    def test_disappearing_process_does_not_skip_other_containers(self):
        runtime=Runtime({'docker_host':'unix:///run/sstack-build-docker/docker.sock'})
        runtime.verify=lambda:'/sstack.slice/sstack-builds.slice'
        runtime.command=lambda args,timeout=30: json.dumps([{'State':{'Pid':123 if args[-1]=='gone' else 456}}]) if 'inspect' in args else 'gone live'
        def membership(path):
            if str(path)=='/proc/123/cgroup':
                raise ProcessLookupError(errno.ESRCH,'No such process')
            return '0::/system.slice/uncontained.scope\n'
        with mock.patch.object(Path,'read_text',membership):
            with self.assertRaisesRegex(ValueError,'outside aggregate'):
                runtime.inspect_containers()
        with mock.patch.object(Path,'read_text',side_effect=[ProcessLookupError(errno.ESRCH,'No such process'),
                '0::/sstack.slice/sstack-builds.slice/docker-container.scope\n']):
            runtime.inspect_containers()

    def test_proc_read_unexpected_errors_propagate(self):
        runtime=Runtime({'docker_host':'unix:///run/sstack-build-docker/docker.sock'})
        runtime.verify=lambda:'/sstack.slice/sstack-builds.slice'
        runtime.command=lambda args,timeout=30: json.dumps([{'State':{'Pid':123}}]) if 'inspect' in args else 'container'
        for error in (PermissionError(errno.EACCES,'Permission denied'),OSError(errno.EIO,'Input/output error')):
            with self.subTest(error=error), mock.patch.object(Path,'read_text',side_effect=error):
                with self.assertRaises(type(error)):
                    runtime.inspect_containers()

    def test_kernel_membership_accepts_default_parent_hidden_by_docker(self):
        runtime=Runtime({'docker_host':'unix:///run/sstack-build-docker/docker.sock'})
        runtime.verify=lambda:'/sstack.slice/sstack-builds.slice'
        def command(args,timeout=30):
            if 'inspect' in args:
                return json.dumps([{'HostConfig':{'CgroupParent':''},'State':{'Pid':123}}])
            return 'container'
        runtime.command=command
        with mock.patch.object(Path,'read_text',return_value='0::/sstack.slice/sstack-builds.slice/docker-container.scope\n'):
            runtime.inspect_containers()
        with mock.patch.object(Path,'read_text',return_value='0::/system.slice/uncontained.scope\n'):
            with self.assertRaisesRegex(ValueError,'outside aggregate'):
                runtime.inspect_containers()

    def test_reaper_race_is_safe_but_failed_cleanup_blocks(self):
        runtime=Runtime({'docker_host':'unix:///run/sstack-build-docker/docker.sock'})
        runtime.verify=lambda:'/sstack.slice/sstack-builds.slice'
        seen=0
        def command(args,timeout=30):
            nonlocal seen
            if args[0]=='systemctl':
                return '/sstack.slice/sstack-builds.slice/maven-scheduler.service'
            if 'stop' in args:
                raise subprocess.CalledProcessError(1,args)
            seen+=1
            return 'already-reaped' if seen==1 else ''
        runtime.command=command
        runtime.clean()
        runtime.command=lambda args,timeout=30: ('/sstack.slice/sstack-builds.slice/maven-scheduler.service'
            if args[0]=='systemctl' else
            (_ for _ in ()).throw(subprocess.CalledProcessError(1,args)) if 'stop' in args else 'not-reaped')
        with self.assertRaisesRegex(ValueError,'cleanup failed'):
            runtime.clean()
