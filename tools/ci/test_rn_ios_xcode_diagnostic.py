"""Bounded private-log classification; no Xcode, child or network execution."""
import copy
import hashlib
import inspect
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import rn_ios_run as r


class XcodeDiagnostics(unittest.TestCase):
    def test_existing_receipt_and_fallback_cannot_discard_known_xcode_log_identity(self):
        value={'xcode_diagnostic':{'stdout':{'status':'observed','bytes':0,
          'sha256':hashlib.sha256(b'').hexdigest(),'scanned_bytes':0,'truncated':False},
          'stderr':{},'verification_error_type':'FileNotFoundError'}}
        self.assertIn('xcode_diagnostic',r.public_result(value))
        self.assertEqual(len([row for row in r.console_diagnostics(value) if row['kind']=='xcode-log']),2)

    def logs(self, root, raw=b'PRIVATE unknown cause'):
        out=root/'stdout.raw';err=root/'stderr.raw'
        out.write_bytes(raw);err.write_bytes(b'')
        return {'stdout':str(out),'stderr':str(err)}

    def test_failed_phase_retains_only_fixed_matches_codes_and_full_file_identity(self):
        with tempfile.TemporaryDirectory() as name:
            raw=(b'PRIVATE /Users/PRIVATE/LogStoreManifest.plist Permission denied\n'
                 b'Could not resolve package dependencies: PRIVATE https://PRIVATE.invalid\n'
                 b'ManifestLoading failed PRIVATE org.swift.swiftpm\n'
                 b'itemReplacementDirectory TemporaryItems error PRIVATE\n'
                 b'Error Domain=NSCocoaErrorDomain Code=513 PRIVATE\n'
                 b'Error Domain=NSPOSIXErrorDomain Code=1 PRIVATE\n'
                 b'sandbox_apply: PRIVATE: Operation not permitted\n'
                 b'Error communicating with helper application: PRIVATE\n'
                 b'error while executing `PRIVATE`: denied\n'
                 b'Invalid manifest (compiled with: PRIVATE)\n'
                 b'invalid manifest (evaluation failed)\n')
            command=self.logs(Path(name).resolve(),raw);result={'phase_results':{}}
            phase={'ok':False,'pid':21927,'exit':74,'timed_out':False,
                   'cleanup':{'cleanup_incomplete':False},'verification_error_type':'FileNotFoundError'}
            r.retain_phase_facts(result,'xcode',command,phase)
            value=result['xcode_diagnostic'];out=value['stdout']
            self.assertEqual(value['verification_error_type'],'FileNotFoundError')
            self.assertEqual(out['bytes'],len(raw));self.assertEqual(out['sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(out['scanned_bytes'],len(raw));self.assertFalse(out['truncated'])
            self.assertEqual(out['status'],'observed');self.assertEqual(out['classification'],'matched')
            for label in r.XCODE_FAMILIES:self.assertTrue(out[label],label)
            for label in r.XCODE_COMPONENTS:self.assertTrue(out[label],label)
            self.assertEqual(out['cocoa_code_0'],513);self.assertEqual(out['posix_code_0'],1)
            public=r.public_result(result);rows=r.console_diagnostics(public)
            self.assertEqual(public['xcode_diagnostic'],value)
            self.assertEqual([row['stream'] for row in rows if row['kind']=='xcode-log'],['stdout','stderr'])
            self.assertNotIn('PRIVATE',str(public));self.assertNotIn('PRIVATE',str(rows))
            self.assertTrue(all(type(v) in [str,int,bool,type(None)] for row in rows for v in row.values()))
            source=inspect.getsource(r.run)
            self.assertLess(source.index('retain_phase_facts(result,name,c,value)'),source.index("require(value['ok'],'ordinary phase incomplete')"))

    def test_literal_sandbox_apply_failure_is_distinct_from_unrelated_permission_text(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve()
            out=r.xcode_diagnostic(self.logs(root,b'sandbox_apply: PRIVATE Operation not permitted'),{})['stdout']
            self.assertIs(out.get('sandbox-apply-failure'),True)
            out=r.xcode_diagnostic(self.logs(root,b'sandbox_apply: PRIVATE\nOperation not permitted'),{})['stdout']
            self.assertIs(out.get('sandbox-apply-failure'),False)
            self.assertNotIn('PRIVATE',str(out))

    def test_literal_apple_helper_communication_failure_is_not_generic_helper_text(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve()
            out=r.xcode_diagnostic(self.logs(root,b'Error communicating with helper application. PRIVATE'),{})['stdout']
            self.assertIs(out.get('helper-communication-failure'),True)
            out=r.xcode_diagnostic(self.logs(root,b'PRIVATE helper communication setup complete'),{})['stdout']
            self.assertIs(out.get('helper-communication-failure'),False)
            self.assertNotIn('PRIVATE',str(out))

    def test_primary_process_and_manifest_errors_have_distinct_fixed_labels(self):
        cases = {
            'process-launch-failure': [b'error while executing `PRIVATE`: denied',
                b"could not find executable for 'PRIVATE'", b'posix_spawn failed: Permission denied',
                b'posix_spawn error: 1 PRIVATE'],
            'manifest-compilation-failure': [b'Invalid manifest (compiled with: PRIVATE)',
                b'Manifest compilation failed with exit status terminated(1)'],
            'manifest-evaluation-failure': [b'invalid manifest (evaluation failed) PRIVATE'],
        }
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            for label, inputs in cases.items():
                for raw in inputs:
                    value = r.xcode_diagnostic(self.logs(root, raw), {})['stdout']
                    self.assertIs(value.get(label), True, (label, raw))
                    self.assertNotIn('PRIVATE', str(value))
            value = r.xcode_diagnostic(self.logs(root,
                b'PRIVATE posix_spawn setup succeeded; manifest compilation succeeded'), {})['stdout']
            for label in cases:
                self.assertIs(value.get(label), False, label)

    def test_fixed_helper_paths_and_basename_tokens_reject_lookalikes_and_urls(self):
        helpers = {'xcrun': '/usr/bin/xcrun', 'sandbox-exec': '/usr/bin/sandbox-exec',
            **{name: str(r.XCODE / 'Toolchains/XcodeDefault.xctoolchain/usr/bin' / name)
               for name in ['swiftc', 'swift-frontend', 'clang']}}
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            for helper, path in helpers.items():
                for token in [helper, path]:
                    value = r.xcode_diagnostic(self.logs(root,
                        ('PRIVATE error while executing `' + token + '`: denied').encode()), {})['stdout']
                    self.assertIs(value.get('helper-' + helper), True, token)
                    self.assertNotIn('PRIVATE', str(value)); self.assertNotIn(path, str(value))
                for token in ['my' + helper, helper + '-other', helper + '.other', '/foreign/' + helper,
                              'https://PRIVATE.invalid' + path]:
                    value = r.xcode_diagnostic(self.logs(root, token.encode()), {})['stdout']
                    self.assertIs(value.get('helper-' + helper), False, token)
            value = r.xcode_diagnostic(self.logs(root, b'xcrun: error: PRIVATE'), {})
            value['stdout']['helper-xcrun'] = 'PRIVATE'
            public = r.public_result({'xcode_diagnostic': value})
            self.assertIsNone(public['xcode_diagnostic']['stdout'].get('helper-xcrun'))
            self.assertNotIn('PRIVATE', str(r.console_diagnostics({'xcode_diagnostic': value})))

    def test_unknown_text_and_empty_stream_do_not_invent_a_cause(self):
        with tempfile.TemporaryDirectory() as name:
            value=r.xcode_diagnostic(self.logs(Path(name).resolve()),{})
            for stream in ['stdout','stderr']:
                self.assertEqual(value[stream]['classification'],'unknown')
                self.assertEqual(value[stream]['status'],'observed')
                self.assertFalse(any(value[stream][label] for label in r.XCODE_FAMILIES))
            self.assertNotIn('PRIVATE',str(value))

    def test_scanning_is_bounded_and_late_errors_are_not_reported_as_observed(self):
        with tempfile.TemporaryDirectory() as name:
            raw=b'x'*r.XCODE_SCAN_LIMIT+b' Permission denied NSCocoaErrorDomain Code=513'
            command=self.logs(Path(name).resolve(),raw)
            value=r.xcode_diagnostic(command,{})['stdout']
            self.assertEqual(value['bytes'],len(raw));self.assertEqual(value['sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(value['scanned_bytes'],r.XCODE_SCAN_LIMIT);self.assertTrue(value['truncated'])
            self.assertEqual(value['classification'],'unknown');self.assertFalse(value['permission-denied'])
            self.assertIsNone(value['cocoa_code_0'])

    def test_codes_are_distinct_bounded_and_cannot_turn_into_arbitrary_text(self):
        with tempfile.TemporaryDirectory() as name:
            raw=b'\n'.join(b'NSCocoaErrorDomain Code='+str(n).encode() for n in [513,513,1,2,3,4,99999999999999999])
            raw+=b'\nNSPOSIXErrorDomain Code=999999 PRIVATE NSCocoaErrorDomain Code=PRIVATE'
            value=r.xcode_diagnostic(self.logs(Path(name).resolve(),raw),{})['stdout']
            self.assertEqual([value['cocoa_code_'+str(i)] for i in range(4)],[1,2,3,4])
            self.assertTrue(value['codes_truncated']);self.assertIsNone(value['posix_code_0'])
            self.assertNotIn('PRIVATE',str(value))

    def test_unreadable_or_changed_logs_stay_unknown_without_replacing_phase_failure(self):
        with tempfile.TemporaryDirectory() as name:
            command=self.logs(Path(name).resolve());Path(command['stderr']).unlink()
            value=r.xcode_diagnostic(command,{'verification_error_type':'PRIVATE'})
            self.assertEqual(value['stderr']['status'],'unknown')
            self.assertEqual(value['stderr']['error_type'],'FileNotFoundError')
            self.assertIsNone(value['verification_error_type']);self.assertNotIn('PRIVATE',str(value))
            first={'bytes':1,'sha256':'a'*64};second={'bytes':2,'sha256':'b'*64}
            with mock.patch.object(r,'record',side_effect=[first,second,FileNotFoundError()]):
                value=r.xcode_diagnostic(command,{})
            self.assertEqual(value['stdout']['status'],'unknown');self.assertIsNone(value['stdout']['sha256'])

    def test_public_and_console_resanitize_malformed_or_private_fields(self):
        with tempfile.TemporaryDirectory() as name:
            value=r.xcode_diagnostic(self.logs(Path(name).resolve()),{})
            value['PRIVATE']='PRIVATE';value['verification_error_type']='PRIVATE'
            value['stdout']['PRIVATE']='PRIVATE';value['stdout']['permission-denied']='PRIVATE'
            value['stdout']['cocoa_code_0']=True;value['stdout']['posix_code_0']=2**63
            value['stderr']['bytes']=True;value['stderr']['sha256']='PRIVATE'
            public=r.public_result({'xcode_diagnostic':value})
            sanitized=public['xcode_diagnostic']
            self.assertIsNone(sanitized['stdout']['permission-denied']);self.assertIsNone(sanitized['stdout']['cocoa_code_0'])
            self.assertIsNone(sanitized['stdout']['posix_code_0']);self.assertEqual(sanitized['stderr']['status'],'unknown')
            rows=r.console_diagnostics({'xcode_diagnostic':value,'PRIVATE':'PRIVATE'})
            self.assertNotIn('PRIVATE',str(public));self.assertNotIn('PRIVATE',str(rows))
            for malformed in [None,[],{'stdout':[],'stderr':{'status':[],'classification':[],'error_type':[]}}]:
                self.assertNotIn('PRIVATE',str(r.public_result({'xcode_diagnostic':malformed})))
                self.assertLessEqual(len(r.console_diagnostics({'xcode_diagnostic':malformed})),6)
            for change in [{'scanned_bytes':2**40},{'truncated':True},{'sha256':'A'*64},{'bytes':-1}]:
                bad=copy.deepcopy(value);bad['stdout'].update(change)
                self.assertEqual(r.public_result({'xcode_diagnostic':bad})['xcode_diagnostic']['stdout']['status'],'unknown')

    def test_success_or_other_phase_does_not_read_xcode_logs(self):
        phase={'ok':True,'pid':1,'exit':0,'timed_out':False,'cleanup':{'cleanup_incomplete':False}}
        with mock.patch.object(r,'xcode_diagnostic') as capture:
            for name in ['xcode','metro']:
                r.retain_phase_facts({'phase_results':{}},name,{},phase)
            capture.assert_not_called()


if __name__=='__main__':unittest.main()
