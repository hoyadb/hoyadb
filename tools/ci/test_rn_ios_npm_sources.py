import io
import pathlib
import tarfile
import tempfile
import unittest
import hashlib
from rn_ios_npm_sources import archive_files, check_files

def tgz(entries):
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as archive:
        for name,value,kind in entries:
            item=tarfile.TarInfo(name);item.type=kind
            item.size=len(value) if kind==tarfile.REGTYPE else 0
            archive.addfile(item,io.BytesIO(value) if item.size else None)
    return stream.getvalue()

class SourceTests(unittest.TestCase):
    def test_exact_bytes_from_one_container_prefix(self):
        data=tgz([('old-package/lib/a.js',b'const a = 1;\n',tarfile.REGTYPE)])
        self.assertEqual(archive_files(data),{'lib/a.js':{'bytes':13,'sha256':hashlib.sha256(b'const a = 1;\n').hexdigest()}})
    def test_no_traversal_absolute_backslash_duplicate_or_second_root(self):
        for name in ['package/../escape','/absolute','package/a\\b','package//a']:
            with self.subTest(name=name),self.assertRaises(ValueError):
                archive_files(tgz([(name,b'x',tarfile.REGTYPE)]))
        for names in [['package/a','package/a'],['package/a','other/b'],['package/a','package/a/b']]:
            with self.subTest(names=names),self.assertRaises(ValueError):
                archive_files(tgz([(name,b'x',tarfile.REGTYPE) for name in names]))
    def test_observed_npm_dot_component_normalizes_without_duplicate_or_escape(self):
        data=tgz([('package/./dist/index.js',b'x',tarfile.REGTYPE)])
        self.assertEqual(archive_files(data),{'dist/index.js':{'bytes':1,'sha256':hashlib.sha256(b'x').hexdigest()}})
        with self.assertRaises(ValueError):
            archive_files(tgz([('package/dist/index.js',b'x',tarfile.REGTYPE),('package/./dist/index.js',b'y',tarfile.REGTYPE)]))
        with self.assertRaises(ValueError):
            archive_files(tgz([('package/./../escape',b'x',tarfile.REGTYPE)]))

    def test_explicit_identical_duplicate_review_requires_exact_names_count_and_bytes(self):
        entries=[('package/./dist/index.js',b'x',tarfile.REGTYPE),('package/dist/index.js',b'x',tarfile.REGTYPE)]
        review={'dist/index.js':{'names':[row[0] for row in entries],'bytes':1,'sha256':hashlib.sha256(b'x').hexdigest()}}
        self.assertEqual(archive_files(tgz(entries),reviewed_duplicates=review)['dist/index.js']['bytes'],1)
        for changed in [entries[:1],entries+[entries[-1]],entries[:1]+[('package/dist/index.js',b'y',tarfile.REGTYPE)]]:
            with self.assertRaises(ValueError):archive_files(tgz(changed),reviewed_duplicates=review)

    def test_explicit_duplicate_review_never_admits_a_directory_alias(self):
        entries=[('package/./dist/index.js',b'',tarfile.DIRTYPE),('package/dist/index.js',b'x',tarfile.REGTYPE)]
        review={'dist/index.js':{'names':[row[0] for row in entries],'bytes':1,'sha256':hashlib.sha256(b'x').hexdigest()}}
        with self.assertRaises(ValueError):archive_files(tgz(entries),reviewed_duplicates=review)

    def test_special_members_not_sources(self):
        for kind in [tarfile.SYMTYPE,tarfile.LNKTYPE,tarfile.FIFOTYPE,tarfile.CHRTYPE]:
            with self.subTest(kind=kind),self.assertRaises(ValueError):
                archive_files(tgz([('package/a',b'',kind)]))
    def test_changed_missing_extra_and_linked_actual_file_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory).resolve();target=root/'a.js';target.write_bytes(b'correct')
            expected={'a.js':{'bytes':7,'sha256':hashlib.sha256(b'correct').hexdigest()}}
            self.assertTrue(check_files(root,expected))
            target.write_bytes(b'changed')
            with self.assertRaises(ValueError):check_files(root,expected)
            target.unlink()
            with self.assertRaises(ValueError):check_files(root,expected)
            target.write_bytes(b'correct');extra=root/'extra.js';extra.write_bytes(b'x')
            with self.assertRaises(ValueError):check_files(root,expected)
            extra.unlink();target.unlink();target.symlink_to('/dev/null')
            with self.assertRaises(ValueError):check_files(root,expected)
    def test_separately_installed_nested_package_is_explicitly_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory).resolve();(root/'a').write_bytes(b'x');(root/'node_modules/nested').mkdir(parents=True)
            (root/'node_modules/nested/a').write_bytes(b'y')
            expected={'a':{'bytes':1,'sha256':hashlib.sha256(b'x').hexdigest()}}
            with self.assertRaises(ValueError):check_files(root,expected)
            self.assertTrue(check_files(root,expected,ignored_roots=('node_modules/nested',)))

if __name__=='__main__':unittest.main()
