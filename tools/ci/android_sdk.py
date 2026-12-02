#!/usr/bin/env python3
"""Test a same-run candidate AAR on the owned Android SDK consumer; never promote."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

import release_candidate as candidate

ROOT = Path(__file__).resolve().parents[2]


def check_inputs(root, directory, repository, run_id, tag):
    root, directory = Path(root), Path(directory)
    proof = json.loads((directory / candidate.PROOF).read_bytes())
    candidate.require(type(run_id) is int and run_id > 0 and proof.get('format') == 1
                      and proof.get('run_id') == run_id and proof.get('repository') == repository
                      and proof.get('workflow') == candidate.WORKFLOW and proof.get('tag') == tag,
                      'candidate identity mismatch')
    commit = candidate.git(root, 'rev-parse', 'HEAD').decode().strip()
    candidate.require(proof.get('source_commit') == commit
                      and (directory / 'SOURCE_REVISION').read_text().strip() == commit,
                      'candidate source revision mismatch')
    candidate.require(proof.get('sources') == candidate.sources(root), 'candidate source inventory differs')
    candidate.require(proof.get('artifacts') == candidate.artifacts(directory), 'candidate artifact inventory differs')
    return directory / 'maven'


def check_runtime(report, aar_sha256):
    candidate.require(isinstance(report, dict) and isinstance(report.get('artifact'), dict), 'SDK runtime acceptance missing')
    artifact = report['artifact']
    expected = json.loads((ROOT / 'bindings/android/consumer/expected-cases.json').read_text())
    expected_groups = sum(len(cases) for cases in expected.values())
    candidate.require(artifact.get('runtime_executed') is True
                      and type(artifact.get('runtime_groups')) is int and artifact['runtime_groups'] == expected_groups
                      and artifact.get('aar_sha256') == aar_sha256
                      and artifact.get('installation_state') == 'uninstalled'
                      and report.get('failure') is None and report.get('process_restart_checked') is True,
                      'SDK runtime acceptance incomplete')


def with_device(device, execute):
    candidate.require(device.running_avd() is None, 'SDK execution requires an unused owned serial')
    process = device.start_emulator(boot_timeout=900)
    try:
        facts = {name: device.adb('shell', *argv) for name, argv in {
            'abi': ['getprop', 'ro.product.cpu.abi'], 'api': ['getprop', 'ro.build.version.sdk'],
            'page_size': ['getconf', 'PAGE_SIZE']}.items()}
        candidate.require(facts == {'abi': 'x86_64', 'api': '37', 'page_size': '16384'}, 'unexpected actual owned device facts')
        execute()
        return facts
    finally:
        device.stop_emulator(process)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--repository', required=True)
    parser.add_argument('--run-id', required=True, type=int)
    parser.add_argument('--tag', required=True)
    args = parser.parse_args()
    maven = check_inputs(ROOT, args.directory, args.repository, args.run_id, args.tag)
    args.out.mkdir(parents=True)
    project = Path(tempfile.gettempdir()).resolve() / ('hoyadb-kotlin-consumer-' + uuid.uuid4().hex)
    aar = maven / 'dev/hoyadb/hoyadb-android/0.1.0/hoyadb-android-0.1.0.aar'
    state = {'status': 'failed', 'candidate_run_id': args.run_id, 'source_commit': candidate.git(ROOT, 'rev-parse', 'HEAD').decode().strip(),
             'candidate_sha256': candidate.sha(args.directory / candidate.PROOF), 'aar_sha256': candidate.sha(aar),
             'project': str(project), 'commands': [], 'published': False}

    def run(name, argv):
        state['commands'].append(argv)
        with (args.out / (name + '.log')).open('xb') as log:
            subprocess.run(argv, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)

    try:
        run('build', [sys.executable, str(ROOT / 'bindings/android/tools/build-consumer.py'), '--maven-repo', str(maven), '--project', str(project)])
        sys.path.insert(0, str(ROOT / 'docs/public'))
        import run_kotlin as device
        device.check_avd_target()
        def execute():
            run('runtime', [sys.executable, str(ROOT / 'bindings/android/tools/run-consumer.py'), '--project', str(project), '--out', str(args.out / 'runtime'), '--uninstall-after'])
            report = json.loads((args.out / 'runtime/runtime-manifest.json').read_text())
            check_runtime(report, state['aar_sha256'])
            state['runtime_groups'] = report['artifact']['runtime_groups']
        state['device'] = with_device(device, execute)
        check_inputs(ROOT, args.directory, args.repository, args.run_id, args.tag)
        state['status'] = 'passed'
    except BaseException as error:
        state['failure_kind'] = type(error).__name__
        raise
    finally:
        (args.out / 'run.json').write_bytes(candidate.json_bytes(state))
    print('PASS exact-candidate Android SDK runtime and independent restart')


if __name__ == '__main__':
    main()
