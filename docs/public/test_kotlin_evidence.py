"""TC-0047 LANG09: current source identity is required before admitting Kotlin evidence."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_kotlin
import verify


class KotlinEvidence(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.kotlin = self.root / 'out/kotlin'
        self.source = self.kotlin / 'src'; self.source.mkdir(parents=True)
        self.guide = self.root / 'examples/guide.kt'; self.guide.parent.mkdir()
        self.guide.write_text('reviewed guide fixture')
        source = self.source / 'sdk.kt'; source.write_text('reviewed SDK fixture')
        artifact = self.kotlin / 'classes.dex'; artifact.write_bytes(b'never activated fixture')
        self.manifest_path = self.kotlin / 'manifest.json'
        self.run_path = self.kotlin / 'run.json'
        self.run_log = self.kotlin / 'logs/run.log'; self.run_log.parent.mkdir()
        self.run_log.write_text('kotlin tour: ok\n\nexit=0\n')
        self.manifest = {'source': {'commit': '1' * 40},
                         'runner_sha256': hashlib.sha256(Path(run_kotlin.__file__).read_bytes()).hexdigest(),
                         'inputs': {str(p.relative_to(self.root)): run_kotlin.sha256(p) for p in [source, self.guide]},
                         'artifacts': {str(artifact.relative_to(self.root)): run_kotlin.sha256(artifact)},
                         'run': {'serial': run_kotlin.SERIAL, 'avd': run_kotlin.AVD}}
        self.write_manifest()
        self.receipt = {'exit': 0, 'completion_line': run_kotlin.COMPLETION,
                        'manifest_sha256': run_kotlin.sha256(self.manifest_path),
                        'runner_sha256': self.manifest['runner_sha256'],
                        'artifacts': self.manifest['artifacts'],
                        'run_log_sha256': run_kotlin.sha256(self.run_log),
                        'command': ['adb', '-s', run_kotlin.SERIAL, 'shell', 'app_process'],
                        'device': {'serial': run_kotlin.SERIAL, 'avd': run_kotlin.AVD,
                                   'abi': 'x86_64', 'sdk': '37', 'page_size': '16384'},
                        'producer': {'platform': 'linux', 'GITHUB_JOB': 'kotlin', 'GITHUB_REPOSITORY': 'hoyadb/hoyadb',
                                     'GITHUB_RUN_ID': '123', 'GITHUB_SHA': '1' * 40,
                                     'GITHUB_REF': 'refs/heads/main',
                                     'GITHUB_WORKFLOW_REF': 'hoyadb/hoyadb/.github/workflows/pages.yml@refs/heads/main'}}
        self.write_receipt()
        for module, values in [(run_kotlin, dict(REPO=self.root, KOTLIN=self.kotlin, SOURCE=self.source,
                                               GUIDE=self.guide, MANIFEST=self.manifest_path, RUN_REPORT=self.run_path)),
                               (run_kotlin.run_native, dict(REPO=self.root, OUT=self.root / 'out'))]:
            manager = patch.multiple(module, **values); manager.start(); self.addCleanup(manager.stop)
        manager = patch.object(run_kotlin.subprocess, 'check_output', return_value='1' * 40 + '\n')
        manager.start(); self.addCleanup(manager.stop)
        manager = patch.dict(os.environ, {'GITHUB_ACTIONS': 'false'})
        manager.start(); self.addCleanup(manager.stop)

    def write_manifest(self):
        self.manifest_path.write_text(json.dumps(self.manifest))

    def write_receipt(self):
        self.run_path.write_text(json.dumps(self.receipt))

    def test_current_source_manifest_is_valid(self):
        self.assertEqual(run_kotlin.validated_manifest()['source']['commit'], '1' * 40)

    def test_stale_commit_cannot_be_admitted_as_current_execution(self):
        self.manifest['source']['commit'] = '2' * 40; self.write_manifest()
        with self.assertRaises(SystemExit):
            run_kotlin.validated_manifest()

    def test_changed_helper_cannot_certify_existing_artifacts(self):
        self.manifest['runner_sha256'] = '0' * 64; self.write_manifest()
        with self.assertRaises(SystemExit):
            run_kotlin.validated_manifest()

    def test_export_contains_only_verified_members_and_admits_their_execution(self):
        hidden = self.source / '.gitignore'; hidden.write_text('reviewed public source fixture')
        self.manifest['inputs'][str(hidden.relative_to(self.root))] = run_kotlin.sha256(hidden)
        self.write_manifest()
        self.receipt['manifest_sha256'] = run_kotlin.sha256(self.manifest_path); self.write_receipt()
        (self.kotlin / 'logs/emulator.log').write_text('never export raw authentication diagnostics')
        exported = run_kotlin.export_evidence()
        self.assertFalse((exported / 'logs/emulator.log').exists())
        self.assertEqual((exported / 'src/.gitignore').read_bytes(), hidden.read_bytes())
        self.assertEqual((exported / 'logs/run.log').read_bytes(), self.run_log.read_bytes())
        self.assertEqual(run_kotlin.checked_execution()['command'], self.receipt['command'])

    def test_nonpassing_or_mutated_execution_never_admits(self):
        for field, value in [('exit', 1), ('completion_line', 'not complete'),
                             ('manifest_sha256', '0' * 64), ('run_log_sha256', '0' * 64),
                             ('artifacts', {}), ('command', ['java'])]:
            with self.subTest(field=field):
                original = self.receipt[field]
                self.receipt[field] = value; self.write_receipt()
                with self.assertRaises(SystemExit):
                    run_kotlin.checked_execution()
                self.receipt[field] = original

    def test_changed_completion_log_fails_even_when_receipt_claims_success(self):
        self.run_log.write_text('setup only\nexit=0\n')
        self.receipt['run_log_sha256'] = run_kotlin.sha256(self.run_log); self.write_receipt()
        with self.assertRaises(SystemExit):
            run_kotlin.checked_execution()

    def test_ci_rejects_foreign_run_and_requires_the_linux_kotlin_job(self):
        env = {k: v for k, v in self.receipt['producer'].items() if k.startswith('GITHUB_')}
        with patch.dict(os.environ, dict(env, GITHUB_ACTIONS='true')):
            self.assertEqual(run_kotlin.checked_execution()['exit'], 0)
            for field, value in [('GITHUB_RUN_ID', '999'), ('GITHUB_JOB', 'build'),
                                 ('GITHUB_WORKFLOW_REF', 'other/workflow'), ('platform', 'darwin')]:
                with self.subTest(field=field):
                    original = self.receipt['producer'][field]
                    self.receipt['producer'][field] = value; self.write_receipt()
                    with self.assertRaises(SystemExit):
                        run_kotlin.checked_execution()
                    self.receipt['producer'][field] = original

    def test_missing_receipt_and_extra_import_member_reject(self):
        (self.kotlin / 'unexpected.txt').write_text('not in the exported payload')
        with self.assertRaises(SystemExit):
            run_kotlin.checked_execution(strict_bundle=True)
        self.run_path.unlink()
        with self.assertRaises(SystemExit):
            run_kotlin.checked_execution()

    def test_receipt_symlink_cannot_read_outside_the_owned_output(self):
        outside = self.root / 'outside.json'; outside.write_bytes(self.run_path.read_bytes())
        self.run_path.unlink(); self.run_path.symlink_to(outside)
        digest = run_kotlin.sha256
        def guarded_digest(path):
            if Path(path).resolve() == outside:
                self.fail('receipt read escaped its owned output')
            return digest(path)
        with patch.object(run_kotlin, 'sha256', side_effect=guarded_digest):
            for operation in [run_kotlin.checked_execution, run_kotlin.export_evidence]:
                with self.subTest(operation=operation.__name__), self.assertRaises(SystemExit):
                    operation()

    def test_documentation_records_the_actual_android_command_and_origin(self):
        self.receipt['producer']['UNLISTED_FIELD'] = 'never copy arbitrary producer fields'
        self.write_receipt()
        row = verify.kotlin_evidence_row()
        self.assertEqual(row['name'], 'kotlin')
        self.assertEqual(row['mode'], 'execution')
        self.assertIn('app_process', row['command'])
        self.assertNotIn('check-evidence', row['command'])
        self.assertEqual(row['execution_origin']['platform'], 'linux')
        self.assertNotIn('UNLISTED_FIELD', row['execution_origin'])
        self.assertIn(run_kotlin.COMPLETION, row['output'].splitlines())

    def test_documentation_never_labels_a_nonpassing_receipt_as_execution(self):
        self.receipt['exit'] = 1; self.write_receipt()
        with self.assertRaises(SystemExit):
            verify.kotlin_evidence_row()

    def test_export_rejects_changed_copy_bytes_before_claiming_success(self):
        copy = run_kotlin.shutil.copy2
        def changed_copy(source, destination):
            copy(source, destination)
            if source.name == 'classes.dex':
                destination.write_bytes(b'changed after validation')
        with patch.object(run_kotlin.shutil, 'copy2', side_effect=changed_copy):
            with self.assertRaises(SystemExit):
                run_kotlin.export_evidence()
