"""Read-only helper identity controls; never invoke OS/Xcode or runtime tools."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import rn_ios_host_tools as h


class ToolIdentities(unittest.TestCase):
    def test_hash_stream_binds_opened_fd_to_named_inode(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name).resolve()/'tool';path.write_bytes(b'old bytes')
            original=Path.open
            def replaced(selected,*args,**kwargs):
                stream=original(selected,*args,**kwargs)
                if selected==path and args==('rb',):
                    selected.rename(selected.with_name('old'))
                    with original(selected,'wb') as out:out.write(b'new bytes')
                return stream
            with patch.object(Path,'open',replaced):
                with self.assertRaisesRegex(ValueError,'file-changed'):h.hash_file(path)

    def test_exact_bytes_and_large_stream_do_not_execute(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name).resolve()/'tool';raw=b'inert native-shaped data'*100000;path.write_bytes(raw)
            row=h.hash_file(path)
            self.assertEqual(row,{'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)})

    def test_missing_tool_is_incomplete_and_error_text_is_local(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name).resolve()/'private-sentinel'
            with patch.object(h,'TOOLS',{'fixed':path}),patch.object(h,'CANONICAL',{path}):result=h.inventory()
            self.assertFalse(result['tools_complete']);self.assertFalse(result['tools']['fixed']['present'])
            self.assertNotIn('private-sentinel',str(h.shared(result)))

    def test_redirected_tool_does_not_read_an_unlisted_target(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();other=root/'unlisted';other.write_bytes(b'never read');link=root/'tool';link.symlink_to(other)
            with patch.object(h,'TOOLS',{'fixed':link}),patch.object(h,'CANONICAL',{link}),patch.object(h,'hash_file') as read:
                result=h.inventory()
            read.assert_not_called();self.assertFalse(result['tools_complete'])

    def test_shared_fields_exclude_canonical_paths_and_unknown_keys(self):
        value={'tools_complete':True,'tools':{'fixed':{'present':True,'sha256':'a'*64,'bytes':3,'canonical':'PRIVATE','error_type':'ValueError','raw':'PRIVATE'}}}
        self.assertNotIn('PRIVATE',str(h.shared(value)))

    def test_list_is_complete_fixed_known_helpers_and_source_has_no_launcher(self):
        import ast
        source=Path(h.__file__).read_text();tree=ast.parse(source)
        modules={n.names[0].name for n in ast.walk(tree) if isinstance(n,ast.Import)}
        self.assertTrue(modules.isdisjoint({'subprocess','ctypes','tarfile','zipfile'}))
        for label in ['sandbox','command','tr','rsync','git','git_upload_pack','tar','curl','bash','sh','env','find','head','basename','mkdir','mv','cp','rm','xcodebuild','clang','swiftc','simctl_wrapper','simctl','plistbuddy']:
            self.assertIn(label,h.TOOLS)
        self.assertEqual(len(h.TOOLS),25)

    def test_source_defined_rn_pod_architecture_check_has_fixed_sysctl_identity(self):
        self.assertEqual(h.TOOLS.get('sysctl'),Path('/usr/sbin/sysctl'))

    def test_successor_workflow_only_uploads_named_sanitized_records(self):
        root=Path(__file__).resolve().parents[2]
        text=(root/'.github/workflows/rn-ios-hosted-tools.yml').read_text()
        self.assertIn('python3 -B tools/ci/rn_ios_host_tools.py --out "$RUNNER_TEMP/hoyadb-rn-ios-helpers"',text)
        self.assertIn('path: ${{ runner.temp }}/hoyadb-rn-ios-helpers/hosted-helper-identities.json',text)
        self.assertNotIn('tool-identities-local.json',text)
        self.assertNotIn('providers-local.json',text)

    def test_wrapper_metadata_match_is_an_observation_and_never_runs_setup(self):
        import plistlib
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();wrapper=root/'simctl';wrapper.write_text('EXPECTED_VERSION="1051.54"\n')
            info=root/'Resources/Info.plist';info.parent.mkdir();info.write_bytes(plistlib.dumps({'CFBundleVersion':'1051.54'}))
            with patch.object(h,'TOOLS',{'simctl_wrapper':wrapper}),patch.object(h,'CANONICAL',{wrapper}),patch.object(h,'CORE_SIMULATOR',root):
                self.assertTrue(h.simulator_setup_facts()['installed_version_matches_wrapper'])
                info.write_bytes(plistlib.dumps({'CFBundleVersion':'different'}))
                facts=h.simulator_setup_facts()
            self.assertFalse(facts['installed_version_matches_wrapper']);self.assertFalse(facts['first_launch_executed'])

    def simulator_versions(self, wrapper_text, metadata):
        import plistlib
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();wrapper=root/'simctl';wrapper.write_text(wrapper_text)
            info=root/'Resources/Info.plist';info.parent.mkdir();raw=plistlib.dumps(metadata);info.write_bytes(raw)
            with patch.object(h,'TOOLS',{'simctl_wrapper':wrapper}),patch.object(h,'CANONICAL',{wrapper}),patch.object(h,'CORE_SIMULATOR',root):
                facts=h.simulator_setup_facts()
            self.assertEqual(facts['wrapper_sha256'],hashlib.sha256(wrapper_text.encode()).hexdigest())
            self.assertEqual(facts['metadata_sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(facts['metadata_bytes'],len(raw))
            self.assertFalse(facts['first_launch_executed'])
            self.assertEqual(set(facts),{'wrapper_sha256','metadata_sha256','metadata_bytes','expected_version','installed_version','installed_version_matches_wrapper','first_launch_executed'})
            self.assertNotIn(str(root),str(facts));self.assertNotIn('PRIVATE',str(facts))
            return facts

    def test_numeric_product_versions_are_retained_without_relaxing_exact_match(self):
        for installed,matched in [('1051.54',True),('1060.7',False)]:
            with self.subTest(installed=installed):
                facts=self.simulator_versions('EXPECTED_VERSION="1051.54"\n',{'CFBundleVersion':installed,'unrelated':'PRIVATE'})
                self.assertEqual(facts['expected_version'],'1051.54');self.assertEqual(facts['installed_version'],installed)
                self.assertIs(facts['installed_version_matches_wrapper'],matched)

    def test_unknown_installed_version_is_null_and_never_matches(self):
        for metadata in [{},{'CFBundleVersion':1051},{'CFBundleVersion':False},{'CFBundleVersion':''},{'CFBundleVersion':'PRIVATE'},{'CFBundleVersion':'1051.54\n'},{'CFBundleVersion':'1'*33}]:
            with self.subTest(metadata=metadata):
                facts=self.simulator_versions('EXPECTED_VERSION="1051.54"\n',metadata)
                self.assertEqual(facts['expected_version'],'1051.54');self.assertIsNone(facts['installed_version'])
                self.assertFalse(facts['installed_version_matches_wrapper'])

    def test_missing_ambiguous_or_unbounded_wrapper_version_is_null(self):
        for wrapper in ['', 'EXPECTED_VERSION="1051.54"\nEXPECTED_VERSION="1051.54"\n','EXPECTED_VERSION="PRIVATE"\n','EXPECTED_VERSION="'+'1'*33+'"\n']:
            with self.subTest(wrapper=wrapper):
                facts=self.simulator_versions(wrapper,{'CFBundleVersion':'1051.54'})
                self.assertIsNone(facts['expected_version']);self.assertEqual(facts['installed_version'],'1051.54')
                self.assertFalse(facts['installed_version_matches_wrapper'])


if __name__=='__main__':unittest.main()
