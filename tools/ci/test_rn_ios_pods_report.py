"""Pure synthetic report controls. No Ruby/Pod/sandbox/payload execution."""
import copy
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch
import rn_ios_pods_report as report_validator
import unittest
from rn_ios_pods_report import validate

class ReportTests(unittest.TestCase):
    def setUp(self):
        def spec(name):return {'version':'1.0','specification_path':'/gems/specifications/'+name+'.gemspec','gem_directory':'/gems/gems/'+name}
        targets={n:spec(n) for n in ['cocoapods','xcodeproj','plugin','inactive']}
        bootstrap={n:spec(n) for n in ['json','digest']}
        plugins={'plugin':targets['plugin']}
        self.data={'expected_files':{'/gems/json.rb':'1'*64,'/gems/tool.rb':'2'*64,'/gems/plugin.rb':'3'*64},
            'expected_plugins':{'/gems/plugin.rb':'3'*64},'expected_plugin_gems':{'plugin':'1.0'},
            'gem_home':'/gems','gem_paths':['/gems','/ruby/gems'],'ruby_path':'/ruby','ruby_description':'ruby fixture',
            'input_sha256':'4'*64,'identities_sha256':'5'*64,'reporter_path':'/owned/reporter.rb','reporter_sha256':'6'*64,
            '_identities':{'target_specs':targets,'stdlib_specs':{},'bootstrap_specs':bootstrap,
                           'builtin_features':{'thread.rb':{}},'reporter_only_additions':['digest']}}
        entry_features=['/gems/json.rb','thread.rb'];names=entry_features+['/gems/tool.rb','/gems/plugin.rb','/owned/reporter.rb']
        files=[{'feature':n,'path':None if n=='thread.rb' else n,'sha256':None if n=='thread.rb' else ({**self.data['expected_files'],'/owned/reporter.rb':'6'*64})[n]} for n in names]
        current={**bootstrap,**{n:targets[n] for n in ['cocoapods','xcodeproj','plugin']}}
        self.report={'schema':'hoyadb.pod.loaded-source/1','purpose':'Ordinary owned Pod install source observation only',
            'ruby_description':'ruby fixture','ruby_executable':'/ruby','gem_paths':['/gems','/ruby/gems'],
            'input_sha256':'4'*64,'identities_sha256':'5'*64,'reporter_sha256':'6'*64,
            'entry_specs':copy.deepcopy(bootstrap),'entry_features':entry_features,
            'spec_snapshots':{p:copy.deepcopy(current) for p in ['at_exit','warm','after']},
            'feature_snapshots':{p:list(names) for p in ['at_exit','warm','after']},
            'loaded_features':files,'loaded_plugin_specs':copy.deepcopy(plugins),'plugin_manager_observed':True,
            'warm_delta':{'added':[],'removed':[]},'collection_delta':{'added':[],'removed':[]},
            'original_exit':{'kind':'normal','status':None,'exception_class':None},'collection_error_classes':[]}
    def check(self,**kwargs):return validate(self.report,self.data,pod_exit=kwargs.get('pod_exit',0))
    def test_exact_facts_complete_without_activating_inactive_target(self):
        result=self.check();self.assertTrue(result['metadata_complete']);self.assertFalse(result['pod_graph_acceptance'])
        self.assertEqual(result['target_spec_count'],3);self.assertEqual(result['inactive_target_count'],1)
    def test_nonzero_or_boolean_external_exit_cannot_complete(self):
        for status in [9,False,None]:self.assertFalse(self.check(pod_exit=status)['metadata_complete'])
    def test_original_failure_or_exception_remains_incomplete(self):
        for value in [{'kind':'system_exit','status':7,'exception_class':'SystemExit'},
                      {'kind':'exception','status':None,'exception_class':'Failure'}]:
            self.report['original_exit']=value;self.assertFalse(self.check()['metadata_complete'])
    def test_system_exit_zero_is_preserved_and_can_have_complete_metadata(self):
        self.report['original_exit']={'kind':'system_exit','status':0,'exception_class':'SystemExit'}
        self.assertTrue(self.check()['metadata_complete'])
    def test_unknown_spec_retained_in_supplied_data_and_incomplete(self):
        self.report['spec_snapshots']['after']['unknown']={'version':'9','specification_path':None,'gem_directory':'/other'}
        result=self.check();self.assertFalse(result['metadata_complete']);self.assertEqual(result['unknown_spec_count'],1)
        self.assertIn('unknown',self.report['spec_snapshots']['after'])
    def test_wrong_spec_version_path_directory_or_missing_root_rejects(self):
        original=copy.deepcopy(self.report)
        for field in ['version','specification_path','gem_directory']:
            self.report=copy.deepcopy(original);self.report['spec_snapshots']['after']['cocoapods'][field]='different'
            self.assertFalse(self.check()['metadata_complete'])
        self.report=copy.deepcopy(original)
        for stage in self.report['spec_snapshots'].values():stage.pop('xcodeproj')
        self.assertFalse(self.check()['metadata_complete'])
    def test_unknown_feature_or_changed_hash_rejects(self):
        self.report['loaded_features'][0]['sha256']='0'*64
        result=self.check();self.assertFalse(result['metadata_complete']);self.assertEqual(result['unknown_feature_count'],1)
    def test_unknown_null_path_not_enrolled_by_suffix(self):
        self.report['loaded_features'].append({'feature':'unknown.so','path':None,'sha256':None})
        result=self.check();self.assertFalse(result['metadata_complete']);self.assertEqual(result['unknown_feature_count'],1)
    def test_reporter_source_is_only_exact_explicit_addition(self):
        self.report['loaded_features'][-1]['sha256']='0'*64
        self.assertFalse(self.check()['metadata_complete'])
    def test_missing_or_changed_plugin_and_unobserved_manager_reject(self):
        self.report['loaded_plugin_specs']={};self.assertFalse(self.check()['metadata_complete'])
        self.report['loaded_plugin_specs']=copy.deepcopy(self.data['_identities']['target_specs']);self.assertFalse(self.check()['metadata_complete'])
        self.report['plugin_manager_observed']=False;self.assertFalse(self.check()['metadata_complete'])
    def test_plugin_specs_alone_without_loaded_entrypoint_are_incomplete(self):
        self.report['loaded_features']=[f for f in self.report['loaded_features'] if f['feature']!='/gems/plugin.rb']
        for names in self.report['feature_snapshots'].values():names.remove('/gems/plugin.rb')
        self.assertFalse(self.check()['metadata_complete'])
    def test_stale_identity_or_wrong_runtime_paths_reject(self):
        original=copy.deepcopy(self.report)
        for field,value in [('input_sha256','0'*64),('identities_sha256','0'*64),('reporter_sha256','0'*64),('ruby_description','other'),('ruby_executable','/other'),('gem_paths',['/other'])]:
            self.report=copy.deepcopy(original);self.report[field]=value;self.assertFalse(self.check()['metadata_complete'])
    def test_collection_addition_remains_incomplete_even_known_source(self):
        self.report['feature_snapshots']['after'].append('/gems/known-but-late.rb')
        self.report['collection_delta']['added']=['/gems/known-but-late.rb']
        self.assertFalse(self.check()['metadata_complete'])
    def test_fabricated_delta_duplicate_features_or_missing_phase_rejects(self):
        original=copy.deepcopy(self.report)
        self.report['warm_delta']['added']=['fabricated'];self.assertFalse(self.check()['metadata_complete'])
        self.report=copy.deepcopy(original);self.report['loaded_features'].append(copy.deepcopy(self.report['loaded_features'][0]));self.assertFalse(self.check()['metadata_complete'])
        self.report=copy.deepcopy(original);self.report['spec_snapshots'].pop('at_exit');self.assertFalse(self.check()['metadata_complete'])
    def test_entry_bootstrap_and_collection_errors_remain_strict(self):
        self.report['entry_specs']['cocoapods']=self.data['_identities']['target_specs']['cocoapods'];self.assertFalse(self.check()['metadata_complete'])
        self.report['entry_specs']=copy.deepcopy(self.data['_identities']['bootstrap_specs'])
        self.report['collection_error_classes']=['LocalPrivateFailure'];result=self.check();self.assertFalse(result['metadata_complete'])
        self.assertNotIn('LocalPrivateFailure',str(result))
    def test_known_source_disappearing_during_operation_rejects(self):
        self.report['entry_features'].append('/gems/disappeared.rb')
        self.assertFalse(self.check()['metadata_complete'])
    def test_malformed_report_never_raises_or_accepts(self):
        for value in [None,{},[],{'schema':'x'}]:self.assertFalse(validate(value,self.data,pod_exit=0)['metadata_complete'])
