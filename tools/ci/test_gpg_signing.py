"""Signing guards use fake GPG output and synthetic files, never a maintainer key."""
import importlib.util
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
FINGERPRINT = '4F3C1E0A0E7B85E827CADC64944BED2E944562B7'


class SigningTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('signing', ROOT / 'tools/ci/gpg_signing.py')
        self.module = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.module)
        self.temp = tempfile.TemporaryDirectory(prefix='hoyadb-signing-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / 'artifact.pom').write_bytes(b'synthetic POM')
        self.calls = []

    def sign(self, imported=FINGERPRINT, failed=False):
        def fake(command, **kwargs):
            self.calls.append((command, kwargs.get('input')))
            self.assertNotIn('synthetic-passphrase', command)
            self.assertNotIn('synthetic-private-key', command)
            output = b''
            if '--list-secret-keys' in command:
                output = f'sec:-:4096:1:key:0:0:::::scSC:\nfpr:::::::::{imported}:\nssb:-:4096:1:sub:0:0:::::e:\nfpr:::::::::{"A" * 40}:\n'.encode()
            if '--detach-sign' in command:
                self.assertEqual(kwargs['input'], b'synthetic-passphrase\n')
                self.assertEqual(command[command.index('--local-user') + 1], FINGERPRINT)
                Path(command[command.index('--output') + 1]).write_bytes(b'synthetic detached signature')
            if '--verify' in command: output = f'[GNUPG:] VALIDSIG {imported} 2026-11-30 0 0 4 0 1 10 00 {imported}\n'.encode()
            return subprocess.CompletedProcess(command, 1 if failed else 0, output, b'')
        with patch.object(subprocess, 'run', side_effect=fake):
            return self.module.sign(self.root, FINGERPRINT, 'synthetic-private-key', 'synthetic-passphrase')

    def test_selects_full_fingerprint_and_verifies_signature(self):
        self.sign()
        self.assertTrue((self.root / 'artifact.pom.asc').is_file())
        self.assertEqual(len([c for c, _ in self.calls if '--verify' in c]), 1)

    def test_wrong_primary_key_cannot_sign(self):
        with self.assertRaisesRegex(ValueError, 'primary fingerprint'): self.sign('B' * 40)
        self.assertFalse(any('--detach-sign' in command for command, _ in self.calls))

    def test_gpg_failure_cannot_be_reported_as_signed(self):
        with self.assertRaisesRegex(ValueError, 'GPG operation failed'): self.sign(failed=True)

    def test_existing_signatures_are_never_overwritten(self):
        (self.root / 'artifact.pom.asc').write_bytes(b'existing signature')
        with self.assertRaisesRegex(ValueError, 'unsigned directory'): self.sign()
        self.assertEqual(self.calls, [])

    @unittest.skipUnless(shutil.which('gpg'), 'GnuPG is required for the real signing integration')
    def test_real_disposable_key_signs_and_verifies_without_maintainer_secrets(self):
        with tempfile.TemporaryDirectory(prefix='hoyadb-synthetic-key-') as name:
            keyring = Path(name); keyring.chmod(0o700)
            command = ['gpg', '--no-options', '--homedir', name, '--batch', '--pinentry-mode', 'loopback', '--passphrase-fd', '0']
            try:
                subprocess.run([*command, '--quick-generate-key', 'HoyaDB synthetic fixture <fixture@invalid>', 'ed25519', 'sign', '1d'],
                               input=b'synthetic-test-only\n', stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
                listed = subprocess.check_output(['gpg', '--no-options', '--homedir', name, '--with-colons', '--list-secret-keys'], stderr=subprocess.PIPE)
                fingerprint = self.module.primary_fingerprints(listed)[0]
                key = subprocess.run([*command, '--armor', '--export-secret-keys', fingerprint], input=b'synthetic-test-only\n',
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout.decode()
                self.assertEqual(self.module.sign(self.root, fingerprint, key, 'synthetic-test-only'), 1)
                self.assertTrue((self.root / 'artifact.pom.asc').read_text().startswith('-----BEGIN PGP SIGNATURE-----'))
            finally:
                subprocess.run(['gpgconf', '--homedir', name, '--kill', 'gpg-agent'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)


if __name__ == '__main__': unittest.main()
