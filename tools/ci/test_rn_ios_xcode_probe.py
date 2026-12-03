"""Short diagnostic controls; no Xcode, child process or network activation."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import rn_ios_run as recipe
import rn_ios_xcode_probe as probe

ROOT = Path(__file__).resolve().parents[2]


class ShortXcodeProbe(unittest.TestCase):
    def test_plan_is_one_fixed_300_second_local_package_build(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            project = root / 'project'; project.mkdir()
            (root / 'logs').mkdir(); (root / 'tmp').mkdir()
            boundary = {'default_temp': root / 'default-temp', 'manifest_cache': root / 'manifest-cache'}
            env = probe.environment(root, {'HOME': '/Users/runner', 'PRIVATE': 'PRIVATE'})
            with mock.patch.object(Path, 'resolve', autospec=True, side_effect=lambda path, **kw: path):
                command = probe.plan(root, project, env, boundary)
            self.assertEqual(command['seconds'], 300)
            self.assertEqual(command['argv'][0], str(recipe.XCODE / 'usr/bin/xcodebuild'))
            self.assertEqual(command['argv'][-1], 'build')
            for flag, value in [('-project', str(project / 'ShortProbe.xcodeproj')),
                                ('-scheme', 'ShortProbe'), ('-jobs', '2'),
                                ('-destination', 'generic/platform=iOS Simulator'),
                                ('-derivedDataPath', str(root / 'derived')),
                                ('-clonedSourcePackagesDirPath', str(root / 'packages')),
                                ('-packageCachePath', str(root / 'package-cache')),
                                ('-resultBundlePath', str(root / 'build.xcresult'))]:
                self.assertEqual(command['argv'][command['argv'].index(flag) + 1], value)
            for flag in ['-disableAutomaticPackageResolution', '-skipPackageUpdates', '-disablePackageRepositoryCache',
                         'ARCHS=x86_64', 'ONLY_ACTIVE_ARCH=YES', 'CODE_SIGNING_ALLOWED=NO', 'CODE_SIGNING_REQUIRED=NO']:
                self.assertIn(flag, command['argv'])
            self.assertEqual(command['predecessors'], [])
            self.assertEqual(command['input_files'], [])
            self.assertEqual(command['outputs'], [str(root / 'derived/Build/Products/Debug-iphonesimulator/ShortProbe.app' / n)
                                                   for n in ['ShortProbe', 'Info.plist']])
            self.assertIn('(deny network*)', command['profile'])
            self.assertIn('(subpath "' + str(project) + '")', command['profile'])
            self.assertNotIn('(subpath "/Users/runner/Library/org.swift.swiftpm', command['profile'])
            self.assertNotIn('(subpath "/Users/runner/.swiftpm', command['profile'])
            self.assertNotIn('npm', command['argv']); self.assertNotIn('pod', command['argv'])

    def test_manifest_module_cache_is_owned_xcode_child_only_without_policy_change(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();project=root/'project';project.mkdir()
            boundary={'default_temp':root/'default-temp','manifest_cache':root/'manifest-cache'}
            env=probe.environment(root,{'HOME':'/Users/runner','SWIFTPM_MODULECACHE_OVERRIDE':'PRIVATE'})
            self.assertNotIn('SWIFTPM_MODULECACHE_OVERRIDE',env)
            env['SWIFTPM_MODULECACHE_OVERRIDE']='PRIVATE'
            before=copy.deepcopy(env)
            with mock.patch.object(Path,'resolve',autospec=True,side_effect=lambda path,**kw:path):
                command=probe.plan(root,project,env,boundary)
            self.assertEqual(env,before)
            self.assertEqual(command['environment'],{**env,'SWIFTPM_MODULECACHE_OVERRIDE':str(root/'swift')})
            self.assertEqual(command['environment']['HOME'],'/Users/runner')
            self.assertTrue((root/'swift').is_dir())
            self.assertIn('(subpath "'+str(root/'swift')+'")',command['profile'])
            self.assertNotIn('(subpath "/Users/runner")',command['profile'])
            self.assertEqual(command['seconds'],300)
            self.assertEqual(command['argv'][command['argv'].index('-jobs')+1],'2')

    def test_environment_preserves_home_and_does_not_inherit_overrides(self):
        parent = {'HOME': '/Users/runner', 'TMPDIR': 'PRIVATE', 'PATH': 'PRIVATE',
                  'XDG_CONFIG_HOME': 'PRIVATE', 'SWIFTPM_MODULECACHE_OVERRIDE': 'PRIVATE'}
        before = dict(parent)
        env = probe.environment(Path('/private/tmp/owned'), parent)
        self.assertEqual(parent, before)
        self.assertEqual(env['HOME'], parent['HOME'])
        self.assertEqual(env['TMPDIR'], '/private/tmp/owned/tmp')
        self.assertEqual(set(env), {'HOME', 'TMPDIR', 'LANG', 'LC_ALL', 'PATH', 'DEVELOPER_DIR'})
        self.assertNotIn('PRIVATE', str(env))
        with self.assertRaises((ValueError, KeyError)):
            probe.environment(Path('/private/tmp/owned'), {})

    def test_exact_primary_declared_paths_classify_without_raw_text(self):
        home = Path('/Users/runner')
        for label, paths in probe.PATH_CATEGORIES.items():
            for relative in paths:
                raw = ('PRIVATE error "' + str(home / relative) + '/file": denied').encode()
                values = probe.classify_paths(raw, home)
                self.assertIs(values[label], True, relative)
                self.assertNotIn('PRIVATE', str(values)); self.assertNotIn('/Users', str(values))
        values = probe.classify_paths(b'/Users/runner/Library/Caches/org.swift.swiftpm/repositories/id', home)
        self.assertTrue(values['swiftpm-user-cache']); self.assertTrue(values['swiftpm-user-repositories'])

    def test_path_lookalikes_other_homes_urls_and_nonpaths_do_not_match(self):
        for raw in [b'/Users/runner/Library/org.swift.swiftpm/configuration-evil',
                    b'/Users/other/Library/org.swift.swiftpm/security',
                    b'https://PRIVATE.invalid/Users/runner/Library/Caches/org.swift.swiftpm/repositories',
                    b'X/Users/runner/.swiftpm/configuration', b'org.swift.swiftpm configuration security cache repositories']:
            self.assertFalse(any(probe.classify_paths(raw, Path('/Users/runner')).values()), raw)

    def test_primary_swiftpm_root_mentions_are_exact_directory_tokens(self):
        home = Path('/Users/runner')
        roots = {'swiftpm-dot-root': '.swiftpm', 'swiftpm-library-root': 'Library/org.swift.swiftpm'}
        for label, relative in roots.items():
            path = str(home / relative)
            for raw in [('PRIVATE "' + path + '": Permission denied').encode(), path.encode()]:
                value = probe.classify_paths(raw, home)
                self.assertIs(value.get(label), True, raw)
                self.assertNotIn('PRIVATE', str(value)); self.assertNotIn(path, str(value))
            for raw in [path + '-other', path + '/configuration', '/Users/other/' + relative,
                        'https://PRIVATE.invalid' + path, 'X' + path]:
                self.assertIs(probe.classify_paths(raw.encode(), home).get(label), False, raw)

    def test_new_root_and_helper_fields_survive_only_strict_boolean_resanitization(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            raw = b'PRIVATE /Users/runner/.swiftpm Permission denied\nxcrun: error: PRIVATE'
            (root / 'out').write_bytes(raw); (root / 'err').write_bytes(b'')
            command = {'stdout': str(root / 'out'), 'stderr': str(root / 'err')}
            value = probe.diagnostics(command, {}, Path('/Users/runner'))
            public = probe.public_result({'xcode_diagnostic': value})
            self.assertIs(public['xcode_diagnostic']['stdout'].get('swiftpm-dot-root'), True)
            self.assertIs(public['xcode_diagnostic']['stdout'].get('helper-xcrun'), True)
            value['stdout']['swiftpm-dot-root'] = 'PRIVATE'
            value['stdout']['helper-xcrun'] = 'PRIVATE'
            public = probe.public_result({'xcode_diagnostic': value})
            self.assertIsNone(public['xcode_diagnostic']['stdout'].get('swiftpm-dot-root'))
            self.assertIsNone(public['xcode_diagnostic']['stdout'].get('helper-xcrun'))
            rows = probe.console_rows({'xcode_diagnostic': value})
            self.assertNotIn('PRIVATE', str(rows)); self.assertNotIn('/Users', str(rows))
            self.assertEqual(len(rows), 5)
            self.assertEqual(sum(row['kind'] == 'short-xcode-payload' for row in rows), 2)

    def test_fixed_xcrun_read_is_data_only_canonical_regular_and_bounded(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name).resolve() / 'xcrun'; path.write_bytes(b'owned synthetic helper')
            with mock.patch.object(probe, 'XCRUN', path):
                value = probe.observe_xcrun()
                self.assertEqual(value, {'status': 'observed', 'bytes': path.stat().st_size,
                    'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'error_type': None})
            alias = path.with_name('alias'); alias.symlink_to(path)
            for bad in [alias, path.with_name('absent'), path.parent]:
                with mock.patch.object(probe, 'XCRUN', bad):
                    self.assertEqual(probe.observe_xcrun()['status'], 'unknown')
            with mock.patch.object(probe, 'XCRUN', path), mock.patch.object(probe, 'XCRUN_SIZE_LIMIT', 1):
                self.assertEqual(probe.observe_xcrun()['status'], 'unknown')
            with mock.patch.object(probe, 'XCRUN', path), \
                 mock.patch.object(probe.host_tools, 'hash_file', side_effect=ValueError('PRIVATE drift')):
                value = probe.observe_xcrun()
                self.assertEqual(value['status'], 'unknown'); self.assertNotIn('PRIVATE', str(value))
            with mock.patch.object(probe, 'XCRUN', path), \
                 mock.patch.object(probe.host_tools, 'hash_file', side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    probe.observe_xcrun()

    def test_xcrun_identity_requires_equal_fresh_reads_and_resanitizes_public_facts(self):
        before = {'status': 'observed', 'bytes': 12, 'sha256': 'a' * 64, 'error_type': None}
        value = probe.xcrun_identity(before, dict(before))
        self.assertEqual(value, {**before, 'prepost_equal': True})
        for change in [{'bytes': 13}, {'sha256': 'b' * 64}]:
            after = {**before, **change}
            value = probe.xcrun_identity(before, after)
            self.assertEqual(value['status'], 'unknown'); self.assertFalse(value['prepost_equal'])
            self.assertIsNone(value['bytes']); self.assertIsNone(value['sha256'])
        for malformed in [None, [], {'status': 'observed', 'bytes': True, 'sha256': 'a' * 64},
                          {'status': 'unknown', 'PRIVATE': 'PRIVATE', 'error_type': 'PRIVATE'}]:
            value = probe.xcrun_identity(before, malformed)
            self.assertEqual(value['status'], 'unknown'); self.assertNotIn('PRIVATE', str(value))
        value = probe.xcrun_identity(None, {**before, 'prepost_equal': True})
        self.assertEqual(value['status'], 'unknown')
        raw = {'xcrun_identity': {**before, 'prepost_equal': True, 'PRIVATE': 'PRIVATE'}}
        public = probe.public_result(raw)
        self.assertEqual(public.get('xcrun_identity'), {**before, 'prepost_equal': True})
        rows = probe.console_rows(raw)
        self.assertEqual(rows[0].get('xcrun_sha256'), 'a' * 64)
        self.assertIs(rows[0].get('xcrun_prepost_equal'), True)
        self.assertNotIn('PRIVATE', str(rows)); self.assertEqual(len(rows), 3)
        for change in [{'bytes': True}, {'sha256': 'PRIVATE'}, {'prepost_equal': 'PRIVATE'}]:
            bad = {'xcrun_identity': {**raw['xcrun_identity'], **change}}
            self.assertEqual(probe.public_result(bad)['xcrun_identity']['status'], 'unknown')
            self.assertNotIn('PRIVATE', str(probe.console_rows(bad)))

    def test_log_observation_retains_hash_codes_and_bounded_path_categories(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve(); raw = (b'PRIVATE /Users/runner/Library/org.swift.swiftpm/configuration Permission denied\n'
                b'Could not resolve package dependencies NSCocoaErrorDomain Code=513\n')
            (root / 'out').write_bytes(raw); (root / 'err').write_bytes(b'')
            c = {'stdout': str(root / 'out'), 'stderr': str(root / 'err')}
            value = probe.diagnostics(c, {'verification_error_type': 'FileNotFoundError'}, Path('/Users/runner'))
            self.assertTrue(value['stdout']['swiftpm-user-configuration'])
            self.assertTrue(value['stdout']['permission-denied']); self.assertEqual(value['stdout']['cocoa_code_0'], 513)
            self.assertEqual(value['stdout']['sha256'], hashlib.sha256(raw).hexdigest())
            self.assertNotIn('PRIVATE', str(value)); self.assertNotIn('/Users', str(value))
            (root / 'out').write_bytes(b'x' * recipe.XCODE_SCAN_LIMIT + raw)
            value = probe.diagnostics(c, {}, Path('/Users/runner'))
            self.assertFalse(value['stdout']['swiftpm-user-configuration']); self.assertTrue(value['stdout']['truncated'])

    def test_unreadable_or_changed_log_categories_are_unknown(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name).resolve() / 'out'; path.write_bytes(b'PRIVATE')
            c = {'stdout': str(path), 'stderr': str(path.with_name('absent'))}
            with mock.patch.object(probe, 'record', side_effect=[{'bytes': 7, 'sha256': 'a' * 64},
                                                                   {'bytes': 8, 'sha256': 'b' * 64}, FileNotFoundError()]):
                value = probe.diagnostics(c, {}, Path('/Users/runner'))
            for stream in ['stdout', 'stderr']:
                self.assertEqual(value[stream]['status'], 'unknown')
                self.assertTrue(all(value[stream][key] is None for key in probe.PATH_CATEGORIES))
            self.assertNotIn('PRIVATE', str(value))

    def test_public_and_console_strictly_resanitize_scalar_fields(self):
        raw = {'format': 1, 'harness_commit': 'a' * 40, 'diagnostic_complete': True,
               'stage': 'build', 'error_type': 'PRIVATE', 'PRIVATE': 'PRIVATE', 'runtime_acceptance': True,
               'phase': {'ok': False, 'pid': 12, 'exit': 74, 'timed_out': False, 'cleanup_complete': True,
                         'PRIVATE': 'PRIVATE'}, 'xcode_diagnostic': {'stdout': {}, 'stderr': {}}}
        public = probe.public_result(raw)
        self.assertFalse(public['runtime_acceptance']); self.assertFalse(public['publication_acceptance'])
        self.assertEqual(public['stage'], 'build'); self.assertEqual(public['harness_commit'], 'a' * 40)
        self.assertNotIn('PRIVATE', str(public)); self.assertNotIn('PRIVATE', str(probe.console_rows(raw)))
        for malformed in [None, [], {'stage': [], 'phase': [], 'xcode_diagnostic': [], 'harness_commit': 'PRIVATE',
                                   'diagnostic_complete': 'true', 'source_unchanged': True}]:
            value = probe.public_result(malformed)
            self.assertFalse(value['diagnostic_complete'])
            self.assertNotIn('PRIVATE', str(value))
        raw['phase'].update(pid=True, exit=2**40, timed_out='PRIVATE')
        public = probe.public_result(raw)
        self.assertIsNone(public['phase']['pid']); self.assertIsNone(public['phase']['exit']); self.assertIsNone(public['phase']['timed_out'])
        self.assertTrue(all(type(v) in [str, int, bool, type(None)] for row in probe.console_rows(raw) for v in row.values()))

    def test_claimed_completion_requires_all_actual_execution_and_cleanup_facts(self):
        value = {'diagnostic_complete': True, 'source_unchanged': True, 'parent_environment_unchanged': True,
                 'phase': {'ok': True, 'pid': 12, 'exit': 0, 'timed_out': False, 'cleanup_complete': True}}
        self.assertTrue(probe.public_result(value)['diagnostic_complete'])
        for change in [{'exit': 74}, {'exit': True}, {'timed_out': True}, {'timed_out': None},
                       {'pid': None}, {'cleanup_complete': False}, {'ok': None}]:
            bad = copy.deepcopy(value); bad['phase'].update(change)
            self.assertFalse(probe.public_result(bad)['diagnostic_complete'], change)

    def test_missing_or_unreviewed_setup_rejects_before_build(self):
        expected = json.loads((ROOT / 'tools/ci/rn_ios_hosted_reviewed_tools.json').read_bytes())
        with mock.patch.object(recipe, 'same_tools'), mock.patch.object(recipe, 'same_setup'), \
             mock.patch.object(recipe, 'providers', return_value={}), mock.patch.object(probe, 'record'), \
             mock.patch.object(probe.host_tools, 'inventory'), mock.patch.object(probe.host_tools, 'shared'), \
             mock.patch.object(probe.host_tools, 'simulator_setup_facts'):
            for setup in [{}, {'setup': {'setup_complete': False}}]:
                with self.assertRaisesRegex(ValueError, 'fresh setup incomplete'):
                    probe.verify_host(expected, setup)

    def test_metadata_uses_existing_fixed_path_reader_without_new_ancestor_constraint(self):
        expected = json.loads((ROOT / 'tools/ci/rn_ios_hosted_reviewed_tools.json').read_bytes())
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve(); canonical = root / 'SDK'; canonical.mkdir()
            (canonical / 'SDKSettings.json').write_bytes(b'fixed metadata')
            (root / 'Versioned.sdk').symlink_to(canonical, target_is_directory=True)
            selected = root / 'Versioned.sdk/SDKSettings.json'
            with mock.patch.object(recipe, 'METADATA', {str(selected): hashlib.sha256(b'fixed metadata').hexdigest()}), \
                 mock.patch.object(recipe, 'same_tools'), mock.patch.object(recipe, 'same_setup'), \
                 mock.patch.object(recipe, 'providers', return_value={'fixed': True}), \
                 mock.patch.object(probe.host_tools, 'inventory'), mock.patch.object(probe.host_tools, 'shared'), \
                 mock.patch.object(probe.host_tools, 'simulator_setup_facts'):
                self.assertEqual(probe.verify_host(expected, {'setup': {'setup_complete': True}}), {'fixed': True})

    def test_failed_build_keeps_known_phase_and_stream_facts(self):
        from argparse import Namespace
        with tempfile.TemporaryDirectory() as name:
            base = Path(name).resolve(); out = base / probe.BASENAME
            setup = base / 'hoyadb-rn-ios-xcode-setup'; setup.mkdir()
            (setup / 'hosted-xcode-setup.json').write_text('{}')
            expected = json.loads((ROOT / 'tools/ci/rn_ios_hosted_reviewed_tools.json').read_bytes())
            def phase(label, inputs, **kwargs):
                c = inputs['commands'][label]
                self.assertEqual(label, 'xcode-probe'); self.assertEqual(c['seconds'], 300)
                self.assertIs(kwargs['cleanup'], recipe.cleanup)
                self.assertIs(kwargs['popen'], probe.subprocess.Popen)
                before = kwargs['integrity']()
                Path(c['stdout']).write_bytes(b'PRIVATE /Users/runner/Library/org.swift.swiftpm/security')
                Path(c['stderr']).write_bytes(b'Permission denied PRIVATE')
                self.assertEqual(kwargs['integrity'](), before)
                return {'ok': False, 'pid': 12, 'exit': 74, 'timed_out': False,
                        'cleanup': {'cleanup_incomplete': False, 'cli_reaped': True},
                        'verification_error_type': 'FileNotFoundError'}
            with mock.patch.dict(os.environ, {'HOME': '/Users/runner', 'GITHUB_SHA': 'a' * 40,
                    'GITHUB_REF': 'refs/heads/codex/rn-ios-hosted-20261203', 'GITHUB_EVENT_NAME': 'workflow_dispatch'}, clear=True), \
                 mock.patch.object(recipe, 'hosted_guard'), mock.patch.object(probe, 'verify_host', return_value={}), \
                 mock.patch.object(probe, 'observe_xcrun', side_effect=[{'status': 'observed',
                    'bytes': 12, 'sha256': 'a' * 64, 'error_type': None}, KeyboardInterrupt]), \
                 mock.patch.object(probe.setup_recipe, 'load', side_effect=[expected, {'setup': {'setup_complete': True}}]), \
                 mock.patch.object(recipe, 'cache_boundary', return_value={'default_temp': base / 'T', 'manifest_cache': base / 'manifests'}), \
                 mock.patch.object(probe, 'plan', wraps=probe.plan) as planned, \
                 mock.patch.object(probe, 'run_phase', side_effect=phase), \
                 mock.patch.object(Path, 'resolve', autospec=True, side_effect=lambda path, **kw: path):
                try:
                    self.assertEqual(probe.run(Namespace(out=out, diagnostic=True)), 1)
                except KeyboardInterrupt:
                    self.fail('post-read interrupt discarded the known failed-build receipt')
                planned.assert_called_once()
            result = json.loads((out / 'diagnostic.json').read_bytes())
            self.assertEqual(result['phase']['exit'], 74); self.assertTrue(result['phase']['cleanup_complete'])
            self.assertTrue(result['xcode_diagnostic']['stderr']['permission-denied'])
            self.assertTrue(result['xcode_diagnostic']['stdout']['swiftpm-user-security'])
            self.assertEqual(result['xcode_diagnostic']['verification_error_type'], 'FileNotFoundError')
            self.assertTrue(result['source_unchanged']); self.assertTrue(result['parent_environment_unchanged'])
            self.assertFalse(result['diagnostic_complete']); self.assertFalse(result['runtime_acceptance'])
            self.assertEqual(result['xcrun_identity']['status'], 'unknown')
            self.assertEqual(result['error_type'], 'KeyboardInterrupt')
            self.assertNotIn('PRIVATE', str(result)); self.assertNotIn('/Users', str(result))

    def test_manual_guard_rejects_before_any_output_or_child(self):
        from argparse import Namespace
        with tempfile.TemporaryDirectory() as name:
            out = Path(name).resolve() / probe.BASENAME
            with mock.patch.object(recipe, 'hosted_guard'), mock.patch.object(probe, 'run_phase') as phase:
                with self.assertRaisesRegex(ValueError, 'manual diagnostic only'):
                    probe.run(Namespace(out=out, diagnostic=False))
                phase.assert_not_called(); self.assertFalse(out.exists())

    def test_tiny_fixture_is_only_first_party_local_package(self):
        fixture = ROOT / 'tools/ci/rn_ios_xcode_probe'
        self.assertEqual(set(probe.FIXTURE_FILES), {str(p.relative_to(fixture)) for p in fixture.rglob('*') if p.is_file()})
        package = (fixture / 'LocalProbe/Package.swift').read_text()
        self.assertIn('// swift-tools-version: 6.0', package)
        self.assertIn('dependencies: []', package)
        project = (fixture / 'ShortProbe.xcodeproj/project.pbxproj').read_text()
        self.assertIn('isa = XCLocalSwiftPackageReference;', project)
        self.assertIn('relativePath = LocalProbe;', project)
        self.assertIn('productName = ProbeValue;', project)
        self.assertIn('com.apple.product-type.application', project)
        self.assertIn('import ProbeValue', (fixture / 'ShortProbe/App.swift').read_text())
        scheme = (fixture / 'ShortProbe.xcodeproj/xcshareddata/xcschemes/ShortProbe.xcscheme').read_text()
        self.assertIn('BlueprintName="ShortProbe"', scheme)
        self.assertNotIn('https://', package + project + scheme)

    def test_workflow_is_default_off_manual_and_has_no_candidate_acquisition(self):
        path = ROOT / '.github/workflows/rn-ios-xcode-diagnostic.yml'
        workflow = path.read_text()
        self.assertIn('workflow_dispatch:', workflow); self.assertNotIn('\n  push:', workflow)
        self.assertIn('default: false', workflow); self.assertIn('inputs.run_diagnostic', workflow)
        self.assertIn("github.event_name == 'workflow_dispatch'", workflow)
        self.assertIn("github.ref == 'refs/heads/codex/rn-ios-hosted-20261203'", workflow)
        self.assertIn('runs-on: macos-26-intel', workflow)
        self.assertIn('rn_ios_xcode_setup.py --provision', workflow)
        self.assertIn('rn_ios_xcode_probe.py run', workflow); self.assertIn('rn_ios_xcode_probe.py retain', workflow)
        self.assertIn('/diagnostic.json', workflow)
        for forbidden in ['download-artifact', 'GH_TOKEN', 'candidate-source', 'npm ', 'ruby ', 'pod ', 'secrets.', 'contents: write']:
            self.assertNotIn(forbidden, workflow)


if __name__ == '__main__': unittest.main()
