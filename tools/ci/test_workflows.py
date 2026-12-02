"""TC-0054: keep GitLab gates and untrusted CI boundaries during the migration.

These source-contract checks complement actionlint's actual YAML/expression lint.
They intentionally do not implement a general YAML parser.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


class WorkflowTests(unittest.TestCase):
    def test_required_design_job_runs_pure_security_controls_in_both_modes(self):
        workflow = (ROOT / '.github/workflows/ci.yml').read_text()
        design = workflow.split('  design:\n', 1)[1].split('  javascript:\n', 1)[0]
        for mode in ['-I', '-I -O']:
            with self.subTest(mode=mode):
                command = f"python3 {mode} -m unittest discover -s packages/react-native/tools/security -p 'test_*.py'"
                self.assertIn('          ' + command + '\n', design)

    def test_github_preserves_gitlab_verification_commands(self):
        github = (ROOT / ".github/workflows/ci.yml").read_text()
        gitlab = (ROOT / ".gitlab-ci.yml").read_text()
        scripts = re.findall(r"^  script:\n((?:    .*\n)+)", gitlab, re.M)
        self.assertTrue(scripts)
        for script in scripts:
            for line in script.splitlines():
                command = line.removeprefix("    - ")
                # Platform setup is supplied by the local Rust action; the
                # quality wrappers already add their own tool path.
                if command.startswith(("apt-get ", "export PATH=", "clang --version", "llvm-ar --version")):
                    continue
                with self.subTest(command=command):
                    self.assertIn(command, github)
        self.assertLess(github.index("sh crates/hoyadb-web/build.sh"), github.index("npm test"))
        self.assertIn("npm run test:packaging", github)
        self.assertIn("cargo fetch --manifest-path spikes/cross-platform/Cargo.toml --locked", github)

    def test_external_actions_are_immutable_and_pull_requests_are_read_only(self):
        for path in (ROOT / ".github").rglob("*.yml"):
            for action in re.findall(r"uses: ([^\s#]+)", path.read_text()):
                with self.subTest(path=path.name, action=action):
                    self.assertTrue(action.startswith("./") or re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", action))
        ci = (ROOT / ".github/workflows/ci.yml").read_text()
        for forbidden in ("pull_request_target", "self-hosted", "secrets.", "contents: write", "id-token: write", "continue-on-error"):
            self.assertNotIn(forbidden, ci)
        self.assertIn("contents: read", ci)
        for path in (ROOT / ".github/workflows").glob("*.yml"):
            if "self-hosted" in path.read_text():
                self.assertNotIn("pull_request", path.read_text())
                self.assertIn("github.ref == 'refs/heads/main'", path.read_text())

    def test_pages_deploys_only_after_complete_verification_and_browser_checks(self):
        pages = (ROOT / ".github/workflows/pages.yml").read_text()
        commands = ["python3 docs/public/verify.py", "python3 docs/public/build.py\n",
                    "node docs/public/browser-check.mjs", "python3 docs/public/build.py --skip-rustdoc",
                    "uses: actions/upload-pages-artifact@"]
        positions = [pages.index(command) for command in commands]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("needs: build", pages)
        self.assertIn("path: docs/public/dist", pages)

    def test_pages_uploader_preserves_generated_hidden_files(self):
        pages = (ROOT / '.github/workflows/pages.yml').read_text()
        upload = re.search(r'^      - uses: actions/upload-pages-artifact@[^\n]+\n'
                           r'((?:        [^\n]*\n|\n)*)', pages, re.M)
        self.assertIsNotNone(upload)
        self.assertLess(pages.index('touch docs/public/dist/.nojekyll'), upload.start())
        self.assertIn('          path: docs/public/dist\n', upload.group(1))
        self.assertRegex(upload.group(1), r'(?m)^          include-hidden-files: true(?:\s+#.*)?$')

    def test_pages_preflights_discoverable_emulator_before_expensive_builds(self):
        pages = (ROOT / '.github/workflows/pages.yml').read_text()
        commands = ['avdmanager create avd', 'python3 docs/public/run_kotlin.py probe',
                    'cargo install wasm-bindgen-cli', 'python3 docs/public/verify.py']
        positions = [pages.index(command) for command in commands]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('export HOYADB_EMULATOR_PORT=5584', pages)
        self.assertIn('HOYADB_EMULATOR_PORT=%s', pages)
        diagnostic = pages.split('- name: Retain redacted emulator startup diagnostics', 1)[1].split('\n  build:', 1)[0]
        self.assertIn('if: failure()', diagnostic)
        self.assertIn('path: |\n            target/documentation-languages/kotlin/logs/emulator-diagnostics.txt\n'
                      '            target/documentation-languages/kotlin/logs/emulator-startup-sample.txt', diagnostic)
        self.assertNotIn('emulator.log', diagnostic)
        self.assertNotIn('*', diagnostic)

    def test_pages_generates_dotted_avd_targets_with_pinned_command_line_tools(self):
        pages = (ROOT / '.github/workflows/pages.yml').read_text()
        installed = pages.index("'cmdline-tools;23.0'")
        selected = pages.index('export PATH="$ANDROID_SDK_ROOT/cmdline-tools/23.0/bin:$PATH"')
        created = pages.index('avdmanager create avd')
        self.assertLess(installed, selected)
        self.assertLess(selected, created)
        self.assertIn('cmdline-tools/23.0/source.properties', pages)
        self.assertLess(pages.index('cmdline-tools/23.0/source.properties'), created)

    def test_pages_waits_for_kvm_device_events_before_asserting_access(self):
        pages = (ROOT / '.github/workflows/pages.yml').read_text()
        triggered = pages.index('sudo udevadm trigger --name-match=kvm')
        settled = pages.index('sudo udevadm settle --timeout=10', triggered)
        self.assertLess(settled, pages.index('test -r /dev/kvm && test -w /dev/kvm', triggered))

    def test_manual_boot_observation_runs_only_after_failure_and_cannot_admit_pages(self):
        pages = (ROOT / '.github/workflows/pages.yml').read_text()
        self.assertIn('observe_boot:', pages)
        observation = pages.split('- name: Observe cold boot after failed preflight', 1)[1].split('- name:', 1)[0]
        self.assertIn("if: failure() && github.event_name == 'workflow_dispatch' && inputs.observe_boot", observation)
        self.assertIn('python3 docs/public/run_kotlin.py observe-boot', observation)
        self.assertNotIn('continue-on-error', pages)
        self.assertNotIn('secrets.', observation)
        inputs = pages.split('workflow_dispatch:', 1)[1].split('permissions:', 1)[0]
        self.assertIn('default: false', inputs)
        self.assertIn('type: boolean', inputs)
        self.assertIn('needs: kotlin', pages)

    def test_pages_requires_same_run_linux_kotlin_execution_before_the_macos_site(self):
        pages = (ROOT / '.github/workflows/pages.yml').read_text()
        kotlin = pages.split('  kotlin:\n', 1)[1].split('  build:\n', 1)[0]
        build = pages.split('  build:\n', 1)[1].split('  deploy:\n', 1)[0]
        self.assertIn('runs-on: ubuntu-24.04', kotlin)
        self.assertIn('apt-get install --no-install-recommends -y libpulse0', kotlin)
        self.assertLess(kotlin.index('apt-get install'), kotlin.index('run_kotlin.py probe'))
        for metadata in ['emulator/source.properties',
                         'system-images/android-37.0/google_apis_playstore_ps16k/x86_64/source.properties',
                         'hw.ramSize', 'hw.cpu.ncore', 'hoyadb_phase7_owned_ps16k.avd/config.ini']:
            self.assertIn(metadata, kotlin)
            self.assertLess(kotlin.index(metadata), kotlin.index('run_kotlin.py probe'))
        commands = ['run_kotlin.py probe', 'run_kotlin.py build', 'run_kotlin.py run', 'run_kotlin.py export-evidence']
        self.assertEqual([kotlin.index(x) for x in commands], sorted(kotlin.index(x) for x in commands))
        self.assertIn('needs: kotlin', build)
        self.assertIn('documentation-kotlin-${{ github.sha }}', kotlin)
        payload = kotlin.split('name: documentation-kotlin-', 1)[1].split('- name: Retain', 1)[0]
        self.assertIn('include-hidden-files: true', payload)
        self.assertIn('documentation-kotlin-${{ github.sha }}', build)
        self.assertIn('path: target/documentation-languages/kotlin', build)
        self.assertIn('python3 docs/public/verify.py --kotlin-evidence', build)
        self.assertNotIn('run-id:', build)
        self.assertNotIn('continue-on-error', pages)

    def test_native_jobs_provision_tools_on_hosted_intel_macos(self):
        for name in ['release-candidate.yml', 'pages.yml']:
            workflow = (ROOT / '.github/workflows' / name).read_text()
            self.assertNotIn('self-hosted', workflow)
            self.assertIn('runs-on: macos-26-intel', workflow)
            self.assertIn('uses: ./.github/actions/native-tools', workflow)
        recipe = (ROOT / 'tools/ci/native.sh').read_text()
        self.assertNotIn('/Users/boristacyniak/', recipe)
        self.assertIn('--provider-nm', recipe)
        self.assertIn('--corpus', recipe)

    def test_native_tool_profile_matches_the_verified_swift_compiler(self):
        action = (ROOT / '.github/actions/native-tools/action.yml').read_text()
        self.assertIn('DEVELOPER_DIR=/Applications/Xcode_26.5.app/Contents/Developer', action)
        self.assertIn('brew --prefix llvm@20', action)
        self.assertIn('xcodebuild -version', action)
        self.assertIn('task_nm="$task_sysroot/lib/rustlib/x86_64-apple-darwin/bin/llvm-nm"', action)

    def test_required_status_covers_all_jobs_even_when_a_dependency_fails(self):
        ci = (ROOT / ".github/workflows/ci.yml").read_text()
        jobs = set(re.findall(r"^  ([\w-]+):\n    (?:runs-on|name):", ci, re.M))
        aggregate = ci.split("  required-checks:\n", 1)[1]
        self.assertIn("if: always()", aggregate)
        needs = re.search(r"needs: \[([^\]]+)\]", aggregate).group(1)
        self.assertEqual(set(needs.replace(" ", "").split(",")), jobs - {"required-checks"})
        self.assertIn("CI_JOB_RESULTS: ${{ toJSON(needs) }}", aggregate)

    def test_registry_credentials_can_be_checked_before_tagging_or_publishing(self):
        eligible = []
        for path in (ROOT / '.github/workflows').glob('*.yml'):
            workflow = path.read_text()
            if ('workflow_dispatch:' in workflow and 'tools/ci/central_auth.py' in workflow
                    and 'npm whoami' in workflow and not any(value in workflow for value in
                    ['inputs.tag', 'candidate_run_id', 'download-artifact@'])):
                eligible.append(workflow)
        self.assertTrue(eligible, 'Registry credentials require a release tag or candidate artifacts')
        for workflow in eligible:
            self.assertIn("github.ref == 'refs/heads/main'", workflow)
            self.assertIn('environment: npm', workflow)
            self.assertIn('environment: maven-central', workflow)
            self.assertIn('tools/ci/gpg_signing.py', workflow)
            self.assertIn('contents: read', workflow)
            for forbidden in ['npm publish', 'gh release create', 'publisher/upload', 'contents: write',
                              'pull_request:', 'secrets: inherit']:
                self.assertNotIn(forbidden, workflow)

    def test_browser_observation_is_trusted_diagnostic_only(self):
        workflow = (ROOT / '.github/workflows/browser-observation.yml').read_text()
        for expected in ['workflow_dispatch:', "github.ref == 'refs/heads/main'", 'runs-on: macos-26-intel',
                         'environment: native-build', 'uses: ./.github/actions/native-tools',
                         'ref: ${{ github.sha }}', 'packed-browser observation only',
                         'sources(Path.cwd())', 'verify.source_hashes()', 'sh crates/hoyadb-web/build.sh --test-controls',
                         'node --test tools/javascript/scripts/packed-browser-ready.test.mjs tools/javascript/scripts/packed-browser.test.mjs',
                         'set -euo pipefail', 'tee target/browser-observation/test.log',
                         "commit != os.environ['GITHUB_SHA']", "json.loads((output / 'before.json').read_text()) != record",
                         "if: always() && steps.observation.outcome != 'skipped'", 'github.run_attempt']:
            self.assertIn(expected, workflow)
        for forbidden in ['pull_request', 'push:', 'secrets.', 'npm publish', 'gh release create',
                          'deploy-pages@', 'contents: write', 'pages: write', 'id-token: write', 'continue-on-error']:
            self.assertNotIn(forbidden, workflow)
        ci = (ROOT / '.github/workflows/ci.yml').read_text()
        self.assertIn("python3 -m unittest discover -s tests/packaging/javascript -p '*_test.py'", ci)

    def test_candidate_requires_its_exact_android_sdk_runtime(self):
        workflow = (ROOT / '.github/workflows/release-candidate.yml').read_text()
        self.assertIn('  android-sdk:\n    needs: [preflight, native]', workflow)
        sdk = workflow.split('  android-sdk:\n', 1)[1]
        self.assertIn('runs-on: ubuntu-24.04', sdk)
        self.assertIn('name: native-${{ needs.preflight.outputs.commit }}', sdk)
        self.assertIn('ref: ${{ needs.preflight.outputs.commit }}', sdk)
        self.assertLess(sdk.index('android_sdk.check_inputs('), sdk.index('name: Provision Android execution tools'))
        self.assertIn('export HOYADB_EMULATOR_PORT=5584', sdk)
        self.assertIn('python3 tools/ci/android_sdk.py', sdk)
        self.assertIn('--run-id "$GITHUB_RUN_ID"', sdk)
        self.assertIn('retention-days: 14', sdk)
        self.assertIn('name: android-sdk-${{ needs.preflight.outputs.commit }}-attempt-${{ github.run_attempt }}', sdk)
        for forbidden in ['continue-on-error', 'secrets.', 'npm publish', 'gh release create', 'emulator.log']:
            self.assertNotIn(forbidden, sdk)

    def test_all_npm_packages_include_the_selected_license(self):
        for name in ("client", "testing", "react-native"):
            self.assertEqual((ROOT / "packages" / name / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())
        for folder in ("crates/hoyadb-native/third-party", "bindings/android/third-party"):
            self.assertEqual((ROOT / folder / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())

    def test_browser_harness_dispatches_shared_review_regressions(self):
        base = ROOT / "spikes/storage-browser"
        entity = (base / "src/entity_conformance.rs").read_text()
        page = (base / "entity-page.js").read_text()
        for case in ("pull_tombstone_mapping_target", "pull_after_rolled_back_sent_cancellation"):
            with self.subTest(case=case):
                self.assertIn(f"pull::{case}(fresh());", entity)
                self.assertIn(f"'{case}'", page)
        self.assertIn("model_cases::review_m01_backfill_reaches_implicit_key_of_same_migration_to_one",
                      (base / "src/model_evidence.rs").read_text())
        self.assertIn("'REVIEW_M01'", (base / "tests.js").read_text())
        self.assertIn("group==='entity'?15:", (base / "security-page.js").read_text())


if __name__ == "__main__":
    unittest.main()
