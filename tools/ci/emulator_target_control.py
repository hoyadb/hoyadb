"""DEF-0075: compare AVD generators, then test boot; never exports guide evidence."""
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
import run_kotlin as runner  # noqa: E402


def properties(path):
    return {key.strip(): value.strip() for line in path.read_text().splitlines() if '=' in line
            for key, _, value in [line.partition('=')]}


def avd_metadata(user):
    ini = user / 'avd' / (runner.AVD + '.ini')
    config = user / 'avd' / (runner.AVD + '.avd/config.ini')
    return {'ini_target': properties(ini).get('target'), 'config_target': properties(config).get('target'),
            'ini_sha256': hashlib.sha256(ini.read_bytes()).hexdigest(),
            'config_sha256': hashlib.sha256(config.read_bytes()).hexdigest()}


def validate_target(metadata):
    if metadata['ini_target'] != 'android-37.0':
        raise ValueError('AVD sibling target must be android-37.0')
    if metadata['config_target'] not in {None, 'android-37.0'}:
        raise ValueError('AVD config target conflicts with sibling target')


def create(manager, case):
    runner.require_inside(case)
    user = case / 'android-user'
    (user / 'avd').mkdir(parents=True)
    if runner.running_avd() is not None:
        raise SystemExit('selected serial must be unused')
    env = dict(os.environ, ANDROID_USER_HOME=str(user), ANDROID_AVD_HOME=str(user / 'avd'))
    with (case / 'avdmanager.log').open('w') as log:
        subprocess.run([str(manager), 'create', 'avd', '--name', runner.AVD,
                        '--package', 'system-images;android-37.0;google_apis_playstore_ps16k;x86_64'],
                       input='no\n', text=True, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
    return user, avd_metadata(user)


def main():
    root = runner.run_native.OUT / 'emulator-target-control'
    runner.require_inside(root)
    if root.exists():
        raise SystemExit('target control requires fresh output')
    root.mkdir(parents=True)
    old_tools = runner.ANDROID_SDK / 'cmdline-tools/latest'
    user, old = create(old_tools / 'bin/avdmanager', root / 'old-generator')
    report = {'scope': 'AVD metadata and boot only; no guide execution or publication acceptance',
              'old_generator_revision': properties(old_tools / 'source.properties').get('Pkg.Revision'),
              'old_metadata': old, 'results': []}

    def save():
        (root / 'results.json').write_text(json.dumps(report, indent=2) + '\n')

    save()
    print('PREINSTALLED GENERATOR ' + json.dumps(report), flush=True)
    shutil.rmtree(user)
    with (root / 'install-tools.log').open('w') as log:
        subprocess.run([str(old_tools / 'bin/sdkmanager'), 'cmdline-tools;23.0'],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=300)
    new_tools = runner.ANDROID_SDK / 'cmdline-tools/23.0'
    report['new_generator_revision'] = properties(new_tools / 'source.properties').get('Pkg.Revision')
    if report['new_generator_revision'] not in {'23.0', '23.0.0'}:
        raise SystemExit('installed generator does not match pinned 23.0')
    save()
    print('UPDATED GENERATOR ' + report['new_generator_revision'], flush=True)
    for index in [1, 2]:
        case = root / f'new-generator-{index}'
        user, metadata = create(new_tools / 'bin/avdmanager', case)
        print('GENERATED TARGET ' + json.dumps(metadata), flush=True)
        validate_target(metadata)
        (case / 'logs').mkdir()
        runner.KOTLIN, runner.ANDROID_USER_HOME = case, user
        started = time.monotonic()
        error = None
        try:
            runner.probe()
        except (SystemExit, subprocess.TimeoutExpired) as exception:
            error = runner.sanitized_emulator_text(str(exception))[:2000]
        finally:
            if (case / 'logs/emulator.log').is_file():
                runner.boot_diagnostics(case / 'logs/emulator.log')
        row = {'case': case.name, 'metadata': metadata, 'boot_health': error is None,
               'seconds': round(time.monotonic() - started, 1), 'error': error}
        report['results'].append(row)
        save()
        print('TARGET CONTROL RESULT ' + json.dumps(row), flush=True)
        shutil.rmtree(user)
    if any(not row['boot_health'] for row in report['results']):
        raise SystemExit('updated-generator boot test failed')
    print('PASS two owned API37/16KiB boots with pinned generator; no guide evidence', flush=True)


if __name__ == '__main__':
    main()
