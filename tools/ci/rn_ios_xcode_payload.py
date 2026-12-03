"""Typed facts from supplied, bounded Xcode log bytes; no I/O or activation.

Words describe mentions on the same line, never an inferred operation/cause.
The fixed vocabulary follows public SwiftPM filesystem/toolchain/manifest APIs
and ordinary POSIX/NSError diagnostics. No raw text, name or path is returned.
"""
import hashlib
from pathlib import PurePosixPath
import re

INPUT_LIMIT = 1024 * 1024
LINE_LIMIT = 2048
ROW_LIMIT = 32
WORDS = ('access', 'cache', 'compile', 'configuration', 'create', 'delete', 'directory',
         'error', 'evaluate', 'execute', 'failed', 'file', 'launch', 'load', 'lock',
         'manifest', 'mkdir', 'open', 'operation', 'package', 'permission', 'read',
         'rename', 'repository', 'resolve', 'save', 'security', 'spawn', 'stat',
         'temp', 'toolchain', 'write')
FORMS = {'accessing':'access', 'cached':'cache', 'caching':'cache', 'compiling':'compile',
         'created':'create', 'creating':'create', 'deleted':'delete', 'deleting':'delete',
         'directories':'directory', 'errors':'error', 'evaluating':'evaluate', 'executing':'execute',
         'failure':'failed', 'files':'file', 'launching':'launch', 'loaded':'load', 'loading':'load',
         'locked':'lock', 'locking':'lock', 'manifests':'manifest', 'opening':'open',
         'packages':'package', 'permissions':'permission', 'reading':'read', 'renaming':'rename',
         'repositories':'repository', 'resolving':'resolve', 'saving':'save', 'spawning':'spawn',
         'temporary':'temp', 'toolchains':'toolchain', 'writing':'write'}
TERMS = {'word-' + word for word in WORDS}
REASONS = {'permission-denied': rb'permission denied|not permitted|not writable|not readable|not executable|don.t have permission',
           'read-only': rb'read.only file system', 'not-found': rb'no such file or directory|does not exist',
           'not-directory': rb'not a directory', 'is-directory': rb'is a directory',
           'already-exists': rb'file exists', 'invalid-argument': rb'invalid argument',
           'no-space': rb'no space left on device', 'too-many-files': rb'too many open files',
           'unsupported': rb'operation not supported|function not implemented',
           'io-error': rb'input/output error', 'timed-out': rb'timed out'}
ROLES = {'owned-project', 'owned-derived', 'owned-packages', 'owned-package-cache',
         'owned-clang', 'owned-swift', 'owned-cache-root', 'owned-result-bundle', 'owned-tmp',
         'owned-output-other', 'darwin-temp', 'swiftpm-manifest-cache', 'swiftpm-cache',
         'swiftpm-configuration', 'swiftpm-security', 'swiftpm-dot-root', 'swiftpm-library-root',
         'home-other', 'xcode-toolchain', 'xcode-installation', 'system-library', 'system-usr',
         'host-library', 'xcrun-helper', 'sandbox-helper', 'other-absolute', 'ambiguous-path'}
COMPONENTS = {'Package.swift': 'package-manifest', 'Package.resolved': 'package-resolved',
              'manifest.db': 'manifest-db', 'ManifestLoading': 'manifest-loading',
              'TemporaryItems': 'temporary-items', 'LogStoreManifest.plist': 'logstore-manifest',
              'workspace-state.json': 'workspace-state'}
SUFFIXES = {'.swiftmodule': 'swiftmodule-suffix', '.dia': 'dia-suffix', '.json': 'json-suffix',
            '.swift': 'swift-suffix', '.o': 'object-suffix', '.plist': 'plist-suffix', '.db': 'db-suffix'}
COMPONENT_LABELS = set(COMPONENTS.values()) | set(SUFFIXES.values())
PATH = re.compile(rb'(?<![A-Za-z0-9_./:%+~-])/(?:[^\s\x00-\x20\x7f"\x27`<>\\])+')
URL = re.compile(rb'\b[A-Za-z][A-Za-z0-9+.-]*://[^\s"\x27<>]+')
WORD = re.compile(rb'[A-Za-z][A-Za-z0-9_]*')


def unknown():
    return {'status': 'unknown', 'line_count': None, 'rows_truncated': None, 'rows': []}


def analyze(raw, roots):
    if type(raw) is not bytes or len(raw) > INPUT_LIMIT or type(roots) is not dict:
        raise ValueError('bounded supplied diagnostic bytes required')
    if any(label not in ROLES or not str(path).startswith('/') or '..' in PurePosixPath(path).parts
           for label, path in roots.items()):
        raise ValueError('fixed diagnostic root role required')
    roots = sorted(((str(path).rstrip('/'), label) for label, path in roots.items()), reverse=True,
                   key=lambda item: len(item[0]))
    rows = []; count = 0
    for number, line in enumerate(raw.splitlines(), 1):
        if not line.strip(): continue
        count += 1
        if len(rows) == ROW_LIMIT: continue
        prefix = line[:LINE_LIMIT]
        # URLs and absolute paths are data, never operation words. No decoding
        # or filesystem resolution of an untrusted diagnostic path is attempted.
        text = URL.sub(b' ', prefix); roles = set(); components = set()
        for match in PATH.finditer(text):
            token = match.group().rstrip(b'):;,]')
            try: path = token.decode('utf-8', errors='strict')
            except UnicodeDecodeError:
                roles.add('ambiguous-path'); continue
            parts = PurePosixPath(path).parts
            if '..' in parts or '%' in path:
                roles.add('ambiguous-path'); continue
            roles.add(next((label for root, label in roots if path == root or path.startswith(root + '/')), 'other-absolute'))
            name = PurePosixPath(path).name
            if name in COMPONENTS: components.add(COMPONENTS[name])
            for suffix, label in SUFFIXES.items():
                if name.endswith(suffix): components.add(label)
        text = PATH.sub(b' ', text)
        for name, label in COMPONENTS.items():
            if re.search(rb'(?<![A-Za-z0-9_./%-])' + re.escape(name.encode()) + rb'(?![A-Za-z0-9_./%-])', text):
                components.add(label)
        for suffix, label in SUFFIXES.items():
            if re.search(rb'(?<![A-Za-z0-9_./%-])[A-Za-z0-9_-]+' + re.escape(suffix.encode()) + rb'(?![A-Za-z0-9_./%-])', text):
                components.add(label)
        words = [word.decode('ascii').lower() for word in WORD.findall(text)]
        words = [FORMS.get(word, word) for word in words]
        terms = sorted({'word-' + word for word in words if word in WORDS})
        reasons = sorted(label for label, pattern in REASONS.items() if re.search(pattern, text, re.IGNORECASE))
        domain = 'unknown'; code = None
        for label, token, low, high in [('cocoa', b'NSCocoaErrorDomain', -2**31, 2**31-1),
                                        ('posix', b'NSPOSIXErrorDomain', 0, 4095)]:
            found = re.search(token + rb'\s+(?:Code\s*=\s*|code\s*:\s*|error\s+)(-?\d{1,10})(?!\d)', text, re.IGNORECASE)
            if found and low <= int(found[1]) <= high:
                domain, code = label, int(found[1]); break
        known_role = any(role not in ['other-absolute', 'ambiguous-path'] for role in roles)
        rows.append({'index': len(rows), 'line_number': number, 'bytes': len(line),
                     'sha256': hashlib.sha256(line).hexdigest(), 'scanned_bytes': len(prefix),
                     'truncated': len(line) > LINE_LIMIT, 'terms': terms, 'reasons': reasons,
                     'roles': sorted(roles), 'components': sorted(components), 'domain': domain, 'code': code,
                     'unknown_word_count': sum(word not in WORDS for word in words),
                     'permission_with_known_role': known_role and ('permission-denied' in reasons or 'word-permission' in terms)})
    return sanitize({'status': 'observed', 'line_count': count, 'rows_truncated': count > ROW_LIMIT, 'rows': rows})


def sanitize(value):
    if type(value) is not dict or value.get('status') != 'observed': return unknown()
    count = value.get('line_count'); rows = value.get('rows'); truncated = value.get('rows_truncated')
    if (type(count) is not int or not 0 <= count <= INPUT_LIMIT or type(rows) is not list
            or len(rows) != min(count, ROW_LIMIT) or type(truncated) is not bool or truncated != (count > ROW_LIMIT)):
        return unknown()
    result = []; last_line = 0
    for index, row in enumerate(rows):
        if type(row) is not dict: return unknown()
        size = row.get('bytes'); scanned = row.get('scanned_bytes'); number = row.get('line_number'); digest = row.get('sha256')
        if (type(row.get('index')) is not int or row['index'] != index or type(size) is not int or not 1 <= size <= INPUT_LIMIT
                or type(scanned) is not int or scanned != min(size, LINE_LIMIT) or type(row.get('truncated')) is not bool
                or row['truncated'] != (size > LINE_LIMIT) or type(number) is not int or not last_line < number <= INPUT_LIMIT
                or type(digest) is not str or re.fullmatch('[0-9a-f]{64}', digest) is None
                or type(row.get('unknown_word_count')) is not int or not 0 <= row['unknown_word_count'] <= LINE_LIMIT):
            return unknown()
        for key, allowed in [('terms', TERMS), ('reasons', REASONS), ('roles', ROLES), ('components', COMPONENT_LABELS)]:
            item = row.get(key)
            if type(item) is not list or any(type(term) is not str or term not in allowed for term in item): return unknown()
            if item != sorted(set(item)): return unknown()
        domain, code = row.get('domain'), row.get('code')
        if (domain not in ['unknown', 'cocoa', 'posix'] or (domain == 'unknown' and code is not None)
                or (domain != 'unknown' and (type(code) is not int or not (-2**31 <= code <= 2**31-1 if domain == 'cocoa' else 0 <= code <= 4095)))):
            return unknown()
        relation = any(role not in ['other-absolute', 'ambiguous-path'] for role in row['roles']) and ('permission-denied' in row['reasons'] or 'word-permission' in row['terms'])
        if type(row.get('permission_with_known_role')) is not bool or row['permission_with_known_role'] != relation: return unknown()
        result.append({key: row[key] for key in ['index', 'line_number', 'bytes', 'sha256', 'scanned_bytes', 'truncated',
                       'terms', 'reasons', 'roles', 'components', 'domain', 'code', 'unknown_word_count', 'permission_with_known_role']})
        last_line = number
    return {'status': 'observed', 'line_count': count, 'rows_truncated': truncated, 'rows': result}


def console_rows(value, stream):
    value = sanitize(value)
    if stream not in ['stdout', 'stderr']: raise ValueError('fixed diagnostic stream required')
    rows = []
    for row in value['rows']:
        fixed = {key: item for key, item in row.items() if key not in ['terms', 'reasons', 'roles', 'components']}
        for field in ['terms', 'reasons', 'roles', 'components']:
            fixed.update({field + '_' + label: True for label in row[field]})
        rows.append({'kind': 'short-xcode-payload', 'stream': stream, **fixed})
    return rows
