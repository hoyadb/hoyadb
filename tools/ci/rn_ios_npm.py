"""Fixed-input public npm staging probe. Review FREEZE before invocation.

No scripts, installers, package bins, helpers, compiler or native build commands.
Only the selected Node executable and exact npm CLI may be invoked by this file.
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import stat
import subprocess
import tarfile
import time
import urllib.parse
import urllib.request

DATA = Path(__file__).resolve().with_name('rn_ios_npm')
SELECTED = DATA
PUBLIC = DATA
ARCHIVES = DATA / 'archives.json'
NODE = DATA / 'node-22.23.5-darwin-x64.tar.gz'
NPM = DATA / 'npm-11.21.3.tgz'
SANDBOX = Path('/usr/bin/sandbox-exec')
PINS = {
    NODE: '35f8c249ce0e4a957a42d9e34ebcd561ffca59c3e6bb9b5ee8f84399c830d3a0',
    NPM: 'ee5fc68e724c4bdba38db9d96d9c661d4e736e4be7001ae44d2fbbaa52159514',
    ARCHIVES: '9f28dab5295b75f87e2389c5e8c9bb337d4ed4c48af894302780066b4e294581',
    PUBLIC / 'package.json': '5c4ecd3e46fb9f62d92498e872c7bd04813065aa330d595bce39172ab86828e8',
    PUBLIC / 'package-lock.json': '384b7004e747ca30641114b57e033f7e5f5f1a3b23e52d1f69a390fe0c323aa3',
}


def configure(acquisition, sandbox_sha256):
    """Bind fresh owned inputs and an independently reviewed host tool hash.

    The caller must supply the reviewed hash, never discover/enroll it here.
    Only the data location changes; public manifest, lock and archive bytes stay
    pinned. Acquisition and activation are separate operations.
    """
    global SELECTED, NODE, NPM, PINS
    if acquisition.resolve(strict=True) != acquisition or not re.fullmatch('[0-9a-f]{64}', sandbox_sha256):
        raise Reject('reviewed canonical inputs required')
    node_sha, npm_sha = PINS[NODE], PINS[NPM]
    SELECTED = acquisition
    NODE, NPM = acquisition / NODE.name, acquisition / NPM.name
    PINS = {key: value for key, value in PINS.items() if key not in [NODE, NPM, SANDBOX] and key.parent == DATA and key.suffix != '.gz' and key.suffix != '.tgz'}
    PINS.update({NODE: node_sha, NPM: npm_sha, SANDBOX: sandbox_sha256})

NODE_BIN_SHA = '25cc84c694014b6c97991915ce3916c331344d7f8f15f73544ae59c05b0778db'
NPM_CLI_SHA = '8e5f6f3429f8cdbe693cdc29904e9d5a7b127a494bd15c804bd54c7403bfcbe7'


class Reject(Exception):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def verify_file(path, expected):
    if path.is_symlink() or path.resolve(strict=True) != path or not path.is_file():
        raise Reject('input identity: nonregular or redirected path')
    data = path.read_bytes()
    if sha(data) != expected:
        raise Reject('input identity: SHA256 drift')
    return data


def acquisition_plan():
    records = json.loads(verify_file(ARCHIVES, PINS[ARCHIVES]))['records']
    result = [
        {'name': 'node-22.23.5-darwin-x64.tar.gz',
         'url': 'https://github.com/actions/node-versions/releases/download/22.23.5-43134205651/node-22.23.5-darwin-x64.tar.gz',
         'sha256': '35f8c249ce0e4a957a42d9e34ebcd561ffca59c3e6bb9b5ee8f84399c830d3a0'},
        {'name': 'npm-11.21.3.tgz', 'url': 'https://registry.npmjs.org/npm/-/npm-11.21.3.tgz',
         'sha256': 'ee5fc68e724c4bdba38db9d96d9c661d4e736e4be7001ae44d2fbbaa52159514'},
    ]
    for row in records:
        if not re.fullmatch('[0-9a-f]{64}\\.tgz', row['filename']) or not re.fullmatch('[0-9a-f]{64}', row['sha256']):
            raise Reject('archive input shape')
        result.append({'name': 'archives/' + row['filename'], 'url': row['resolved'], 'sha256': row['sha256']})
    if len(result) != 453 or len({row['name'] for row in result}) != 453:
        raise Reject('fixed acquisition closure')
    return result


def fetch_public(url):
    deadline = time.monotonic() + 120
    chunks, total = [], 0
    with urllib.request.urlopen(url, timeout=30) as response:
        while True:
            block = response.read(1024 * 1024)
            if not block: break
            total += len(block)
            if total > 128 * 1024 * 1024 or time.monotonic() >= deadline:
                raise Reject('bounded acquisition')
            chunks.append(block)
    return b''.join(chunks)


def acquire_file(path, url, expected, fetch=fetch_public):
    parsed = urllib.parse.urlsplit(url)
    node_url = 'https://github.com/actions/node-versions/releases/download/22.23.5-43134205651/node-22.23.5-darwin-x64.tar.gz'
    if (parsed.scheme != 'https' or parsed.username is not None or parsed.password is not None
            or parsed.port is not None or parsed.query or parsed.fragment
            or (parsed.hostname != 'registry.npmjs.org' and url != node_url)
            or not re.fullmatch(r'[A-Za-z0-9/@_.+%=-]+', parsed.path) or '..' in parsed.path.split('/')):
        raise Reject('unreviewed acquisition URL')
    raw = fetch(url)
    if type(raw) is not bytes or sha(raw) != expected:
        raise Reject('acquired archive identity')
    with path.open('xb') as stream: stream.write(raw)
    path.chmod(0o444)


def acquire(out, fetch=fetch_public):
    if not out.is_absolute() or out.parent.resolve(strict=True) != out.parent or out.is_symlink():
        raise Reject('fresh canonical acquisition output')
    out.mkdir(mode=0o700)
    (out / 'archives').mkdir(mode=0o700)
    for row in acquisition_plan():
        acquire_file(out / row['name'], row['url'], row['sha256'], fetch)
    return {'archives': 451, 'tool_archives': 2, 'extracted': False, 'payload_executed': False}


def check_all():
    for path, digest in PINS.items():
        verify_file(path, digest)
    if os.uname().sysname != 'Darwin' or os.uname().machine != 'x86_64':
        raise Reject('fixed Darwin x64 host required')
    lock = json.loads((PUBLIC / 'package-lock.json').read_bytes())
    by_url = {}
    for key, entry in lock['packages'].items():
        if not key:
            continue
        if not entry['resolved'].startswith('https://registry.npmjs.org/') or not entry['integrity'].startswith('sha512-'):
            raise Reject('unreviewed dependency source')
        by_url.setdefault(entry['resolved'], set()).add(entry['integrity'])
    records = json.loads(ARCHIVES.read_bytes())['records']
    if len(records) != 451 or len(by_url) != 451 or len(lock['packages']) != 478:
        raise Reject('fixed public closure count')
    seen = set()
    paths = []
    for record in records:
        path = SELECTED / 'archives' / record['filename']
        if path.parent != SELECTED / 'archives' or not re.fullmatch(r'[0-9a-f]{64}\.tgz', path.name):
            raise Reject('unreviewed archive location')
        data = verify_file(path, record['sha256'])
        integrity = 'sha512-' + base64.b64encode(hashlib.sha512(data).digest()).decode()
        if record['resolved'] in seen or by_url.get(record['resolved']) != {integrity}:
            raise Reject('public archive lock integrity')
        seen.add(record['resolved'])
        paths.append(path)
    if seen != set(by_url):
        raise Reject('public archive closure incomplete')
    return paths


def member_plan(path, strip, data=None):
    """Validate the entire archive before writing anything from it."""
    plan = []
    names = set()
    links = set()
    if data is None:
        data = path.read_bytes()
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        for member in archive:
            raw = PurePosixPath(member.name)
            if raw.is_absolute() or '..' in raw.parts or (strip and (not raw.parts or raw.parts[0] != 'package')):
                raise Reject('archive path: absolute, traversal or wrong container')
            parts = raw.parts[strip:]
            if not parts:
                if member.isdir():
                    continue
                raise Reject('archive path: empty file name')
            name = '/'.join(parts)
            if name in names or not (member.isfile() or member.isdir() or member.issym()):
                raise Reject('archive path: duplicate or special member')
            names.add(name)
            if member.issym():
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), member.linkname))
                if member.linkname.startswith('/') or target == '..' or target.startswith('../'):
                    raise Reject('archive path: escaping link')
                links.add(name)
            plan.append((member, name))
    for _, name in plan:
        if any('/'.join(PurePosixPath(name).parts[:i]) in links for i in range(1, len(PurePosixPath(name).parts))):
            raise Reject('archive path: member beneath symlink')
    for member, name in plan:
        if member.issym():
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), member.linkname))
            if target not in names or target in links:
                raise Reject('archive path: missing or chained link target')
    return plan


def unpack(path, destination, strip):
    # Production paths are fixed PINS. Validate and extract the same in-memory
    # bytes; reopening a pathname after verification would admit input drift.
    data = verify_file(path, PINS[path]) if path in PINS else path.read_bytes()
    plan = member_plan(path, strip, data)
    destination.mkdir()
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        for member, name in plan:
            if member.issym():
                continue
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if member.isdir():
                target.mkdir(exist_ok=True)
            else:
                with archive.extractfile(member) as source, target.open('xb') as output:
                    shutil.copyfileobj(source, output)
                target.chmod(0o555 if member.mode & 0o111 else 0o444)
        for member, name in plan:
            if member.issym():
                (destination / name).symlink_to(member.linkname)
    directories = [destination, *[x for x in destination.rglob('*') if x.is_dir() and not x.is_symlink()]]
    for directory in sorted(directories, key=lambda p: len(p.parts), reverse=True):
        directory.chmod(0o555)


def reserve_output(out):
    if not out.is_absolute() or out.parent != SELECTED or SELECTED.resolve(strict=True) != SELECTED or not re.fullmatch(r'offline-staging-[A-Za-z0-9_-]+', out.name):
        raise Reject('fresh immediate owned output required')
    try:
        out.mkdir(mode=0o700)
    except FileExistsError as error:
        raise Reject('fresh output already exists') from error


def child_environment(out):
    return {'HOME': os.environ['HOME'], 'TMPDIR': str(out / 'tmp'),
            'PATH': str(out / 'tools/node/bin') + ':/usr/bin:/bin', 'LANG': 'C'}


def sandbox_profile(out):
    node = out / 'tools/node/bin/node'
    writable = [out / name for name in ['cache', 'logs', 'tmp', 'home', 'fixture/node_modules']]
    for path in [out, node, *writable]:
        if path.resolve() != path:
            raise Reject('redirected boundary')
    return ('(version 1)(allow default)(deny network-outbound)'
            '(deny process-fork)(deny mach-lookup)'
            '(deny process-exec (require-not (literal ' + json.dumps(str(node.resolve())) + ')))'
            '(deny file-write* (require-all ' + ''.join(
                '(require-not (subpath ' + json.dumps(str(path.resolve())) + '))'
                for path in [*writable, Path('/dev')]) + '))')


def command_plan(out, archives):
    node = str(out / 'tools/node/bin/node')
    npm = str(out / 'tools/npm/bin/npm-cli.js')
    common = [f'--prefix={out / "fixture"}', f'--cache={out / "cache"}',
              f'--userconfig={out / "config/user-empty.conf"}',
              f'--globalconfig={out / "config/global-empty.conf"}',
              '--offline', '--ignore-scripts', '--no-audit', '--no-fund', '--no-update-notifier']
    commands = [('node-version', [node, '--version'], 30),
                ('npm-version', [node, npm, '--version', *common], 30)]
    for start in range(0, len(archives), 16):
        commands.append((f'cache-{start // 16 + 1:02}',
                         [node, npm, 'cache', 'add', *common, *map(str, archives[start:start + 16])], 90))
    commands.append(('offline-ci', [node, npm, 'ci', *common], 180))
    return commands


def tree_digest(root):
    records = []
    for path in sorted(root.rglob('*')):
        relative = str(path.relative_to(root))
        mode = stat.S_IMODE(path.lstat().st_mode)
        if path.is_symlink():
            records.append([relative, mode, 'link', os.readlink(path)])
        elif path.is_file():
            records.append([relative, mode, 'file', sha(path.read_bytes())])
        elif path.is_dir():
            records.append([relative, mode, 'directory'])
        else:
            raise Reject('unexpected tool member')
    return sha(json.dumps(records, separators=(',', ':')).encode())


def bounded_cleanup(process):
    result = {'reaped': False, 'cleanup_timed_out': False,
              'cleanup_timeout_seconds': 5, 'kill_error': None, 'cleanup_error': None}
    try:
        process.kill()  # Only the PID directly owned by this invocation.
    except ProcessLookupError:
        pass  # Exited between timeout and kill; still attempt the bounded reap.
    except BaseException as error:
        result['kill_error'] = type(error).__name__
    try:
        process.wait(timeout=5)
        result['reaped'] = True
    except subprocess.TimeoutExpired:
        result['cleanup_timed_out'] = True
    except BaseException as error:
        result['cleanup_error'] = type(error).__name__
    return result


def run_one(out, command):
    name, argv, budget = command
    log = out / 'logs'
    profile = sandbox_profile(out)
    write_json(log / f'{name}-launch-local.json', {'argv': argv, 'environment': child_environment(out), 'profile': profile, 'timeout_seconds': budget})
    stdout = log / f'{name}.stdout'
    stderr = log / f'{name}.stderr'
    process = None
    timed_out = False
    launch_error = None
    controller_failure = None
    cleanup = {'reaped': False, 'cleanup_timed_out': False,
               'cleanup_timeout_seconds': 5, 'kill_error': None, 'cleanup_error': None}
    with stdout.open('xb') as output, stderr.open('xb') as error:
        try:
            process = subprocess.Popen([str(SANDBOX), '-p', profile, *argv],
                                       cwd=out / 'fixture', env=child_environment(out),
                                       stdout=output, stderr=error, stdin=subprocess.DEVNULL)
        except OSError as failure:
            launch_error = type(failure).__name__
            (log / f'{name}-launch-error-local.txt').write_text(str(failure))
        else:
            try:
                process.wait(timeout=budget)
            except subprocess.TimeoutExpired:
                timed_out = True
                cleanup = bounded_cleanup(process)
            except BaseException as failure:
                controller_failure = failure
                cleanup = bounded_cleanup(process)
                (log / f'{name}-controller-error-local.txt').write_text(str(failure))
            else:
                cleanup['reaped'] = True
    code = process.returncode if process is not None else None
    result = {'name': name, 'pid': process.pid if process else None, 'exit_code': code,
              'timed_out': timed_out, 'launch_error': launch_error,
              'controller_error': type(controller_failure).__name__ if controller_failure else None,
              'timeout_seconds': budget, 'stdout_sha256': sha(stdout.read_bytes()),
              'stderr_sha256': sha(stderr.read_bytes()), 'stderr_bytes': stderr.stat().st_size}
    result.update(cleanup)
    result['ok'] = (code == 0 and not timed_out and launch_error is None
                    and controller_failure is None and not stderr.stat().st_size
                    and cleanup['reaped'] and not cleanup['cleanup_timed_out']
                    and cleanup['kill_error'] is None and cleanup['cleanup_error'] is None)
    if name in ['node-version', 'npm-version']:
        expected = b'v22.23.5' if name == 'node-version' else b'11.21.3'
        result['ok'] = result['ok'] and stdout.read_bytes().strip() == expected
    write_json(log / f'{name}-status.json', result)
    if controller_failure is not None:
        raise controller_failure
    return result


def run_sequence(out, commands, tools_digest):
    results = []
    for command in commands:
        check_all()
        if tree_digest(out / 'tools') != tools_digest:
            raise Reject('extracted tool drift')
        for filename in ['package.json', 'package-lock.json']:
            verify_file(out / 'fixture' / filename, PINS[PUBLIC / filename])
        result = run_one(out, command)
        results.append(result)
        write_json(out / 'commands-summary.json', results)
        check_all()
        if tree_digest(out / 'tools') != tools_digest:
            raise Reject('extracted tool drift')
        for filename in ['package.json', 'package-lock.json']:
            verify_file(out / 'fixture' / filename, PINS[PUBLIC / filename])
        if not result['ok']:
            raise Reject('command failed; no retry')
    return results


def platform_mismatch(entry):
    for key, actual in [('os', 'darwin'), ('cpu', 'x64')]:
        values = entry.get(key, [])
        if isinstance(values, str):
            values = [values]
        positives = [value for value in values if not value.startswith('!')]
        if '!' + actual in values or (positives and actual not in positives and 'any' not in positives):
            return key
    return None


def installed_inventory(out):
    lock = json.loads((out / 'fixture/package-lock.json').read_bytes())['packages']
    actual = {}
    fixture = out / 'fixture'

    def visit(directory):
        if not directory.exists():
            return
        if directory.is_symlink():
            raise Reject('redirected node_modules')
        for child in sorted(directory.iterdir()):
            if child.name.startswith('.'):
                continue
            if child.name.startswith('@'):
                if child.is_symlink():
                    raise Reject('redirected scope')
                children = sorted(child.iterdir())
            else:
                children = [child]
            for package in children:
                if package.is_symlink() or not package.is_dir():
                    raise Reject('unexpected installed package path')
                data = json.loads((package / 'package.json').read_bytes())
                actual[str(package.relative_to(fixture))] = {'name': data.get('name'), 'version': data.get('version'), 'package_json_sha256': sha((package / 'package.json').read_bytes())}
                visit(package / 'node_modules')

    visit(fixture / 'node_modules')
    hidden = json.loads((fixture / 'node_modules/.package-lock.json').read_bytes())['packages']
    omitted = []
    for key, entry in lock.items():
        if not key:
            continue
        expected_name = entry.get('name', key.rsplit('node_modules/', 1)[-1])
        if key not in actual:
            reason = platform_mismatch(entry)
            if not entry.get('optional') or not reason:
                raise Reject('unexplained installed omission')
            omitted.append({'name': expected_name, 'version': entry['version'], 'reason': reason})
            continue
        if actual[key]['name'] != expected_name or actual[key]['version'] != entry['version']:
            raise Reject('installed name or version mismatch')
        if any(hidden.get(key, {}).get(field) != entry.get(field) for field in ['version', 'resolved', 'integrity']):
            raise Reject('installed lock identity mismatch')
        actual[key].update({field: entry[field] for field in ['resolved', 'integrity']})
    if set(actual) - set(lock) or set(hidden) - set(lock):
        raise Reject('unexpected installed package')
    write_json(out / 'installed-inventory-local.json', {'packages': actual, 'platform_optional_omissions': omitted})
    return {'installed_count': len(actual), 'platform_optional_omissions': omitted, 'inventory_sha256': sha((out / 'installed-inventory-local.json').read_bytes())}


def preflight():
    archives = check_all()
    node_members = member_plan(NODE, 0)
    npm_members = member_plan(NPM, 1)
    return {'input_count': len(PINS) + len(archives), 'public_archive_count': len(archives),
            'node_members': len(node_members), 'npm_members': len(npm_members),
            'extracted': False, 'payload_executed': False,
            'pins': [{'name': path.name, 'sha256': digest} for path, digest in PINS.items()]}


def run(out):
    reserve_output(out)
    parent_environment = dict(os.environ)
    summary = {'status': 'STOP', 'payload_execution_attempted': False, 'started_utc': datetime.now(timezone.utc).isoformat()}
    try:
        for name in ['tools', 'fixture', 'cache', 'logs', 'tmp', 'home', 'config']:
            (out / name).mkdir()
        (out / 'fixture/node_modules').mkdir()
        write_json(out / 'preflight.json', preflight())
        for name in ['user-empty.conf', 'global-empty.conf']:
            path = out / 'config' / name
            path.write_bytes(b'')
            path.chmod(0o444)
        unpack(NODE, out / 'tools/node', 0)
        unpack(NPM, out / 'tools/npm', 1)
        verify_file(out / 'tools/node/bin/node', NODE_BIN_SHA)
        verify_file(out / 'tools/npm/bin/npm-cli.js', NPM_CLI_SHA)
        for filename in ['package.json', 'package-lock.json']:
            destination = out / 'fixture' / filename
            destination.write_bytes(verify_file(PUBLIC / filename, PINS[PUBLIC / filename]))
            destination.chmod(0o444)
        tools_digest = tree_digest(out / 'tools')
        summary['tools_sha256'] = tools_digest
        archives = check_all()
        summary['payload_execution_attempted'] = True
        results = run_sequence(out, command_plan(out, archives), tools_digest)
        summary.update(installed_inventory(out))
        summary.update(status='PASS-staging-only', command_count=len(results))
    except BaseException as error:
        summary['error_type'] = type(error).__name__
        (out / 'failure-local.txt').write_text(str(error))
    finally:
        try:
            check_all()
            summary['original_inputs_unchanged'] = True
        except BaseException as error:
            summary.update(status='STOP', original_inputs_unchanged=False, postcheck_error_type=type(error).__name__)
        summary['parent_environment_unchanged'] = parent_environment == dict(os.environ)
        if not summary['parent_environment_unchanged']:
            summary['status'] = 'STOP'
        write_json(out / 'summary.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--inputs', required=True, type=Path)
    parser.add_argument('--reviewed-sandbox-sha256', required=True)
    args = parser.parse_args()
    configure(args.inputs, args.reviewed_sandbox_sha256)
    summary = run(args.out)
    print(json.dumps(summary))
    return 0 if summary['status'] == 'PASS-staging-only' else 1


if __name__ == '__main__':
    raise SystemExit(main())
