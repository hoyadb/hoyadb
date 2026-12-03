"""Inert native-provider observation: hostile bytes and unrelated paths fail closed."""
import io
import struct
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import rn_ios_host as h


def macho(name='/usr/local/opt/gmp/lib/libgmp.10.dylib'):
    raw=name.encode()+b'\0'; length=(24+len(raw)+7)//8*8
    command=struct.pack('<6I',12,length,24,0,0x10000,0x10000)+raw
    command+=b'\0'*(length-len(command))
    return struct.pack('<8I',0xfeedfacf,0x1000007,3,6,1,length,0,0)+command


class HostObservation(unittest.TestCase):
    def test_reads_thin_image_import_without_loading_it(self):
        facts=h.macho(macho())
        self.assertEqual(facts['imports'],['/usr/local/opt/gmp/lib/libgmp.10.dylib'])
        self.assertEqual(facts['cpu'],0x1000007)

    def test_malformed_header_commands_and_names_reject(self):
        good=macho()
        for raw in [b'',good[:31],good[:-1],good[:20]+struct.pack('<I',0)+good[24:],
                    good[:36]+struct.pack('<I',0)+good[40:],
                    good[:-1].rstrip(b'\0')]:
            with self.subTest(length=len(raw)):
                with self.assertRaises(ValueError):h.macho(raw)

    def test_fat_bounds_duplicate_and_missing_x64_reject(self):
        thin=macho(); head=struct.pack('>II',0xcafebabe,1)
        fat=head+struct.pack('>IIIII',0x1000007,3,28,len(thin),0)+thin
        self.assertEqual(h.macho(fat),h.macho(thin))
        for raw in [fat[:20],head+struct.pack('>IIIII',0x1000007,3,27,len(thin),0)+thin,
                    head+struct.pack('>IIIII',0x100000c,3,28,len(thin),0)+thin,
                    struct.pack('>II',0xcafebabe,2)+struct.pack('>IIIII',0x1000007,3,48,len(thin),0)*2+thin]:
            with self.assertRaises(ValueError):h.macho(raw)

    def test_unrelated_or_injected_imports_never_expand_discovery(self):
        for name in ['/Users/person/private.dylib','@rpath/unknown.dylib','/usr/local/opt/other/lib/x.dylib']:
            with self.assertRaisesRegex(ValueError,'unreviewed-import'):h.import_label(name)
        self.assertEqual(h.import_label('/usr/lib/libSystem.B.dylib'),'system')
        self.assertEqual(h.import_label('/usr/local/opt/openssl@3/lib/libssl.3.dylib'),'ssl')

    def test_observation_never_executes_or_auto_approves(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve(); lib=root/'gmp/1.0/lib';lib.mkdir(parents=True);p=lib/'lib.dylib';p.write_bytes(macho(str(p)))
            with patch.object(h,'CELLAR',root),patch.object(h,'PROVIDERS',{'gmp':p}),patch.object(h,'formula_metadata',return_value={}):
                result=h.observe_providers()
            self.assertFalse(result['activation_reviewed'])
            self.assertEqual(result['providers']['gmp']['sha256'],h.digest(p.read_bytes()))
            self.assertNotIn(str(root),str(h.sanitize(result)))

    def test_unknown_missing_or_changed_bytes_never_claim_complete(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();p=root/'missing'
            with patch.object(h,'PROVIDERS',{'gmp':p}):result=h.observe_providers()
            self.assertFalse(result['observation_complete'])
            self.assertFalse(result['providers']['gmp']['present'])

    def test_fixed_canonical_crypto_import_is_compared_without_cellar_discovery(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();lib=root/'openssl@3/3.6.3/lib';lib.mkdir(parents=True)
            crypto=lib/'libcrypto.3.dylib';ssl=lib/'libssl.3.dylib'
            crypto.write_bytes(macho('/usr/lib/libSystem.B.dylib'));ssl.write_bytes(macho(str(crypto)))
            selected=root/'opt';selected.mkdir();(selected/'crypto').symlink_to(crypto);(selected/'ssl').symlink_to(ssl)
            with patch.object(h,'CELLAR',root),patch.object(h,'PROVIDERS',{'crypto':selected/'crypto','ssl':selected/'ssl'}),patch.object(h,'formula_metadata',return_value={}):
                result=h.observe_providers()
            self.assertTrue(result['observation_complete'])
            self.assertEqual(result['providers']['ssl']['import_labels'],['crypto'])

    def test_unknown_import_retains_hash_and_count_without_raw_path(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();lib=root/'gmp/6.3.0/lib';lib.mkdir(parents=True);p=lib/'libgmp.10.dylib'
            p.write_bytes(macho('/PRIVATE_UNREVIEWED/image.dylib'))
            with patch.object(h,'CELLAR',root),patch.object(h,'PROVIDERS',{'gmp':p}),patch.object(h,'formula_metadata',return_value={}):result=h.observe_providers()
            shared=h.sanitize(result)
            self.assertFalse(shared['observation_complete']);self.assertEqual(shared['providers']['gmp']['unclassified_import_count'],1)
            self.assertEqual(len(shared['providers']['gmp']['unclassified_import_sha256'][0]),64)
            self.assertNotIn('PRIVATE_UNREVIEWED',str(shared))

    def test_primary_gnu_formula_download_url_is_kept_without_inventing_mirror(self):
        fields={'version':'6.3.0','license':'LGPL-3.0-or-later OR GPL-2.0-or-later','source_url':'https://ftpmirror.gnu.org/gmp/gmp-6.3.0.tar.xz','source_sha256':'a'*64}
        self.assertEqual(h.public_metadata(fields).get('source_url'),fields['source_url'])

    def test_path_replacement_after_open_never_binds_old_bytes_to_new_identity(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name).resolve()/'provider';path.write_bytes(b'old image')
            original=Path.open
            def replace_after_open(selected,*args,**kwargs):
                stream=original(selected,*args,**kwargs)
                if selected==path and args==('rb',):
                    selected.rename(selected.with_name('old-provider'))
                    with original(selected,'wb') as new:new.write(b'new image')
                return stream
            with patch.object(Path,'open',replace_after_open):
                with self.assertRaisesRegex(ValueError,'file-changed'):h.read(path)

    def test_public_provider_fields_withhold_private_urls_and_arbitrary_text(self):
        fields={'version':'3.6.1','license':'Apache-2.0','source_url':'https://github.com/openssl/openssl/releases/download/openssl-3.6.1/openssl-3.6.1.tar.gz','source_sha256':'a'*64}
        self.assertFalse(h.public_metadata(fields)['metadata_withheld_or_unknown'])
        for url in ['https://user:pass@github.com/openssl/openssl/x','https://github.com/openssl/openssl/x?secret=value',
                    'https://private.example/x','file:///Users/private','https://github.com/openssl/openssl/x#secret',
                    'https://github.com:443/openssl/openssl/x','https://github.com/openssl/openssl/../private']:
            with self.subTest(url=url):
                result=h.public_metadata(dict(fields,source_url=url))
                self.assertTrue(result['metadata_withheld_or_unknown'])
                self.assertNotIn('source_url',result)
        for key in ['version','license','source_sha256']:
            result=h.public_metadata(dict(fields,**{key:'PRIVATE\nSENTINEL'}))
            self.assertNotIn(key,result)
            self.assertNotIn('SENTINEL',str(result))

    def test_formula_metadata_records_only_selected_public_fields_and_hashes(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();version=root/'gmp/6.3.0';(version/'.brew').mkdir(parents=True)
            (version/'INSTALL_RECEIPT.json').write_text('{"source":{"versions":{"stable":"6.3.0"}},"private":"SENTINEL"}')
            (version/'.brew/gmp.rb').write_text('  url "https://ftp.gnu.org/gnu/gmp/gmp-6.3.0.tar.xz"\n  sha256 "'+'a'*64+'"\n  license any_of: ["LGPL-3.0-or-later", "GPL-2.0-or-later"]\n')
            with patch.object(h,'CELLAR',root):result=h.formula_metadata('gmp',version/'lib/libgmp.10.dylib')
            self.assertFalse(result['public']['metadata_withheld_or_unknown'])
            self.assertEqual(result['public']['version'],'6.3.0')
            self.assertNotIn('SENTINEL',str(result))

    def test_observer_source_cannot_launch_processes_or_extract_archives(self):
        import ast
        tree=ast.parse(Path(h.__file__).read_text())
        imports={node.names[0].name for node in ast.walk(tree) if isinstance(node,ast.Import)}
        self.assertTrue(imports.isdisjoint({'subprocess','ctypes','tarfile','zipfile'}))
        self.assertNotIn('os.system',Path(h.__file__).read_text())

    def test_workflow_observes_only_named_outputs_on_review_branch(self):
        root=Path(__file__).resolve().parents[2]
        text=(root/'.github/workflows/rn-ios-hosted-tools.yml').read_text()
        for item in ['macos-26-intel','contents: read','codex/rn-ios-hosted-20261203','persist-credentials: false','hosted-tool-observation.json']:
            self.assertIn(item,text)
        # Inspect actual upload paths across both jobs. Text after the first
        # upload also contains the acceptance job's unittest discovery globs.
        import re
        uploads=re.findall(r'uses: actions/upload-artifact@[^\n]+\n((?:        [^\n]*\n|\n)*)',text)
        paths=[]
        for upload in uploads:
            selected=re.findall(r'^          path: (.+)$',upload,re.M)
            self.assertEqual(len(selected),1)
            self.assertNotIn('*',selected[0])
            paths.extend(selected)
        self.assertEqual(len(paths),4)
        self.assertEqual(set(paths),{
            '${{ runner.temp }}/hoyadb-rn-ios-xcode-setup/hosted-xcode-setup.json',
            '${{ runner.temp }}/hoyadb-rn-ios-tools/hosted-tool-observation.json',
            '${{ runner.temp }}/hoyadb-rn-ios-helpers/hosted-helper-identities.json',
            '${{ runner.temp }}/hoyadb-rn-ios-public-report/acceptance.json'})
        for item in ['native-tools','xcodebuild','pod install','ruby --version','continue-on-error','secrets.']:
            self.assertNotIn(item,text)


if __name__=='__main__':unittest.main()
