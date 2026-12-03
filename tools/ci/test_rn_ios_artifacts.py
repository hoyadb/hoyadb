"""Pure fixed metadata/ZIP controls. No HTTP, subprocess or payload execution."""
import copy
from email.message import Message
import hashlib
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import Mock, patch
import urllib.error
import urllib.request
import zipfile

import rn_ios
import rn_ios_artifacts as a

TOKEN = 'ghs_private_test_credential_never_recorded'


def run_record():
    return {'id':47016492367,'head_sha':rn_ios.CANDIDATE_COMMIT,'status':'completed','conclusion':'success',
      'event':'workflow_dispatch','head_branch':'main','path':rn_ios.WORKFLOW,
      'repository':{'full_name':'hoyadb/hoyadb'},'head_repository':{'full_name':'hoyadb/hoyadb'}}


def artifact_records():
    return [{'id':identity,'digest':'sha256:'+value,'expired':False,
      'workflow_run':{'id':47016492367,'head_sha':rn_ios.CANDIDATE_COMMIT}} for identity,value in a.ARTIFACT_SHA.items()]


class Response(io.BytesIO):
    def __init__(self, value, url, status=200):
        super().__init__(value);self.url=url;self.status=status
    def geturl(self):return self.url


def zip_bytes(entries):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_STORED) as archive:
        for name,value in entries:archive.writestr(name,value)
    return out.getvalue()


def description(raw, members, total):
    return {'zip_sha256':hashlib.sha256(raw).hexdigest(),'zip_bytes':len(raw),
      'uncompressed_bytes':total,'members':members}


class Metadata(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.parent=Path(self.temp.name).resolve();self.out=self.parent/'candidate'

    def opener(self, changes=None):
        values=[run_record(),*artifact_records()]
        if changes:changes(values)
        seen=[]
        def opened(request, timeout):
            seen.append(request)
            self.assertEqual(timeout,30)
            self.assertEqual(request.full_url,a.API_ROOT+a.API_PATHS[len(seen)-1])
            self.assertEqual(request.get_header('Authorization'),'Bearer '+TOKEN)
            return Response(json.dumps(values[len(seen)-1]).encode(),request.full_url)
        return Mock(open=Mock(side_effect=opened)),seen

    def test_exact_three_api_calls_write_fixed_metadata_and_fresh_empty_incoming_roots(self):
        opener,seen=self.opener();result=a.prepare_metadata(self.out,TOKEN,opener=opener)
        self.assertEqual(len(seen),3);self.assertTrue(result['metadata_complete']);self.assertFalse(result['platform_acceptance'])
        self.assertEqual(json.loads((self.out/'candidate-run.json').read_bytes()),run_record())
        self.assertEqual(json.loads((self.out/'candidate-artifacts.json').read_bytes()),artifact_records())
        self.assertEqual({p.name for p in (self.out/'incoming').iterdir()},{'native','javascript'})
        self.assertTrue(all(not list(p.iterdir()) for p in (self.out/'incoming').iterdir()))
        self.assertNotIn(TOKEN,str(result))
        self.assertTrue(all(TOKEN not in p.read_text() for p in self.out.iterdir() if p.is_file()))

    def test_wrong_unfinished_fork_run_and_wrong_ids_expiration_digest_reject_before_write(self):
        changes=[lambda x:x[0].update(id=True),lambda x:x[0].update(id=47016492368),lambda x:x[0].update(conclusion='failure'),
          lambda x:x[0].update(event='pull_request'),lambda x:x[0].update(head_branch='other'),lambda x:x[0].update(head_sha='a'*40),
          lambda x:x[0].update(path='.github/workflows/ci.yml'),lambda x:x[0].update(repository={'full_name':'foreign/repo'}),
          lambda x:x[0].update(head_repository={'full_name':'foreign/repo'}),lambda x:x[1].update(id=15679462635),
          lambda x:x[1].update(expired=True),lambda x:x[1].update(digest='sha256:'+'a'*64),
          lambda x:x[1]['workflow_run'].update(id=47016492368)]
        for change in changes:
            with self.subTest(change=change):
                opener,_=self.opener(change)
                with self.assertRaises((ValueError,KeyError)):a.prepare_metadata(self.out,TOKEN,opener=opener)
                self.assertFalse(self.out.exists())

    def test_existing_or_aliased_output_is_rejected_without_network_or_mutation(self):
        keep=self.parent/'keep';keep.mkdir();(keep/'user').write_bytes(b'original')
        alias=self.parent/'alias';alias.symlink_to(keep,target_is_directory=True)
        for out in [keep,alias,self.parent/'missing'/'nested']:
            opener=Mock()
            with self.assertRaises((ValueError,FileNotFoundError)):a.prepare_metadata(out,TOKEN,opener=opener)
            opener.open.assert_not_called()
        self.assertEqual((keep/'user').read_bytes(),b'original')

    def test_api_endpoint_is_closed_and_redirect_never_forwards_authorization(self):
        opener=Mock()
        for endpoint in ['https://private.invalid/path','actions/runs/latest','actions/artifacts/1']:
            with self.assertRaises(ValueError):a.read_api(endpoint,TOKEN,opener=opener)
        opener.open.assert_not_called()
        handler=a.NoRedirect();handler.parent=Mock()
        request=urllib.request.Request(a.API_ROOT+a.API_PATHS[0],headers={'Authorization':'Bearer '+TOKEN})
        headers=Message();headers['Location']='https://different.invalid/private'
        with self.assertRaises(ValueError):handler.http_error_302(request,io.BytesIO(),302,'redirect',headers)
        handler.parent.open.assert_not_called()
        self.assertEqual(request.get_header('Authorization'),'Bearer '+TOKEN)

    def test_default_opener_installs_redirect_rejection_and_wrong_response_location_fails(self):
        url=a.API_ROOT+a.API_PATHS[0]
        for final,status in [(url,302),('https://different.invalid/path',200)]:
            opener=Mock();opener.open.return_value=Response(b'{}',final,status)
            with patch.object(a.urllib.request,'build_opener',return_value=opener) as build:
                with self.assertRaises(ValueError):a.read_api(a.API_PATHS[0],TOKEN)
            self.assertIsInstance(build.call_args.args[0],a.NoRedirect)
            self.assertEqual(opener.open.call_count,1)

    def test_duplicate_json_oversize_response_and_elapsed_read_budget_reject(self):
        url=a.API_ROOT+a.API_PATHS[0]
        for raw in [b'{"id":1,"id":2}',b'{"n":NaN}',b'x'*(2*1024**2+1)]:
            opener=Mock();opener.open.return_value=Response(raw,url)
            with self.assertRaises(ValueError):a.read_api(a.API_PATHS[0],TOKEN,opener=opener)
        opener=Mock();opener.open.return_value=Response(b'{}',url)
        with self.assertRaises(ValueError):a.read_api(a.API_PATHS[0],TOKEN,opener=opener,clock=iter([0,61]).__next__)

    def test_artifact_response_id_must_match_its_fixed_requested_endpoint(self):
        def swapped(values):values[1],values[2]=values[2],values[1]
        opener,_=self.opener(swapped)
        with self.assertRaises(ValueError):a.prepare_metadata(self.out,TOKEN,opener=opener)
        self.assertFalse(self.out.exists())

    def test_cli_failure_does_not_print_private_exception_or_credential(self):
        output=io.StringIO()
        with patch.object(a,'prepare_metadata',side_effect=ValueError(TOKEN+' https://private.invalid/?credential=PRIVATE')),patch.dict(a.os.environ,{'GH_TOKEN':TOKEN}),redirect_stdout(output):
            code=a.main(['metadata','--root',str(self.out)])
        self.assertEqual(code,1)
        self.assertEqual(json.loads(output.getvalue()),{'complete':False,'error_type':'ValueError','platform_acceptance':False})
        self.assertNotIn(TOKEN,output.getvalue());self.assertNotIn('private.invalid',output.getvalue())


class Extraction(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.parent=Path(self.temp.name).resolve()

    def fixture(self):
        root=self.parent/'candidate';root.mkdir();incoming=root/'incoming';incoming.mkdir()
        plans={}
        for name in ['native','javascript']:
            folder=incoming/name;folder.mkdir();raw=zip_bytes([('public.txt',name.encode())]);(folder/'arbitrary-action-name.zip').write_bytes(raw)
            plans[name]=description(raw,['public.txt'],len(name))
        return root,plans

    def test_fixed_production_records_are_exact24_and4_known_sizes_hashes(self):
        self.assertEqual(len(a.CHECKED['native']['members']),24);self.assertEqual(len(a.CHECKED['javascript']['members']),4)
        self.assertEqual(a.CHECKED['native']['zip_bytes'],110326801);self.assertEqual(a.CHECKED['javascript']['zip_bytes'],1737396)
        self.assertEqual(a.CHECKED['native']['uncompressed_bytes'],111250199);self.assertEqual(a.CHECKED['javascript']['uncompressed_bytes'],1741043)
        self.assertEqual(a.CHECKED['native']['zip_sha256'],a.ARTIFACT_SHA[15679462634])
        self.assertEqual(a.CHECKED['javascript']['zip_sha256'],a.ARTIFACT_SHA[15678400173])
        self.assertIn('candidate.json',a.CHECKED['native']['members'])
        self.assertEqual(set(a.CHECKED['javascript']['members']),set(rn_ios.JAVASCRIPT))

    def test_checked_zip_validates_crc_inventory_bytes_before_fresh_extraction(self):
        raw=zip_bytes([('folder/a',b'public'),('LICENSE',b'notice')]);expected=description(raw,['folder/a','LICENSE'],12)
        out=self.parent/'out';a.extract(raw,out,expected)
        self.assertEqual((out/'folder/a').read_bytes(),b'public');self.assertEqual((out/'LICENSE').read_bytes(),b'notice')
        self.assertEqual({str(p.relative_to(out)) for p in out.rglob('*') if p.is_file()},{'folder/a','LICENSE'})

    def test_wrong_zip_sha_size_missing_extra_and_uncompressed_count_fail_before_write(self):
        raw=zip_bytes([('a',b'public')]);expected=description(raw,['a'],6)
        for key,value in [('zip_sha256','0'*64),('zip_bytes',len(raw)+1),('members',['different']),('members',['a','missing']),('uncompressed_bytes',5),('uncompressed_bytes',7)]:
            out=self.parent/'out';changed=dict(expected);changed[key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):a.extract(raw,out,changed)
            self.assertFalse(out.exists())

    def test_duplicate_traversal_absolute_link_directory_and_type_collision_never_write(self):
        link=zipfile.ZipInfo('link');link.create_system=3;link.external_attr=(stat.S_IFLNK|0o777)<<16
        for entries in [[('same',b'a'),('same',b'b')],[('../escape',b'a')],[('/escape',b'a')],[('a\\b',b'a')],[(link,b'outside')],[('dir/',b'')],[('a',b'a'),('a/file',b'b')],[('a/file',b'b'),('a',b'a')]]:
            raw=zip_bytes(entries);names=[n.filename if isinstance(n,zipfile.ZipInfo) else n for n,_ in entries]
            expected=description(raw,names,sum(len(v) for _,v in entries));out=self.parent/'out'
            with self.subTest(entries=names),self.assertRaises(ValueError):a.extract(raw,out,expected)
            self.assertFalse(out.exists())

    def test_crc_corruption_rejects_even_when_raw_hash_matches_fixture_expectation(self):
        raw=zip_bytes([('a',b'unique public CRC data')]);corrupt=raw.replace(b'unique public CRC data',b'changedpublic CRC data')
        self.assertEqual(len(raw),len(corrupt));expected=description(corrupt,['a'],22);out=self.parent/'out'
        with self.assertRaises((ValueError,zipfile.BadZipFile)):a.extract(corrupt,out,expected)
        self.assertFalse(out.exists())

    def test_existing_output_or_output_alias_preserves_original(self):
        raw=zip_bytes([('a',b'public')]);expected=description(raw,['a'],6)
        keep=self.parent/'keep';keep.mkdir();(keep/'user').write_bytes(b'original');alias=self.parent/'alias';alias.symlink_to(keep,target_is_directory=True)
        for out in [keep,alias]:
            with self.assertRaises(ValueError):a.extract(raw,out,expected)
        self.assertEqual((keep/'user').read_bytes(),b'original')

    def test_one_canonical_incoming_file_admits_and_validates_both_before_any_write(self):
        root,plans=self.fixture()
        with patch.object(a,'CHECKED',plans),patch.object(a,'verify_payload',return_value={}) as verify:
            result=a.extract_all(root)
        self.assertTrue(result['artifacts_verified']);self.assertFalse(result['platform_acceptance']);verify.assert_called_once_with(root)
        self.assertEqual((root/'native/public.txt').read_bytes(),b'native')
        self.assertEqual((root/'javascript/public.txt').read_bytes(),b'javascript')

    def test_extra_missing_symlink_or_wrong_second_raw_input_does_not_create_outputs(self):
        for variant in ['extra','missing','symlink','wrong-second','incoming-alias']:
            with self.subTest(variant=variant),tempfile.TemporaryDirectory(dir=self.parent) as name:
                old=self.parent;self.parent=Path(name).resolve();root,plans=self.fixture();self.parent=old
                path=next((root/'incoming/javascript').iterdir())
                if variant=='extra':(path.parent/'extra').write_bytes(b'no')
                elif variant=='missing':path.unlink()
                elif variant=='symlink':
                    target=root/'outside';target.write_bytes(path.read_bytes());path.unlink();path.symlink_to(target)
                elif variant=='wrong-second':path.write_bytes(b'wrong size and digest')
                else:
                    (root/'incoming/javascript').rename(root/'alias-target');(root/'incoming/javascript').symlink_to(root/'alias-target',target_is_directory=True)
                with patch.object(a,'CHECKED',plans),patch.object(a,'verify_payload') as verify:
                    with self.assertRaises((ValueError,FileNotFoundError)):a.extract_all(root)
                verify.assert_not_called();self.assertFalse((root/'native').exists());self.assertFalse((root/'javascript').exists())

    def test_existing_payload_is_rejected_before_hashing_incoming(self):
        root,plans=self.fixture();(root/'native').mkdir();(root/'native/user').write_bytes(b'original')
        with patch.object(a,'CHECKED',plans),patch.object(a,'record') as record:
            with self.assertRaises(ValueError):a.extract_all(root)
            record.assert_not_called()
        self.assertEqual((root/'native/user').read_bytes(),b'original')

    def test_incoming_path_change_after_checked_read_rejects_before_any_payload_write(self):
        root,plans=self.fixture();original=Path.read_bytes;changed=False
        def read_then_change(path):
            nonlocal changed
            raw=original(path)
            if path.parent.name=='javascript' and not changed:
                changed=True;path.write_bytes(b'changed'+raw[7:])
            return raw
        with patch.object(a,'CHECKED',plans),patch.object(Path,'read_bytes',read_then_change),patch.object(a,'verify_payload') as verify:
            with self.assertRaises(ValueError):a.extract_all(root)
        self.assertTrue(changed);verify.assert_not_called()
        self.assertFalse((root/'native').exists());self.assertFalse((root/'javascript').exists())

    def test_final_pinned_proof_and_js_guard_remain_required(self):
        root=self.parent/'payload';root.mkdir();(root/'native').mkdir();proof=root/'native/candidate.json';proof.write_bytes(b'wrong')
        with patch.object(rn_ios,'check_javascript') as js:
            with self.assertRaises(ValueError):a.verify_payload(root)
            js.assert_not_called()
        with patch.object(a,'record',return_value={'sha256':rn_ios.PROOF_SHA256}),patch.object(rn_ios,'check_javascript',return_value={'checked':True}) as js:
            result=a.verify_payload(root)
        js.assert_called_once_with(root/'javascript');self.assertEqual(result['candidate_proof_sha256'],rn_ios.PROOF_SHA256)


if __name__=='__main__':unittest.main()
