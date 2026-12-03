"""Read/hash the fixed OS/Xcode helpers used by the reviewed iOS recipes.

This is observation only. Installed Apple tool provenance retains SPEC-0052's
host boundary; this inventory does not demand universal OS source equivalence.
No executable, wrapper, compiler, first-launch setup or simulator is invoked.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import stat

XCODE = Path('/Applications/Xcode_26.5.app/Contents/Developer')
CORE_SIMULATOR = Path('/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A')
TOOLS = {
    'sandbox': Path('/usr/bin/sandbox-exec'), 'command': Path('/usr/bin/command'),
    'tr': Path('/usr/bin/tr'), 'rsync': Path('/usr/bin/rsync'),
    'sysctl': Path('/usr/sbin/sysctl'),
    'git': XCODE / 'usr/bin/git', 'git_upload_pack': XCODE / 'usr/libexec/git-core/git-upload-pack',
    'tar': Path('/usr/bin/tar'), 'curl': Path('/usr/bin/curl'),
    'bash': Path('/bin/bash'), 'sh': Path('/bin/sh'), 'env': Path('/usr/bin/env'),
    'find': Path('/usr/bin/find'), 'head': Path('/usr/bin/head'), 'basename': Path('/usr/bin/basename'),
    'mkdir': Path('/bin/mkdir'), 'mv': Path('/bin/mv'), 'cp': Path('/bin/cp'), 'rm': Path('/bin/rm'),
    'xcodebuild': XCODE / 'usr/bin/xcodebuild',
    'clang': XCODE / 'Toolchains/XcodeDefault.xctoolchain/usr/bin/clang',
    'swiftc': XCODE / 'Toolchains/XcodeDefault.xctoolchain/usr/bin/swiftc',
    'simctl_wrapper': XCODE / 'usr/bin/simctl',
    'simctl': CORE_SIMULATOR / 'Resources/bin/simctl',
    'plistbuddy': Path('/usr/libexec/PlistBuddy'),
}
# Only the already observed aliases may change the selected pathname.
CANONICAL = set(TOOLS.values()) | {Path('/usr/bin/bsdtar'), XCODE / 'Toolchains/XcodeDefault.xctoolchain/usr/bin/swift-frontend'}


def require(value, problem):
    if not value: raise ValueError(problem)


def identity(row):
    return row.st_dev, row.st_ino, row.st_mode, row.st_size, row.st_mtime_ns, row.st_ctime_ns


def hash_file(path):
    value, size = hashlib.sha256(), 0
    with path.open('rb') as stream:
        before, named_before = os.fstat(stream.fileno()), path.lstat()
        require(stat.S_ISREG(before.st_mode) and before.st_size <= 2 * 1024**3, 'tool-file-type-or-size')
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block); size += len(block)
            require(size <= before.st_size, 'file-changed')
        after, named_after = os.fstat(stream.fileno()), path.lstat()
    require(identity(before) == identity(after) == identity(named_before) == identity(named_after)
            and size == before.st_size, 'file-changed')
    return {'sha256': value.hexdigest(), 'bytes': size}


def inventory():
    result = {'tools_complete': True, 'tools': {}}
    for label, selected in TOOLS.items():
        row = {'present': False}
        try:
            canonical = selected.resolve(strict=True)
            require(canonical in CANONICAL, 'unlisted-tool-target')
            row.update(hash_file(canonical), present=True, canonical=str(canonical))
        except (OSError, ValueError) as error:
            row['error_type'] = type(error).__name__; result['tools_complete'] = False
        result['tools'][label] = row
    return result


def shared(value):
    return {'tools_complete': value['tools_complete'], 'tools': {
        label: {key: row[key] for key in ['present', 'sha256', 'bytes', 'error_type'] if key in row}
        for label, row in value['tools'].items()}}


def simulator_setup_facts():
    # The reviewed wrapper may run global first-launch setup on mismatch. Read
    # its actual version check and installed metadata; never execute that branch.
    from rn_ios_host import read
    wrapper = TOOLS['simctl_wrapper'].resolve(strict=True)
    metadata = (CORE_SIMULATOR / 'Resources/Info.plist').resolve(strict=True)
    require(wrapper in CANONICAL and metadata == CORE_SIMULATOR / 'Resources/Info.plist', 'simulator-metadata-location')
    raw, info = read(wrapper), read(metadata)
    matches = re.findall(rb'^EXPECTED_VERSION="([0-9.]{1,32})"$', raw, re.M)
    version = plistlib.loads(info).get('CFBundleVersion')
    expected = matches[0].decode('ascii') if len(matches) == 1 else None
    installed = version if isinstance(version, str) and re.fullmatch(r'[0-9.]{1,32}', version) else None
    matched = expected is not None and installed is not None and expected == installed
    return {'wrapper_sha256': hashlib.sha256(raw).hexdigest(),
            'metadata_sha256': hashlib.sha256(info).hexdigest(), 'metadata_bytes': len(info),
            'expected_version': expected, 'installed_version': installed,
            'installed_version_matches_wrapper': matched, 'first_launch_executed': False}


# Dated user authorization is only for this exact observed pair and installed bytes.
COMPATIBILITY_TEST_AUTHORIZATION = {'state': 'compatibility-test-authorized',
 'authorized_on': '2026-12-03',
 'scope': 'exact-1051.54-wrapper-1051.55-installed-compatibility-test'}
COMPATIBILITY_TEST_FACTS = {'expected_version': '1051.54',
 'first_launch_executed': False,
 'installed_version': '1051.55',
 'installed_version_matches_wrapper': False,
 'metadata_bytes': 874,
 'metadata_sha256': 'd3c289f5476c94b1c089c757ca704c676c2e03cf6b649160de643f42b7257ded',
 'wrapper_sha256': '52b0b0e1d558df72146de39aa365df14d355fe07f6aac4e2ac7223d2d769ba8e'}
COMPATIBILITY_TEST_TOOLS = {'simctl': {'bytes': 1460336,
            'present': True,
            'sha256': '1c780d45d0ac9e6f1daff53e3c17ca8408602c58e3fc6d555d453d5b1af1b224'},
 'simctl_wrapper': {'bytes': 729,
                    'present': True,
                    'sha256': '52b0b0e1d558df72146de39aa365df14d355fe07f6aac4e2ac7223d2d769ba8e'},
 'xcodebuild': {'bytes': 182752,
                'present': True,
                'sha256': '7521e30043289fafe6db5d4759e7b9014525887a4aff601c1b740877402fd06c'}}


def setup_compatibility(facts, observed_tools):
    if facts.get('installed_version_matches_wrapper') is True:
        return 'version-match'
    if facts != COMPATIBILITY_TEST_FACTS or observed_tools.get('tools_complete') is not True:
        return 'blocked'
    observed = observed_tools.get('tools', {})
    for label, expected in COMPATIBILITY_TEST_TOOLS.items():
        row = observed.get(label, {})
        if ({key: row.get(key) for key in ['present', 'bytes', 'sha256']} != expected
                or row.get('error_type') is not None):
            return 'blocked'
    return 'compatibility-test-authorized'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    out = parser.parse_args().out
    require(out.is_absolute() and out.parent.resolve(strict=True) == out.parent and not out.is_symlink(), 'fresh-canonical-output')
    harness = os.environ.get('GITHUB_SHA', '')
    require(re.fullmatch('[0-9a-f]{40}', harness), 'harness-commit')
    parent = dict(os.environ)
    out.mkdir(mode=0o700)
    result = inventory()
    public = shared(result)
    try:
        public['simulator_setup'] = simulator_setup_facts()
    except (OSError, ValueError, UnicodeError) as error:
        public['simulator_setup'] = {'observed': False, 'error_type': type(error).__name__}
        public['tools_complete'] = False
    public.update(format=1, purpose='inert-fixed-hosted-tool-identities', activation_reviewed=False,
                  runtime_acceptance=False, harness_commit=harness, candidate_run_id=47016492367,
                  candidate_commit='874dce5c265363d1dcd8b9088d12209fc292b153',
                  observer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  parent_environment_unchanged=parent == dict(os.environ))
    (out / 'tool-identities-local.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    (out / 'hosted-helper-identities.json').write_text(json.dumps(public, indent=2, sort_keys=True) + '\n')
    return 0 if public['tools_complete'] else 1


if __name__ == '__main__': raise SystemExit(main())
