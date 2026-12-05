"""Classify actual Maven invocations before starting local Java."""
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from .config import DEFAULT_REACTOR_THREADS
from .snapshot import git

PHASES = {'clean','validate','compile','test-compile','process-resources',
          'process-test-resources','test','package','verify','install'}
GOALS = {'spotless:check','surefire:test','failsafe:integration-test','failsafe:verify'}
VALUE_OPTIONS = {'-pl','--projects','-P','--activate-profiles','-rf','--resume-from',
                 '-T','--threads','-f','--file','-D','--define','-l','--log-file'}


def origin(value):
    value=value.strip().replace('git@github.com:', 'https://github.com/')
    parsed=urlsplit(value)
    if parsed.hostname and parsed.hostname.lower()=='github.com':
        return 'https://github.com/'+re.sub(r'\.git$', '',parsed.path.strip('/')).lower()
    return re.sub(r'\.git$', '',value).rstrip('/').lower()


def project(config, cwd):
    cwd=Path(cwd).resolve()
    known=any(cwd.is_relative_to(Path(v).resolve()) for v in config.get('roots',[]))
    try:
        root = Path(os.fsdecode(git(cwd,'rev-parse','--show-toplevel')).strip()).resolve()
        common=Path(os.fsdecode(git(root,'rev-parse','--path-format=absolute','--git-common-dir')).strip()).resolve()
        try:
            remote = origin(os.fsdecode(git(root,'config','--get','remote.origin.url')))
        except Exception:
            if str(common) not in config.get('common_dirs',[]):
                raise
            remote=origin(config['repositories'][0])
    except Exception as exc:
        if known:
            raise ValueError('registered source cannot be identified by Git; refusing local fallback') from exc
        return None
    if remote not in {origin(v) for v in config['repositories']} and str(common) not in config.get('common_dirs',[]):
        return None
    return root, remote


def supported_launcher(launcher,root,version):
    descriptor=root/'.mvn/wrapper/maven-wrapper.properties'
    if descriptor.exists() and ('apache-maven-'+version+'-bin.') not in descriptor.read_text():
        raise ValueError('wrapper distribution differs from the registered remote Maven version')
    if launcher:
        path=Path(launcher).resolve()
        script=path.read_text()
        if '.mavenrc' not in script or 'MAVEN_SKIP_RC' not in script:
            raise ValueError('launcher startup integration needs revalidation')
        jars=list((path.parent.parent/'lib').glob('maven-core-*.jar'))
        if jars and not any(p.name=='maven-core-'+version+'.jar' for p in jars):
            raise ValueError('local Maven launcher differs from the registered remote version')


def effective(argv, environ):
    # The inspected Maven launcher expands ${MAVEN_ARGS} without quotes. Quote
    # characters inside the variable are literal; shell splitting and globs
    # apply, but the variable's contents are never evaluated as shell code.
    expanded=subprocess.check_output(
        ['/bin/sh','-c','for arg in $MAVEN_ARGS; do printf \'%s\\0\' "$arg"; done'],
        env={'MAVEN_ARGS':environ.get('MAVEN_ARGS','')})
    return [os.fsdecode(v) for v in expanded.split(b'\0')[:-1]] + list(argv)


def classify(argv):
    if not argv:
        raise ValueError('supply Maven goals')
    goals = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if '\0' in arg:
            raise ValueError('invalid Maven argument')
        if arg in {'-s','--settings','-gs','--global-settings','-t','--toolchains'} or arg.startswith(('--settings=','--global-settings=','--toolchains=')):
            raise ValueError('local settings paths need a remote toolchain profile')
        if arg in VALUE_OPTIONS:
            i += 1
            if i == len(argv):
                raise ValueError('Maven option is missing its value')
        elif not arg.startswith('-'):
            goals.append(arg)
        i += 1
    if not goals and any(v in argv for v in ('-v','--version','-h','--help','-V')):
        return 'local'
    if goals and all(v == 'spotless:apply' or v.endswith(':spotless-maven-plugin:apply') for v in goals):
        return 'local'
    if not goals or any(v not in PHASES | GOALS for v in goals):
        raise ValueError('unsupported Maven goals; run formatting separately and register other goals explicitly')
    return 'remote'


def reactor_argv(argv, threads=DEFAULT_REACTOR_THREADS):
    if type(threads) is not int or threads not in (1, 2, 3):
        raise ValueError('reactor_threads must be the integer 1, 2 or 3')
    limit=max(2,threads)
    explicit=[]
    i=0
    while i<len(argv):
        arg=argv[i]
        if arg in {'-T','--threads'}:
            i+=1
            if i==len(argv):
                raise ValueError('Maven thread count is missing')
            explicit.append(argv[i])
        elif arg.startswith('--threads='):
            explicit.append(arg.split('=',1)[1])
        elif arg.startswith('-T'):
            explicit.append(arg[2:])
        elif arg in VALUE_OPTIONS:
            i+=1
        i+=1
    if len(explicit)>1 or any(value not in {str(n) for n in range(1,limit+1)} for value in explicit):
        raise ValueError(f'remote Maven requires one fixed thread count from 1 to {limit}; CPU-scaled counts are not supported')
    if explicit or threads==1:
        return list(argv)
    return ['-T',str(threads),*argv]


def remote_argv(argv, root, cwd):
    result = list(argv)
    for i, value in enumerate(result):
        if value in {'-f','--file'} and i+1 < len(result):
            path = (Path(cwd) / result[i+1]).resolve()
            if not path.is_relative_to(root):
                raise ValueError('POM path is outside snapshot')
            result[i+1] = os.path.relpath(path,cwd)
        elif value.startswith(('-Dmaven.repo.local=','-Dmaven.home=','-Duser.home=')):
            raise ValueError('local runtime paths cannot be forwarded')
        elif value.startswith('--file='):
            path=(Path(cwd)/value.split('=',1)[1]).resolve()
            if not path.is_relative_to(root):
                raise ValueError('POM path is outside snapshot')
            result[i]='--file='+os.path.relpath(path,cwd)
    return result
