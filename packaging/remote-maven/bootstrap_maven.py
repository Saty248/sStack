#!/usr/bin/env python3
"""Install the project-pinned Maven distribution after SHA-512 verification."""
import hashlib
import io
import os
from pathlib import Path
import tarfile
import urllib.request


def main():
    if os.geteuid()!=0:
        raise SystemExit('Maven toolchain installation requires root')
    target=Path('/opt/apache-maven-3.9.12')
    link=Path('/opt/sstack-maven')
    if target.exists() or link.exists() or link.is_symlink():
        raise SystemExit('toolchain destination exists; inspect it instead of overwriting')
    url='https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/3.9.12/apache-maven-3.9.12-bin.tar.gz'
    with urllib.request.urlopen(url,timeout=60) as source:
        data=source.read(64*1024*1024+1)
    if len(data)>64*1024*1024:
        raise ValueError('distribution exceeds download limit')
    with urllib.request.urlopen(url+'.sha512',timeout=30) as source:
        expected=source.read(4096).decode().split()[0]
    if hashlib.sha512(data).hexdigest()!=expected:
        raise ValueError('Maven distribution SHA-512 mismatch')
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        if any(not p.name.startswith('apache-maven-3.9.12/') for p in archive.getmembers()):
            raise ValueError('unexpected distribution layout')
        archive.extractall('/opt',filter='data')
    (target/'.sstack-distribution.sha512').write_text(expected+'\n')
    link.symlink_to(target,target_is_directory=True)
    print('Installed verified Maven 3.9.12 at /opt/sstack-maven.')


if __name__=='__main__':
    main()
