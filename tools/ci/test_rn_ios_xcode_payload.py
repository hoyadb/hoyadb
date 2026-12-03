"""Pure typed diagnostic controls. Never run Xcode or a child process."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import rn_ios_xcode_payload as payload
import rn_ios_xcode_probe as probe


class TypedPayload(unittest.TestCase):
    def test_every_nonempty_error_line_retains_only_typed_facts(self):
        raw = b'xcodebuild: error: Could not resolve package dependencies:\n  failed to open "/Users/runner/PRIVATE/manifest.db": Permission denied\n  PRIVATE opaque-reason\n'
        value = payload.analyze(raw, {'owned-project':Path('/Users/runner/PRIVATE')})
        self.assertEqual(value.get('status'), 'observed')
        self.assertEqual(value['line_count'], 3)
        row = value['rows'][1]
        self.assertIn('word-open', row['terms'])
        self.assertIn('permission-denied', row['reasons'])
        self.assertEqual(row['roles'], ['owned-project'])
        self.assertIn('manifest-db',row['components'])
        self.assertEqual(value['rows'][2]['terms'], [])
        self.assertGreater(value['rows'][2]['unknown_word_count'],0)
        self.assertEqual(row['sha256'],hashlib.sha256(raw.splitlines()[1]).hexdigest())
        self.assertNotIn('PRIVATE',json.dumps(value)); self.assertNotIn('/Users',json.dumps(value))

    def test_lexical_roots_are_exact_longest_and_paths_cannot_inject_words(self):
        roots={'home-other':Path('/Users/runner'),'swiftpm-cache':Path('/Users/runner/Library/Caches/org.swift.swiftpm')}
        raw=b'open /Users/runner/Library/Caches/org.swift.swiftpm/PRIVATE\n/Users/runner-foreign/PRIVATE\n/Users/runner/../PRIVATE\nhttps://PRIVATE.invalid/Users/runner/Library/Caches/org.swift.swiftpm/open\n'
        value=payload.analyze(raw,roots)
        self.assertEqual(value['rows'][0]['roles'],['swiftpm-cache'])
        self.assertEqual(value['rows'][1]['roles'],['other-absolute'])
        self.assertEqual(value['rows'][2]['roles'],['ambiguous-path'])
        self.assertEqual(value['rows'][3]['roles'],[])
        self.assertEqual(value['rows'][3]['terms'],[])
        self.assertNotIn('PRIVATE',json.dumps(value))

    def test_source_word_forms_suffixes_and_same_line_relation_are_bounded(self):
        value=payload.analyze(b'Error creating /Library/PRIVATE/file.swiftmodule: permission denied\nwriting PRIVATE.dia reading PRIVATE.json temporary cache toolchains resolving\n',{'host-library':Path('/Library')})
        first,second=value['rows']
        self.assertIn('word-create',first['terms']);self.assertTrue(first['permission_with_known_role'])
        self.assertIn('swiftmodule-suffix',first['components'])
        for term in ['word-write','word-read','word-temp','word-cache','word-toolchain','word-resolve']:
            self.assertIn(term,second['terms'])
        self.assertIn('dia-suffix',second['components']);self.assertIn('json-suffix',second['components'])
        self.assertFalse(second['permission_with_known_role'])
        self.assertNotIn('PRIVATE',json.dumps(value))

    def test_explicit_error_domain_codes_are_bounded_and_not_inferred(self):
        rows=payload.analyze(b'Error Domain=NSCocoaErrorDomain Code=513 PRIVATE\nNSPOSIXErrorDomain Code=1\nNSPOSIXErrorDomain Code=99999\nCode=513 PRIVATE\n',{})['rows']
        self.assertEqual((rows[0]['domain'],rows[0]['code']),('cocoa',513))
        self.assertEqual((rows[1]['domain'],rows[1]['code']),('posix',1))
        self.assertIsNone(rows[2]['code']);self.assertIsNone(rows[3]['code'])

    def test_line_and_input_bounds_are_explicit_and_never_look_beyond_prefix(self):
        raw=b'PRIVATE '+b'x'*3000+b'\n'+b'PRIVATE\n'*40
        value=payload.analyze(raw,{})
        self.assertEqual(len(value['rows']),32);self.assertEqual(value['line_count'],41)
        self.assertTrue(value['rows_truncated']);self.assertTrue(value['rows'][0]['truncated'])
        self.assertEqual(value['rows'][0]['scanned_bytes'],2048)
        self.assertEqual(payload.analyze(b'',{}),{'status':'observed','line_count':0,'rows_truncated':False,'rows':[]})
        with self.assertRaises(ValueError):payload.analyze(b'x'*(1024*1024+1),{})

    def test_resanitization_rejects_malformed_rows_and_drops_private_fields(self):
        value=payload.analyze(b'open /PRIVATE: Permission denied',{})
        value['PRIVATE']='PRIVATE';value['rows'][0]['PRIVATE']='PRIVATE'
        safe=payload.sanitize(value)
        self.assertNotIn('PRIVATE',json.dumps(safe));self.assertEqual(safe['status'],'observed')
        for key,bad in [('terms',['PRIVATE']),('roles',['PRIVATE']),('components',['PRIVATE']),('reasons',['PRIVATE']),('bytes',True),('sha256','PRIVATE'),('code',True),('unknown_word_count',-1)]:
            changed=copy.deepcopy(value);changed['rows'][0][key]=bad
            with self.subTest(key=key):self.assertEqual(payload.sanitize(changed)['status'],'unknown')

    def test_probe_retains_payload_only_with_verified_log_identity_and_scalar_console(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();(root/'out').write_bytes(b'open /PRIVATE: Permission denied');(root/'err').write_bytes(b'opaque PRIVATE')
            value=probe.diagnostics({'stdout':str(root/'out'),'stderr':str(root/'err')},{},Path('/Users/runner'))
            public=probe.public_result({'xcode_diagnostic':value})
            self.assertEqual(public['xcode_diagnostic']['stderr'].get('payload',{}).get('status'),'observed')
            rows=probe.console_rows(public)
            typed=[r for r in rows if r.get('kind')=='short-xcode-payload']
            self.assertEqual(len(typed),2)
            self.assertTrue(all(type(v) in [str,int,bool,type(None)] for r in rows for v in r.values()))
            self.assertNotIn('PRIVATE',json.dumps(rows));self.assertNotIn('/Users',json.dumps(rows))
            value['stderr']['sha256']='malformed'
            self.assertEqual(probe.public_result({'xcode_diagnostic':value})['xcode_diagnostic']['stderr']['payload']['status'],'unknown')

if __name__=='__main__':unittest.main()
