"""Manual candidate execution keeps trusted identities and local diagnostics."""
from pathlib import Path
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


class AcceptanceWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / '.github/workflows/rn-ios-hosted-tools.yml').read_text()

    def acceptance(self):
        self.assertIn('  acceptance:\n', self.text)
        return self.text.split('  acceptance:\n', 1)[1]

    def test_candidate_execution_is_manual_default_off_and_separate_from_observation(self):
        job = self.acceptance()
        inputs = self.text.split('workflow_dispatch:', 1)[1].split('  push:', 1)[0]
        self.assertRegex(inputs, r'accept_candidate:\n(?:        [^\n]*\n)*?        default: false')
        self.assertIn("github.event_name == 'workflow_dispatch' && inputs.accept_candidate", job)
        self.assertIn("github.repository == 'hoyadb/hoyadb'", job)
        self.assertIn("github.ref == 'refs/heads/codex/rn-ios-hosted-20261203'", job)
        observation = self.text.split('  observe:\n', 1)[1].split('  acceptance:\n', 1)[0]
        self.assertIn('!inputs.accept_candidate', observation)
        for forbidden in ['pull_request', 'self-hosted', 'continue-on-error', 'contents: write', 'id-token: write', 'secrets.']:
            self.assertNotIn(forbidden, self.text)

    def test_tiny_diagnostic_routes_locally_from_the_registered_manual_workflow(self):
        inputs = self.text.split('workflow_dispatch:', 1)[1].split('  push:', 1)[0]
        self.assertRegex(inputs, r'run_xcode_diagnostic:\n(?:        [^\n]*\n)*?        type: boolean')
        self.assertRegex(inputs, r'run_xcode_diagnostic:\n(?:        [^\n]*\n)*?        default: false')
        self.assertIn('  xcode_diagnostic:\n', self.text)
        routed = self.text.split('  xcode_diagnostic:\n', 1)[1].split('  observe:\n', 1)[0]
        for gate in ["github.repository == 'hoyadb/hoyadb'", "github.ref == 'refs/heads/codex/rn-ios-hosted-20261203'",
                     "github.event_name == 'workflow_dispatch'", '!inputs.accept_candidate',
                     'inputs.run_xcode_diagnostic', 'inputs.provision_selected_xcode']:
            self.assertIn(gate, routed)
        self.assertIn('uses: ./.github/workflows/rn-ios-xcode-diagnostic.yml', routed)
        self.assertIn('run_diagnostic: ${{ inputs.run_xcode_diagnostic }}', routed)
        self.assertIn('provision_selected_xcode: ${{ inputs.provision_selected_xcode }}', routed)
        self.assertNotIn('secrets:', routed); self.assertNotIn('steps:', routed)
        observation = self.text.split('  observe:\n', 1)[1].split('  acceptance:\n', 1)[0]
        self.assertIn('!inputs.accept_candidate && !inputs.run_xcode_diagnostic', observation)
        called = (ROOT / '.github/workflows/rn-ios-xcode-diagnostic.yml').read_text()
        self.assertIn('  workflow_call:\n', called)
        declared = called.split('  workflow_call:\n', 1)[1].split('permissions:', 1)[0]
        for name in ['run_diagnostic', 'provision_selected_xcode']:
            self.assertRegex(declared, name + r':\n(?:        [^\n]*\n)*?        type: boolean')
            self.assertRegex(declared, name + r':\n(?:        [^\n]*\n)*?        default: false')
        self.assertIn("github.event_name == 'workflow_dispatch' && inputs.run_diagnostic && inputs.provision_selected_xcode", called)

    def test_candidate_source_and_both_raw_artifacts_are_immutable(self):
        job = self.acceptance()
        for required in ['ref: ${{ github.sha }}', 'path: harness',
                         'ref: 874dce5c265363d1dcd8b9088d12209fc292b153', 'path: candidate-source',
                         "artifact-ids: '15679462634'", "artifact-ids: '15678400173'",
                         "run-id: '47016492367'", 'skip-decompress: true', 'digest-mismatch: error',
                         'tools/ci/rn_ios_artifacts.py metadata', 'tools/ci/rn_ios_artifacts.py extract']:
            self.assertIn(required, job)
        self.assertEqual(job.count('skip-decompress: true'), 2)
        self.assertEqual(job.count('persist-credentials: false'), 2)
        self.assertLess(job.index('rn_ios_artifacts.py extract'), job.index('tools/ci/rn_ios_run.py'))

    def test_reviewed_expected_input_is_checked_before_any_setup_or_candidate_execution(self):
        job = self.acceptance()
        self.assertRegex(job, r'REVIEWED_TOOLS_SHA256: [0-9a-f]{64}\n')
        ordered = ['Require explicit setup and independent reviewed expected data',
                   'Verify pure preparation controls', 'Prepare selected Xcode components on this fresh host only',
                   'Verify setup and compare actual data to the reviewed record',
                   'Read exact official candidate API metadata', 'tools/ci/rn_ios_run.py']
        self.assertEqual(sorted(job.index(value) for value in ordered), [job.index(value) for value in ordered])
        self.assertIn("os.environ['PROVISION_SELECTED_XCODE']!='true'", job)
        self.assertIn("hashlib.sha256(path.read_bytes()).hexdigest()!=expected", job)
        self.assertIn("recipe.reviewed_setup_compatibility(data)", job)
        self.assertIn("setup.get('setup',{}).get('setup_complete') is not True", job)
        self.assertIn('recipe.same_tools(expected,tools.shared(tools.inventory()))', job)
        self.assertIn("recipe.same_setup(expected['simulator_setup'],tools.simulator_setup_facts(),expected)", job)

    def test_token_is_step_scoped_and_upload_is_only_the_public_receipt(self):
        job = self.acceptance()
        self.assertEqual(job.count('GH_TOKEN:'), 1)
        metadata = job.split('- name: Read exact official candidate API metadata', 1)[1].split('      - uses:', 1)[0]
        self.assertIn('GH_TOKEN: ${{ github.token }}', metadata)
        self.assertNotIn('GH_TOKEN', job[job.index('- name: Run ordinary Pod bundle Xcode and owned simulator acceptance'):])
        upload = job.split('      - uses: actions/upload-artifact@', 1)[1]
        self.assertIn('path: ${{ runner.temp }}/hoyadb-rn-ios-public-report/acceptance.json', upload)
        self.assertNotIn('*', upload)
        self.assertNotIn('acceptance-local.json', upload)
        self.assertNotIn('logs/', upload)
        self.assertIn("'preparation_incomplete':True", job)
        self.assertIn('actions: read', self.text)

    def test_always_retainer_prints_safe_known_failure_before_lost_upload(self):
        step=self.acceptance().split('- name: Retain the one sanitized acceptance receipt',1)[1].split('      - uses: actions/upload-artifact@',1)[0]
        self.assertIn('if: always()',step)
        script=step.split("<<'PY'\n",1)[1].rsplit('          PY',1)[0]
        script='\n'.join(line.removeprefix('          ') for line in script.splitlines())
        for exists in [True,False]:
            with self.subTest(receipt=exists),tempfile.TemporaryDirectory() as name:
                root=Path(name).resolve();acceptance=root/'hoyadb-rn-ios-acceptance';acceptance.mkdir()
                value={'ok':False,'error_type':'ValueError','diagnostic':{'stage':'native-containers-acquisition'},
                  'graph':{'PRIVATE':'PRIVATE'},'argv':['PRIVATE'],'environment':{'PRIVATE':'PRIVATE'},
                  'xcode_diagnostic':{'verification_error_type':'PRIVATE',
                    'stdout':{'status':'observed','bytes':12,'sha256':'a'*64,'scanned_bytes':12,'truncated':False,
                              'permission-denied':True,'raw':'PRIVATE'},'stderr':{'raw':'PRIVATE'}},
                  'phase_results':{'container-acquisition-0':{'pid':42,'exit':6,'timed_out':False,'cleanup_complete':True}}}
                if exists:(acceptance/'acceptance.json').write_text(json.dumps(value))
                (acceptance/'acceptance-local.json').write_text('PRIVATE')
                output=io.StringIO()
                with mock.patch.dict(os.environ,{'RUNNER_TEMP':str(root),'GITHUB_SHA':'a'*40}),contextlib.redirect_stdout(output),mock.patch.object(sys,'path',[str(ROOT/'tools/ci'),*sys.path]):
                    exec(compile(script,'workflow-retainer','exec'),{})
                # The uploader is never called: these lines must survive its failure.
                rows=[json.loads(line.removeprefix('RN_IOS_DIAGNOSTIC ')) for line in output.getvalue().splitlines()]
                self.assertTrue(rows)
                self.assertEqual(rows[0]['stage'],'native-containers-acquisition' if exists else 'unknown')
                self.assertEqual(rows[0]['status'],'failed' if exists else 'incomplete')
                xcode=[row for row in rows if row['kind']=='xcode-log']
                self.assertEqual(len(xcode),2 if exists else 0)
                if exists:
                    self.assertTrue(xcode[0]['permission-denied']);self.assertEqual(xcode[0]['sha256'],'a'*64)
                    self.assertIsNone(xcode[0]['verification_error_type']);self.assertEqual(xcode[1]['status'],'unknown')
                self.assertNotIn('PRIVATE',output.getvalue())
                self.assertTrue(all(type(v) in [str,int,bool,type(None)] for row in rows for v in row.values()))
                self.assertEqual(sorted(p.name for p in (root/'hoyadb-rn-ios-public-report').iterdir()),['acceptance.json'])


if __name__ == '__main__':
    unittest.main()
