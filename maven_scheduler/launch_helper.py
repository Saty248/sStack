"""Private helper: wait for containment, drop privileges, then exec Maven."""
import json
import os
import pwd
import sys


def main():
    fd = int(sys.argv[1])
    with os.fdopen(fd, 'rb') as stream:
        data = stream.read(1048577)
    if len(data) > 1048576:
        raise ValueError('launch request too large')
    request = json.loads(data)
    account = pwd.getpwuid(request['uid'])
    # This helper is started by a privileged coordinator. Resolve group
    # membership locally rather than accepting credentials from the client.
    if os.geteuid() == 0:
        os.initgroups(account.pw_name, account.pw_gid)
        os.setgid(account.pw_gid)
        os.setuid(account.pw_uid)
    elif os.geteuid() != account.pw_uid:
        raise PermissionError('cannot switch to requested account')
    # Apply priority only as the authenticated user. A claimed negative nice
    # value must not gain privileges from the root coordinator.
    os.setpriority(os.PRIO_PROCESS, 0, request['nice'])
    os.umask(request['umask'])
    os.chdir(request['cwd'])
    os.execvpe(request['argv'][0], request['argv'], request['env'])


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('scheduler launcher failed: ' + str(exc), file=sys.stderr)
        sys.exit(125)
