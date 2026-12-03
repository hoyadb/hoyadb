"""Fixed official candidate metadata and data-only ZIP extraction.

No network, extraction or payload action occurs during import. The workflow
uses its existing pinned artifact action for the two fixed raw ZIP downloads;
this module validates API identity and complete bytes before local extraction.
"""
import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import stat
import time
import urllib.request
import zipfile

import rn_ios
from rn_ios_process import record, require
from rn_ios_run import ARTIFACT_SHA, check_downloads

API_ROOT = 'https://api.github.com/repos/hoyadb/hoyadb/'
API_PATHS = ('actions/runs/47016492367', 'actions/artifacts/15679462634', 'actions/artifacts/15678400173')
MAX_METADATA = 2 * 1024**2
CHECKED = {'javascript': {'members': ['SHA256SUMS',
                            'SOURCE_REVISION',
                            'hoyadb-client-0.1.0.tgz',
                            'hoyadb-testing-0.1.0.tgz'],
                'uncompressed_bytes': 1741043,
                'zip_bytes': 1737396,
                'zip_sha256': '6b19f2429b89fc00152018d104af39e2d2bc2a453228c9817c839323a8d7fde6'},
 'native': {'members': ['Package.swift',
                        'SHA256SUMS',
                        'SOURCE_REVISION',
                        'candidate.json',
                        'central/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0-javadoc.jar',
                        'central/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0-notices.zip',
                        'central/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0-sources.jar',
                        'central/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0.aar',
                        'central/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0.pom',
                        'maven/certificate.json',
                        'maven/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0-notices.zip',
                        'maven/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0-notices.zip.sha256',
                        'maven/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0-sources.jar',
                        'maven/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0-sources.jar.sha256',
                        'maven/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0.aar',
                        'maven/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0.aar.sha256',
                        'maven/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0.pom',
                        'maven/dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0.pom.sha256',
                        'native/APPLE_PARENT_SHA256',
                        'native/HoyaNative.xcframework.zip',
                        'native/native-build.json',
                        'native/rn-pack.json',
                        'npm/hoyadb-react-native-0.1.0.tgz',
                        'release-candidate.json'],
            'uncompressed_bytes': 111250199,
            'zip_bytes': 110326801,
            'zip_sha256': 'b87fb0b39ce2d3dbc68b73b398cc06f7fbe575ee877f6361aa39cd3cf14f1e5d'}}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        # Never construct a second authenticated request to a Location target.
        raise ValueError('unexpected API redirect')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate metadata key')
        result[key] = value
    return result


def _decode(raw):
    def finite(text):
        value = float(text)
        require(math.isfinite(value), 'nonfinite metadata value')
        return value

    def invalid(_value):
        raise ValueError('nonfinite metadata value')

    return json.loads(raw, object_pairs_hook=_unique, parse_float=finite, parse_constant=invalid)


def read_api(endpoint, token, *, opener=None, clock=time.monotonic):
    """Three fixed GETs only; 30s socket timeout and 60s checked read budget."""
    require(endpoint in API_PATHS, 'unlisted API endpoint')
    require(type(token) is str and token and not any(ord(ch) < 33 or ord(ch) > 126 for ch in token), 'API credential required')
    url = API_ROOT + endpoint
    request = urllib.request.Request(url, headers={'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28', 'Authorization': 'Bearer ' + token})
    if opener is None:
        opener = urllib.request.build_opener(NoRedirect())
    deadline, raw = clock() + 60, bytearray()
    with opener.open(request, timeout=30) as response:
        require(response.status == 200 and response.geturl() == url, 'unexpected API response')
        while True:
            require(clock() < deadline, 'metadata read budget')
            block = response.read(65536)
            require(clock() < deadline, 'metadata read budget')
            if not block:
                break
            raw.extend(block)
            require(len(raw) <= MAX_METADATA, 'metadata byte limit')
    value = _decode(bytes(raw))
    require(type(value) is dict, 'metadata object required')
    return value


def validate_metadata(run, rows):
    # The proof and source inventories are not available before download.
    # Mirror only rn_ios.check_candidate's trusted-run portion here; the full
    # pinned proof/source/artifact guard remains required by the consumer CLI.
    require(type(run) is dict and type(run.get('repository')) is dict
            and type(run.get('head_repository')) is dict, 'candidate run shape')
    require(type(run.get('id')) is int and run['id'] == rn_ios.CANDIDATE_RUN
        and run.get('head_sha') == rn_ios.CANDIDATE_COMMIT
        and run.get('status') == 'completed' and run.get('conclusion') == 'success'
        and run.get('event') == 'workflow_dispatch' and run.get('head_branch') == 'main'
        and run.get('path') == rn_ios.WORKFLOW
        and run['repository'].get('full_name') == rn_ios.REPOSITORY
        and run['head_repository'].get('full_name') == rn_ios.REPOSITORY,
        'exact successful official candidate required')
    require(type(rows) is list and all(type(row) is dict and type(row.get('workflow_run')) is dict for row in rows), 'artifact metadata shape')
    check_downloads(rows)
    require(tuple(row['id'] for row in rows) == tuple(int(path.rsplit('/', 1)[1]) for path in API_PATHS[1:]),
            'artifact response does not match requested endpoint')
    return True


def _fresh(path):
    require(path.is_absolute() and path.parent.is_dir()
        and path.parent.resolve(strict=True) == path.parent
        and not path.exists() and not path.is_symlink(), 'fresh canonical output required')


def prepare_metadata(root, token, *, opener=None):
    root = Path(root)
    _fresh(root)  # Existing output is rejected before any authenticated call.
    values = [read_api(endpoint, token, opener=opener) for endpoint in API_PATHS]
    run, rows = values[0], values[1:]
    validate_metadata(run, rows)
    root.mkdir(mode=0o700)
    for name, value in [('candidate-run.json', run), ('candidate-artifacts.json', rows)]:
        with (root / name).open('x') as stream:
            stream.write(json.dumps(value, sort_keys=True, indent=2) + '\n')
    incoming = root / 'incoming'
    incoming.mkdir(mode=0o700)
    for name in CHECKED:
        (incoming / name).mkdir(mode=0o700)
    return {'metadata_complete': True, 'candidate_run_id': rn_ios.CANDIDATE_RUN,
            'candidate_commit': rn_ios.CANDIDATE_COMMIT,
            'artifact_ids': list(ARTIFACT_SHA), 'platform_acceptance': False}


def _zip_files(raw, expected):
    require(type(raw) is bytes and len(raw) == expected['zip_bytes']
        and hashlib.sha256(raw).hexdigest() == expected['zip_sha256'], 'candidate ZIP identity')
    files, total = {}, 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        require(len(entries) == len(expected['members']), 'candidate member count')
        for entry in entries:
            name = entry.filename
            path, mode = PurePosixPath(name), entry.external_attr >> 16
            require(name and not path.is_absolute() and path.as_posix() == name
                and '..' not in path.parts and '\\' not in name and '\0' not in name
                and name not in files and not entry.is_dir()
                and stat.S_IFMT(mode) in [0, stat.S_IFREG] and name in expected['members']
                and not any(str(parent) in files for parent in path.parents)
                and not any(old.startswith(name + '/') for old in files), 'unsafe candidate ZIP')
            total += entry.file_size
            require(0 <= entry.file_size and total <= expected['uncompressed_bytes'], 'candidate extraction byte limit')
            value = archive.read(entry)  # Complete CRC validation before writes.
            require(len(value) == entry.file_size, 'candidate member size')
            files[name] = value
    require(set(files) == set(expected['members']) and total == expected['uncompressed_bytes'], 'candidate file inventory')
    return files


def _write_files(out, files):
    _fresh(out)
    out.mkdir(mode=0o700)
    for name, value in files.items():
        destination = out / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('xb') as stream:
            stream.write(value)


def extract(raw, out, expected):
    """Purely checked ZIP data; expected is the fixed production table."""
    _fresh(out)
    files = _zip_files(raw, expected)
    _write_files(out, files)


def verify_payload(root):
    require(record(root / 'native/candidate.json')['sha256'] == rn_ios.PROOF_SHA256, 'candidate proof identity')
    rn_ios.check_javascript(root / 'javascript')
    return {'candidate_proof_sha256': rn_ios.PROOF_SHA256}


def extract_all(root):
    root = Path(root)
    require(root.is_absolute() and root.is_dir() and not root.is_symlink()
        and root.resolve(strict=True) == root, 'canonical candidate input root')
    incoming = root / 'incoming'
    require(incoming.is_dir() and not incoming.is_symlink() and incoming.resolve(strict=True) == incoming
        and {path.name for path in incoming.iterdir()} == set(CHECKED), 'fixed incoming root inventory')
    for name in CHECKED:
        _fresh(root / name)  # Reject old payloads before hashing any input.
    prepared = {}
    for name, expected in CHECKED.items():
        folder = incoming / name
        require(folder.is_dir() and not folder.is_symlink() and folder.resolve(strict=True) == folder, 'canonical incoming artifact root')
        paths = list(folder.iterdir())
        require(len(paths) == 1, 'one raw ZIP per fixed artifact ID')
        path = paths[0]
        state = path.lstat()
        require(stat.S_ISREG(state.st_mode) and state.st_size == expected['zip_bytes']
            and path.resolve(strict=True) == path, 'raw candidate ZIP type or size')
        before = record(path)
        require(before == {'bytes': expected['zip_bytes'], 'sha256': expected['zip_sha256']}, 'raw candidate ZIP identity')
        raw = path.read_bytes()
        require(record(path) == before, 'candidate ZIP changed')
        prepared[name] = _zip_files(raw, expected)
    # A bad second ZIP cannot leave an apparently ready first payload root.
    for name, files in prepared.items():
        _write_files(root / name, files)
    proof = verify_payload(root)
    return {'artifacts_verified': True, 'candidate_run_id': rn_ios.CANDIDATE_RUN,
            'candidate_commit': rn_ios.CANDIDATE_COMMIT, **proof,
            'member_counts': {name: len(files) for name, files in prepared.items()},
            'zip_sha256': {name: row['zip_sha256'] for name, row in CHECKED.items()},
            'platform_acceptance': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['metadata', 'extract'])
    parser.add_argument('--root', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        result = prepare_metadata(args.root, os.environ['GH_TOKEN']) if args.phase == 'metadata' else extract_all(args.root)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (Exception, KeyboardInterrupt) as error:
        # Never emit HTTP headers, signed URLs, raw response bodies or tokens.
        print(json.dumps({'complete': False, 'error_type': type(error).__name__, 'platform_acceptance': False}, sort_keys=True))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
