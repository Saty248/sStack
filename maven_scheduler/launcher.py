"""Start a gated helper in a build cgroup; not yet a complete coordinator."""
import json
import os
from pathlib import Path
import subprocess
import sys


class LaunchError(Exception):
    pass


def prepare_payload(uid, cwd, argv, env, *, nice, umask):
    """Validate and serialize before a request can reserve admission."""
    if type(uid) is not int or uid < 0 or not isinstance(cwd, str) or not os.path.isabs(cwd):
        raise LaunchError('invalid identity or working directory')
    if not isinstance(argv, list) or not argv or any(not isinstance(a, str) or '\0' in a for a in argv):
        raise LaunchError('invalid argument vector')
    if not isinstance(env, dict) or any(not isinstance(k, str) or not isinstance(v, str) or not k or '=' in k or '\0' in k or '\0' in v for k, v in env.items()):
        raise LaunchError('invalid environment')
    if type(nice) is not int or not -20 <= nice <= 19:
        raise LaunchError('nice must be an integer between -20 and 19')
    if type(umask) is not int or not 0 <= umask <= 0o777:
        raise LaunchError('umask must be an integer between 0 and 0o777')
    payload = json.dumps({'uid': uid, 'cwd': cwd, 'argv': argv, 'env': env,
                          'nice': nice, 'umask': umask}).encode()
    if len(payload) > 1048576:
        raise LaunchError('launch request too large')
    return payload


def launch(groups, request_id, uid, cwd, argv, env, *, nice, umask, stdin=None, stdout=None, stderr=None):
    """Launch after cgroup attachment; uid comes from authenticated peer credentials."""
    payload = prepare_payload(uid, cwd, argv, env, nice=nice, umask=umask)
    helper = Path(__file__).resolve().with_name('launch_helper.py')
    groups.create(request_id)
    read_fd, write_fd = os.pipe()
    process = None
    try:
        process = subprocess.Popen([sys.executable, '-I', str(helper), str(read_fd)],
                                   pass_fds=(read_fd,), stdin=stdin, stdout=stdout, stderr=stderr,
                                   env={'PATH': '/usr/bin:/bin'})
        os.close(read_fd)
        read_fd = -1
        groups.attach(request_id, process.pid)
        with os.fdopen(write_fd, 'wb') as stream:
            write_fd = -1
            stream.write(payload)
        return process
    except Exception as exc:
        if process is not None:
            process.kill()
            process.wait()
        # No successful launch is returned on failure. A failure to establish
        # that the cgroup is empty must be surfaced to the coordinator.
        try:
            groups.remove_empty(request_id)
        except Exception as cleanup:
            raise LaunchError(f'launch failed; cleanup uncertain: {cleanup}') from exc
        raise LaunchError(f'launch failed: {exc}') from exc
    finally:
        if read_fd != -1:
            os.close(read_fd)
        if write_fd != -1:
            os.close(write_fd)
