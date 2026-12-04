#!/usr/bin/env python3
"""Install a user bridge without editing an application checkout."""
import argparse
from pathlib import Path
import shlex
import sys

SOURCE=Path(__file__).resolve().parents[2]
BEGIN='# BEGIN sStack remote Maven'
END='# END sStack remote Maven'


def install(home,source=SOURCE,remove=False,maven_launcher=None):
    home=Path(home)
    rc=home/'.mavenrc'
    old=rc.read_text() if rc.exists() else ''
    if rc.is_symlink():
        raise ValueError('refusing to replace a symlinked Maven startup file')
    if BEGIN in old:
        if old.count(BEGIN)!=1 or old.count(END)!=1:
            raise ValueError('ambiguous managed startup block')
        start=old.index(BEGIN); finish=old.index(END)+len(END)
        old=old[:start]+old[finish:].removeprefix('\n')
    entry=home/'.local/bin/sstack-maven'
    bridge=source/'packaging/remote-maven/mavenrc.sh'
    if remove:
        rc.write_text(old)
        if entry.is_file() and '# sStack managed entry' in entry.read_text():
            entry.unlink()
        shim=home/'.local/bin/mvn'
        if shim.is_file() and '# sStack managed Maven launcher' in shim.read_text():
            shim.unlink()
        return
    if not (source/'remote_maven/entry.py').is_file() or not bridge.is_file():
        raise ValueError('incomplete source installation')
    shim=home/'.local/bin/mvn'
    if entry.is_symlink() or shim.is_symlink():
        raise ValueError('existing executable symlinks are preserved')
    if maven_launcher:
        launcher=Path(maven_launcher).resolve()
        if not launcher.is_file() or '.mavenrc' not in launcher.read_text():
            raise ValueError('the provided launcher does not support Maven startup integration')
        if shim.exists() and '# sStack managed Maven launcher' not in shim.read_text():
            raise ValueError('existing Maven command preserved; validate it separately')
    entry.parent.mkdir(parents=True,exist_ok=True)
    expected='#!/bin/sh\n# sStack managed entry\nexec '+shlex.quote(sys.executable)+' -I '+shlex.quote(str(source/'remote_maven/entry.py'))+' "$@"\n'
    if entry.exists() and entry.read_text()!=expected and '# sStack managed entry' not in entry.read_text():
        raise ValueError('unrelated sstack-maven executable exists')
    entry.write_text(expected); entry.chmod(0o755)
    backup=home/'.local/state/sstack/remote-maven/mavenrc.before-install'
    if not backup.exists():
        backup.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        backup.write_text(rc.read_text() if rc.exists() else ''); backup.chmod(0o600)
    block=BEGIN+'\nSSTACK_MAVEN_CLIENT='+shlex.quote(str(entry))+'\n. '+shlex.quote(str(bridge))+'\n'+END+'\n'
    rc.write_text(old+('' if not old or old.endswith('\n') else '\n')+block)
    rc.chmod(0o600)
    if maven_launcher:
        shim.write_text('#!/bin/sh\n# sStack managed Maven launcher\nexec '+shlex.quote(str(launcher))+' "$@"\n')
        shim.chmod(0o755)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home',type=Path,default=Path.home())
    parser.add_argument('--uninstall',action='store_true')
    parser.add_argument('--maven-launcher',type=Path)
    args=parser.parse_args()
    install(args.home,remove=args.uninstall,maven_launcher=args.maven_launcher)
    print('User Maven startup integration updated; no application repository was modified.')


if __name__=='__main__':
    main()
