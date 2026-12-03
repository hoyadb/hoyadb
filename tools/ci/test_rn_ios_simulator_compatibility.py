"""Exact user-authorized simulator pair controls; no Apple tool/device execution."""
import copy
import json
from pathlib import Path
import unittest
import rn_ios_host_tools as h
import rn_ios_run as r

ROOT=Path(__file__).resolve().parents[2]
class SimulatorCompatibility(unittest.TestCase):
 def reviewed(self):return json.loads((ROOT/'tools/ci/rn_ios_hosted_reviewed_tools.json').read_bytes())
 def test_exact_documented_pair_is_authorized_without_falsifying_version_match(self):
  reviewed=self.reviewed();original=copy.deepcopy(reviewed)
  self.assertEqual(h.setup_compatibility(reviewed['simulator_setup'],reviewed),'compatibility-test-authorized')
  self.assertEqual(r.reviewed_setup_compatibility(reviewed),'compatibility-test-authorized')
  self.assertTrue(r.same_setup(reviewed['simulator_setup'],copy.deepcopy(reviewed['simulator_setup']),reviewed))
  self.assertIs(reviewed['simulator_setup']['installed_version_matches_wrapper'],False)
  self.assertEqual(reviewed,original)
 def test_other_versions_or_metadata_wrapper_identity_do_not_inherit_authorization(self):
  original=self.reviewed()
  for key,value in [('expected_version','1051.55'),('installed_version','1051.56'),('installed_version','1060.7'),('metadata_sha256','a'*64),('metadata_bytes',875),('wrapper_sha256','b'*64),('first_launch_executed',True)]:
   reviewed=copy.deepcopy(original);reviewed['simulator_setup'][key]=value
   with self.subTest(field=key,value=value):
    self.assertEqual(h.setup_compatibility(reviewed['simulator_setup'],reviewed),'blocked')
    with self.assertRaises(ValueError):r.reviewed_setup_compatibility(reviewed)
 def test_all_three_fixed_tool_hashes_sizes_and_presence_are_required(self):
  for label in ['simctl','simctl_wrapper','xcodebuild']:
   for field,value in [('sha256','c'*64),('bytes',1),('present',False)]:
    reviewed=self.reviewed();reviewed['tools'][label][field]=value
    with self.subTest(label=label,field=field):
     self.assertEqual(h.setup_compatibility(reviewed['simulator_setup'],reviewed),'blocked')
     with self.assertRaises(ValueError):r.reviewed_setup_compatibility(reviewed)
  reviewed=self.reviewed();reviewed['tools_complete']=False
  self.assertEqual(h.setup_compatibility(reviewed['simulator_setup'],reviewed),'blocked')
 def test_missing_or_changed_explicit_disposition_never_self_enrolls(self):
  for value in [None,{}, {'state':'version-match'}, {'state':'compatibility-test-authorized','authorized_on':'2026-12-04'}]:
   reviewed=self.reviewed();reviewed['simulator_compatibility']=value
   with self.subTest(value=value),self.assertRaises(ValueError):r.reviewed_setup_compatibility(reviewed)
 def test_actual_drift_rejects_even_when_expected_pair_is_authorized(self):
  reviewed=self.reviewed();observed=copy.deepcopy(reviewed['simulator_setup']);observed['metadata_sha256']='d'*64
  with self.assertRaises(ValueError):r.same_setup(reviewed['simulator_setup'],observed,reviewed)
 def test_runtime_profile_still_excludes_implicit_first_launch_tool(self):
  text=r.profile([Path('/fixed/simctl')],[Path('/owned')],Path('/Users/runner'),Path('/fixed/ruby'))
  self.assertIn('(deny process-exec',text);self.assertNotIn(str(h.TOOLS['xcodebuild']),text)
if __name__=='__main__':unittest.main()
