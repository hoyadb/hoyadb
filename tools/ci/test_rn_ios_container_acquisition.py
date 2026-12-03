"""Pure fake curl phases; no network, tool payload or owned-process execution."""
import copy
import hashlib
import inspect
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from urllib.error import HTTPError
import rn_ios_run as r


class ContainerAcquisition(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root/'logs').mkdir(); (self.root/'tmp').mkdir()
        self.out = self.root/'containers'
        self.bodies = {name:('public fixture '+name).encode() for name in r.CONTAINERS}
        self.catalog = {name:(row[0],len(self.bodies[name]),hashlib.sha256(self.bodies[name]).hexdigest(),
                             hashlib.sha512(self.bodies[name]).hexdigest()) for name,row in r.CONTAINERS.items()}
        self.calls = []
        self.integrity = mock.Mock(return_value={'fixed-source':'unchanged'})

    def fake_phase(self, name, inputs, **kwargs):
        c = inputs['commands'][name]; self.calls.append((name,c,kwargs))
        partial = Path(c['outputs'][0])
        label = partial.name.removesuffix('.partial')
        partial.write_bytes(self.bodies[label])
        Path(c['stdout']).write_text('200\n'); Path(c['stderr']).write_bytes(b'')
        return {'ok':True,'exit':0,'timed_out':False,'cleanup':{'cleanup_incomplete':False},
                'source_prepost_equal':True,'parent_environment_unchanged':True}

    def invoke(self, phase=None, catalog=None, phase_results=None):
        # Bridge the old private helper signature so RED exercises its actual
        # urllib403 path, rather than merely failing on a new keyword argument.
        blocked=HTTPError('PRIVATE',403,'PRIVATE',None,None)
        self.addCleanup(blocked.close)
        with mock.patch.object(r,'CONTAINERS',self.catalog if catalog is None else catalog), \
             mock.patch.object(r,'run_phase',side_effect=phase or self.fake_phase), \
             mock.patch.object(r.npm,'fetch_public',side_effect=blocked) as old:
            if 'integrity' in inspect.signature(r.acquire_containers).parameters:
                options={'integrity':self.integrity}
                if 'phase_results' in inspect.signature(r.acquire_containers).parameters:options['phase_results']=phase_results
                value=r.acquire_containers(self.out,**options)
            else:
                value=r.acquire_containers(self.out)
            self.assertEqual(old.call_count,0)
            return value

    def test_default_curl_replaces_the_observed_urllib403_without_changing_exact_inputs(self):
        parent = {'HOME':'/Users/runner','HTTPS_PROXY':'PRIVATE','http_proxy':'PRIVATE','ALL_PROXY':'PRIVATE',
                  'CURL_CA_BUNDLE':'PRIVATE','DYLD_INSERT_LIBRARIES':'PRIVATE','PATH':'PRIVATE'}
        before=copy.deepcopy(self.catalog)
        with mock.patch.dict(os.environ,parent,clear=True):
            self.invoke()
            self.assertEqual(dict(os.environ),parent)
        self.assertEqual(self.catalog,before); self.assertEqual(len(self.calls),3)
        for name,c,kw in self.calls:
            label=Path(c['outputs'][0]).name.removesuffix('.partial')
            self.assertEqual(c['argv'][:2],[str(r.host_tools.TOOLS['curl']),'-q'])
            self.assertEqual(c['argv'][-1],self.catalog[label][0])
            self.assertEqual(c['environment']['HOME'],parent['HOME'])
            self.assertEqual(set(c['environment']),{'HOME','PATH','LANG','LC_ALL','TMPDIR','CURL_HOME'})
            self.assertEqual(Path(c['environment']['CURL_HOME']),self.root/'container-curl-home')
            self.assertEqual(list((self.root/'container-curl-home').iterdir()),[])
            self.assertIn('--fail',c['argv']); self.assertIn('--location',c['argv'])
            self.assertEqual(c['argv'][c['argv'].index('--max-filesize')+1],str(self.catalog[label][1]))
            self.assertEqual(c['argv'][c['argv'].index('--connect-timeout')+1],'30')
            self.assertEqual(c['argv'][c['argv'].index('--max-time')+1],'120')
            self.assertEqual(c['seconds'],125)
            for option in ['--proto','--proto-redir']:
                self.assertEqual(c['argv'][c['argv'].index(option)+1],'=https')
            self.assertNotIn('--insecure',c['argv']);self.assertNotIn('--user-agent',c['argv'])
            self.assertNotIn('--retry',c['argv']);self.assertNotIn('--netrc',c['argv'])
            self.assertIs(kw['integrity'],self.integrity)
            self.assertIs(kw['cleanup'],r.cleanup)
            self.assertIs(kw['popen'],r.subprocess.Popen)
            final=self.out/label
            self.assertEqual(final.read_bytes(),self.bodies[label]);self.assertEqual(final.stat().st_mode&0o777,0o444)
        self.assertFalse(list(self.out.glob('*.partial')))

    def test_each_failed_exit_timeout_cleanup_or_source_check_rejects_and_removes_partial(self):
        for changes in [{'ok':False,'exit':22},{'ok':False,'timed_out':True},
                        {'ok':False,'cleanup':{'cleanup_incomplete':True}},
                        {'ok':False,'source_prepost_equal':False}]:
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as name:
                original=self.root,self.out
                self.root=Path(name).resolve();self.out=self.root/'containers'
                (self.root/'logs').mkdir();(self.root/'tmp').mkdir()
                def fail(phase,inputs,**kwargs):
                    return {**self.fake_phase(phase,inputs,**kwargs),**changes}
                with self.assertRaises(ValueError):self.invoke(fail)
                self.assertEqual(list(self.out.iterdir()),[])
                self.root,self.out=original

    def test_observed_http_failure_retains_only_safe_status_and_stage(self):
        def fail(name,inputs,**kwargs):
            value=self.fake_phase(name,inputs,**kwargs)
            Path(inputs['commands'][name]['stdout']).write_text('403\n')
            return {**value,'ok':False,'exit':22}
        with self.assertRaises(HTTPError) as caught:self.invoke(fail)
        self.assertEqual(r.failure_diagnostic(caught.exception,'native-containers-acquisition'),
                         {'stage':'native-containers-acquisition','http_status':403})
        caught.exception.close()
        self.assertEqual(list(self.out.iterdir()),[])

    def test_failed_phase_retains_only_fixed_safe_process_facts_before_raise(self):
        phases={}
        def fail(name,inputs,**kwargs):
            value=self.fake_phase(name,inputs,**kwargs)
            return {**value,'ok':False,'pid':321,'exit':6,'cleanup':{'cleanup_incomplete':False,'cli_reaped':True,'PRIVATE':'PRIVATE'},
                    'argv':['PRIVATE'],'environment':{'PRIVATE':'PRIVATE'},'stderr':'PRIVATE'}
        with self.assertRaises(ValueError):self.invoke(fail,phase_results=phases)
        self.assertEqual(phases,{'container-acquisition-0':{'phase_index':0,'phase':'container-acquisition-0',
          'pid':321,'exit':6,'ok':False,'timed_out':False,'cleanup_complete':True,'cli_reaped':True,
          'source_prepost_equal':True,'parent_environment_unchanged':True}})
        self.assertNotIn('PRIVATE',str(r.public_result({'phase_results':phases})))
        import inspect
        self.assertIn("phase_results=result['phase_results']",inspect.getsource(r.run))

    def test_malformed_status_cannot_manufacture_http_diagnostic(self):
        def fail(name,inputs,**kwargs):
            value=self.fake_phase(name,inputs,**kwargs)
            Path(inputs['commands'][name]['stdout']).write_text('403 PRIVATE\n')
            return {**value,'ok':False,'exit':22}
        with self.assertRaises(ValueError):self.invoke(fail)
        self.assertEqual(list(self.out.iterdir()),[])

    def test_successful_exit_cannot_admit_wrong_size_sha256_or_sha512(self):
        for field in [1,2,3]:
            with self.subTest(field=field),tempfile.TemporaryDirectory() as name:
                original=self.root,self.out;self.root=Path(name).resolve();self.out=self.root/'containers'
                (self.root/'logs').mkdir();(self.root/'tmp').mkdir()
                catalog=copy.deepcopy(self.catalog);label=next(iter(catalog));row=list(catalog[label]);row[field]=row[field]+1 if field==1 else '0'*len(row[field]);catalog[label]=tuple(row)
                with self.assertRaises(ValueError):self.invoke(catalog=catalog)
                self.assertEqual(list(self.out.iterdir()),[])
                self.root,self.out=original

    def test_missing_or_symlink_download_is_not_adopted(self):
        def bad(name,inputs,**kwargs):
            value=self.fake_phase(name,inputs,**kwargs);p=Path(inputs['commands'][name]['outputs'][0]);p.unlink();p.symlink_to(self.root/'foreign')
            return value
        with self.assertRaises(ValueError):self.invoke(bad)
        self.assertEqual(list(self.out.iterdir()),[])

    def test_existing_output_or_curl_configuration_is_never_reused(self):
        (self.root/'container-curl-home').mkdir();(self.root/'container-curl-home/.curlrc').write_text('PRIVATE')
        with self.assertRaises(ValueError):self.invoke()
        self.assertEqual(self.calls,[])
        self.assertEqual((self.root/'container-curl-home/.curlrc').read_text(),'PRIVATE')

    def test_acquisition_network_scope_is_separate_from_runtime_network_denial(self):
        self.invoke()
        for _,c,_ in self.calls:
            self.assertIn('(deny process-fork)',c['profile'])
            self.assertIn('(deny process-exec',c['profile'])
            self.assertIn('(deny file-write*',c['profile'])
            self.assertIn('(literal "/usr/bin/curl")',c['profile'])
            self.assertIn(str(Path(c['environment']['HOME'])/'.curlrc'),c['profile'])
            self.assertNotIn('(subpath '+r.literal(Path(c['environment']['HOME']))+')',c['profile'])
        self.assertIn('(deny network*)',r.profile([Path('/usr/bin/curl')],[self.root/'tmp'],Path('/Users/runner'),r.RUBY))

if __name__=='__main__':unittest.main()
