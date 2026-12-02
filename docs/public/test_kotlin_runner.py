"""SPEC-0043 / TC-0047: run_kotlin.py reports only real passes and stops only its own emulator.

Pure logic with fakes for adb and the device: no compiler, emulator or JVM runs here.
"""
import io
import json
import os
import runpy
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_kotlin  # noqa: E402


class HostedTools(unittest.TestCase):
    def test_linux_build_uses_the_ndk_linux_host_tools(self):
        with patch.object(sys, 'platform', 'linux'):
            module = runpy.run_path(str(Path(run_kotlin.__file__)))
        self.assertEqual(module['NDK_BIN'], module['NDK'] / 'toolchains/llvm/prebuilt/linux-x86_64/bin')

    def test_explicit_discoverable_port_selects_the_owned_serial(self):
        with patch.dict(os.environ, {'HOYADB_EMULATOR_PORT': '5584'}):
            module = runpy.run_path(str(Path(run_kotlin.__file__)))
        self.assertEqual(module['PORT'], '5584')
        self.assertEqual(module['SERIAL'], 'emulator-5584')

    def test_invalid_explicit_ports_reject_before_device_interaction(self):
        for value in ['', '5555', '5588', '0005584', '65536', '5584; command']:
            with self.subTest(port=value), patch.dict(os.environ, {'HOYADB_EMULATOR_PORT': value}), \
                    patch.object(run_kotlin.subprocess, 'run') as device:
                with self.assertRaises(SystemExit):
                    runpy.run_path(str(Path(run_kotlin.__file__)))
                device.assert_not_called()

    def test_explicit_roots_select_hosted_tools(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.dict(os.environ, {'ANDROID_SDK_ROOT': str(root / 'sdk'), 'JAVA_HOME': str(root / 'jdk'),
                                         'HOYADB_KOTLIN_HOME': str(root / 'kotlinc')}):
                module = runpy.run_path(str(Path(run_kotlin.__file__)))
            self.assertEqual(module['ANDROID_SDK'], root / 'sdk')
            self.assertEqual(module['JAVA'], root / 'jdk/bin')
            self.assertEqual(module['KOTLINC'], root / 'kotlinc')

    def test_relocated_runtime_still_requires_exact_reviewed_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'archived/bindings/android'
            source.mkdir(parents=True)
            runtime = root / 'runtime'; runtime.mkdir()
            (runtime / 'kotlin-stdlib.jar').write_bytes(b'different runtime')
            (source / 'toolchain-review.json').write_text(json.dumps({
                'installed_tool_closure': {}, 'runtime_artifacts': [
                    {'path': 'target/runtime/kotlin-stdlib.jar', 'sha256': '0' * 64}]}))
            with patch.object(run_kotlin, 'SOURCE', root / 'archived'), \
                    patch.dict(os.environ, {'HOYADB_KOTLIN_RUNTIME_DIR': str(runtime)}):
                with self.assertRaisesRegex(SystemExit, 'reviewed Kotlin runtime archive changed'):
                    run_kotlin.reviewed_tools()


class Process:
    def __init__(self, alive):
        self.alive, self.killed, self.reaped = alive, False, False

    def poll(self):
        return None if self.alive else 1

    def wait(self, timeout=None):
        self.alive = False
        self.reaped = True
        return 0

    def kill(self):
        self.killed, self.alive = True, False

    terminate = kill


def avd_fixture(home, sibling='android-37.0', config='android-37.0'):
    avds = home / 'avd'
    (avds / (run_kotlin.AVD + '.avd')).mkdir(parents=True)
    (avds / (run_kotlin.AVD + '.ini')).write_text('' if sibling is None else f'target={sibling}\n')
    (avds / (run_kotlin.AVD + '.avd/config.ini')).write_text('' if config is None else f'target={config}\n')


class AvdTarget(unittest.TestCase):
    def test_missing_or_unreadable_metadata_rejects_before_launch(self):
        for malformed in [False, True]:
            with self.subTest(malformed=malformed), tempfile.TemporaryDirectory() as directory:
                root = Path(directory); avd_fixture(root)
                ini = root / 'avd' / (run_kotlin.AVD + '.ini')
                if malformed:
                    ini.write_bytes(b'\xff\xfe')
                else:
                    ini.unlink()
                with patch.object(run_kotlin, 'ANDROID_USER_HOME', root), \
                        patch.object(run_kotlin.subprocess, 'Popen') as launch, \
                        patch.object(run_kotlin.subprocess, 'run') as device:
                    with self.assertRaisesRegex(SystemExit, 'AVD target metadata unavailable'):
                        run_kotlin.start_emulator()
                    launch.assert_not_called(); device.assert_not_called()

    def test_bad_or_missing_target_rejects_before_launch_even_with_correct_config(self):
        for sibling, config in [('android-0', 'android-37.0'), (None, 'android-37.0'),
                                ('android-37.0', 'android-0'), ('android-37', None)]:
            with self.subTest(sibling=sibling, config=config), tempfile.TemporaryDirectory() as directory:
                root = Path(directory); (root / 'logs').mkdir()
                avd_fixture(root, sibling, config)
                with patch.object(run_kotlin, 'ANDROID_USER_HOME', root), \
                        patch.object(run_kotlin, 'KOTLIN', root), \
                        patch.object(run_kotlin.subprocess, 'Popen', side_effect=AssertionError('premature emulator launch')) as launch, \
                        patch.object(run_kotlin.subprocess, 'run') as device:
                    with self.assertRaisesRegex(SystemExit, 'AVD target'):
                        run_kotlin.start_emulator()
                    launch.assert_not_called()
                    device.assert_not_called()

    def test_valid_dotted_target_is_read_without_modification_or_device_access(self):
        for config in ['android-37.0', None]:
            with self.subTest(config=config), tempfile.TemporaryDirectory() as directory:
                root = Path(directory); avd_fixture(root, config=config)
                before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
                with patch.object(run_kotlin, 'ANDROID_USER_HOME', root), \
                        patch.object(run_kotlin.subprocess, 'Popen') as launch, \
                        patch.object(run_kotlin.subprocess, 'run') as device:
                    run_kotlin.check_avd_target()
                    launch.assert_not_called(); device.assert_not_called()
                self.assertEqual(before, {p: p.read_bytes() for p in root.rglob('*') if p.is_file()})

    def test_duplicate_target_is_ambiguous_and_unknown_values_are_not_printed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); avd_fixture(root)
            ini = root / 'avd' / (run_kotlin.AVD + '.ini')
            ini.write_text('target=token=SYNTHETIC_AVD_SECRET\ntarget=android-37.0\n')
            with patch.object(run_kotlin, 'ANDROID_USER_HOME', root):
                with self.assertRaisesRegex(SystemExit, 'AVD target') as error:
                    run_kotlin.check_avd_target()
            self.assertNotIn('SYNTHETIC_AVD_SECRET', str(error.exception))


class StartupDiagnostics(unittest.TestCase):
    def test_clean_sdk_start_creates_its_log_directory_before_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kotlin = root / 'fresh/kotlin'
            avd_fixture(root)
            prior = root / 'prior-guide-run.json'
            prior.write_text('retained prior execution evidence')
            process = Process(True)
            def launch(command, **kwargs):
                self.assertEqual(Path(kwargs['stdout'].name), kotlin / 'logs/emulator.log')
                self.assertTrue((kotlin / 'logs').is_dir())
                kwargs['stdout'].write('owned fixture launch\n')
                return process
            with patch.object(run_kotlin, 'KOTLIN', kotlin), \
                    patch.object(run_kotlin, 'ANDROID_USER_HOME', root), \
                    patch.object(run_kotlin.subprocess, 'Popen', side_effect=launch) as start, \
                    patch.object(run_kotlin.subprocess, 'run') as device, \
                    patch.object(run_kotlin, 'running_avd', return_value=run_kotlin.AVD), \
                    patch.object(run_kotlin, 'adb', return_value='1'), \
                    patch.object(run_kotlin.time, 'sleep'), redirect_stdout(io.StringIO()):
                self.assertIs(run_kotlin.start_emulator(), process)
                start.assert_called_once()
                device.assert_not_called()
            self.assertEqual((kotlin / 'logs/emulator.log').read_text(), 'owned fixture launch\n')
            self.assertEqual(prior.read_text(), 'retained prior execution evidence')
            self.assertFalse(process.killed)

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        avd_fixture(root)
        owned = patch.object(run_kotlin, 'ANDROID_USER_HOME', root)
        owned.start()
        self.addCleanup(owned.stop)

    def startup(self, alive):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); (root / 'logs').mkdir()
            process = Process(alive)
            process.returncode = None if alive else 1
            def launch(*args, **kwargs):
                process.command = args[0]
                kwargs['stdout'].write('ERROR HVF startup failed\nINFO adb.pubkey=SYNTHETIC_KEY\n'
                                       'INFO Sending adb public key SYNTHETIC_PUBLIC_KEY\n'
                                       'INFO grpc_token=SYNTHETIC_TOKEN\nINFO proxy=SYNTHETIC_PROXY\n')
                kwargs['stdout'].flush()
                return process
            state = types.SimpleNamespace(returncode=1, stdout='', stderr='error: device not found')
            output = io.StringIO()
            with patch.object(run_kotlin, 'KOTLIN', root), \
                    patch.object(run_kotlin, 'relative', lambda path: 'owned/emulator.log'), \
                    patch.object(run_kotlin.subprocess, 'Popen', side_effect=launch), \
                    patch.object(run_kotlin.subprocess, 'run', return_value=state), \
                    patch.object(run_kotlin.time, 'monotonic', side_effect=[0, 901]), \
                    redirect_stdout(output):
                with self.assertRaises(SystemExit):
                    run_kotlin.start_emulator()
            return output.getvalue(), process

    def test_startup_exit_explains_the_failure_and_redacts_authentication(self):
        output, _ = self.startup(False)
        self.assertIn('HVF startup failed', output)
        self.assertIn('ADB state: missing', output)
        for secret in ['SYNTHETIC_KEY', 'SYNTHETIC_PUBLIC_KEY', 'SYNTHETIC_TOKEN', 'SYNTHETIC_PROXY']:
            self.assertNotIn(secret, output)

    def test_timeout_keeps_diagnostics_and_reaps_only_the_launched_process(self):
        output, process = self.startup(True)
        self.assertIn('HVF startup failed', output)
        self.assertTrue(process.killed)
        self.assertTrue(process.reaped)

    def test_guest_kernel_startup_is_available_to_bounded_diagnostics(self):
        _, process = self.startup(False)
        self.assertIn('-show-kernel', process.command)

    def test_effective_hardware_initialization_is_available_without_logcat(self):
        _, process = self.startup(False)
        self.assertIn('-verbose', process.command)
        self.assertNotIn('-logcat', process.command)

    def test_api37_boot_requests_the_documented_four_gibibyte_memory_profile(self):
        _, process = self.startup(False)
        self.assertIn('-memory', process.command)
        self.assertEqual(process.command[process.command.index('-memory') + 1], '4096')

    def test_boot_property_before_adbd_restart_is_not_ready_for_guide_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); (root / 'logs').mkdir()
            process = Process(True)
            with patch.object(run_kotlin, 'KOTLIN', root), \
                    patch.object(run_kotlin.subprocess, 'Popen', return_value=process), \
                    patch.object(run_kotlin, 'running_avd', return_value=run_kotlin.AVD), \
                    patch.object(run_kotlin, 'adb', side_effect=['1', SystemExit('adbd restart'), '1', '1', '1']) as adb, \
                    patch.object(run_kotlin.time, 'monotonic', side_effect=[0, 1, 2, 3, 4, 5]), \
                    patch.object(run_kotlin.time, 'sleep'):
                self.assertIs(run_kotlin.start_emulator(), process)
            self.assertEqual(adb.call_count, 5, 'a transport restart must reset boot readiness')
            self.assertTrue(all(call.kwargs.get('check', True) for call in adb.call_args_list))

    def test_diagnostics_keep_early_host_error_and_late_guest_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'emulator.log'
            path.write_text('EARLY_HOST_ERROR\npublic key SYNTHETIC_HEAD_KEY\n' +
                            'ordinary guest startup\n' * 2000 +
                            'authorization=SYNTHETIC_TAIL_KEY\nLATE_GUEST_STATE\n')
            reply = types.SimpleNamespace(stdout='offline', stderr='', returncode=1)
            with patch.object(run_kotlin.subprocess, 'run', return_value=reply), redirect_stdout(io.StringIO()):
                run_kotlin.boot_diagnostics(path)
            output = path.with_name('emulator-diagnostics.txt').read_text()
            self.assertTrue('EARLY_HOST_ERROR' in output, 'early host diagnostic was lost')
            self.assertIn('LATE_GUEST_STATE', output)
            self.assertNotIn('SYNTHETIC_HEAD_KEY', output)
            self.assertNotIn('SYNTHETIC_TAIL_KEY', output)
            self.assertLess(len(output.encode()), 50000)

    def test_diagnostics_never_emit_a_partial_authentication_line_at_the_byte_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'emulator.log'
            path.write_text('EARLY_HOST_ERROR\nauthorization=' + 'SYNTHETIC_BOUNDARY_SECRET' * 2000 + '\nLATE_GUEST_STATE\n')
            reply = types.SimpleNamespace(stdout='offline', stderr='', returncode=1)
            with patch.object(run_kotlin.subprocess, 'run', return_value=reply), redirect_stdout(io.StringIO()):
                run_kotlin.boot_diagnostics(path)
            output = path.with_name('emulator-diagnostics.txt').read_text()
            self.assertIn('LATE_GUEST_STATE', output)
            self.assertTrue('EARLY_HOST_ERROR' in output, 'bounded head context was lost')
            self.assertFalse('SYNTHETIC_BOUNDARY_SECRET' in output, 'partial authentication line was emitted')

    def test_diagnostics_record_numeric_guest_memory_outside_the_retained_head_and_tail(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'emulator.log'
            path.write_text('ordinary startup\n' * 3000 +
                            '[    0.357107] Memory: 3994464K/4193744K available (kernel details)\n' +
                            'ordinary guest startup\n' * 3000)
            reply = types.SimpleNamespace(stdout='offline', stderr='', returncode=1)
            with patch.object(run_kotlin.subprocess, 'run', return_value=reply), redirect_stdout(io.StringIO()):
                run_kotlin.boot_diagnostics(path)
            output = path.with_name('emulator-diagnostics.txt').read_text()
            self.assertTrue('Guest kernel memory: 3994464K/4193744K available' in output,
                            'effective guest memory was not retained')

    def test_diagnostics_summarize_only_numeric_hardware_and_sampled_service_events(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'emulator.log'
            path.write_text('ordinary startup\n' * 2000 +
                            'INFO | hw.cpu.ncore = 2\nINFO | hw.ramSize = 4096\n'
                            'INFO | vm.heapSize = 576\nINFO | vm.heapSize = SYNTHETIC_SECRET\n' +
                            "[ 1.0] init: starting service 'zygote'...\n"
                            "[ 2.0] init: Service 'zygote' (pid 10) exited with status 1\n"
                            "[ 3.0] init: starting service 'adbd'...\n"
                            "[ 4.0] init: Service 'adbd' (pid 20) received SIGKILL\n"
                            "[ 5.0] init: starting service 'adbd'...\n"
                            '[ 6.0] init: processing action (sys.boot_completed=1) from (fixture)\n' +
                            'ordinary guest startup\n' * 2000)
            reply = types.SimpleNamespace(stdout='offline', stderr='', returncode=1)
            with patch.object(run_kotlin.subprocess, 'run', return_value=reply), redirect_stdout(io.StringIO()):
                run_kotlin.boot_diagnostics(path)
            output = path.with_name('emulator-diagnostics.txt').read_text()
            self.assertIn('hw.cpu.ncore=2, hw.ramSize=4096, vm.heapSize=576', output)
            self.assertIn('zygote starts=1 exits=1; adbd starts=2 exits=1; boot_completed=observed', output)
            self.assertNotIn('SYNTHETIC_SECRET', output)

    def test_diagnostics_do_not_infer_completion_outside_the_bounded_sample(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'emulator.log'
            path.write_text('ordinary startup\n' * 70000 +
                            '[ 1000.0] init: processing action (sys.boot_completed=1) from (fixture)\n')
            reply = types.SimpleNamespace(stdout='offline', stderr='', returncode=1)
            with patch.object(run_kotlin.subprocess, 'run', return_value=reply), redirect_stdout(io.StringIO()):
                run_kotlin.boot_diagnostics(path)
            output = path.with_name('emulator-diagnostics.txt').read_text()
            self.assertIn('vm.heapSize=not recorded', output)
            self.assertIn('boot_completed=not observed', output)

    def test_startup_sample_keeps_middle_failures_and_redacts_complete_authentication_lines(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'emulator.log'
            path.write_text('ordinary startup\n' * 2000 +
                            'pubkey=SYNTHETIC_PUBLIC_KEY\nauthorization=SYNTHETIC_TOKEN\n'
                            "[ 30.0] init: Service 'zygote' (pid 400) exited with status 1\n" +
                            'ordinary guest startup\n' * 70000 + 'OUTSIDE_INPUT_SAMPLE\n')
            reply = types.SimpleNamespace(stdout='offline', stderr='', returncode=1)
            with patch.object(run_kotlin.subprocess, 'run', return_value=reply), redirect_stdout(io.StringIO()):
                run_kotlin.boot_diagnostics(path)
            sample = path.with_name('emulator-startup-sample.txt').read_bytes()
            self.assertIn(b"Service 'zygote' (pid 400) exited with status 1", sample)
            self.assertNotIn(b'SYNTHETIC_PUBLIC_KEY', sample)
            self.assertNotIn(b'SYNTHETIC_TOKEN', sample)
            self.assertNotIn(b'OUTSIDE_INPUT_SAMPLE', sample)
            self.assertLessEqual(len(sample), 1048576)

    def test_startup_sample_discards_boundary_authentication_and_bounds_utf8_output(self):
        for content in [b'FIRST_LINE\nauthorization=' + b'SYNTHETIC_BOUNDARY_SECRET' * 60000 + b'\nLAST_LINE\n',
                        b'FIRST_LINE\n' + b'\xff\n' * 524288]:
            with self.subTest(prefix=content[:10]), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'emulator.log'; path.write_bytes(content)
                reply = types.SimpleNamespace(stdout='offline', stderr='', returncode=1)
                with patch.object(run_kotlin.subprocess, 'run', return_value=reply), redirect_stdout(io.StringIO()):
                    run_kotlin.boot_diagnostics(path)
                sample = path.with_name('emulator-startup-sample.txt').read_bytes()
                self.assertIn(b'FIRST_LINE', sample)
                self.assertNotIn(b'SYNTHETIC_BOUNDARY_SECRET', sample)
                self.assertNotIn(b'LAST_LINE', sample)
                self.assertLessEqual(len(sample), 1048576)
                sample.decode(errors='strict')
                self.assertTrue(sample.endswith(b'\n'), 'partial output line was retained')


class BootObservation(unittest.TestCase):
    def test_observation_checks_actual_facts_cleans_up_and_never_writes_guide_evidence(self):
        for succeeds in [True, False]:
            with self.subTest(succeeds=succeeds), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                report = root / 'run.json'; report.write_text('existing evidence')
                process = Process(True)
                with patch.multiple(run_kotlin, KOTLIN=root, RUN_REPORT=report,
                                    require_inside=lambda path: None, running_avd=lambda: None), \
                        patch.object(run_kotlin, 'start_emulator', return_value=process) as start, \
                        patch.object(run_kotlin, 'probe', side_effect=None if succeeds else SystemExit('bad ABI')) as probe, \
                        patch.object(run_kotlin, 'stop_emulator') as stop, \
                        patch.object(run_kotlin, 'boot_diagnostics') as diagnostics, \
                        redirect_stdout(io.StringIO()) as output:
                    if succeeds:
                        run_kotlin.observe_boot()
                    else:
                        with self.assertRaises(SystemExit):
                            run_kotlin.observe_boot()
                start.assert_called_once_with(boot_timeout=900)
                probe.assert_called_once_with()
                stop.assert_called_once_with(process)
                diagnostics.assert_called_once_with(root / 'logs/emulator.log')
                self.assertEqual(report.read_text(), 'existing evidence')
                self.assertEqual('OBSERVATION ONLY' in output.getvalue(), succeeds)

    def test_observation_refuses_to_reuse_or_stop_an_existing_device(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(run_kotlin, 'KOTLIN', Path(directory)), patch.object(run_kotlin, 'require_inside'), \
                patch.object(run_kotlin, 'running_avd', return_value=run_kotlin.AVD), \
                patch.object(run_kotlin, 'start_emulator') as start, \
                patch.object(run_kotlin, 'stop_emulator') as stop, self.assertRaises(SystemExit):
            run_kotlin.observe_boot()
        start.assert_not_called(); stop.assert_not_called()


class EmulatorPreflight(unittest.TestCase):
    def test_failed_emulator_tool_check_stops_before_device_boot(self):
        for option in ['-version', '-accel-check']:
            with self.subTest(option=option), tempfile.TemporaryDirectory() as directory:
                success = types.SimpleNamespace(returncode=0, stdout='ok', stderr='')
                failure = types.SimpleNamespace(returncode=127, stdout='', stderr='missing host library')
                values = {'ro.product.cpu.abi': 'x86_64', 'ro.build.version.sdk': '37', 'PAGE_SIZE': '16384'}
                with patch.object(run_kotlin, 'KOTLIN', Path(directory)), \
                        patch.object(run_kotlin, 'require_inside'), \
                        patch.object(run_kotlin, 'running_avd', return_value=None), \
                        patch.object(run_kotlin.subprocess, 'run', side_effect=lambda command, **kw:
                                     failure if command[-1] == option else success), \
                        patch.object(run_kotlin, 'adb', side_effect=lambda *args: values[args[-1]]), \
                        patch.object(run_kotlin, 'start_emulator') as start, \
                        patch.object(run_kotlin, 'stop_emulator'), \
                        redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                    run_kotlin.probe()
                start.assert_not_called()

    def probe(self, current, page='16384'):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / 'guide-run.json'; report.write_text('prior execution evidence')
            process = Process(True)
            metadata = types.SimpleNamespace(returncode=0, stdout='synthetic emulator metadata\n', stderr='')
            values = {'ro.product.cpu.abi': 'x86_64', 'ro.build.version.sdk': '37', 'PAGE_SIZE': page}
            with patch.multiple(run_kotlin, KOTLIN=root, RUN_REPORT=report,
                                require_inside=lambda path: None, running_avd=lambda: current,
                                adb=lambda *args, **kwargs: values[args[-1]]), \
                    patch.object(run_kotlin, 'start_emulator', return_value=process) as start, \
                    patch.object(run_kotlin, 'stop_emulator') as stop, \
                    patch.object(run_kotlin.subprocess, 'run', return_value=metadata), \
                    redirect_stdout(io.StringIO()):
                try:
                    run_kotlin.probe()
                    passed = True
                except SystemExit:
                    passed = False
            self.assertEqual(report.read_text(), 'prior execution evidence', 'boot health is not guide execution')
            return passed, process, start, stop

    def test_preflight_validates_the_owned_device_and_cleans_up_its_process(self):
        passed, process, start, stop = self.probe(None)
        self.assertTrue(passed)
        start.assert_called_once_with(boot_timeout=300)
        stop.assert_called_once_with(process)

    def test_preflight_leaves_an_existing_owned_emulator_running(self):
        passed, _, start, stop = self.probe(run_kotlin.AVD)
        self.assertTrue(passed)
        start.assert_not_called(); stop.assert_not_called()

    def test_preflight_rejects_a_foreign_avd_before_start_or_stop(self):
        passed, _, start, stop = self.probe('Unrelated_AVD')
        self.assertFalse(passed)
        start.assert_not_called(); stop.assert_not_called()

    def test_wrong_page_size_fails_and_still_cleans_up_its_process(self):
        passed, process, _, stop = self.probe(None, page='4096')
        self.assertFalse(passed)
        stop.assert_called_once_with(process)


class RunReport(unittest.TestCase):
    def run_guide(self, stdout, returncode=0):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest, report = root / 'manifest.json', root / 'run.json'
            manifest.write_text('{}')
            report.write_text('{"exit": 0, "stale": true}')
            fake_manifest = {'run': {'dex': 'x.dex', 'jni': 'x.so', 'main_class': 'TodoGuideKt'}, 'artifacts': {}}
            device = {'ro.product.cpu.abi': 'x86_64'}
            adb = lambda *args, check=True, timeout=120: device.get(args[-1], '1')
            guide = types.SimpleNamespace(returncode=returncode, stdout=stdout, stderr='')
            order = []
            def server_probe():
                order.append('probe')
                return True
            def recording_adb(*args, **kwargs):
                order.append('adb')
                return adb(*args, **kwargs)
            with patch.multiple(run_kotlin, KOTLIN=root, MANIFEST=manifest, RUN_REPORT=report,
                                adb_server_running=server_probe,
                                validated_manifest=lambda: fake_manifest,
                                running_avd=lambda: (order.append('adb'), run_kotlin.AVD)[1], adb=recording_adb), \
                 patch.object(run_kotlin.subprocess, 'run', return_value=guide):
                try:
                    run_kotlin.run()
                    passed = True
                except SystemExit:
                    passed = False
            self.assertEqual(order[0], 'probe', 'the adb server is probed before any adb command')
            return passed, (json.loads(report.read_text()) if report.exists() else None)

    def test_no_report_without_the_completion_line(self):
        passed, report = self.run_guide('setup only\n')
        self.assertFalse(passed)
        self.assertIsNone(report)

    def test_no_report_after_a_failing_exit(self):
        passed, report = self.run_guide('kotlin tour: ok\n', returncode=1)
        self.assertFalse(passed)
        self.assertIsNone(report)

    def test_report_after_a_real_pass(self):
        passed, report = self.run_guide('kotlin tour: ok\n')
        self.assertTrue(passed)
        self.assertEqual(report['exit'], 0)
        self.assertEqual(report['completion_line'], 'kotlin tour: ok')
        self.assertIs(report['adb_server_already_running'], True)
        self.assertNotIn('stale', report)


class StopEmulator(unittest.TestCase):
    def test_adb_shutdown_errors_still_kill_and_reap_the_owned_process(self):
        for stage in ['ownership', 'shutdown']:
            for error in [OSError('synthetic ADB failure'),
                          run_kotlin.subprocess.TimeoutExpired('synthetic-adb', 1), SystemExit('synthetic ownership failure')]:
                with self.subTest(stage=stage, error=type(error).__name__):
                    process = Process(alive=True)
                    with patch.object(run_kotlin, 'running_avd',
                                      side_effect=error if stage == 'ownership' else None,
                                      return_value=run_kotlin.AVD), \
                            patch.object(run_kotlin.subprocess, 'run',
                                         side_effect=error if stage == 'shutdown' else None) as shutdown:
                        with self.assertRaises(type(error)) as raised:
                            run_kotlin.stop_emulator(process)
                    self.assertIs(raised.exception, error)
                    self.assertTrue(process.killed)
                    self.assertTrue(process.reaped)
                    if stage == 'ownership':
                        shutdown.assert_not_called()

    def stop(self, process, current):
        calls = []
        with patch.object(run_kotlin, 'running_avd', lambda: current), \
             patch.object(run_kotlin.subprocess, 'run', lambda args, **kw: calls.append(args)):
            run_kotlin.stop_emulator(process)
        return [call for call in calls if 'kill' in call]

    def test_kills_only_the_owned_emulator_it_started(self):
        process = Process(alive=True)
        self.assertEqual(len(self.stop(process, run_kotlin.AVD)), 1)
        self.assertFalse(process.killed, 'successful graceful shutdown needs no process kill')
        self.assertTrue(process.reaped)

    def test_graceful_shutdown_timeout_falls_back_to_owned_process_kill(self):
        process = Process(alive=True)
        wait = process.wait
        def delayed_wait(timeout=None):
            if timeout is not None:
                raise run_kotlin.subprocess.TimeoutExpired('synthetic-emulator', timeout)
            return wait()
        process.wait = delayed_wait
        self.assertEqual(len(self.stop(process, run_kotlin.AVD)), 1)
        self.assertTrue(process.killed)
        self.assertTrue(process.reaped)

    def test_leaves_the_serial_alone_when_its_emulator_already_exited(self):
        self.assertEqual(self.stop(Process(alive=False), run_kotlin.AVD), [])

    def test_leaves_another_emulator_on_the_serial_alone(self):
        process = Process(alive=True)
        self.assertEqual(self.stop(process, 'Monstera_E2E'), [])
        self.assertTrue(process.killed, 'its own emulator process is still stopped')


if __name__ == '__main__':
    unittest.main()
