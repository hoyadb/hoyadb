"""Control orchestration tests; fake tools never establish Android boot health."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import emulator_boot_control as control


class RendererControl(unittest.TestCase):
    def test_control_settles_device_events_before_asserting_kvm_access(self):
        workflow = (control.REPO / '.github/workflows/emulator-control.yml').read_text()
        trigger = workflow.index('sudo udevadm trigger --name-match=kvm')
        settled = workflow.index('sudo udevadm settle --timeout=10', trigger)
        self.assertLess(settled, workflow.index('test -r /dev/kvm && test -w /dev/kvm', trigger))

    def test_fresh_output_refuses_occupied_serial_before_creating_an_avd(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory).resolve()
            with patch.object(control, 'REPO', repo), \
                    patch.object(control.run_kotlin.run_native, 'REPO', repo), \
                    patch.object(control.run_kotlin.run_native, 'OUT', repo / 'target/documentation-languages'), \
                    patch.object(control.run_kotlin, 'adb_server_running', return_value=True), \
                    patch.object(control.run_kotlin, 'running_avd', return_value='foreign'), \
                    patch.object(control.subprocess, 'run') as launch:
                with self.assertRaisesRegex(SystemExit, 'selected serial is occupied'):
                    control.main()
                launch.assert_not_called()

    def test_control_uses_owned_paths_preserves_evidence_and_pairs_real_argv(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory).resolve()
            out = repo / 'target/documentation-languages'
            out.mkdir(parents=True)
            evidence = out / 'kotlin/run.json'
            evidence.parent.mkdir()
            evidence.write_text('existing guide evidence')
            sdk = repo / 'sdk'
            manager = sdk / 'cmdline-tools/latest/bin/avdmanager'
            manager.parent.mkdir(parents=True)
            manager.write_text('#!/usr/bin/env python3\nimport os\nfrom pathlib import Path\n'
                               "p=Path(os.environ['ANDROID_AVD_HOME'])/'hoyadb_phase7_owned_ps16k.avd/config.ini'\n"
                               "p.parent.mkdir(); p.write_text('identical config')\n")
            manager.chmod(0o700)
            emulator = sdk / 'emulator'
            emulator.write_text('#!/usr/bin/env python3\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\n')
            emulator.chmod(0o700)
            observed = []
            real_output = subprocess.check_output

            def metadata(args, **kwargs):
                if args == ['git', 'rev-parse', 'HEAD']:
                    return '0' * 40 + '\n'
                return real_output(args, **kwargs)

            def probe():
                observed.append(json.loads(real_output([str(control.run_kotlin.EMULATOR),
                                                       '-read-only', '-gpu', 'swiftshader', '-memory', '4096'],
                                                      text=True)))
                if observed[-1][2] == 'swiftshader':
                    raise SystemExit('synthetic baseline failure token=SYNTHETIC_ERROR_SECRET')

            with patch.object(control, 'REPO', repo), \
                    patch.object(control.run_kotlin.run_native, 'REPO', repo), \
                    patch.object(control.run_kotlin.run_native, 'OUT', out), \
                    patch.object(control.run_kotlin, 'ANDROID_SDK', sdk), \
                    patch.object(control.run_kotlin, 'EMULATOR', emulator), \
                    patch.object(control.run_kotlin, 'KOTLIN', evidence.parent), \
                    patch.object(control.run_kotlin, 'ANDROID_USER_HOME', repo / 'unused'), \
                    patch.object(control.run_kotlin, 'running_avd', return_value=None), \
                    patch.object(control.run_kotlin, 'adb_server_running', return_value=True), \
                    patch.object(control.run_kotlin, 'probe', side_effect=probe), \
                    patch.object(control.subprocess, 'check_output', side_effect=metadata):
                control.main()
            report = json.loads((out / 'emulator-renderer-control/results.json').read_text())
            self.assertEqual([row['boot_health'] for row in report['results']], [False, True, False, True])
            self.assertEqual([args[2] for args in observed], ['swiftshader', 'software', 'swiftshader', 'software'])
            self.assertTrue(all(args[0] == '-read-only' and args[3:] == ['-memory', '4096'] for args in observed))
            self.assertEqual(evidence.read_text(), 'existing guide evidence')
            self.assertEqual(len({row['config_sha256'] for row in report['results']}), 1)
            self.assertTrue(report['shared_adb_before'] and report['shared_adb_after'])
            self.assertIn('no guide execution', report['scope'])
            self.assertNotIn('SYNTHETIC_ERROR_SECRET', json.dumps(report))
            self.assertFalse(any((out / 'emulator-renderer-control').glob('*/android-user')))


if __name__ == '__main__':
    unittest.main()
