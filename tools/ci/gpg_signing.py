#!/usr/bin/env python3
"""Sign and locally verify unsigned release files using one expected primary key.

Private key/passphrase values are read only from workflow environment secrets,
passed through stdin, and never written into logs, argv or release artifacts.
The temporary keyring is removed on success and failure.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile


def require(value, message):
    if not value: raise ValueError(message)


def primary_fingerprints(output):
    values, primary = [], False
    for line in output.decode().splitlines():
        fields = line.split(':')
        if fields[0] == 'sec': primary = True
        elif fields[0] == 'ssb': primary = False
        elif fields[0] == 'fpr' and primary:
            values.append(fields[9]); primary = False
    return values


def sign(directory, fingerprint, private_key, passphrase):
    directory = Path(directory)
    require(re.fullmatch(r'[0-9A-F]{40}', fingerprint) and private_key, 'full fingerprint and signing key are required')
    files = sorted(path for path in directory.rglob('*') if path.is_file())
    require(files and all(not path.is_symlink() and path.suffix != '.asc' for path in directory.rglob('*')),
            'fresh unsigned directory required')
    before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
    with tempfile.TemporaryDirectory(prefix='hoyadb-signing-') as name:
        keyring = Path(name); keyring.chmod(0o700)
        def gpg(*args, data=None):
            command = ['gpg', '--no-options', '--homedir', str(keyring), '--batch', '--no-auto-key-retrieve', *map(str, args)]
            result = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
            require(result.returncode == 0, 'GPG operation failed; signing refused')
            return result.stdout
        gpg('--import', data=private_key.encode())
        imported = primary_fingerprints(gpg('--with-colons', '--list-secret-keys'))
        require(imported == [fingerprint], 'signing primary fingerprint does not match the reviewed public key')
        for path in files:
            signature = path.with_name(path.name + '.asc')
            gpg('--pinentry-mode', 'loopback', '--passphrase-fd', '0', '--local-user', fingerprint,
                '--armor', '--output', signature, '--detach-sign', path, data=(passphrase + '\n').encode())
            output = gpg('--status-fd', '1', '--verify', signature, path).decode()
            valid = [line.split() for line in output.splitlines() if line.startswith('[GNUPG:] VALIDSIG ')]
            require(len(valid) == 1 and fingerprint in [valid[0][2], valid[0][-1]], 'signature fingerprint verification failed')
    require(before == {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in files}, 'release files changed during signing')
    return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--fingerprint', required=True)
    args = parser.parse_args()
    count = sign(args.directory, args.fingerprint, os.environ.get('MAVEN_GPG_PRIVATE_KEY', ''),
                 os.environ.get('MAVEN_GPG_PASSPHRASE', ''))
    print(f'Signed and verified {count} release files using {args.fingerprint}')


if __name__ == '__main__': main()
