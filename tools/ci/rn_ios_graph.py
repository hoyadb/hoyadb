"""Pure exact current-install graph reader; expected inputs never become evidence.

Only three reviewed local container-root strings and the one source-defined
Codegen RN relative path may relocate. Every other byte is preserved. Raw
podspec checksums are recalculated into the otherwise exact reviewed lock.
"""
import hashlib
import json
from pathlib import Path
import re

DATA = Path(__file__).with_name('rn_ios_graph')
INPUTS_SHA256 = '4f5168e10ead9210d3f9ede00df4b6219264ccc49d5f0951d58c530f4eef88d5'


def require(value, problem):
    if not value: raise ValueError(problem)


def expected_bytes(containers, rn_relative):
    require(containers.is_absolute() and all(re.fullmatch('[A-Za-z0-9_./-]+', text) for text in [str(containers), rn_relative]), 'literal-script-path')
    raw = (DATA / 'inputs.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == INPUTS_SHA256, 'graph-input-pin')
    inputs = json.loads(raw)
    lock = (DATA / 'Podfile.lock').read_bytes()
    require(hashlib.sha256(lock).hexdigest() == inputs['lock_sha256'], 'expected-lock-pin')
    files = list((DATA / 'specs').iterdir())
    require({p.name for p in files} == {name + '.podspec.json' for name in inputs['specs']}, 'expected-spec-set')
    specs, counts = {}, {'@CONTAINERS@': 0, '@RN_RELATIVE_TO_IOS@': 0}
    for name, row in inputs['specs'].items():
        path = DATA / 'specs' / (name + '.podspec.json')
        require(path.is_file() and not path.is_symlink(), 'expected-spec-file')
        value = path.read_bytes()
        require(hashlib.sha256(value).hexdigest() == row['sha256'], 'expected-spec-pin')
        for token, replacement in [('@CONTAINERS@', str(containers)), ('@RN_RELATIVE_TO_IOS@', rn_relative)]:
            counts[token] += value.count(token.encode())
            value = value.replace(token.encode(), replacement.encode())
        specs[name] = value
        old = ('  ' + name + ': ' + row['original_sha1']).encode()
        new = ('  ' + name + ': ' + hashlib.sha1(value).hexdigest()).encode()
        require(lock.count(old) == 1, 'expected-checksum-row')
        lock = lock.replace(old, new)
    require(counts == inputs['tokens'] == {'@CONTAINERS@': 3, '@RN_RELATIVE_TO_IOS@': 1}, 'expected-path-slot-count')
    return lock, specs


def compare_graph(lock, manifest, specs, expected):
    problems = []
    if hashlib.sha256(lock).hexdigest() != expected['lock_sha256']: problems.append('lock-identity')
    if manifest != lock: problems.append('manifest-lock-drift')
    if set(specs) != set(expected['specs']): problems.append('local-spec-set')
    if any(hashlib.sha256(raw).hexdigest() != expected['specs'][name]['sha256']
           or hashlib.sha1(raw).hexdigest() != expected['specs'][name]['sha1'] for name, raw in specs.items() if name in expected['specs']):
        problems.append('local-spec-identity')
    return {'graph_identity_consistent': not problems, 'operation_accepted': False, 'platform_acceptance': False,
            'local_spec_count': len(specs), 'problems': problems}


def check(ios, containers, dependency_root):
    import os
    expected_lock, expected_specs = expected_bytes(containers, os.path.relpath(dependency_root / 'react-native', ios))
    directory = ios / 'Pods/Local Podspecs'
    files = list(directory.iterdir())
    require(all(p.name.endswith('.podspec.json') and p.is_file() and not p.is_symlink() for p in files), 'actual-spec-file')
    actual = {p.name.removesuffix('.podspec.json'): p.read_bytes() for p in files}
    expected = {'lock_sha256': hashlib.sha256(expected_lock).hexdigest(), 'specs': {
        name: {'sha256': hashlib.sha256(raw).hexdigest(), 'sha1': hashlib.sha1(raw).hexdigest()} for name, raw in expected_specs.items()}}
    result = compare_graph((ios / 'Podfile.lock').read_bytes(), (ios / 'Pods/Manifest.lock').read_bytes(), actual, expected)
    require(result['graph_identity_consistent'], 'actual-pod-graph-differs')
    return result
