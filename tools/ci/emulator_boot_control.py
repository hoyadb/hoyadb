"""DEF-0075: same-host renderer control; never produces guide/release evidence."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'docs/public'))
import run_kotlin  # noqa: E402


def main():
    root = REPO / 'target/documentation-languages/emulator-renderer-control'
    if root.exists():
        raise SystemExit('control requires a fresh task-owned output directory')
    run_kotlin.require_inside(root)
    root.mkdir(parents=True)
    real_emulator = run_kotlin.EMULATOR
    avdmanager = run_kotlin.ANDROID_SDK / 'cmdline-tools/latest/bin/avdmanager'
    package = 'system-images;android-37.0;google_apis_playstore_ps16k;x86_64'
    results = []
    shared_adb_before = run_kotlin.adb_server_running()
    for index, selector in enumerate(['swiftshader', 'software', 'swiftshader', 'software'], 1):
        name = f'{index}-{selector}'
        case = root / name
        logs = case / 'logs'
        logs.mkdir(parents=True)
        user = case / 'android-user'
        avds = user / 'avd'
        avds.mkdir(parents=True)
        if run_kotlin.running_avd() is not None:
            raise SystemExit('selected serial is occupied; no existing device may be reused')
        env = dict(os.environ, ANDROID_USER_HOME=str(user), ANDROID_AVD_HOME=str(avds))
        with (case / 'avdmanager.log').open('w') as log:
            subprocess.run([str(avdmanager), 'create', 'avd', '--name', run_kotlin.AVD,
                            '--package', package], input='no\n', text=True, env=env,
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
        config = avds / (run_kotlin.AVD + '.avd/config.ini')
        config_hash = hashlib.sha256(config.read_bytes()).hexdigest()
        # Both selectors use the same exec-only wrapper. The normal runner and
        # all boot/ownership/ABI/page-size checks remain byte-for-byte unchanged.
        wrapper = case / 'emulator'
        wrapper.write_text('#!/usr/bin/env python3\nimport os, sys\nargs = sys.argv[1:]\n'
                           "if '-gpu' in args:\n    args[args.index('-gpu') + 1] = " + repr(selector) + '\n'
                           'os.execv(' + repr(str(real_emulator)) + ', [' + repr(str(real_emulator)) + ', *args])\n')
        wrapper.chmod(0o700)
        run_kotlin.EMULATOR = wrapper
        run_kotlin.KOTLIN = case
        run_kotlin.ANDROID_USER_HOME = user
        started = time.monotonic()
        error = None
        print(f'DIAGNOSTIC ONLY: {name}; normal 300-second probe and owned-device checks', flush=True)
        try:
            run_kotlin.probe()
        except (SystemExit, subprocess.TimeoutExpired) as exception:
            error = run_kotlin.sanitized_emulator_text(str(exception))[:2000]
        finally:
            # Existing helper bounds and redacts before writing either upload.
            if (logs / 'emulator.log').is_file():
                run_kotlin.boot_diagnostics(logs / 'emulator.log')
        row = {'case': name, 'selector': selector, 'boot_health': error is None,
               'error': error, 'seconds': round(time.monotonic() - started, 1),
               'config_sha256': config_hash, 'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest()}
        results.append(row)
        report = {'scope': 'Diagnostic boot comparison only; no guide execution or release acceptance',
                  'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip(),
                  'runner_sha256': hashlib.sha256(Path(run_kotlin.__file__).read_bytes()).hexdigest(),
                  'shared_adb_before': shared_adb_before, 'shared_adb_after': run_kotlin.adb_server_running(),
                  'results': results}
        (root / 'results.json').write_text(json.dumps(report, indent=2) + '\n')
        print('CONTROL RESULT ' + json.dumps(row), flush=True)
        # Only the fresh AVD created above; never user SDKs, AVDs or shared ADB.
        shutil.rmtree(user)
    print('DIAGNOSTIC COMPLETE: inspect paired results; this is not guide or publication evidence', flush=True)


if __name__ == '__main__':
    main()
