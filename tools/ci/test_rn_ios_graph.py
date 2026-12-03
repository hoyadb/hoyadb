from pathlib import Path
import hashlib,unittest
from rn_ios_graph import compare_graph
class GraphIdentity(unittest.TestCase):
 def setUp(self):
  self.lock=b"reviewed exact public lock bytes\n";self.specs={"A":b"{\"name\":\"A\"}\n","B":b"{\"name\":\"B\"}\n"}
  self.expected={"lock_sha256":hashlib.sha256(self.lock).hexdigest(),"specs":{n:{"sha256":hashlib.sha256(v).hexdigest(),"sha1":hashlib.sha1(v).hexdigest()} for n,v in self.specs.items()}}
 def check(self,lock=None,manifest=None,specs=None):return compare_graph(self.lock if lock is None else lock,self.lock if manifest is None else manifest,self.specs if specs is None else specs,self.expected)
 def test_exact_identity_is_consistent_without_operation_or_platform_acceptance(self):
  r=self.check();self.assertTrue(r['graph_identity_consistent']);self.assertFalse(r['operation_accepted']);self.assertFalse(r['platform_acceptance'])
 def test_changed_lock_even_with_matching_manifest_rejects(self):
  r=self.check(lock=self.lock+b'drift',manifest=self.lock+b'drift');self.assertIn('lock-identity',r['problems'])
 def test_manifest_difference_rejects(self):self.assertIn('manifest-lock-drift',self.check(manifest=b'other')['problems'])
 def test_missing_or_extra_pod_is_not_enrolled(self):
  for specs in [{"A":self.specs['A']},{**self.specs,"New":b'{}'}]:self.assertIn('local-spec-set',self.check(specs=specs)['problems'])
 def test_reserialized_json_byte_change_rejects(self):
  self.specs['A']=b'{ "name": "A" }\n';self.assertIn('local-spec-identity',self.check()['problems'])
 def test_wrong_expected_raw_sha1_is_rejected(self):
  self.expected['specs']['A']['sha1']='0'*40;self.assertIn('local-spec-identity',self.check()['problems'])
if __name__=='__main__':unittest.main()

class PortableExpected(unittest.TestCase):
 def test_only_exact_path_slots_change_and_lock_checksums_follow_raw_bytes(self):
  import rn_ios_graph as g
  lock,specs=g.expected_bytes(Path('/owned/containers'),'../../npm/fixture/node_modules/react-native')
  self.assertIn(b'file:///owned/containers/reactnative-core-0.86.3-debug.tar.gz',specs['React-Core-prebuilt'])
  self.assertIn(b'../../npm/fixture/node_modules/react-native',specs['ReactCodegen'])
  for name,raw in specs.items():
   self.assertNotIn(b'@CONTAINERS@',raw);self.assertNotIn(b'@RN_RELATIVE_TO_IOS@',raw)
   self.assertIn(('  '+name+': '+hashlib.sha1(raw).hexdigest()).encode(),lock)
  self.assertNotIn(b'/private/tmp',lock)
 def test_unquoted_script_path_characters_never_enter_expected_script(self):
  import rn_ios_graph as g
  for path in ['/owned/containers with space',"/owned/';payload",'/owned/new\nline']:
   with self.assertRaises(ValueError):g.expected_bytes(Path(path),'../../npm/react-native')
