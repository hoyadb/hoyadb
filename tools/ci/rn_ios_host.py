"""Inert hosted provider observation; never execute tools or load library bytes.

Formats: Apple's xnu EXTERNAL_HEADERS/mach-o/loader.h and cctools
include/mach-o/fat.h. Parsing never validates signatures or approves activation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import urllib.parse
import urllib.request

CELLAR = Path('/usr/local/Cellar')
PROVIDERS = {'gmp': Path('/usr/local/opt/gmp/lib/libgmp.10.dylib'),
             'yaml': Path('/usr/local/opt/libyaml/lib/libyaml-0.2.dylib'),
             'crypto': Path('/usr/local/opt/openssl@3/lib/libcrypto.3.dylib'),
             'ssl': Path('/usr/local/opt/openssl@3/lib/libssl.3.dylib')}
FORMULAE = {'gmp': 'gmp', 'yaml': 'libyaml', 'crypto': 'openssl@3', 'ssl': 'openssl@3'}
RUBY_URL = 'https://github.com/ruby/ruby-builder/releases/download/ruby-3.4.9/ruby-3.4.9-darwin-x64.tar.gz'
RUBY_SHA = 'ae979a800bafe131806f0ed0807bb385a452cb5269c5d06832503d6dba1fd941'
RUBY_BYTES = 15222453
MAX_FILE = 64 * 1024 * 1024


def require(value, problem):
    if not value: raise ValueError(problem)


def digest(raw): return hashlib.sha256(raw).hexdigest()


def macho(raw):
    require(len(raw) >= 8, 'macho-header')
    if raw[:4] in [b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf']:
        wide = raw[:4] == b'\xca\xfe\xba\xbf'
        count = struct.unpack_from('>I', raw, 4)[0]
        width = 32 if wide else 20
        require(0 < count <= 32 and 8 + count * width <= len(raw), 'fat-header')
        regions, selected = [], []
        for index in range(count):
            record = struct.unpack_from('>IIQQII' if wide else '>IIIII', raw, 8 + index * width)
            cpu, _subtype, offset, size, align = record[:5]
            require(align <= 30 and offset % (1 << align) == 0 and size >= 32
                    and offset >= 8 + count * width and offset + size <= len(raw), 'fat-bounds')
            require(all(offset + size <= start or offset >= end for start, end in regions), 'fat-overlap')
            regions.append((offset, offset + size))
            if cpu == 0x1000007: selected.append(raw[offset:offset + size])
        require(len(selected) == 1, 'fat-x64-count')
        raw = selected[0]
    require(len(raw) >= 32 and raw[:4] == b'\xcf\xfa\xed\xfe', 'macho-header')
    _magic, cpu, _subtype, kind, count, size, _flags, _reserved = struct.unpack_from('<8I', raw)
    require(cpu == 0x1000007 and 0 < count <= 4096 and 8 * count <= size <= len(raw) - 32, 'macho-commands')
    imports, identity, cursor = [], None, 32
    for _index in range(count):
        require(cursor + 8 <= 32 + size, 'macho-command-header')
        command, length = struct.unpack_from('<II', raw, cursor)
        require(length >= 8 and length % 8 == 0 and cursor + length <= 32 + size, 'macho-command-bounds')
        if command in [0xc, 0xd, 0x80000018, 0x8000001f, 0x20, 0x80000023]:
            require(length >= 24, 'macho-dylib-header')
            offset, _timestamp, current, compatibility = struct.unpack_from('<4I', raw, cursor + 8)
            require(24 <= offset < length, 'macho-dylib-offset')
            value = raw[cursor + offset:cursor + length].split(b'\0', 1)
            require(len(value) == 2 and value[0] and all(32 <= c < 127 for c in value[0]), 'macho-dylib-name')
            name = value[0].decode('ascii')
            if command == 0xd:
                require(identity is None, 'macho-duplicate-id')
                identity = {'name': name, 'current': current, 'compatibility': compatibility}
            else: imports.append(name)
        cursor += length
    require(cursor == 32 + size, 'macho-command-count')
    return {'cpu': cpu, 'filetype': kind, 'imports': imports, 'identity': identity}


def import_label(name, canonical=None):
    if name.startswith(('/usr/lib/', '/System/Library/')) and '..' not in Path(name).parts: return 'system'
    for label, path in PROVIDERS.items():
        if name == str(path) and (canonical is None or label in canonical): return label
    if canonical is not None:
        for label, path in canonical.items():
            if name == str(path): return label
    raise ValueError('unreviewed-import')


def read(path):
    with path.open('rb') as stream:
        before, named_before = os.fstat(stream.fileno()), path.lstat()
        require(before.st_size <= MAX_FILE, 'file-size')
        raw = stream.read(MAX_FILE + 1)
        after, named_after = os.fstat(stream.fileno()), path.lstat()
    stable = lambda row: (row.st_dev, row.st_ino, row.st_mode, row.st_size, row.st_mtime_ns, row.st_ctime_ns)
    require(stable(before) == stable(after) == stable(named_before) == stable(named_after)
            and len(raw) == before.st_size, 'file-changed')
    return raw


def public_metadata(fields):
    result = {}
    for key in ['version', 'license']:
        value = fields.get(key)
        pattern = r'[0-9][A-Za-z0-9.+_-]{0,63}' if key == 'version' else r'[A-Za-z0-9.+() -]{1,160}'
        licenses = ['MIT', 'Apache-2.0', 'LGPL-3.0-or-later OR GPL-2.0-or-later', 'GPL-2.0-or-later OR LGPL-3.0-or-later']
        if isinstance(value, str) and re.fullmatch(pattern, value) and (key != 'license' or value in licenses): result[key] = value
    checksum = fields.get('source_sha256')
    if isinstance(checksum, str) and re.fullmatch('[0-9a-f]{64}', checksum): result['source_sha256'] = checksum
    url = fields.get('source_url')
    if isinstance(url, str):
        try:
            parsed = urllib.parse.urlsplit(url)
            allowed = [('ftp.gnu.org', '/gnu/gmp/'), ('ftpmirror.gnu.org', '/gmp/'), ('gmplib.org', '/download/gmp/'),
                       ('github.com', '/yaml/libyaml/'), ('github.com', '/openssl/openssl/'),
                       ('openssl.org', '/source/'), ('www.openssl.org', '/source/')]
            if (len(url) <= 512 and parsed.scheme == 'https' and parsed.port is None
                    and parsed.username is None and parsed.password is None and not parsed.query and not parsed.fragment
                    and '..' not in Path(parsed.path).parts
                    and any(parsed.hostname == host and parsed.path.startswith(prefix) for host, prefix in allowed)
                    and re.fullmatch(r'[A-Za-z0-9/_.+=-]+', parsed.path)):
                result['source_url'] = url
        except ValueError: pass
    result['metadata_withheld_or_unknown'] = any(key not in result for key in ['version', 'license', 'source_url', 'source_sha256'])
    return result


def formula_metadata(label, canonical):
    formula, root = FORMULAE[label], canonical.parent.parent
    require(root.parent.name == formula and root.parent.parent == CELLAR, 'formula-location')
    result, hashes = {}, {}
    for key, path in [('receipt', root / 'INSTALL_RECEIPT.json'), ('formula', root / '.brew' / (formula + '.rb'))]:
        if not path.is_file() or path.is_symlink(): continue
        raw = read(path); hashes[key] = {'sha256': digest(raw), 'bytes': len(raw)}
        if key == 'receipt': result['version'] = json.loads(raw).get('source', {}).get('versions', {}).get('stable')
        else:
            text = raw.decode('utf-8')
            for field, pattern in [('source_url', r'^  url "([^"\n]+)"$'),
                                   ('source_sha256', r'^  sha256 "([0-9a-f]{64})"$'),
                                   ('license', r'^  license "([^"\n]+)"$')]:
                matches = re.findall(pattern, text, re.M)
                if len(matches) == 1: result[field] = matches[0]
            if 'license' not in result:
                match = re.search(r'^  license any_of: \[([^\]\n]+)\]$', text, re.M)
                if match and re.fullmatch(r'"[A-Za-z0-9.+-]+"(?:, "[A-Za-z0-9.+-]+")*', match[1]):
                    result['license'] = ' OR '.join(re.findall('"([^"]+)"', match[1]))
    return {'files': hashes, 'public': public_metadata(result)}


def provider_paths():
    """Resolve only the four fixed aliases, never an observed import pathname."""
    result = {}
    for label, selected in PROVIDERS.items():
        try:
            canonical = selected.resolve(strict=True)
            relative = canonical.relative_to(CELLAR / FORMULAE[label])
            if (len(relative.parts) == 3 and relative.parts[1] == 'lib'
                    and re.fullmatch('[0-9][A-Za-z0-9._+-]{0,63}', relative.parts[0])
                    and canonical.is_file()):
                result[label] = canonical
        except (OSError, ValueError): pass
    return result


def observe_providers():
    result = {'activation_reviewed': False, 'observation_complete': True, 'providers': {}}
    canonical_paths = provider_paths()
    for label, selected in PROVIDERS.items():
        fact = {'present': False}
        try:
            require(label in canonical_paths, 'provider-location')
            canonical = canonical_paths[label]
            raw = read(canonical)
            fact.update(present=True, selected=str(selected), canonical=str(canonical), sha256=digest(raw), bytes=len(raw))
            parsed = macho(raw)
            fact['macho'] = parsed
            fact['import_labels'], unknown = [], []
            for name in parsed['imports']:
                try: fact['import_labels'].append(import_label(name, canonical_paths))
                except ValueError:
                    fact['import_labels'].append('unknown'); unknown.append(digest(name.encode('ascii')))
            fact['unclassified_import_sha256'] = unknown
            fact['unclassified_import_count'] = len(unknown)
            if unknown: result['observation_complete'] = False
            fact['metadata'] = formula_metadata(label, canonical)
        except (OSError, ValueError, UnicodeError, KeyError) as error:
            result['observation_complete'] = False; fact['error_type'] = type(error).__name__
        result['providers'][label] = fact
    return result


def sanitize(result):
    shared = {key: result[key] for key in ['activation_reviewed', 'observation_complete']}
    shared['providers'] = {}
    for label, fact in result['providers'].items():
        row = {key: fact[key] for key in ['present', 'sha256', 'bytes', 'error_type', 'unclassified_import_count', 'unclassified_import_sha256'] if key in fact}
        if 'macho' in fact:
            row.update(cpu=fact['macho']['cpu'], filetype=fact['macho']['filetype'],
                       imports=fact.get('import_labels', []), metadata=fact.get('metadata', {}))
        shared['providers'][label] = row
    return shared


def acquire_ruby(directory):
    path = directory / 'ruby-3.4.9-darwin-x64.tar.gz'
    with urllib.request.urlopen(RUBY_URL, timeout=30) as response: raw = response.read(RUBY_BYTES + 1)
    require(len(raw) == RUBY_BYTES and digest(raw) == RUBY_SHA, 'ruby-archive-identity')
    with path.open('xb') as stream: stream.write(raw)
    return {'sha256': RUBY_SHA, 'bytes': RUBY_BYTES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    out = parser.parse_args().out
    require(out.is_absolute() and out.parent.resolve(strict=True) == out.parent and not out.is_symlink(), 'fresh-canonical-output')
    harness = os.environ.get('GITHUB_SHA', '')
    require(re.fullmatch('[0-9a-f]{40}', harness), 'harness-commit')
    parent = dict(os.environ)
    out.mkdir(mode=0o700)
    ruby = acquire_ruby(out)
    result = observe_providers()
    (out / 'providers-local.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    shared = sanitize(result)
    shared.update(format=1, purpose='inert-hosted-provider-observation', runtime_acceptance=False, ruby_archive=ruby,
                  harness_commit=harness, candidate_run_id=47016492367, candidate_commit='874dce5c265363d1dcd8b9088d12209fc292b153',
                  observer_sha256=digest(Path(__file__).read_bytes()), parent_environment_unchanged=parent == dict(os.environ))
    known = {'system': Path('/System/Library/CoreServices/SystemVersion.plist'),
             'xcode': Path('/Applications/Xcode_26.5.app/Contents/version.plist'),
             'sdk': Path('/Applications/Xcode_26.5.app/Contents/Developer/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator26.5.sdk/SDKSettings.json')}
    shared['metadata_files'] = {}
    for label, path in known.items():
        if path.is_file():
            raw = read(path)
            shared['metadata_files'][label] = {'present': True, 'sha256': digest(raw), 'bytes': len(raw)}
            (out / (label + '-metadata-local.raw')).write_bytes(raw)
        else:
            shared['metadata_files'][label] = {'present': False}; shared['observation_complete'] = False
    (out / 'hosted-tool-observation.json').write_text(json.dumps(shared, indent=2, sort_keys=True) + '\n')
    return 0 if shared['observation_complete'] else 1


if __name__ == '__main__': raise SystemExit(main())
