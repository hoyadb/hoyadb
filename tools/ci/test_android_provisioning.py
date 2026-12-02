"""TC-0054: refresh hosted package indexes before installing emulator dependencies."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[2]

# Execute only the workflow's package setup prefix. This fixture never invokes
# sudo, apt, network access or Android tools outside its disposable directory.
SUDO = '''
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
root = Path(os.environ['HOYADB_APT_FIXTURE'])
with (root / 'calls.jsonl').open('a') as log:
    log.write(json.dumps(args) + '\\n')
if args == ['apt-get', 'update']:
    if os.environ.get('HOYADB_APT_FAIL_UPDATE') == '1': sys.exit(73)
    (root / 'fresh-index').write_text('fixture only')
elif args == ['apt-get', 'install', '--no-install-recommends', '-y', 'libpulse0']:
    if not (root / 'fresh-index').exists():
        sys.stderr.write('fixture stale index: package archive 404\\n')
        sys.exit(100)
else:
    sys.exit('unexpected fixture command')
'''


class AndroidProvisioningTests(unittest.TestCase):
    def run_prefix(self, workflow, fail_update=False):
        source = (ROOT / '.github/workflows' / workflow).read_text()
        block = source.split('      - name: Provision Android execution tools\n', 1)[1]
        prefix = textwrap.dedent(block.split('        run: |\n', 1)[1]
                                 .split('          export JAVA_HOME=', 1)[0])
        with tempfile.TemporaryDirectory(prefix='hoyadb-apt-fixture-') as tmp:
            root = Path(tmp)
            sudo = root / 'sudo'
            sudo.write_text('#!' + sys.executable + '\n' + SUDO)
            sudo.chmod(0o755)
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ['PATH'],
                       HOYADB_APT_FIXTURE=str(root), HOYADB_APT_FAIL_UPDATE='1' if fail_update else '0')
            result = subprocess.run(['/bin/bash', '-e', '-o', 'pipefail', '-c', prefix], cwd=root,
                                    env=env, capture_output=True, text=True, timeout=5)
            calls = [json.loads(line) for line in (root / 'calls.jsonl').read_text().splitlines()]
            return result, calls

    def test_stale_host_index_is_refreshed_before_install(self):
        for workflow in ['release-candidate.yml', 'pages.yml']:
            with self.subTest(workflow=workflow):
                result, calls = self.run_prefix(workflow)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(calls, [['apt-get', 'update'],
                    ['apt-get', 'install', '--no-install-recommends', '-y', 'libpulse0']])

    def test_failed_index_refresh_stops_before_install(self):
        for workflow in ['release-candidate.yml', 'pages.yml']:
            with self.subTest(workflow=workflow):
                result, calls = self.run_prefix(workflow, fail_update=True)
                self.assertEqual(result.returncode, 73, result.stdout + result.stderr)
                self.assertEqual(calls, [['apt-get', 'update']])


if __name__ == '__main__':
    unittest.main()
