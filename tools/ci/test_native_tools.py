"""TC-0056: install only exact reviewed archives into fresh task-owned outputs."""
import hashlib
import importlib.util
import io
from pathlib import Path
import stat
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]


class NativeToolsTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('native_tools', ROOT / 'tools/ci/native_tools.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.temp = tempfile.TemporaryDirectory(prefix='hoyadb-reviewed-tools-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.output = self.root / 'installed'
        self.files = {'kotlinc/bin/kotlinc': b'never activated synthetic launcher',
                      'kotlinc/lib/kotlin-compiler.jar': b'never activated synthetic compiler'}
        self.runtime = b'synthetic runtime; never executed'
        self.pom = b'synthetic publisher license metadata'
        self.urls = {}
        self.review = {'installed_tool_closure': {
            name.removeprefix('kotlinc/'): hashlib.sha256(data).hexdigest()
            for name, data in self.files.items()}, 'runtime_artifacts': [{
                'path': 'portable/runtime/kotlin-stdlib.jar',
                'url': 'https://repo.maven.apache.org/synthetic/runtime.jar',
                'sha256': hashlib.sha256(self.runtime).hexdigest(),
                'pom': {'url': 'https://repo.maven.apache.org/synthetic/runtime.pom',
                        'sha256': hashlib.sha256(self.pom).hexdigest()}}]}

    def archive(self, extra=None):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            for name, data in self.files.items():
                archive.writestr(name, data)
            if extra is not None:
                archive.writestr(*extra)
        data = buffer.getvalue()
        url = 'https://github.com/JetBrains/kotlin/releases/download/test/compiler.zip'
        self.review['compiler_archive'] = {'url': url, 'sha256': hashlib.sha256(data).hexdigest()}
        artifact = self.review['runtime_artifacts'][0]
        self.urls = {url: data, artifact['url']: self.runtime, artifact['pom']['url']: self.pom}

    def install(self):
        return self.module.install_kotlin(self.review, self.output, self.urls.__getitem__)

    def test_exact_reviewed_bytes_install_without_activating_a_tool(self):
        self.archive()
        result = self.install()
        self.assertEqual(result['kotlin_home'], self.output / 'kotlinc')
        for name, data in self.files.items():
            self.assertEqual((self.output / name).read_bytes(), data)
        self.assertEqual((result['runtime_directory'] / 'kotlin-stdlib.jar').read_bytes(), self.runtime)
        self.assertEqual((result['runtime_directory'] / 'kotlin-stdlib.pom').read_bytes(), self.pom)

    def test_wrong_archive_digest_never_installs(self):
        self.archive()
        self.review['compiler_archive']['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'download digest mismatch'):
            self.install()
        self.assertFalse(self.output.exists())

    def test_archive_cannot_change_individually_reviewed_compiler_bytes(self):
        self.archive()
        self.review['installed_tool_closure']['lib/kotlin-compiler.jar'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'compiler closure mismatch'):
            self.install()
        self.assertFalse(self.output.exists())

    def test_wrong_runtime_digest_never_installs(self):
        self.archive()
        self.review['runtime_artifacts'][0]['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'download digest mismatch'):
            self.install()
        self.assertFalse(self.output.exists())

    def test_archive_traversal_and_symlinks_are_rejected(self):
        link = zipfile.ZipInfo('kotlinc/lib/linked.jar')
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for extra in [('../escaped', b'bad'), ('/absolute', b'bad'), (link, b'../../escaped')]:
            with self.subTest(extra=extra[0]):
                self.archive(extra)
                with self.assertRaisesRegex(ValueError, 'unsafe compiler archive entry'):
                    self.install()
                self.assertFalse(self.output.exists())
                self.assertFalse((self.root / 'escaped').exists())

    def test_existing_output_is_preserved(self):
        self.archive()
        self.output.mkdir()
        sentinel = self.output / 'keep'
        sentinel.write_bytes(b'user work')
        with self.assertRaisesRegex(ValueError, 'fresh output'):
            self.install()
        self.assertEqual(sentinel.read_bytes(), b'user work')


if __name__ == '__main__':
    unittest.main()
