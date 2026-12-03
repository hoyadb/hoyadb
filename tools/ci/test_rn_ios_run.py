"""Pure fixed-recipe and admission failures; never dispatch tools."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import rn_ios_run as r


class FixedRunner(unittest.TestCase):
    def test_environment_preserves_home_and_drops_inherited_activation(self):
        parent={'HOME':'/Users/runner','DYLD_INSERT_LIBRARIES':'PRIVATE','RUBYOPT':'PRIVATE','NODE_OPTIONS':'PRIVATE','PATH':'PRIVATE'}
        with mock.patch.dict(r.os.environ,parent,clear=True):env=r.environment(Path('/tmp/owned'),Path('/tmp/node'),Path('/tmp/ruby'))
        self.assertEqual(env['HOME'],parent['HOME'])
        self.assertEqual(env['LANG'],'en_US.UTF-8');self.assertEqual(env['LC_ALL'],'en_US.UTF-8')
        self.assertTrue({'DYLD_INSERT_LIBRARIES','RUBYOPT','NODE_OPTIONS'}.isdisjoint(env))
        self.assertEqual(parent['PATH'],'PRIVATE')

    def test_xcode_manifest_cache_routes_only_child_env_to_existing_owned_swift_root(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();app=root/'app'
            parent={'HOME':'/Users/runner','SWIFTPM_MODULECACHE_OVERRIDE':'PRIVATE',
                    'SWIFTPM_TESTS_MODULECACHE':'PRIVATE','CLANG_MODULE_CACHE_PATH':'PRIVATE'}
            with mock.patch.dict(r.os.environ,parent,clear=True):
                env=r.environment(root,root/'node',r.RUBY)
            self.assertTrue({'SWIFTPM_MODULECACHE_OVERRIDE','SWIFTPM_TESTS_MODULECACHE','CLANG_MODULE_CACHE_PATH'}.isdisjoint(env))
            env['SWIFTPM_MODULECACHE_OVERRIDE']='PRIVATE';before=copy.deepcopy(env)
            boundary={'default_temp':root/'default-temp','manifest_cache':root/'manifest-cache'}
            with mock.patch.object(Path,'resolve',autospec=True,side_effect=lambda path,**kw:path):
                command,output=r.xcode_plan(root,app,env,boundary,app/'main.jsbundle')
            self.assertEqual(env,before)
            self.assertEqual(command['environment'],{**env,'SWIFTPM_MODULECACHE_OVERRIDE':str(root/'swift')})
            self.assertEqual(command['environment']['HOME'],parent['HOME'])
            self.assertTrue((root/'swift').is_dir())
            self.assertEqual(command['seconds'],1800)
            self.assertIn('(deny network*)',command['profile'])
            self.assertIn('(subpath "'+str(root/'swift')+'")',command['profile'])
            self.assertNotIn('(subpath "/Users/runner")',command['profile'])
            self.assertIn('CLANG_MODULE_CACHE_PATH='+str(root/'clang'),command['argv'])
            self.assertIn('SWIFT_MODULECACHE_PATH='+str(root/'swift'),command['argv'])
            self.assertEqual(command['argv'][command['argv'].index('-jobs')+1],'2')
            self.assertEqual(output,root/'derived/Build/Products/Debug-iphonesimulator/HoyaConsumer.app')

    def test_profile_keeps_network_and_global_configuration_denials(self):
        profile=r.profile([Path('/tmp/node')],[Path('/tmp/owned')],Path('/Users/runner'),Path('/tmp/ruby'))
        for value in ['(deny network*)','/Users/runner/.curlrc','/Users/runner/.netrc','/etc/gemrc','/Users/runner/.bundle','/tmp/ruby/etc/gemrc']:
            self.assertIn(value,profile)
        self.assertNotIn('(subpath "/Users/runner")',profile)
        with self.assertRaises(ValueError):r.profile([Path('/tmp/"bad')],[Path('/tmp/owned')],Path('/Users/runner'),Path('/tmp/ruby'))

    def test_ephemeral_manifest_cache_cannot_adopt_nonempty_or_symlink(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();home=root/'home';home.mkdir();temp=root/'T';temp.mkdir()
            with mock.patch.object(r,'default_temp',return_value=temp):
                value=r.cache_boundary(home)
                self.assertEqual(value['default_temp'],temp)
                (value['manifest_cache']/'unexpected').write_text('prior')
                with self.assertRaises(ValueError):r.cache_boundary(home)

    def test_host_gate_never_enrolls_changed_or_missing_inputs(self):
        before={'tools_complete':True,'tools':{'fixed':{'present':True,'sha256':'a'*64,'bytes':1}}}
        self.assertTrue(r.same_tools(before,copy.deepcopy(before)))
        changed=copy.deepcopy(before);changed['tools']['fixed']['sha256']='b'*64
        with self.assertRaises(ValueError):r.same_tools(before,changed)
        changed=copy.deepcopy(before);changed['tools_complete']=False
        with self.assertRaises(ValueError):r.same_tools(before,changed)

    def test_packaged_bundle_must_match_staged_exact_bytes(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();a=root/'accepted';b=root/'packaged';a.write_bytes(b'yes');b.write_bytes(b'no')
            with self.assertRaises(ValueError):r.check_packaged_bundle(a,b)
            b.write_bytes(b'yes');self.assertTrue(r.check_packaged_bundle(a,b))

    def test_public_result_is_allowlisted_and_excludes_private_reports(self):
        value=r.public_result({'candidate_run_id':47016492367,'ok':True,'error_type':'ValueError','raw':'PRIVATE','environment':'PRIVATE',
            'runtime':{'runtime_complete':True,'cleanup_complete':True,'created_device':'OWNED','launches':[{'mode':'all','pid':12}],
                       'reports':{'case_counts':{'all':51,'writer':1,'reader':1},'raw_report_sha256':['a'*64]*3,'envelope':'PRIVATE'}}})
        self.assertNotIn('PRIVATE',str(value));self.assertEqual(value['runtime']['reports']['case_counts']['all'],51)
        self.assertNotIn('envelope',value['runtime']['reports'])

    def test_http_failure_diagnostic_keeps_only_status_and_fixed_stage(self):
        from urllib.error import HTTPError
        error=HTTPError('https://PRIVATE.invalid/path?secret=PRIVATE',429,'PRIVATE',{'PRIVATE':'PRIVATE'},None)
        facts=r.failure_diagnostic(error,'npm-acquisition')
        error.close()
        self.assertEqual(facts,{'stage':'npm-acquisition','http_status':429})
        public=r.public_result({'ok':False,'diagnostic':{**facts,'url':'PRIVATE','body':'PRIVATE'}})
        self.assertEqual(public['diagnostic'],facts)
        self.assertNotIn('PRIVATE',str(public))

    def test_failure_diagnostic_does_not_share_exception_text_or_unknown_stage(self):
        self.assertEqual(r.failure_diagnostic(ValueError('PRIVATE'),'PRIVATE'),{'stage':'unknown'})
        self.assertEqual(r.public_result({'diagnostic':{'stage':'PRIVATE','http_status':True,'error':'PRIVATE'}})['diagnostic'],{'stage':'unknown'})

    def test_console_diagnostics_are_bounded_scalar_facts_not_nested_public_data(self):
        value={'ok':False,'error_type':'ValueError','diagnostic':{'stage':'native-containers-acquisition','http_status':403,'body':'PRIVATE'},
          'graph':{'PRIVATE':'PRIVATE'},'argv':['PRIVATE'],'environment':{'PRIVATE':'PRIVATE'},
          'phase_results':{'container-acquisition-0':{'pid':123,'exit':22,'timed_out':False,'ok':False,
            'cleanup_complete':True,'cli_reaped':True,'source_prepost_equal':True,'parent_environment_unchanged':True,'stdout':'PRIVATE'},
            'PRIVATE':{'pid':999,'exit':0}}}
        rows=r.console_diagnostics(value)
        self.assertEqual(rows[0],{'kind':'summary','stage':'native-containers-acquisition','status':'failed','error_type':'ValueError','http_status':403})
        self.assertEqual(rows[1],{'kind':'container-phase','phase_index':0,'phase':'container-acquisition-0',
          'pid':123,'exit':22,'timed_out':False,'ok':False,'cleanup_complete':True,'cli_reaped':True,
          'source_prepost_equal':True,'parent_environment_unchanged':True})
        self.assertNotIn('PRIVATE',str(rows));self.assertEqual(len(rows),2)
        self.assertTrue(all(type(v) in [str,int,bool,type(None)] for row in rows for v in row.values()))
        for malformed in [None,[],{'ok':'PRIVATE','error_type':'PRIVATE','diagnostic':{'stage':[],'http_status':True},
                                    'phase_results':{'container-acquisition-0':{'pid':True,'exit':'PRIVATE','timed_out':'PRIVATE'}}}]:
            with self.subTest(value=malformed):
                result=r.console_diagnostics(malformed)
                self.assertEqual(result[0],{'kind':'summary','stage':'unknown','status':'unknown'})
                self.assertNotIn('PRIVATE',str(result));self.assertLessEqual(len(result),4)

    def test_exact_native_and_javascript_download_metadata_are_required(self):
        rows=[{'id':key,'expired':False,'digest':'sha256:'+value,'workflow_run':{'id':47016492367,'head_sha':r.rn_ios.CANDIDATE_COMMIT}} for key,value in r.ARTIFACT_SHA.items()]
        self.assertTrue(r.check_downloads(rows))
        rows[0]['workflow_run']['id']=47016492368
        with self.assertRaises(ValueError):r.check_downloads(rows)

    def test_ruby_description_is_observed_not_assumed_and_version_only_is_bounded(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();(root/'logs').mkdir();(root/'tmp').mkdir()
            def phase(name,inputs,**kwargs):
                c=inputs['commands'][name]
                self.assertEqual(c['seconds'],30);self.assertEqual(c['argv'][1:3],['--disable-gems','-e'])
                self.assertEqual(c['argv'][-1],'STDOUT.write(RUBY_DESCRIPTION)')
                Path(c['stdout']).write_text('ruby 3.4.9 (2026-03-11 revision 76cca827ab) +PRISM [x86_64-darwin24]')
                return {'ok':True}
            with mock.patch.object(r,'run_phase',side_effect=phase):
                value=r.observe_ruby_description(root,{'HOME':'/Users/runner'},lambda:{})
            self.assertIn('+PRISM',value)

    def test_installed_native_payload_must_equal_exact_container_member(self):
        import io,tarfile
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();containers=root/'containers';containers.mkdir();ios=root/'ios';ios.mkdir()
            for archive,member,target in [
              ('reactnative-core-0.86.3-debug.tar.gz','React.xcframework/a/React','Pods/React-Core-prebuilt/React.xcframework/a/React'),
              ('reactnative-dependencies-0.86.3-debug.tar.gz','packages/react-native/third-party/ReactNativeDependencies.xcframework/a/Native','Pods/ReactNativeDependencies/framework/packages/react-native/ReactNativeDependencies.xcframework/a/Native'),
              ('hermes-ios-250829098.0.17-debug.tar.gz','./destroot/bin/hermesc','Pods/hermes-engine/destroot/bin/hermesc')]:
                raw=b'\xcf\xfa\xed\xfepublic exact native'
                with tarfile.open(containers/archive,'w:gz') as stream:
                    m=tarfile.TarInfo(member);m.size=len(raw);stream.addfile(m,io.BytesIO(raw))
                path=ios/target;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
            self.assertEqual(len(r.installed_native(ios,containers)),3)
            (ios/'Pods/hermes-engine/destroot/bin/hermesc').write_bytes(b'\xcf\xfa\xed\xfedifferent')
            with self.assertRaises(ValueError):r.installed_native(ios,containers)

    def test_receiver_cleanup_failure_keeps_owned_device_receipt_and_fails_acceptance(self):
        value=r.finish_runtime({'runtime_complete':True,'cleanup_complete':True,'created_device':'OWNED','launches':[{'mode':'all','pid':12}]},
          {'cleanup_incomplete':True},True)
        self.assertEqual(value['created_device'],'OWNED');self.assertEqual(value['launches'][0]['pid'],12)
        self.assertFalse(value['runtime_complete']);self.assertFalse(value['cleanup_complete'])
        value=r.finish_runtime({'runtime_complete':True,'cleanup_complete':True},{'cleanup_incomplete':False},False)
        self.assertFalse(value['runtime_complete']);self.assertFalse(value['source_prepost_equal'])

    def test_selected_metro_reads_resolver_use_watchman_and_owned_map_cache_is_created(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();env={'HOME':'/Users/runner'}
            with mock.patch.object(r,'record',return_value={'sha256':r.HERMESC_SHA}):
                plan=r.bundle_plan(root,root/'app',root/'node_modules',root/'node',env)
            source=(root/'metro.config.cjs').read_text()
            self.assertIn('resolver:{...base.resolver,useWatchman:false}',source)
            self.assertNotIn('watcher:{...base.watcher,useWatchman:false}',source)
            self.assertTrue((root/'cache/file-map').is_dir())
            self.assertEqual(plan['metro']['seconds'],300)

    def test_reviewed_simulator_metadata_drift_or_lost_version_match_rejects_each_phase(self):
        expected={'wrapper_sha256':'a'*64,'metadata_sha256':'b'*64,'metadata_bytes':874,
          'installed_version_matches_wrapper':True,'first_launch_executed':False}
        self.assertTrue(r.same_setup(expected,copy.deepcopy(expected)))
        for key,value in [('metadata_sha256','c'*64),('metadata_bytes',875),('wrapper_sha256','d'*64),('installed_version_matches_wrapper',False)]:
            changed=dict(expected);changed[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):r.same_setup(expected,changed)

    def test_pod_openssl_uses_owned_empty_pinned_config_without_inherited_settings(self):
        import hashlib,inspect
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();config=root/'config';config.mkdir();pins={}
            parent={'HOME':'/Users/runner','OPENSSL_CONF':'PRIVATE','OPENSSL_MODULES':'PRIVATE','OPENSSL_CONF_INCLUDE':'PRIVATE'}
            with mock.patch.dict(r.os.environ,parent,clear=True):env=r.environment(root,root/'node',r.RUBY)
            r.configure_openssl(env,config,pins)
            selected=config/'openssl-empty.cnf'
            self.assertEqual(selected.read_bytes(),b'')
            self.assertEqual(env['OPENSSL_CONF'],str(selected))
            self.assertEqual({key for key in env if key.startswith('OPENSSL_')},{'OPENSSL_CONF'})
            self.assertEqual(pins[str(selected)],{'bytes':0,'sha256':hashlib.sha256(b'').hexdigest()})
            selected.write_text('unreviewed include')
            self.assertNotEqual(pins[str(selected)],r.record(selected))
            self.assertIn('configure_openssl(env,config,extra_pins)',inspect.getsource(r.run))


if __name__=='__main__':unittest.main()
