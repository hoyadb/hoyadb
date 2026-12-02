"""TC-0036/TC-0056: exact-candidate SDK execution, never a build-only pass."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_release_candidate as candidate_fixtures


class AndroidSdkTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('android_sdk', HERE / 'android_sdk.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        # Reuse the existing synthetic Git/candidate fixture, not its tests.
        self.fixture = candidate_fixtures.CandidateTests(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root, self.bundle = self.fixture.source, self.fixture.artifacts
        self.coordinate = self.bundle / 'maven/dev/hoyadb/hoyadb-android/0.1.0'
        self.coordinate.mkdir(parents=True)
        (self.coordinate / 'hoyadb-android-0.1.0.aar').write_bytes(b'synthetic AAR; never activated')
        self.fixture.create()

    def check(self, **overrides):
        args = dict(root=self.root, directory=self.bundle, repository='hoyadb/hoyadb', run_id=42, tag='v0.1.0')
        args.update(overrides)
        return self.module.check_inputs(**args)

    def test_exact_same_run_candidate_is_accepted_for_testing_without_tag_or_promotion(self):
        result = self.check()
        self.assertEqual(result, self.bundle / 'maven')
        self.assertFalse((self.root / 'Package.swift').exists())
        self.assertFalse((self.root / '.github/release-candidate.json').exists())

    def test_different_run_repository_tag_or_source_is_rejected(self):
        for key, value in [('run_id', 43), ('repository', 'other/fork'), ('tag', 'v0.2.0')]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'candidate identity'):
                self.check(**{key: value})
        proof_path = self.bundle / 'candidate.json'
        proof = json.loads(proof_path.read_text())
        proof['source_commit'] = '0' * 40
        proof_path.write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, 'source revision'):
            self.check()

    def test_current_source_and_actual_aar_drift_reject_before_activation(self):
        (self.root / 'core.rs').write_text('drift')
        self.fixture.commit('synthetic source drift')
        with self.assertRaisesRegex(ValueError, 'source revision|source inventory'):
            self.check()

    def test_changed_or_extra_artifact_cannot_supply_the_sdk(self):
        aar = self.coordinate / 'hoyadb-android-0.1.0.aar'
        aar.write_bytes(b'changed synthetic AAR')
        with self.assertRaisesRegex(ValueError, 'artifact inventory'):
            self.check()

    def test_runtime_requires_complete_success_and_independent_restart(self):
        report = {'artifact': {'runtime_executed': True, 'runtime_groups': 25, 'aar_sha256': 'a' * 64, 'installation_state': 'uninstalled'}, 'failure': None, 'process_restart_checked': True}
        self.module.check_runtime(report, 'a' * 64)
        for section, key, value in [('artifact', 'runtime_executed', False), ('artifact', 'aar_sha256', 'b' * 64), ('artifact', 'installation_state', 'installed'), ('artifact', 'runtime_groups', 24), ('artifact', 'runtime_groups', True), (None, 'failure', {'phase': 'full'}), (None, 'process_restart_checked', False)]:
            bad = copy.deepcopy(report)
            (bad if section is None else bad[section])[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'runtime acceptance'):
                self.module.check_runtime(bad, 'a' * 64)

    def test_failed_runtime_stops_only_the_process_started_by_this_runner(self):
        device = Mock()
        device.running_avd.return_value = None
        device.adb.side_effect = ['x86_64', '37', '16384']
        process = object()
        device.start_emulator.return_value = process
        failure = RuntimeError('synthetic SDK failure')
        with self.assertRaisesRegex(RuntimeError, 'synthetic SDK failure'):
            self.module.with_device(device, lambda: (_ for _ in ()).throw(failure))
        device.start_emulator.assert_called_once_with(boot_timeout=900)
        device.stop_emulator.assert_called_once_with(process)

    def test_wrong_actual_device_facts_reject_before_sdk_execution_and_stop_owned_vm(self):
        for values in [['arm64-v8a', '37', '16384'], ['x86_64', '36', '16384'], ['x86_64', '37', '4096']]:
            device = Mock()
            device.running_avd.return_value = None
            device.adb.side_effect = values
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, 'actual owned device'):
                self.module.with_device(device, lambda: self.fail('unexpected SDK activation'))
            device.stop_emulator.assert_called_once_with(device.start_emulator.return_value)

    def test_existing_device_is_not_reused_or_stopped(self):
        device = Mock()
        device.running_avd.return_value = 'existing-device'
        with self.assertRaisesRegex(ValueError, 'unused owned serial'):
            self.module.with_device(device, lambda: self.fail('unexpected execution'))
        device.start_emulator.assert_not_called()
        device.stop_emulator.assert_not_called()


if __name__ == '__main__':
    unittest.main()
