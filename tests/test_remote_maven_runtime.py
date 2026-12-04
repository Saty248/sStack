import json
from pathlib import Path
import subprocess
from unittest import mock
import unittest

from remote_maven.runtime import Runtime


class DockerContainmentTests(unittest.TestCase):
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
        runtime.command=lambda args,timeout=30: (_ for _ in ()).throw(subprocess.CalledProcessError(1,args)) if 'stop' in args else 'not-reaped'
        with self.assertRaisesRegex(ValueError,'cleanup failed'):
            runtime.clean()
