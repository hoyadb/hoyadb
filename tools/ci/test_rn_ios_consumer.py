"""Synthetic archive and exact source preparation controls; never compile."""
import io
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock
import zipfile
import rn_ios_consumer as c


def archive(entries):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for name,value in entries:z.writestr(name,value)
    return out.getvalue()


class ConsumerPreparation(unittest.TestCase):
    def test_exact_native_container_extracts_as_data(self):
        with tempfile.TemporaryDirectory() as name:
            out=Path(name).resolve()/'Artifacts'
            c.unzip(archive([('HoyaNative.xcframework/Info.plist',b'public metadata')]),out)
            self.assertEqual((out/'HoyaNative.xcframework/Info.plist').read_bytes(),b'public metadata')

    def test_zip_traversal_duplicate_link_and_foreign_top_level_reject_before_write(self):
        link=zipfile.ZipInfo('HoyaNative.xcframework/link');link.create_system=3;link.external_attr=(stat.S_IFLNK|0o777)<<16
        for entries in [[('../escape',b'bad')],[('other/file',b'bad')],[('HoyaNative.xcframework/a',b'1'),('HoyaNative.xcframework/a',b'2')],[(link,b'../../outside')]]:
            with self.subTest(entries=entries),tempfile.TemporaryDirectory() as name:
                out=Path(name).resolve()/'Artifacts'
                with self.assertRaises(ValueError):c.unzip(archive(entries),out)
                self.assertFalse(out.exists())

    def test_existing_output_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as name:
            out=Path(name).resolve()/'Artifacts';out.mkdir();(out/'keep').write_bytes(b'original')
            with self.assertRaises(ValueError):c.unzip(archive([('HoyaNative.xcframework/a',b'new')]),out)
            self.assertEqual((out/'keep').read_bytes(),b'original')

    def test_only_three_fixed_packed_nodes_extend_original_lock(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();app=root/'app';app.mkdir()
            paths={key:root/(key.rsplit('/',1)[1]+'.tgz') for key in ['@hoyadb/client','@hoyadb/react-native','@hoyadb/testing']}
            for path in paths.values():path.write_bytes(b'checked fixture')
            manifest,lock=c.package_inputs(paths,app)
            import json
            old=json.loads((c.DATA/'package-lock.json').read_bytes())['packages']
            self.assertEqual(len(lock['packages']),481)
            self.assertTrue(all(lock['packages'][key]==row for key,row in old.items() if key))
            self.assertEqual(manifest['dependencies']['@hoyadb/testing'],'file:'+str(paths['@hoyadb/testing']))
            (app/'package-lock.json').write_text(json.dumps(lock))
            self.assertEqual(c.check_lock(app,lock)['packages'],480)
            lock['packages']['node_modules/react']['version']='0.0.0'
            with self.assertRaises(ValueError):c.check_lock(app,lock)

    def test_generated_info_adds_only_source_defined_new_arch_key(self):
        import plistlib
        original=plistlib.dumps({'CFBundleName':'Fixture'})
        result=c.derived_info(original)
        self.assertEqual(plistlib.loads(result),{'CFBundleName':'Fixture','RCTNewArchEnabled':True})
        with self.assertRaises(ValueError):c.derived_info(result)

    def test_packed_native_sdk_allows_its_large_regular_static_library_without_links(self):
        import tarfile
        def tar(name,raw,kind=tarfile.REGTYPE):
            data=io.BytesIO()
            with tarfile.open(fileobj=data,mode='w:gz') as archive:
                member=tarfile.TarInfo(name);member.size=len(raw);member.type=kind
                archive.addfile(member,io.BytesIO(raw))
            return data.getvalue()
        raw=b'0'*(17*1024**2)
        self.assertEqual(c.packed_files(tar('package/Artifacts/native.a',raw))['package/Artifacts/native.a'],raw)
        for name,kind in [('../escape',tarfile.REGTYPE),('other/a',tarfile.REGTYPE),('package/link',tarfile.SYMTYPE)]:
            with self.assertRaises(ValueError):c.packed_files(tar(name,b'',kind))

    def test_dependency_links_preserve_reviewed_scope_and_bin_roots(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();source=root/'source';source.mkdir();out=root/'modules';out.mkdir()
            for name in ['@scope','.bin','react-native']:(source/name).mkdir()
            (source/'@scope/pkg').mkdir();(source/'.package-lock.json').write_text('{}')
            links=c.link_dependencies(source,out)
            self.assertEqual(len(links),3)
            self.assertTrue((out/'@scope').is_symlink());self.assertTrue((out/'.bin').is_symlink())
            self.assertFalse((out/'.package-lock.json').exists())

    def test_only_exact_generated_lock_can_be_bound_after_ordinary_lock_command(self):
        import json
        with tempfile.TemporaryDirectory() as name:
            app=Path(name).resolve();path=app/'package-lock.json';expected={'packages':{'':{}}};pins={}
            path.write_text(json.dumps(expected));c.bind_generated_lock(pins,app,expected)
            self.assertEqual(pins[str(path)],c.record(path))
            path.write_text('{"packages":{}}')
            with self.assertRaises(ValueError):c.bind_generated_lock({},app,expected)


if __name__=='__main__':unittest.main()
