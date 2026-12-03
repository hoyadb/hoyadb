"""Pure mocked first-launch guard/timeout checks; never runs Apple tools/sudo."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import subprocess
import signal
import sys
from contextlib import ExitStack
from types import SimpleNamespace
import rn_ios_xcode_setup as s


class FirstLaunch(unittest.TestCase):
 def test_selected_metadata_and_developer_paths_are_exact(self):
  import os
  env={'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'github-hosted','RUNNER_OS':'macOS','RUNNER_ARCH':'X64','GITHUB_REPOSITORY':'hoyadb/hoyadb','GITHUB_REF':'refs/heads/codex/rn-ios-hosted-20261203','HOME':'/Users/runner','RUNNER_TEMP':'/private/tmp','GITHUB_EVENT_NAME':'workflow_dispatch'}
  with patch.dict(os.environ,env,clear=True),patch.object(s.os,'uname',return_value=Mock(sysname='Darwin',machine='x86_64')),patch.object(s,'record',return_value={'sha256':s.XCODE_METADATA_SHA256}) as observed:
   self.assertTrue(s.fresh_host(Path('/private/tmp/hoyadb-rn-ios-xcode-setup')))
  observed.assert_called_once_with(Path('/Applications/Xcode_26.5.app/Contents/version.plist'))
  result,launch,_clean,_process=self.invoke()
  self.assertEqual(s.child_environment({'HOME':'/Users/runner'},Path('/owned'))['DEVELOPER_DIR'],'/Applications/Xcode_26.5.app/Contents/Developer')
 def test_push_is_not_explicit_manual_provisioning(self):
  import os
  env={'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'github-hosted','RUNNER_OS':'macOS','RUNNER_ARCH':'X64','GITHUB_REPOSITORY':'hoyadb/hoyadb','GITHUB_REF':'refs/heads/codex/rn-ios-hosted-20261203','HOME':'/Users/runner','RUNNER_TEMP':'/private/tmp','GITHUB_EVENT_NAME':'push'}
  with patch.dict(os.environ,env,clear=True),patch.object(s.os,'uname',return_value=Mock(sysname='Darwin',machine='x86_64')),patch.object(s,'record',return_value={'sha256':s.XCODE_METADATA_SHA256}):
   self.assertFalse(s.fresh_host(Path('/private/tmp/hoyadb-rn-ios-xcode-setup')))
 def test_default_off_and_non_hosted_context_never_launch(self):
  with tempfile.TemporaryDirectory() as name:
   for enabled in [False,True]:
    launch=Mock()
    with self.assertRaises(ValueError):s.run(Path(name)/'new',enabled,popen=launch)
    launch.assert_not_called()
 def invoke(self,*,timeout=False,post_match=True,drift=False,worker_change=None,host_change=False,setup_rows=None,tool_rows=None):
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);root=Path(temp.name).resolve();out=root/'new';tool=root/'xcodebuild';tool.write_bytes(b'Apple pinned fixture never run')
  process=Mock(pid=1234,returncode=0)
  facts={'activation_reviewed':False,'observation_complete':True,'providers':{'fixed':{'present':True,'sha256':'a'*64}}}
  after={'activation_reviewed':False,'observation_complete':True,'providers':{'fixed':{'present':True,'sha256':('b' if drift else 'a')*64}}}
  bootstrap={'path':'/Users/runner/hostedtoolcache/Python/3.14.10/x64/bin/python3.14','bytes':123,'sha256':'a'*64}
  def wait(timeout):
   if timeout==330 and timed:raise subprocess.TimeoutExpired('owned',330)
   context=s.load(out/'supervisor-input-local.json')
   receipt={'worker_flags':s.WORKER_FLAGS,'worker_uid':0,'pid':321,'session':321,'group':321,'exit':0,'timed_out':False,'error_type':None,'tools_unchanged':True,'input_sha256':s.record(out/'supervisor-input-local.json')['sha256'],'source':context['source'],'python':context['python'],'cleanup':{'cli_reaped':True,'group_absent':True,'cleanup_incomplete':False,'cleanup_errors':[]}}
   if worker_change:receipt.update(worker_change)
   if not (out/'supervisor-result-local.json').exists():s.write(out/'supervisor-result-local.json',receipt)
   return 0
  timed=timeout;process.wait.side_effect=wait
  import hashlib
  with patch.object(s,'fresh_host',side_effect=[True,not host_change]),patch.object(s,'XCODEBUILD',tool),patch.object(s,'XCODEBUILD_SHA256',hashlib.sha256(tool.read_bytes()).hexdigest()),patch.object(s,'runtime_identity',return_value=bootstrap),patch.object(s,'provider_observation',side_effect=[facts,after]),patch.object(s,'setup_observation',side_effect=setup_rows or [{'installed_version_matches_wrapper':False},{'installed_version_matches_wrapper':post_match}]),patch.object(s,'tool_observation',return_value=tool_rows or {'tools_complete':True,'tools':{}}):
   launch=Mock(return_value=process);result=s.run(out,True,popen=launch)
  return result,launch,out,process
 def test_authorized_exact_pair_still_requires_fresh_worker_and_retains_mismatch(self):
  import copy,json
  reviewed=json.loads(Path(__file__).with_name('rn_ios_hosted_reviewed_tools.json').read_bytes())
  facts=reviewed['simulator_setup']
  result,launch,_out,_process=self.invoke(setup_rows=[copy.deepcopy(facts),copy.deepcopy(facts)],tool_rows=reviewed)
  self.assertTrue(result['setup_complete']);self.assertTrue(result['attempted']);self.assertTrue(result['worker_complete'])
  self.assertEqual(result['simulator_compatibility'],'compatibility-test-authorized')
  self.assertFalse(result['installed_version_matches_wrapper']);launch.assert_called_once()
 def test_authorized_pair_cannot_replace_worker_cleanup_or_provider_evidence(self):
  import copy,json
  reviewed=json.loads(Path(__file__).with_name('rn_ios_hosted_reviewed_tools.json').read_bytes());facts=reviewed['simulator_setup']
  for options in [{'worker_change':{'tools_unchanged':False}},{'worker_change':{'cleanup':{'cli_reaped':True,'group_absent':False,'cleanup_incomplete':True,'cleanup_errors':[]}}},{'drift':True}]:
   with self.subTest(options=options):
    result,_launch,_out,_process=self.invoke(setup_rows=[copy.deepcopy(facts),copy.deepcopy(facts)],tool_rows=reviewed,**options)
    self.assertFalse(result['setup_complete'])
 def test_exact_command_once_bounded_and_home_unchanged(self):
  result,launch,_clean,process=self.invoke();self.assertTrue(result['setup_complete'])
  argv=launch.call_args.args[0];self.assertEqual(argv[0:2],['/usr/bin/sudo','-n']);self.assertEqual(argv[3:6],['-I','-B','-S']);self.assertIn('--worker',argv)
  self.assertNotIn('-checkForNewerComponents',argv);self.assertNotIn('-downloadAllPlatforms',argv)
  import os
  self.assertEqual(launch.call_args.kwargs['env']['HOME'],os.environ['HOME'])
  process.wait.assert_called_once_with(timeout=330)
 def test_timeout_remains_incomplete_even_if_cleanup_and_post_match(self):
  result,launch,clean,process=self.invoke(timeout=True);self.assertFalse(result['setup_complete']);self.assertTrue(result['timed_out'])
 def test_version_mismatch_and_provider_drift_never_pass(self):
  for kwargs in [{'post_match':False},{'drift':True}]:
   with self.subTest(kwargs=kwargs):self.assertFalse(self.invoke(**kwargs)[0]['setup_complete'])
 def test_post_selected_metadata_or_host_drift_stays_incomplete(self):
  self.assertFalse(self.invoke(host_change=True)[0]['setup_complete'])
 def test_shared_summary_retains_identity_cleanup_without_raw_context(self):
  _result,_launch,out,_process=self.invoke()
  public=s.load(out/'hosted-xcode-setup.json')
  self.assertEqual(public['bootstrap_python']['version'],'3.14.10')
  self.assertEqual(public['bootstrap_python']['sha256'],'a'*64)
  self.assertEqual(public['setup']['worker']['pid'],321)
  self.assertTrue(public['setup']['worker']['cleanup']['group_absent'])
  self.assertNotIn(str(out),(out/'hosted-xcode-setup.json').read_text())
  self.assertTrue((out/'pre-provider-observation-local.json').is_file())
 def test_invalid_worker_receipts_never_pass_post_observation(self):
  for change in [{'worker_uid':False},{'exit':False},{'input_sha256':'wrong'},
                 {'source':{}},{'python':{}},{'timed_out':True},{'tools_unchanged':False},
                 {'cleanup':{'cli_reaped':True,'group_absent':False,'cleanup_incomplete':False,'cleanup_errors':[]}}]:
   with self.subTest(change=change):self.assertFalse(self.invoke(worker_change=change)[0]['setup_complete'])
 def test_actual_spawn_error_shape_preserves_original_oserror(self):
  result,_launch,out,_process=self.invoke(worker_change={'pid':None,'session':None,'group':None,'exit':None,'cleanup':None,'error_type':'OSError'})
  self.assertFalse(result['setup_complete'])
  self.assertEqual(result['worker']['error_type'],'OSError')
  self.assertEqual(s.load(out/'hosted-xcode-setup.json')['setup']['worker']['error_type'],'OSError')


class PrivilegedSupervisor(unittest.TestCase):
 def test_actual_xcode_spawn_oserror_writes_original_receipt_without_retry(self):
  with tempfile.TemporaryDirectory() as name:
   out,digest=self.worker_context(Path(name).resolve())
   original=s.supervise;launch=Mock(side_effect=OSError('private spawn detail'))
   with patch.object(s.sys,'flags',SimpleNamespace(isolated=1,ignore_environment=1,no_site=1,dont_write_bytecode=1)),patch.object(s.signal,'signal',return_value=signal.SIG_DFL),patch.object(s,'supervise',side_effect=lambda out,env:original(out,env,popen=launch)),patch.object(s,'owned_cleanup') as clean:
    result=s.worker(out,digest)
   self.assertEqual(launch.call_count,1);clean.assert_not_called()
   self.assertEqual(result['error_type'],'OSError');self.assertIsNone(result['cleanup'])
   raw=s.load(out/'supervisor-result-local.json')
   self.assertEqual(raw['error_type'],'OSError');self.assertNotIn('private spawn detail',str(raw))
   self.assertFalse(s.worker_complete(raw,s.load(out/'supervisor-input-local.json'),digest))
 def test_root_receipt_handoff_uses_new_owned_fd_only(self):
  with tempfile.TemporaryDirectory() as name:
   path=Path(name).resolve()/'receipt.json'
   with patch.object(s.os,'fchown') as owner:
    s.write(path,{'counts_only':True},owner=(501,20))
   self.assertEqual(owner.call_count,1)
   fd,uid,gid=owner.call_args.args
   self.assertIs(type(fd),int);self.assertEqual((uid,gid),(501,20))
   self.assertEqual(path.stat().st_mode & 0o777,0o600)
   self.assertEqual(s.load(path),{'counts_only':True})
 def worker_context(self, root):
  import os
  out=root/s.BASENAME;out.mkdir();(out/'tmp').mkdir()
  tool=root/'xcodebuild';tool.write_bytes(b'not executed')
  source=Path(s.__file__).resolve()
  python={'path':'/Users/runner/hostedtoolcache/Python/3.14.10/x64/bin/python3.14','bytes':100,'sha256':'a'*64}
  context={'host':s.HOST_ENV,'output':str(out),'runner_temp':str(root),'parent_uid':os.getuid(),'source':{'path':str(source),**s.record(source)},'python':python,'environment':s.child_environment(s.HOST_ENV,out)}
  # Match the fixed environment to the synthetic selected-tool path.
  context['environment']['DEVELOPER_DIR']=str(tool.parents[2])
  s.write(out/'supervisor-input-local.json',context)
  stack=ExitStack();self.addCleanup(stack.close)
  for item in [patch.object(s.os,'geteuid',return_value=0),patch.object(s.os,'uname',return_value=Mock(sysname='Darwin',machine='x86_64')),patch.object(s,'XCODEBUILD',tool),patch.object(s,'XCODEBUILD_SHA256',s.record(tool)['sha256']),patch.object(s,'runtime_identity',return_value=python)]:stack.enter_context(item)
  return out,s.record(out/'supervisor-input-local.json')['sha256']
 def test_worker_rejects_missing_actual_isolation_before_child(self):
  with tempfile.TemporaryDirectory() as name:
   out,digest=self.worker_context(Path(name).resolve())
   with patch.object(s.sys,'flags',SimpleNamespace(isolated=0,ignore_environment=0,no_site=0,dont_write_bytecode=0)),patch.object(s,'supervise',return_value={'exit':0,'timed_out':False,'error_type':None,'cleanup':{'cleanup_incomplete':False}}) as launch,self.assertRaisesRegex(ValueError,'worker-isolation-required'):
    s.worker(out,digest)
   launch.assert_not_called()
 def test_repeated_interrupt_during_cleanup_is_retained_and_reaped(self):
  with tempfile.TemporaryDirectory() as name:
   out,digest=self.worker_context(Path(name).resolve());handlers={}
   process=Mock(pid=321,returncode=0)
   def wait(timeout):handlers[signal.SIGTERM](signal.SIGTERM,None)
   process.wait.side_effect=wait
   def registered(sig,handler):
    old=handlers.get(sig,signal.SIG_DFL);handlers[sig]=handler;return old
   def cleanup(process,admitted):
    handlers[signal.SIGTERM](signal.SIGTERM,None)
    return {'cli_reaped':True,'group_absent':True,'cleanup_incomplete':False,'cleanup_errors':[]}
   original=s.supervise
   with patch.object(s.sys,'flags',SimpleNamespace(isolated=1,ignore_environment=1,no_site=1,dont_write_bytecode=1)),patch.object(s.signal,'signal',side_effect=registered),patch.object(s.os,'getsid',return_value=321),patch.object(s.os,'getpgid',return_value=321),patch.object(s,'supervise',side_effect=lambda out,env:original(out,env,popen=Mock(return_value=process))),patch.object(s,'owned_cleanup',side_effect=cleanup):
    result=s.worker(out,digest)
   self.assertEqual(result['error_type'],'InterruptedError');self.assertTrue(result['cleanup']['cli_reaped'])
 def test_interrupt_during_spawn_keeps_child_owned_until_cleanup(self):
  with tempfile.TemporaryDirectory() as name:
   out,digest=self.worker_context(Path(name).resolve());handlers={};process=Mock(pid=321,returncode=0)
   def registered(sig,handler):
    old=handlers.get(sig,signal.SIG_DFL);handlers[sig]=handler;return old
   def launch(*args,**kwargs):
    handlers[signal.SIGTERM](signal.SIGTERM,None)
    return process
   original=s.supervise
   with patch.object(s.sys,'flags',SimpleNamespace(isolated=1,ignore_environment=1,no_site=1,dont_write_bytecode=1)),patch.object(s.signal,'signal',side_effect=registered),patch.object(s.os,'getsid',return_value=321),patch.object(s.os,'getpgid',return_value=321),patch.object(s,'supervise',side_effect=lambda out,env:original(out,env,popen=launch)),patch.object(s,'owned_cleanup',return_value={'cli_reaped':True,'group_absent':True,'cleanup_incomplete':False,'cleanup_errors':[]}) as clean:
    result=s.worker(out,digest)
   clean.assert_called_once_with(process,True)
   self.assertEqual(result['error_type'],'InterruptedError');self.assertEqual(result['pid'],321)
 def process(self, waits=(0,)):
  process=Mock(pid=321,returncode=None)
  def wait(timeout):
   self.assertIsNotNone(timeout)
   self.assertGreater(timeout,0)
   result=next(iterator)
   if isinstance(result,BaseException):raise result
   process.returncode=result
   return result
  iterator=iter(waits);process.wait.side_effect=wait
  return process
 def test_root_supervisor_exact_child_and_truthful_session(self):
  process=self.process()
  launch=Mock(return_value=process)
  with tempfile.TemporaryDirectory() as name,patch.object(s.os,'geteuid',return_value=0),patch.object(s.os,'getsid',return_value=321),patch.object(s.os,'getpgid',return_value=321),patch.object(s,'owned_cleanup',return_value={'cli_reaped':True,'group_absent':True,'cleanup_incomplete':False}) as clean:
   result=s.supervise(Path(name),{'HOME':'/Users/runner'},popen=launch)
  self.assertEqual(launch.call_args.args[0],[str(s.XCODEBUILD),'-runFirstLaunch'])
  self.assertTrue(launch.call_args.kwargs['start_new_session'])
  self.assertEqual(result['session'],321);self.assertEqual(result['group'],321)
  self.assertEqual(result['exit'],0);self.assertFalse(result['timed_out'])
  clean.assert_called_once_with(process,True)
 def test_supervisor_requires_root_and_never_uses_foreign_group(self):
  launch=Mock()
  with patch.object(s.os,'geteuid',return_value=501),self.assertRaises(ValueError):
   s.supervise(Path('/owned'),{},popen=launch)
  launch.assert_not_called()
  process=self.process()
  with patch.object(s.os,'geteuid',return_value=0),patch.object(s.os,'getsid',return_value=999),patch.object(s.os,'getpgid',return_value=999),patch.object(s,'owned_cleanup',return_value={'cleanup_incomplete':True}) as clean:
   result=s.supervise(Path('/owned'),{},popen=Mock(return_value=process))
  self.assertEqual(result['session'],999);self.assertEqual(result['group'],999)
  self.assertEqual(result['error_type'],'ValueError');clean.assert_called_once_with(process,False)
 def test_timeout_remains_failure_after_successful_cleanup(self):
  process=self.process([subprocess.TimeoutExpired('owned',300)])
  with patch.object(s.os,'geteuid',return_value=0),patch.object(s.os,'getsid',return_value=321),patch.object(s.os,'getpgid',return_value=321),patch.object(s,'owned_cleanup',return_value={'cleanup_incomplete':False}):
   result=s.supervise(Path('/owned'),{},popen=Mock(return_value=process))
  self.assertTrue(result['timed_out'])
  process.wait.assert_called_once_with(timeout=300)
 def test_cleanup_escalates_only_owned_group_with_finite_waits(self):
  process=self.process([subprocess.TimeoutExpired('owned',5),0])
  signals=[]
  def killpg(group,sig):
   self.assertEqual(group,321)
   signals.append(sig)
   if sig==0:raise ProcessLookupError()
  with patch.object(s.os,'killpg',side_effect=killpg),patch.object(s.time,'monotonic',return_value=10):
   result=s.owned_cleanup(process,True)
  self.assertFalse(result['cleanup_incomplete']);self.assertTrue(result['cli_reaped']);self.assertTrue(result['group_absent'])
  self.assertEqual(signals,[signal.SIGTERM,signal.SIGKILL,0])
  self.assertEqual([x.kwargs['timeout'] for x in process.wait.call_args_list],[5,5])
 def test_cleanup_permission_or_reap_failure_stays_incomplete(self):
  process=self.process([subprocess.TimeoutExpired('owned',5),subprocess.TimeoutExpired('owned',5)])
  with patch.object(s.os,'killpg',side_effect=PermissionError),patch.object(s.time,'monotonic',return_value=10):
   result=s.owned_cleanup(process,True)
  self.assertTrue(result['cleanup_incomplete']);self.assertFalse(result['group_absent'])
  self.assertTrue(result['cleanup_errors'])
 def test_wrong_session_cleanup_signals_exact_child_only(self):
  process=self.process([0])
  with patch.object(s.os,'killpg') as groups,patch.object(s.time,'monotonic',return_value=10):
   result=s.owned_cleanup(process,False)
  groups.assert_not_called();process.terminate.assert_called_once()
  self.assertTrue(result['cleanup_incomplete'])
 def test_runtime_identity_requires_exact_bootstrap_version_and_prefix(self):
  with patch.object(sys,'version_info',(3,14,9)),self.assertRaises(ValueError):s.runtime_identity()
  with patch.object(sys,'version_info',(3,14,10)),patch.object(sys,'executable','/usr/bin/python3'),self.assertRaises(ValueError):s.runtime_identity()
 def framework_identity(self, *, mismatch=False, outside=False):
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);root=Path(temp.name).resolve()
  framework=root/'Python.framework/Versions/3.14';toolcache=root/'Python/3.14.10/x64'
  actual=(root/'outside' if outside else framework/'Resources/Python.app/Contents/MacOS')/'Python'
  actual.parent.mkdir(parents=True);actual.write_bytes(b'official framework layout fixture never executed')
  target=actual
  if mismatch:target=actual.with_name('different');target.write_bytes(b'different selected interpreter')
  (framework/'bin').mkdir(parents=True,exist_ok=True)
  (framework/'bin/python3.14').symlink_to(target)
  toolcache.mkdir(parents=True);(toolcache/'bin').symlink_to(framework/'bin',target_is_directory=True)
  stack=ExitStack();self.addCleanup(stack.close)
  for item in [patch.object(sys,'version_info',(3,14,10)),patch.object(sys,'executable',str(actual)),patch.object(s,'PYTHON_ROOT',toolcache),patch.object(s,'PYTHON_FRAMEWORK_ROOT',framework,create=True)]:stack.enter_context(item)
  return actual
 def test_official_framework_target_matches_selected_toolcache_alias(self):
  actual=self.framework_identity()
  self.assertEqual(s.runtime_identity(),{'path':str(actual),**s.record(actual)})
 def test_selected_toolcache_alias_cannot_name_another_framework_binary(self):
  self.framework_identity(mismatch=True)
  with self.assertRaises(ValueError):s.runtime_identity()
 def test_matching_toolcache_alias_cannot_admit_outside_framework_target(self):
  self.framework_identity(outside=True)
  with self.assertRaises(ValueError):s.runtime_identity()


if __name__=='__main__':unittest.main()
