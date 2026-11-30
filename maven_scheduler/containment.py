"""Fail-closed lifecycle operations for a delegated cgroup v2 subtree.

The caller must ensure that untrusted users cannot modify the subtree and that
children cannot execute before being attached. This module does not launch jobs.
"""
from pathlib import Path
import os
import signal
import re


class ContainmentError(Exception):
    """Containment could not be established or verified."""


_NAME = re.compile(r'build-[0-9a-f]{32}\Z')


def validate_host_view(proc=Path('/proc'), mount=Path('/sys/fs/cgroup')):
    """Reject visibly restricted cgroup views; this cannot prove host access.

    An administrator must additionally establish that PID 1 and its namespaces
    are the real host's, rather than those of a nested container.
    """
    try:
        for namespace in ('cgroup', 'pid'):
            if not os.path.samefile(proc / 'self/ns' / namespace, proc / '1/ns' / namespace):
                raise ContainmentError(f'{namespace} namespace differs from PID 1')
        matches = []
        for line in (proc / 'self/mountinfo').read_text().splitlines():
            left, separator, right = line.partition(' - ')
            fields, detail = left.split(), right.split()
            if separator and len(fields) >= 5 and detail and detail[0] == 'cgroup2' and fields[4] == str(mount):
                matches.append(fields[3])
        if matches != ['/']:
            raise ContainmentError('cgroup v2 mount must expose its namespace root at /sys/fs/cgroup')
        entries = [line[3:] for line in (proc / 'self/cgroup').read_text().splitlines()
                   if line.startswith('0::')]
        if len(entries) != 1 or not entries[0].startswith('/') or '..' in Path(entries[0]).parts:
            raise ContainmentError('invalid process cgroup path')
        if not (mount / entries[0].lstrip('/')).is_dir():
            raise ContainmentError('process cgroup is not visible at the expected mount')
    except OSError as exc:
        raise ContainmentError(f'cannot verify host cgroup view: {exc}') from exc


class Cgroups:
    def __init__(self, root):
        self.root = Path(root)
        if not self.root.is_dir() or self.root.is_symlink():
            raise ContainmentError(f'invalid cgroup subtree: {self.root}')

    def _path(self, request_id):
        name = 'build-' + request_id
        if not _NAME.fullmatch(name):
            raise ContainmentError('invalid build id')
        return self.root / name

    def create(self, request_id):
        path = self._path(request_id)
        try:
            path.mkdir(mode=0o700)
        except OSError as exc:
            raise ContainmentError(f'cannot create build cgroup: {exc}') from exc
        return path

    def attach(self, request_id, pid):
        if type(pid) is not int or pid <= 0:
            raise ContainmentError('invalid process id')
        try:
            (self._path(request_id) / 'cgroup.procs').write_text(str(pid))
        except OSError as exc:
            raise ContainmentError(f'cannot attach process to build cgroup: {exc}') from exc

    def populated(self, request_id):
        path = self._path(request_id) / 'cgroup.events'
        try:
            entries = [line.split() for line in path.read_text().splitlines()]
            values = [parts[1] for parts in entries if len(parts) == 2 and parts[0] == 'populated']
            if len(values) != 1 or values[0] not in ('0', '1'):
                raise ValueError('missing or invalid populated field')
            return values[0] == '1'
        except (OSError, ValueError) as exc:
            raise ContainmentError(f'cannot verify {path}: {exc}') from exc

    def signal_all(self, request_id, signum):
        """Signal a snapshot of subtree members using pidfds.

        The caller must ensure /proc and the cgroup mount expose the same
        cgroup namespace and that untrusted users cannot move processes out of
        this subtree. Repeat as needed; newly forked processes may miss a scan.
        """
        target = self._path(request_id).resolve(strict=True)
        if not hasattr(os, 'pidfd_open') or not hasattr(signal, 'pidfd_send_signal'):
            raise ContainmentError('pidfd signalling is unavailable')
        try:
            procs_files = []
            def onerror(error):
                raise error
            for directory, subdirs, _ in os.walk(target, onerror=onerror, followlinks=False):
                if any((Path(directory) / name).is_symlink() for name in subdirs):
                    raise ContainmentError('unexpected cgroup symlink')
                procs_files.append(Path(directory) / 'cgroup.procs')
            pids = {int(value) for path in procs_files for value in path.read_text().split()}
            for pid in pids:
                if pid <= 0:
                    raise ValueError('invalid cgroup process id')
                try:
                    fd = os.pidfd_open(pid)
                except ProcessLookupError:
                    continue
                try:
                    try:
                        lines = Path(f'/proc/{pid}/cgroup').read_text().splitlines()
                    except FileNotFoundError:
                        continue
                    paths = [line[3:] for line in lines if line.startswith('0::')]
                    if len(paths) != 1 or not paths[0].startswith('/') or '..' in Path(paths[0]).parts:
                        raise ContainmentError('invalid process cgroup membership')
                    member = (Path('/sys/fs/cgroup') / paths[0].lstrip('/')).resolve(strict=True)
                    if member != target and target not in member.parents:
                        raise ContainmentError('process moved outside build cgroup during signalling')
                    try:
                        signal.pidfd_send_signal(fd, signum)
                    except ProcessLookupError:
                        pass
                finally:
                    os.close(fd)
        except (OSError, ValueError) as exc:
            raise ContainmentError(f'cannot signal cgroup subtree: {exc}') from exc

    def kill(self, request_id):
        """Ask the kernel to kill all processes in the cgroup subtree.

        This is SIGKILL, not graceful termination. It does not prove that the
        subtree is empty; callers must still verify cleanup before admission.
        """
        path = self._path(request_id) / 'cgroup.kill'
        try:
            # Avoid creating a regular file if the kernel feature is absent.
            fd = os.open(path, os.O_WRONLY)
            try:
                if os.write(fd, b'1') != 1:
                    raise OSError('short write to cgroup.kill')
            finally:
                os.close(fd)
        except OSError as exc:
            raise ContainmentError(f'cannot kill cgroup subtree {path}: {exc}') from exc

    def remove_empty(self, request_id):
        if self.populated(request_id):
            raise ContainmentError('build cgroup still contains processes')
        try:
            self._path(request_id).rmdir()
        except OSError as exc:
            raise ContainmentError(f'cannot remove build cgroup: {exc}') from exc

    def reconcile(self):
        """Remove empty old build cgroups; reject live or unexpected directories."""
        try:
            children = list(self.root.iterdir())
        except OSError as exc:
            raise ContainmentError(f'cannot inspect cgroup subtree: {exc}') from exc
        for path in children:
            if path.is_symlink():
                raise ContainmentError(f'unexpected symlink in cgroup subtree: {path}')
            if not path.is_dir():
                continue  # kernel control files
            if not _NAME.fullmatch(path.name):
                raise ContainmentError(f'unexpected cgroup: {path}')
            self.remove_empty(path.name[6:])
