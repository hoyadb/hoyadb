"""Fresh provider review uses synthetic archives and a mocked inspector, never native code."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_apple_notices import CC, SEC, make_corpus, make_framework, sha


class FreshProviderReview(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('provider_review', Path(__file__).with_name('apple_provider_review.py'))
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.temp = tempfile.TemporaryDirectory(prefix='hoyadb-provider-review-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.corpus, self.lock = make_corpus(self.root / 'native')
        index = json.loads((self.corpus / 'index.json').read_text())
        for package in index['packages']:
            if package['role'] == 'toolchain_aggregate':
                for item in package['verified_link_inputs']:
                    path = self.root / 'sysroot' / item['target'] / 'libstd.rlib'
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(b'synthetic reviewed sysroot archive')
                    item.update(path=str(path), sha256=sha(path.read_bytes()))
        (self.corpus / 'index.json').write_text(json.dumps(index))
        self.framework, self.parent = make_framework(self.root)
        self.nm = self.root / 'llvm-nm'
        self.nm.write_bytes(b'synthetic inspector, never executed')
        self.out = self.root / 'review'

    def review(self, bad=None):
        def inspect(command, **kwargs):
            data = '\n'.join(CC + SEC) if '--undefined-only' in command else '_hoya_v1_abi_version\n_hmac_salt_mask'
            if bad == 'extra': data += '\n_CCUnreviewedProvider'
            if bad == 'ltc': data += '\n_rijndael_setup'
            if bad == 'openssl': data += '\n_EVP_EncryptInit_ex'
            if bad == 'drift':
                archive = Path(command[-1])
                archive.write_bytes(b'changed while inspecting')
            return subprocess.CompletedProcess(command, 1 if bad == 'exit' else 0, data.encode(), b'')
        with patch.object(subprocess, 'run', side_effect=inspect):
            return self.module.review(self.framework, self.parent, self.corpus, self.lock, self.nm, self.out)

    def test_records_actual_inspections_for_every_architecture(self):
        corpus, lock = self.review()
        index = json.loads((corpus / 'index.json').read_text())
        self.assertEqual(lock.read_bytes(), self.lock.read_bytes())
        inspections = index['provider_review']['inspections']
        self.assertEqual(len(inspections), 4)
        self.assertEqual(index['provider_review']['inspector_sha256'], sha(self.nm.read_bytes()))
        self.assertTrue(all(item['commands'] and item['outputs_sha256'] for item in inspections))
        for package in index['packages']:
            if package['name'] in ['CommonCrypto', 'Security']:
                self.assertEqual(len(package['evidence']), 3)
        self.module.notices.finalize_framework(self.framework, self.parent, corpus, lock)

    def test_unreviewed_provider_rejects(self):
        with self.assertRaisesRegex(SystemExit, 'provider symbol policy'): self.review('extra')

    def test_libtomcrypt_rejects(self):
        with self.assertRaisesRegex(SystemExit, 'LibTomCrypt'): self.review('ltc')

    def test_unapproved_alternative_crypto_provider_rejects(self):
        with self.assertRaisesRegex(SystemExit, 'unapproved crypto provider'): self.review('openssl')

    def test_failed_inspection_cannot_create_review(self):
        with self.assertRaisesRegex(SystemExit, 'inspector failed'): self.review('exit')
        self.assertFalse(self.out.exists())

    def test_changed_binary_cannot_create_review(self):
        with self.assertRaisesRegex(SystemExit, 'library changed'): self.review('drift')
        self.assertFalse(self.out.exists())

    def test_parent_must_bind_actual_binary(self):
        (self.framework / 'macos-x86_64/libhoyadb_native.a').write_bytes(b'unbound library')
        with self.assertRaisesRegex(SystemExit, 'parent library mismatch'): self.review()

    def test_review_cannot_overwrite_existing_evidence(self):
        self.out.mkdir()
        with self.assertRaisesRegex(SystemExit, 'fresh review output'): self.review()

    def test_changed_toolchain_archive_rejects(self):
        path = next((self.root / 'sysroot').rglob('*.rlib'))
        path.write_bytes(b'different toolchain')
        with self.assertRaisesRegex(SystemExit, 'toolchain link input changed'): self.review()


if __name__ == '__main__': unittest.main()
