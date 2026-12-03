"""Manual tiny local-package Xcode diagnostic, never platform acceptance.

No import-time activation. Reuse the ordinary recipe's selected tool checks,
cache boundary, sandbox and finite process supervisor. Raw data stays job-local.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess

import rn_ios_host_tools as host_tools
import rn_ios_run as recipe
import rn_ios_xcode_setup as setup_recipe
import rn_ios_xcode_payload as payload
from rn_ios_process import cleanup, record, require, run_phase, write

BASENAME = 'hoyadb-rn-ios-xcode-diagnostic'
REVIEWED_SHA256 = '8a624d6adbfaac8812e24dbf5d0a96b5dcbb8019b34160fe1ef6806e6f0a0bcd'
FIXTURE = Path(__file__).with_suffix('')
XCRUN = Path('/usr/bin/xcrun')
XCRUN_SIZE_LIMIT = 16 * 1024 * 1024
FIXTURE_FILES = ('ShortProbe/App.swift', 'LocalProbe/Package.swift',
                 'LocalProbe/Sources/ProbeValue/ProbeValue.swift',
                 'ShortProbe.xcodeproj/project.pbxproj',
                 'ShortProbe.xcodeproj/xcshareddata/xcschemes/ShortProbe.xcscheme',
                 'swiftpm-path-sources.json')
# Public SwiftPM FileSystem+Extensions.swift and Workspace+Configuration.swift,
# bound in the fixture's source record. No XDG override is inherited.
PATH_CATEGORIES = {
    'swiftpm-user-configuration': ('Library/org.swift.swiftpm/configuration', '.swiftpm/configuration'),
    'swiftpm-user-security': ('Library/org.swift.swiftpm/security', '.swiftpm/security'),
    'swiftpm-user-cache': ('Library/Caches/org.swift.swiftpm', '.swiftpm/cache'),
    'swiftpm-user-repositories': ('Library/Caches/org.swift.swiftpm/repositories', '.swiftpm/cache/repositories'),
}
ROOT_PATH_CATEGORIES = {'swiftpm-dot-root': '.swiftpm',
                        'swiftpm-library-root': 'Library/org.swift.swiftpm'}
STAGES = {'host-verification', 'fixture-preparation', 'cache-boundary', 'build', 'post-verification'}


def environment(root, parent):
    require(type(parent.get('HOME')) is str and bool(parent['HOME']), 'unchanged HOME required')
    return {'HOME': parent['HOME'], 'TMPDIR': str(root / 'tmp'), 'LANG': 'en_US.UTF-8',
            'LC_ALL': 'en_US.UTF-8', 'DEVELOPER_DIR': str(recipe.XCODE),
            'PATH': ':'.join(map(str, [recipe.XCODE / 'usr/bin', '/usr/bin', '/bin', '/usr/sbin', '/sbin']))}


def plan(root, project, env, boundary):
    for name in ['derived', 'packages', 'package-cache', 'clang', 'swift', 'cache-root']:
        (root / name).mkdir()
    output = root / 'derived/Build/Products/Debug-iphonesimulator/ShortProbe.app'
    argv = [recipe.XCODE / 'usr/bin/xcodebuild', '-project', project / 'ShortProbe.xcodeproj',
            '-scheme', 'ShortProbe', '-configuration', 'Debug', '-destination', 'generic/platform=iOS Simulator',
            '-derivedDataPath', root / 'derived', '-clonedSourcePackagesDirPath', root / 'packages',
            '-packageCachePath', root / 'package-cache', '-disableAutomaticPackageResolution', '-skipPackageUpdates',
            '-disablePackageRepositoryCache', '-jobs', '2', '-resultBundlePath', root / 'build.xcresult',
            'ARCHS=x86_64', 'ONLY_ACTIVE_ARCH=YES', 'CODE_SIGNING_ALLOWED=NO', 'CODE_SIGNING_REQUIRED=NO',
            'CLANG_MODULE_CACHE_PATH=' + str(root / 'clang'), 'SWIFT_MODULECACHE_PATH=' + str(root / 'swift'),
            'CACHE_ROOT=' + str(root / 'cache-root'), 'build']
    policy = recipe.profile(
        [path.resolve(strict=True) for name, path in host_tools.TOOLS.items() if name not in ['simctl', 'simctl_wrapper']],
        [*[root / name for name in ['derived', 'packages', 'package-cache', 'clang', 'swift', 'cache-root',
                                   'build.xcresult', 'tmp', 'logs']],
         project, boundary['default_temp'], boundary['manifest_cache']], Path(env['HOME']), recipe.RUBY, xcode=True)
    # ManifestLoader consumes this cache override before app build settings.
    env = {**env, 'SWIFTPM_MODULECACHE_OVERRIDE': str(root / 'swift')}
    return recipe.command(root, 'xcode-probe', argv, project, env, policy, 300,
                          outputs=[output / name for name in ['ShortProbe', 'Info.plist']])


def classify_paths(raw, home):
    result = {}
    for label, paths in PATH_CATEGORIES.items():
        # Absolute path tokens only: no URL, another home or prefix lookalike.
        result[label] = any(re.search(rb'(?<![A-Za-z0-9_./:%+~-])' + re.escape(str(home / path).encode())
                           + rb'(?=$|[/\s\x22\x27<>):,\]])', raw) is not None for path in paths)
    for label, path in ROOT_PATH_CATEGORIES.items():
        result[label] = re.search(rb'(?<![A-Za-z0-9_./:%+~-])' + re.escape(str(home / path).encode())
            + rb'(?=$|[\s\x22\x27`<>):,\]])', raw) is not None
    return result


def public_stream(value):
    source = value if type(value) is dict else {}
    result = recipe.public_xcode_stream(source)
    for label in [*PATH_CATEGORIES, *ROOT_PATH_CATEGORIES]:
        item = source.get(label)
        result[label] = item if result['status'] == 'observed' and type(item) is bool else None
    result['payload'] = payload.sanitize(source.get('payload')) if result['status'] == 'observed' else payload.unknown()
    return result


def observe_xcrun():
    """Read one fixed installed helper; never execute it or alter its policy."""
    try:
        before = XCRUN.lstat()
        require(XCRUN.resolve(strict=True) == XCRUN and stat.S_ISREG(before.st_mode)
                and 0 < before.st_size <= XCRUN_SIZE_LIMIT, 'fixed xcrun file required')
        return {'status': 'observed', **host_tools.hash_file(XCRUN), 'error_type': None}
    except Exception as error:
        return {'status': 'unknown', 'bytes': None, 'sha256': None,
                'error_type': type(error).__name__ if type(error).__name__ in recipe.DIAGNOSTIC_ERRORS else None}


def public_xcrun_identity(value):
    value = value if type(value) is dict else {}
    error = value.get('error_type')
    result = {'status': 'unknown', 'bytes': None, 'sha256': None, 'prepost_equal': None,
              'error_type': error if type(error) is str and error in recipe.DIAGNOSTIC_ERRORS else None}
    if value.get('status') == 'unknown' and value.get('prepost_equal') is False:
        result['prepost_equal'] = False
    size, digest = value.get('bytes'), value.get('sha256')
    if (value.get('status') == 'observed' and value.get('prepost_equal') is True
            and error is None and type(size) is int and 0 < size <= XCRUN_SIZE_LIMIT
            and type(digest) is str and re.fullmatch('[0-9a-f]{64}', digest)):
        result.update(status='observed', bytes=size, sha256=digest, prepost_equal=True)
    return result


def xcrun_identity(before, after):
    def valid(value):
        return (type(value) is dict and value.get('status') == 'observed' and value.get('error_type') is None
            and type(value.get('bytes')) is int and 0 < value['bytes'] <= XCRUN_SIZE_LIMIT
            and type(value.get('sha256')) is str and re.fullmatch('[0-9a-f]{64}', value['sha256']))
    if valid(before) and valid(after):
        if all(before[key] == after[key] for key in ['bytes', 'sha256']):
            return public_xcrun_identity({**before, 'prepost_equal': True})
        return public_xcrun_identity({'status': 'unknown', 'prepost_equal': False, 'error_type': 'ValueError'})
    return public_xcrun_identity({'error_type': after.get('error_type')} if type(after) is dict else {})


def diagnostic_roots(root, project, home, boundary):
    # Only existing configured locations, never a path learned from log text.
    return {'owned-project': project, **{'owned-' + name: root / name for name in
        ['derived', 'packages', 'package-cache', 'clang', 'swift', 'cache-root', 'tmp']},
        'owned-result-bundle': root / 'build.xcresult', 'owned-output-other': root,
        'darwin-temp': boundary['default_temp'], 'swiftpm-manifest-cache': boundary['manifest_cache'],
        'swiftpm-cache': home / 'Library/Caches/org.swift.swiftpm',
        'swiftpm-configuration': home / 'Library/org.swift.swiftpm/configuration',
        'swiftpm-security': home / 'Library/org.swift.swiftpm/security',
        'swiftpm-dot-root': home / '.swiftpm', 'swiftpm-library-root': home / 'Library/org.swift.swiftpm',
        'home-other': home, 'xcode-toolchain': recipe.XCODE / 'Toolchains',
        'xcode-installation': recipe.XCODE, 'system-library': Path('/System/Library'),
        'system-usr': Path('/usr'), 'host-library': Path('/Library'), 'xcrun-helper': XCRUN, 'sandbox-helper': Path('/usr/bin/sandbox-exec')}


def diagnostics(command, phase, home, *, roots=None):
    result = recipe.xcode_diagnostic(command, phase)
    for name in ['stdout', 'stderr']:
        try:
            path = Path(command[name]); before = record(path)
            with path.open('rb') as stream:
                raw = stream.read(recipe.XCODE_SCAN_LIMIT)
            require(record(path) == before and len(raw) == min(before['bytes'], recipe.XCODE_SCAN_LIMIT)
                    and all(result[name].get(key) == value for key, value in before.items()), 'diagnostic log drift')
            result[name].update(classify_paths(raw, home))
            result[name]['payload'] = payload.analyze(raw, roots or {})
        except (Exception, KeyboardInterrupt) as error:
            result[name] = {'error_type': type(error).__name__}
        result[name] = public_stream(result[name])
    return result


def public_result(value):
    value = value if type(value) is dict else {}
    boolean = lambda item: item if type(item) is bool else None
    phase = recipe.container_phase_facts(0, value.get('phase'))
    phase = {key: item for key, item in phase.items() if key not in ['phase', 'phase_index']}
    digest = value.get('harness_commit')
    error = value.get('error_type')
    result = {'format': 1, 'purpose': 'tiny-local-package-xcode-diagnostic',
              'runtime_acceptance': False, 'publication_acceptance': False,
              'diagnostic_complete': value.get('diagnostic_complete') is True and phase.get('ok') is True
                  and phase.get('exit') == 0 and phase.get('pid') is not None
                  and phase.get('timed_out') is False and phase.get('cleanup_complete') is True
                  and value.get('source_unchanged') is True and value.get('parent_environment_unchanged') is True,
              'harness_commit': digest if type(digest) is str and re.fullmatch('[0-9a-f]{40}', digest) else None,
              'stage': value.get('stage') if type(value.get('stage')) is str and value['stage'] in STAGES else 'unknown',
              'error_type': error if type(error) is str and error in recipe.DIAGNOSTIC_ERRORS else None,
              'source_unchanged': boolean(value.get('source_unchanged')),
              'parent_environment_unchanged': boolean(value.get('parent_environment_unchanged')), 'phase': phase,
              'xcrun_identity': public_xcrun_identity(value.get('xcrun_identity'))}
    source = value.get('xcode_diagnostic')
    source = source if type(source) is dict else {}
    error = source.get('verification_error_type')
    result['xcode_diagnostic'] = {'verification_error_type': error if type(error) is str
        and error in recipe.DIAGNOSTIC_ERRORS else None,
        **{name: public_stream(source.get(name)) for name in ['stdout', 'stderr']}}
    return result


def console_rows(value):
    public = public_result(value)
    rows = [{'kind': 'short-xcode-summary', **{key: public[key] for key in [
        'stage', 'diagnostic_complete', 'runtime_acceptance', 'publication_acceptance', 'error_type',
        'source_unchanged', 'parent_environment_unchanged']}, **public['phase'],
        **{'xcrun_' + key: item for key, item in public['xcrun_identity'].items()}},
        *[{'kind': 'short-xcode-log', 'stream': name,
           **{key: item for key, item in public['xcode_diagnostic'][name].items() if key != 'payload'},
           'payload_status': public['xcode_diagnostic'][name]['payload']['status'],
           'payload_line_count': public['xcode_diagnostic'][name]['payload']['line_count'],
           'payload_rows_truncated': public['xcode_diagnostic'][name]['payload']['rows_truncated']}
          for name in ['stdout', 'stderr']]]
    for name in ['stdout', 'stderr']:
        rows.extend(payload.console_rows(public['xcode_diagnostic'][name]['payload'], name))
    return rows


def verify_host(expected, setup):
    require(setup.get('setup', {}).get('setup_complete') is True, 'fresh setup incomplete')
    recipe.reviewed_setup_compatibility(expected)
    recipe.same_tools(expected, host_tools.shared(host_tools.inventory()))
    recipe.same_setup(expected['simulator_setup'], host_tools.simulator_setup_facts(), expected)
    require(all(hashlib.sha256(recipe.rn_ios_host.read(Path(path))).hexdigest() == sha
                for path, sha in recipe.METADATA.items()),
            'reviewed OS/Xcode/SDK metadata differs')
    return recipe.providers()


def source_records():
    files = [*Path(__file__).parent.glob('rn_ios*.py'),
             Path(__file__).with_name('rn_ios_hosted_reviewed_tools.json'),
             *[FIXTURE / name for name in FIXTURE_FILES]]
    require(set(FIXTURE_FILES) == {str(path.relative_to(FIXTURE)) for path in FIXTURE.rglob('*') if path.is_file()},
            'unexpected fixture input')
    return {str(path): record(path) for path in files}


def run(args):
    root = args.out; parent = dict(os.environ)
    recipe.hosted_guard(root)
    require(args.diagnostic and root.name == BASENAME and os.environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and os.environ.get('GITHUB_REF') == 'refs/heads/codex/rn-ios-hosted-20261203', 'manual diagnostic only')
    root.mkdir(mode=0o700); (root / 'logs').mkdir(); (root / 'tmp').mkdir()
    result = {'harness_commit': os.environ['GITHUB_SHA'], 'diagnostic_complete': False, 'stage': 'host-verification'}
    before = xcrun_before = None
    try:
        expected_path = Path(__file__).with_name('rn_ios_hosted_reviewed_tools.json')
        require(record(expected_path)['sha256'] == REVIEWED_SHA256, 'independent reviewed tool pin')
        expected = setup_recipe.load(expected_path)
        setup_path = root.parent / setup_recipe.BASENAME / 'hosted-xcode-setup.json'
        setup = setup_recipe.load(setup_path); setup_pin = record(setup_path)
        providers = verify_host(expected, setup)
        xcrun_before = observe_xcrun()
        before = source_records()
        result['stage'] = 'fixture-preparation'
        project = root / 'project'; shutil.copytree(FIXTURE, project, symlinks=False)
        fixture_pins = {name: record(project / name) for name in FIXTURE_FILES}
        require(fixture_pins == {name: before[str(FIXTURE / name)] for name in FIXTURE_FILES}, 'fixture copy differs')
        def integrity():
            require(source_records() == before and record(setup_path) == setup_pin, 'diagnostic input drift')
            require(verify_host(expected, setup) == providers, 'provider drift')
            require({name: record(project / name) for name in FIXTURE_FILES} == fixture_pins, 'fixture source drift')
            return {'source': before, 'fixture': fixture_pins, 'setup': setup_pin, 'providers': providers}
        result['stage'] = 'cache-boundary'
        boundary = recipe.cache_boundary(Path(parent['HOME']))
        env = environment(root, parent)
        c = plan(root, project, env, boundary)
        result['stage'] = 'build'
        phase = run_phase('xcode-probe', {'output_root': str(root), 'commands': {'xcode-probe': c}},
                          integrity=integrity, cleanup=cleanup, popen=subprocess.Popen)
        # Retain known phase and stream facts even when expected outputs are missing.
        result['phase'] = {**phase, 'cleanup_complete': phase.get('cleanup') is not None
                            and not phase['cleanup']['cleanup_incomplete']}
        result['xcode_diagnostic'] = diagnostics(c, phase, Path(parent['HOME']),
            roots=diagnostic_roots(root, project, Path(parent['HOME']), boundary))
        result['stage'] = 'post-verification'
        integrity()
        result['source_unchanged'] = True
        result['diagnostic_complete'] = phase['ok']
    except (Exception, KeyboardInterrupt) as error:
        result['error_type'] = type(error).__name__
    finally:
        if xcrun_before is not None:
            try:
                result['xcrun_identity'] = xcrun_identity(xcrun_before, observe_xcrun())
            except KeyboardInterrupt:
                result['xcrun_identity'] = public_xcrun_identity({'error_type': 'KeyboardInterrupt'})
                result.update(error_type='KeyboardInterrupt', diagnostic_complete=False)
        result['parent_environment_unchanged'] = parent == dict(os.environ)
        if before is not None:
            try:
                result['source_unchanged'] = source_records() == before and result.get('source_unchanged') is True
            except (OSError, ValueError):
                result['source_unchanged'] = False
        write(root / 'diagnostic-local.json', result)
        write(root / 'diagnostic.json', public_result(result))
    return 0 if public_result(result)['diagnostic_complete'] else 1


def retain(out):
    recipe.hosted_guard(out)
    require(out.name == BASENAME, 'fixed diagnostic root')
    source = out / 'diagnostic.json'
    try:
        value = setup_recipe.load(source)
    except (OSError, ValueError):
        value = {}
    public = public_result(value)
    for row in console_rows(public):
        print('RN_IOS_XCODE_DIAGNOSTIC ' + json.dumps(row, sort_keys=True), flush=True)
    destination = out.parent / 'hoyadb-rn-ios-xcode-public'; destination.mkdir(mode=0o700)
    write(destination / 'diagnostic.json', public)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    execute = sub.add_parser('run'); execute.add_argument('--diagnostic', action='store_true')
    execute.add_argument('--out', type=Path, required=True)
    save = sub.add_parser('retain'); save.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    return run(args) if args.operation == 'run' else retain(args.out)


if __name__ == '__main__':
    raise SystemExit(main())
