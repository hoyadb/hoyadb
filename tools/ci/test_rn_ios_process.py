"""Pure fake-process controls. Never runs Node/Hermes/sandbox/build payloads."""
import hashlib,json,os,subprocess,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch
from rn_ios_process import run_phase,record
class FixedPhases(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name).resolve();self.output=self.root/'output';self.calls=[];self.integrity_calls=0
  self.inputs={'output_root':str(self.root),'commands':{'metro':{'argv':['fixed-node','fixed-script'],'environment':{'TMPDIR':str(self.root)},'cwd':str(self.root),'seconds':300,'stdout':str(self.root/'stdout'),'stderr':str(self.root/'stderr'),'outputs':[str(self.output)],'predecessors':[],'input_files':[],'profile':'fixed-profile'}}}
  self.code=0;self.missing=False;self.timeout=False;self.spawn_error=False;self.bad_cleanup=False;self.bad_post=False;self.mutate_input=False
 def integrity(self):
  self.integrity_calls+=1
  if self.bad_post and self.integrity_calls>1:raise ValueError('controlled-post-integrity')
  return {'known':True}
 def cleanup(self,p,pid):
  if self.timeout:p.returncode=-9
  return {'cli_reaped':True,'cleanup_incomplete':self.bad_cleanup}
 def popen(self,*args,**kwargs):
  self.calls.append((args,kwargs))
  if self.spawn_error:raise OSError('controlled-spawn')
  owner=self
  class Process:
   pid=12345
   returncode=owner.code
   def wait(self,timeout):
    owner.wait_budget=timeout
    if owner.mutate_input:Path(owner.inputs['commands']['metro']['input_files'][0]).write_bytes(b'drift')
    if not owner.missing:owner.output.write_bytes(b'compiled-output')
    if owner.timeout:raise subprocess.TimeoutExpired('fixed',timeout)
    return self.returncode
  return Process()
 def invoke(self):return run_phase('metro',self.inputs,integrity=self.integrity,cleanup=self.cleanup,popen=self.popen)
 def test_success_fixed_budget_owned_group_and_receipts(self):
  r=self.invoke();self.assertTrue(r['ok']);self.assertEqual(self.wait_budget,300);self.assertTrue(self.calls[0][1]['start_new_session']);self.assertFalse(r['platform_acceptance']);self.assertTrue((self.root/'metro-execution-outcome.json').is_file())
 def test_post_integrity_failure_retains_nonzero_exit_and_reaped_facts(self):
  self.code=7;self.bad_post=True;r=self.invoke();self.assertFalse(r['ok']);raw=json.loads((self.root/'metro-execution-outcome.json').read_text());self.assertEqual(raw['exit'],7);self.assertEqual(raw['pid'],12345);self.assertTrue(raw['cleanup']['cli_reaped']);self.assertFalse(raw['operation_verified'])
 def test_timeout_remains_failed_after_cleanup(self):
  self.timeout=True;r=self.invoke();self.assertTrue(r['timed_out']);self.assertFalse(r['ok']);self.assertEqual(r['exit'],-9)
 def test_spawn_failure_has_raw_receipt_without_fake_pid(self):
  self.spawn_error=True;r=self.invoke();self.assertFalse(r['ok']);self.assertIsNone(r['pid']);self.assertEqual(r['error_type'],'OSError')
 def test_exit_zero_missing_output_is_incomplete(self):
  self.missing=True;r=self.invoke();self.assertFalse(r['ok']);self.assertEqual(r['verification_error_type'],'FileNotFoundError')
 def test_existing_output_cannot_be_overwritten(self):
  self.output.write_bytes(b'prior')
  with self.assertRaises(ValueError):self.invoke()
  self.assertFalse(self.calls);self.assertEqual(self.output.read_bytes(),b'prior')
 def test_missing_predecessor_cannot_launch(self):
  self.inputs['commands']['metro']['predecessors']=['required']
  with self.assertRaises(FileNotFoundError):self.invoke()
  self.assertFalse(self.calls)
 def test_changed_predecessor_input_cannot_launch(self):
  path=self.root/'prior-input';path.write_bytes(b'drift');self.inputs['commands']['metro']['input_files']=[str(path)];self.inputs['commands']['metro']['predecessors']=['required'];(self.root/'required-outcome.json').write_text(json.dumps({'ok':True,'output_files':{str(path):{'bytes':4,'sha256':'0'*64}}}))
  with self.assertRaises(ValueError):self.invoke()
  self.assertFalse(self.calls)
 def test_input_changed_by_child_after_verified_predecessor_is_incomplete(self):
  path=self.root/'prior-input';path.write_bytes(b'prior');self.inputs['commands']['metro']['input_files']=[str(path)];self.inputs['commands']['metro']['predecessors']=['required'];(self.root/'required-outcome.json').write_text(json.dumps({'ok':True,'output_files':{str(path):{'bytes':5,'sha256':hashlib.sha256(b'prior').hexdigest()}}}));self.mutate_input=True;r=self.invoke();self.assertFalse(r['ok']);self.assertFalse(r['artifact_inputs_equal'])
 def test_incomplete_cleanup_prevents_success(self):
  self.bad_cleanup=True;self.assertFalse(self.invoke()['ok'])
 def test_read_access_time_does_not_change_artifact_identity(self):
  self.output.write_bytes(b'known');original=os.fstat
  def access_only(fd):
   s=original(fd)
   return types.SimpleNamespace(**{k:getattr(s,k) for k in ['st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns']},st_atime_ns=s.st_atime_ns+1)
  with patch('rn_ios_process.os.fstat',access_only):self.assertEqual(record(self.output)['sha256'],hashlib.sha256(b'known').hexdigest())
if __name__=='__main__':unittest.main()
