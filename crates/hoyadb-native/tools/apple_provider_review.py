#!/usr/bin/env python3
"""Inspect fresh Apple archives against the reviewed provider policy before notice finalization.

The source corpus defines allowed imports per library. Digests are obtained only
after successful independent symbol inspection of each architecture. A generated
corpus retains the original policy digest, inspector digest, commands and output
digests. Existing source evidence and the notice validators are never rewritten.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

_spec = importlib.util.spec_from_file_location('apple_notices', Path(__file__).with_name('apple_notices.py'))
notices = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(notices)
# HMAC API names come from the reviewed LibTomCrypt tomcrypt_mac.h. SQLCipher's
# own hmac_salt_mask data is not a provider implementation and must not match.
LTC = re.compile(r'^_?(?:ltc_|aes_|rijndael_|hmac_(?:init|process|done|test|memory|memory_multi|file)$|sha(?:1|224|256|384|512)_|fortuna_|yarrow_|rng_get_bytes|register_(?:cipher|hash|prng)|crypt_)')
OTHER_CRYPTO = re.compile(r'^_?(?:EVP_|OPENSSL_|CRYPTO_|HMAC_|RAND_|AES_|SHA[0-9_]|RSA_|SSL_|PK11_|NSS_|mbedtls_|wolfSSL_|aws_lc_)')


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def require(value, reason):
    if not value: raise SystemExit(reason)


def review(framework, parent, corpus, lock, nm, out, rust_sysroot=None):
    framework, parent, corpus, lock, nm, out = map(Path, (framework, parent, corpus, lock, nm, out))
    require(not out.exists() and not out.is_symlink() and out.parent.resolve() == out.parent, 'fresh review output required')
    notices.validate_corpus(corpus, lock)
    inputs = {path: sha(path) for path in [parent, lock, nm, *notices._files(corpus).values()]}
    index = json.loads((corpus / 'index.json').read_bytes())
    native = notices._native_expected(framework, parent.read_bytes())
    for package in index['packages']:
        if package['role'] == 'toolchain_aggregate':
            for item in package['verified_link_inputs']:
                path = Path(item['path'])
                if rust_sysroot:
                    require('/lib/rustlib/' in str(path), 'unrecognized Rust link input path')
                    path = Path(rust_sysroot) / 'lib/rustlib' / str(path).split('/lib/rustlib/', 1)[1]
                require(path.is_file() and not path.is_symlink() and sha(path) == item['sha256'], 'toolchain link input changed')
                inputs[path] = item['sha256']
                item['path'] = str(path)
    providers = {p['name']: p for p in index['packages'] if p['role'] == 'os_framework_not_redistributed'}
    approved = {name: {e['library']: e for e in p['evidence']} for name, p in providers.items()}
    libraries = {k: v for k, v in native.items() if k.endswith('.a')}
    require(libraries and all(set(policy) == set(libraries) for policy in approved.values()), 'provider library policy mismatch')
    inspections, evidence = [], {name: [] for name in providers}
    for relative, expected in sorted(libraries.items()):
        library = framework / relative
        require(library.is_file() and not library.is_symlink() and sha(library) == expected, 'parent library mismatch')
        architectures = approved['CommonCrypto'][relative].get('architectures')
        if not architectures:
            architectures = {'macos-x86_64': ['x86_64'], 'ios-arm64': ['arm64'], 'ios-arm64_x86_64-simulator': ['arm64', 'x86_64']}.get(relative.split('/')[0])
        require(architectures, 'unreviewed library architectures')
        for arch in architectures:
            outputs, commands = {}, []
            for mode in ['--undefined-only', '--defined-only']:
                command = [str(nm), '--arch=' + arch, '--format=just-symbols', mode, str(library)]
                result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
                require(result.returncode == 0, 'provider inspector failed')
                commands.append(command)
                outputs[mode] = result.stdout
            undefined = set(outputs['--undefined-only'].decode().splitlines())
            defined = set(outputs['--defined-only'].decode().splitlines())
            require(not any(LTC.match(s) for s in undefined | defined), 'LibTomCrypt symbols found on Apple')
            require(not any(OTHER_CRYPTO.match(s) for s in undefined | defined), 'unapproved crypto provider symbols found on Apple')
            for name in providers:
                prefixes = notices.OS_PROVIDERS[name]
                actual = {s for s in undefined if s.startswith(prefixes)}
                allowed = set(approved[name][relative]['imported_symbols'])
                require(actual == allowed and not any(s.startswith(prefixes) for s in defined), 'provider symbol policy mismatch')
            inspections.append({'library': relative, 'architecture': arch, 'library_sha256': expected,
                                'commands': commands, 'outputs_sha256': {mode: hashlib.sha256(data).hexdigest() for mode, data in outputs.items()}})
        require(sha(library) == expected, 'library changed during provider inspection')
        inputs[library] = expected
        for name in providers:
            evidence[name].append({'library': relative, 'sha256': expected, 'architectures': architectures,
                                   'imported_symbols': sorted(approved[name][relative]['imported_symbols']), 'libtomcrypt_symbols': 0})
    require(all(path.is_file() and not path.is_symlink() and sha(path) == expected for path, expected in inputs.items()), 'provider review input drift')
    for name in providers: providers[name]['evidence'] = evidence[name]
    index['provider_review'] = {'format': 1, 'source_policy_sha256': inputs[corpus / 'index.json'],
                                'inspector_sha256': inputs[nm], 'reviewer_sha256': sha(Path(__file__)), 'inspections': inspections}
    with tempfile.TemporaryDirectory(prefix=out.name + '-pending-', dir=out.parent) as temp:
        pending = Path(temp)
        shutil.copytree(corpus, pending / 'third-party')
        shutil.copyfile(lock, pending / 'Cargo.lock')
        (pending / 'third-party/index.json').write_text(json.dumps(index, indent=2) + '\n')
        notices.validate_corpus(pending / 'third-party', pending / 'Cargo.lock')
        require(not out.exists() and not out.is_symlink(), 'fresh review output required')
        pending.rename(out)
    return out / 'third-party', out / 'Cargo.lock'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['framework', 'parent', 'corpus', 'lock', 'nm', 'out', 'rust-sysroot']:
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    corpus, lock = review(args.framework, args.parent, args.corpus, args.lock, args.nm, args.out, args.rust_sysroot)
    print(json.dumps({'corpus': str(corpus), 'lock': str(lock), 'index_sha256': sha(corpus / 'index.json')}))


if __name__ == '__main__': main()
