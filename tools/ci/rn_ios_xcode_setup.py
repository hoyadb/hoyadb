"""Explicit fresh GitHub-hosted Xcode provisioning; no Pod/build activation.

The isolated root worker imports standard library only and runs one fixed Xcode
first-launch command. Raw output stays local. No component-download flags or policy changes.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time

XCODEBUILD = Path('/Applications/Xcode_26.5.app/Contents/Developer/usr/bin/xcodebuild')
XCODEBUILD_SHA256 = '7521e30043289fafe6db5d4759e7b9014525887a4aff601c1b740877402fd06c'
XCODE_METADATA_SHA256 = '14fe47aa50107e5eebb39f6e93acb96c2c81dc39ed9bd51ad1edbcc71488b91f'
PYTHON_ROOT = Path('/Users/runner/hostedtoolcache/Python/3.14.10/x64')
PYTHON_FRAMEWORK_ROOT = Path('/Library/Frameworks/Python.framework/Versions/3.14')
BASENAME = 'hoyadb-rn-ios-xcode-setup'
CLEANUP_ACTIVE = False
INTERRUPTED = False
WORKER_FLAGS = {'isolated': 1, 'ignore_environment': 1, 'no_site': 1, 'dont_write_bytecode': 1}
HOST_ENV = {'GITHUB_ACTIONS': 'true', 'RUNNER_ENVIRONMENT': 'github-hosted',
            'RUNNER_OS': 'macOS', 'RUNNER_ARCH': 'X64',
            'GITHUB_REPOSITORY': 'hoyadb/hoyadb',
            'GITHUB_REF': 'refs/heads/codex/rn-ios-hosted-20261203',
            'GITHUB_EVENT_NAME': 'workflow_dispatch', 'HOME': '/Users/runner'}


def require(value, problem):
    if not value:
        raise ValueError(problem)


def record(path):
    path = Path(path)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and path.resolve(strict=True) == path,
            'canonical-artifact-required')
    identity = lambda value: (value.st_dev, value.st_ino, value.st_mode,
                              value.st_size, value.st_mtime_ns, value.st_ctime_ns)
    digest = hashlib.sha256()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            require(identity(os.fstat(fd)) == identity(before), 'artifact-open-drift')
            while block := stream.read(1024 * 1024):
                digest.update(block)
            require(identity(os.fstat(fd)) == identity(before), 'artifact-read-drift')
        require(identity(path.lstat()) == identity(before), 'artifact-path-drift')
        return {'bytes': before.st_size, 'sha256': digest.hexdigest()}
    finally:
        os.close(fd)


def write(path, value, owner=None):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as stream:
        if owner is not None:
            os.fchown(fd, *owner)
        os.fchmod(fd, 0o600)
        stream.write(json.dumps(value, sort_keys=True, indent=2) + '\n')


def load(path):
    before = record(path)
    require(before['bytes'] <= 1024 * 1024, 'bounded-structured-input')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'duplicate-input-key')
            result[key] = value
        return result
    value = json.loads(Path(path).read_bytes(), object_pairs_hook=unique)
    require(record(path) == before, 'structured-input-drift')
    return value


def fresh_host(out):
    if any(os.environ.get(key) != value for key, value in HOST_ENV.items()):
        return False
    try:
        temporary = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
        return (os.uname().sysname == 'Darwin' and os.uname().machine == 'x86_64'
                and out.is_absolute() and out.parent == temporary and out.name == BASENAME
                and record(XCODEBUILD.parents[3] / 'version.plist')['sha256'] == XCODE_METADATA_SHA256)
    except (OSError, KeyError, ValueError):
        return False


def runtime_identity():
    require(sys.version_info[:3] == (3, 14, 10), 'selected-bootstrap-Python-version')
    path = Path(sys.executable).resolve(strict=True)
    # The official macOS >=3.11 installer aliases this toolcache bin directory
    # to the selected Python.org framework, rather than copying the binary.
    require(path.is_relative_to(PYTHON_FRAMEWORK_ROOT) and path != PYTHON_FRAMEWORK_ROOT
            and (PYTHON_ROOT / 'bin/python3.14').resolve(strict=True) == path,
            'selected-bootstrap-Python-prefix')
    return {'path': str(path), **record(path)}


def child_environment(parent, out):
    return {'HOME': parent['HOME'], 'PATH': '/usr/bin:/bin:/usr/sbin:/sbin',
            'DEVELOPER_DIR': str(XCODEBUILD.parents[2]), 'TMPDIR': str(out / 'tmp'),
            'LANG': 'en_US.UTF-8', 'LC_ALL': 'en_US.UTF-8'}


def owned_cleanup(process, admitted):
    """Called by root for its own Popen child and measured new session only."""
    result = {'cli_reaped': False, 'group_absent': False,
              'cleanup_incomplete': not admitted, 'cleanup_errors': []}
    for kind, sig in [('term', signal.SIGTERM), ('kill', signal.SIGKILL)]:
        deadline = time.monotonic() + 5
        try:
            if admitted:
                os.killpg(process.pid, sig)
            elif process.returncode is None:
                (process.terminate if kind == 'term' else process.kill)()
        except ProcessLookupError:
            pass
        except BaseException as error:
            result['cleanup_errors'].append(type(error).__name__)
        if not result['cli_reaped']:
            try:
                remaining = deadline - time.monotonic()
                require(remaining > 0, 'cleanup-deadline')
                process.wait(timeout=remaining)
                result['cli_reaped'] = True
            except subprocess.TimeoutExpired:
                pass
            except BaseException as error:
                result['cleanup_errors'].append(type(error).__name__)
        if kind == 'term' and not result['cli_reaped']:
            continue
        if admitted:
            for _attempt in range(201):
                try:
                    os.killpg(process.pid, 0)
                except ProcessLookupError:
                    result['group_absent'] = True
                    break
                except BaseException as error:
                    result['cleanup_errors'].append(type(error).__name__)
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(0.025, remaining))
        if result['cli_reaped'] and result['group_absent']:
            break
    result['cleanup_incomplete'] |= (not result['cli_reaped'] or not result['group_absent']
                                     or bool(result['cleanup_errors']))
    return result


def supervise(out, environment, popen=subprocess.Popen):
    global CLEANUP_ACTIVE
    require(os.geteuid() == 0, 'privileged-supervisor-required')
    state = {'pid': None, 'session': None, 'group': None, 'exit': None,
             'timed_out': False, 'error_type': None, 'cleanup': None}
    process, admitted = None, False
    try:
        # Defer raising a signal until the returned child and actual new session
        # are owned. This avoids losing a child created inside Popen.
        CLEANUP_ACTIVE = True
        try:
            process = popen([str(XCODEBUILD), '-runFirstLaunch'], cwd=out, env=environment,
                            stdin=subprocess.DEVNULL, start_new_session=True)
            state['pid'] = process.pid
            state['session'], state['group'] = os.getsid(process.pid), os.getpgid(process.pid)
            admitted = state['session'] == state['group'] == process.pid
        finally:
            CLEANUP_ACTIVE = False
        require(admitted, 'owned-Xcode-session-required')
        if INTERRUPTED:
            raise InterruptedError('owned-supervisor-interrupted')
        try:
            process.wait(timeout=300)
        except subprocess.TimeoutExpired:
            state['timed_out'] = True
    except BaseException as error:
        state['error_type'] = type(error).__name__
    finally:
        if process is not None:
            CLEANUP_ACTIVE = True
            try:
                state['cleanup'] = owned_cleanup(process, admitted)
            finally:
                CLEANUP_ACTIVE = False
            state['exit'] = process.returncode
    return state


def worker(out, expected_context_sha256):
    global INTERRUPTED
    INTERRUPTED = False
    require(os.geteuid() == 0 and os.uname().sysname == 'Darwin'
            and os.uname().machine == 'x86_64', 'fresh-host-root-worker-only')
    flags = {key: getattr(sys.flags, key) for key in WORKER_FLAGS}
    require(flags == WORKER_FLAGS, 'worker-isolation-required')
    require(out.name == BASENAME and out.resolve(strict=True) == out, 'fixed-worker-output')
    context_path = out / 'supervisor-input-local.json'
    require(record(context_path)['sha256'] == expected_context_sha256, 'worker-context-identity')
    context = load(context_path)
    require(context['host'] == HOST_ENV and context['output'] == str(out)
            and context['runner_temp'] == str(out.parent)
            and out.stat().st_uid == context_path.stat().st_uid == context['parent_uid'],
            'worker-owned-host-context')
    source = Path(__file__).resolve(strict=True)
    require(context['source'] == {'path': str(source), **record(source)}
            and context['python'] == runtime_identity()
            and record(XCODEBUILD)['sha256'] == XCODEBUILD_SHA256,
            'worker-source-or-tool-identity')
    environment = child_environment(HOST_ENV, out)
    require(context['environment'] == environment, 'fixed-worker-environment')
    def interrupted(_signal, _frame):
        global INTERRUPTED
        INTERRUPTED = True
        if not CLEANUP_ACTIVE:
            raise InterruptedError('owned-supervisor-interrupted')
    prior = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        result = supervise(out, environment)
    finally:
        for sig, previous in prior.items():
            signal.signal(sig, previous)
    if INTERRUPTED:
        result['error_type'] = result['error_type'] or 'InterruptedError'
    INTERRUPTED = False
    result.update(worker_uid=os.geteuid(), worker_flags=flags,
                  python=context['python'], source=context['source'],
                  input_sha256=expected_context_sha256,
                  tools_unchanged=(context['python'] == runtime_identity()
                      and context['source'] == {'path': str(source), **record(source)}
                      and record(XCODEBUILD)['sha256'] == XCODEBUILD_SHA256))
    write(out / 'supervisor-result-local.json', result,
          owner=(context['parent_uid'], out.stat().st_gid))
    return result


def observer_module(name):
    # Parent only. The privileged worker never loads these project readers.
    path = Path(__file__).resolve().with_name(name + '.py')
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def provider_observation():
    return observer_module('rn_ios_host').observe_providers()


def setup_observation():
    return observer_module('rn_ios_host_tools').simulator_setup_facts()


def tool_observation():
    return observer_module('rn_ios_host_tools').inventory()


def worker_complete(result, context, context_sha256):
    return (type(result.get('worker_uid')) is int and result['worker_uid'] == 0
            and type(result.get('exit')) is int and type(result.get('pid')) is int
            and result['pid'] > 1 and result.get('session') == result['pid']
            and result.get('group') == result['pid'] and result.get('exit') == 0
            and result.get('timed_out') is False and result.get('error_type') is None
            and result.get('worker_flags') == WORKER_FLAGS
            and result.get('tools_unchanged') is True
            and result.get('input_sha256') == context_sha256
            and result.get('source') == context['source'] and result.get('python') == context['python']
            and result.get('cleanup', {}).get('cli_reaped') is True
            and result.get('cleanup', {}).get('group_absent') is True
            and result.get('cleanup', {}).get('cleanup_incomplete') is False
            and result.get('cleanup', {}).get('cleanup_errors') == [])


def run(out, enabled=False, popen=subprocess.Popen):
    require(enabled is True and fresh_host(out), 'explicit-fresh-host-provisioning-only')
    require(record(XCODEBUILD)['sha256'] == XCODEBUILD_SHA256, 'selected-xcodebuild-identity')
    parent, source = dict(os.environ), Path(__file__).resolve(strict=True)
    bootstrap, driver = runtime_identity(), {'path': str(source), **record(source)}
    helpers = {str(source.with_name(name + '.py')): record(source.with_name(name + '.py'))
               for name in ['rn_ios_host', 'rn_ios_host_tools']}
    out.mkdir(mode=0o700)
    (out / 'tmp').mkdir(mode=0o700)
    before, initial = provider_observation(), setup_observation()
    initial_tools = tool_observation()
    write(out / 'pre-provider-observation-local.json', before)
    write(out / 'pre-setup-metadata-local.json', initial)
    write(out / 'pre-helper-observation-local.json', initial_tools)
    require(before.get('observation_complete') is True, 'provider-observation-incomplete')
    state = {'setup_complete': False, 'activation_reviewed': False, 'runtime_acceptance': False,
             'attempted': False, 'timed_out': False, 'exit': None, 'pid': None,
             'worker_complete': False, 'supervisor_reaped': False}
    environment = child_environment(parent, out)
    context = {'host': HOST_ENV, 'output': str(out), 'runner_temp': str(out.parent),
               'parent_uid': os.getuid(), 'source': driver, 'python': bootstrap,
               'environment': environment}
    context_path = out / 'supervisor-input-local.json'
    write(context_path, context)
    context_path.chmod(0o400)
    context_sha = record(context_path)['sha256']
    argv = ['/usr/bin/sudo', '-n', bootstrap['path'], '-I', '-B', '-S', str(source),
            '--worker', '--out', str(out), '--context-sha256', context_sha]
    write(out / 'invocation-local.json', {'argv': argv, 'environment': environment,
                                         'command_seconds': 300, 'supervisor_seconds': 330})
    try:
        if initial.get('installed_version_matches_wrapper') is not True:
            state['attempted'] = True
            with (out / 'stdout.raw').open('xb') as stdout, (out / 'stderr.raw').open('xb') as stderr:
                try:
                    process = popen(argv, cwd=out, env=environment, stdin=subprocess.DEVNULL,
                                    stdout=stdout, stderr=stderr, start_new_session=True)
                    state['pid'] = process.pid
                    try:
                        process.wait(timeout=330)
                        state['supervisor_reaped'] = True
                    except BaseException as error:
                        state['error_type'] = type(error).__name__
                        state['timed_out'] = isinstance(error, subprocess.TimeoutExpired)
                        try:
                            # Exact Popen sudo PID only; no guessed privileged PID.
                            process.terminate()
                        except ProcessLookupError:
                            pass
                        except BaseException as cleanup_error:
                            state['cleanup_error_type'] = type(cleanup_error).__name__
                        try:
                            process.wait(timeout=15)
                            state['supervisor_reaped'] = True
                        except BaseException as cleanup_error:
                            state['cleanup_error_type'] = type(cleanup_error).__name__
                    state['exit'] = process.returncode
                    result = load(out / 'supervisor-result-local.json')
                    state['worker_complete'] = worker_complete(result, context, context_sha)
                    state['worker'] = {key: result[key] for key in ['pid', 'session', 'group', 'exit',
                        'timed_out', 'error_type', 'cleanup', 'worker_uid', 'worker_flags', 'tools_unchanged',
                        'input_sha256'] if key in result}
                except BaseException as error:
                    state['error_type'] = type(error).__name__
            write(out / 'execution-outcome.json', state)
        after, final, tools = provider_observation(), setup_observation(), tool_observation()
        write(out / 'post-provider-observation-local.json', after)
        write(out / 'post-helper-observation-local.json', tools)
        tool_reader = observer_module('rn_ios_host_tools')
        disposition = tool_reader.setup_compatibility(final, tools)
        if disposition == 'compatibility-test-authorized' and not (
                initial == final and tool_reader.setup_compatibility(initial, initial_tools) == disposition
                and tool_reader.shared(initial_tools) == tool_reader.shared(tools)):
            disposition = 'blocked'
        state.update(simulator_compatibility=disposition,
                     simulator_compatibility_verified=disposition in ['version-match', 'compatibility-test-authorized'],
                     provider_bytes_unchanged=before == after,
                     installed_version_matches_wrapper=final.get('installed_version_matches_wrapper') is True,
                     tools_complete=tools.get('tools_complete') is True,
                     source_unchanged=(driver == {'path': str(source), **record(source)}
                         and bootstrap == runtime_identity()
                         and all(record(path) == value for path, value in helpers.items())
                         and record(context_path)['sha256'] == context_sha
                         and fresh_host(out)
                         and record(XCODEBUILD)['sha256'] == XCODEBUILD_SHA256),
                     parent_environment_unchanged=parent == dict(os.environ))
        state['setup_complete'] = (not state.get('error_type') and not state.get('cleanup_error_type')
            and not state['timed_out'] and (not state['attempted'] or
                (state['exit'] == 0 and state['supervisor_reaped'] and state['worker_complete']))
            and all(state[key] for key in ['provider_bytes_unchanged', 'simulator_compatibility_verified',
                                          'tools_complete', 'source_unchanged', 'parent_environment_unchanged']))
        host, tool_reader = observer_module('rn_ios_host'), observer_module('rn_ios_host_tools')
        write(out / 'hosted-xcode-setup.json', {'setup': state, 'helpers': tool_reader.shared(tools),
              'providers': host.sanitize(after), 'simulator_setup': final,
              'bootstrap_python': {**{key: bootstrap[key] for key in ['bytes', 'sha256']},
                                   'version': '3.14.10'}, 'driver_sha256': driver['sha256']})
    finally:
        write(out / 'outcome-local.json', state)
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--provision', action='store_true', default=False)
    mode.add_argument('--worker', action='store_true', default=False)
    parser.add_argument('--context-sha256')
    args = parser.parse_args()
    if args.worker:
        result = worker(args.out, args.context_sha256)
        return 0 if (result['exit'] == 0 and not result['timed_out'] and not result['error_type']
                     and result['tools_unchanged'] and not result['cleanup']['cleanup_incomplete']) else 1
    require(args.context_sha256 is None, 'internal-context-only')
    return 0 if run(args.out, args.provision)['setup_complete'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
