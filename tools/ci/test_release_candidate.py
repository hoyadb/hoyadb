"""TC-0056: immutable candidate promotion, source identity and Swift checksum binding."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class CandidateTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('release_candidate', ROOT / 'tools/ci/release_candidate.py')
        self.module = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.module)
        self.temp = tempfile.TemporaryDirectory(prefix='hoyadb-candidate-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.source = self.root / 'source'; self.source.mkdir()
        path = self.source / 'bindings/swift'; path.mkdir(parents=True)
        (path / 'Package.swift').write_bytes((ROOT / 'bindings/swift/Package.swift').read_bytes())
        (self.source / 'core.rs').write_text('synthetic source')
        self.git('init', '-q', '-b', 'main'); self.commit('fixture')
        self.commit_id = self.git('rev-parse', 'HEAD').strip()
        self.artifacts = self.root / 'artifacts'; (self.artifacts / 'native').mkdir(parents=True)
        (self.artifacts / 'native/HoyaNative.xcframework.zip').write_bytes(b'synthetic archive, never executed')
        (self.artifacts / 'SOURCE_REVISION').write_text(self.commit_id + '\n')
        self.run = {'id': 42, 'path': '.github/workflows/release-candidate.yml', 'event': 'workflow_dispatch',
                    'head_branch': 'main', 'head_sha': self.commit_id, 'status': 'completed', 'conclusion': 'success',
                    'repository': {'full_name': 'hoyadb/hoyadb'}, 'head_repository': {'full_name': 'hoyadb/hoyadb'}}

    def git(self, *args):
        env = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_AUTHOR_NAME='fixture', GIT_AUTHOR_EMAIL='fixture@invalid',
                   GIT_COMMITTER_NAME='fixture', GIT_COMMITTER_EMAIL='fixture@invalid')
        return subprocess.check_output(['git', '-C', str(self.source), *args], env=env, text=True, stderr=subprocess.PIPE)

    def commit(self, message):
        self.git('add', '.'); self.git('commit', '-q', '-m', message)

    def create(self):
        return self.module.create(self.source, self.artifacts, 'v0.1.0', 'hoyadb/hoyadb', 42)

    def install_manifest(self):
        for source, target in [('Package.swift', 'Package.swift'), ('release-candidate.json', '.github/release-candidate.json')]:
            path = self.source / target; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((self.artifacts / source).read_bytes())
        self.commit('prepare exact candidate')

    def verify(self, run=None):
        return self.module.verify(self.source, self.artifacts, run or self.run, 'v0.1.0', 'hoyadb/hoyadb', 42)

    def test_promotes_exact_archive_and_generated_manifest_with_unchanged_sources(self):
        self.create(); self.install_manifest(); result = self.verify()
        self.assertEqual(result['source_commit'], self.commit_id)
        manifest = (self.source / 'Package.swift').read_text()
        self.assertIn('releases/download/v0.1.0/HoyaNative.xcframework.zip', manifest)
        self.assertIn(self.module.sha(self.artifacts / 'native/HoyaNative.xcframework.zip'), manifest)
        self.assertIn('path: "bindings/swift/Sources/HoyaDB"', manifest)
        self.assertNotIn('path: "Artifacts/HoyaNative.xcframework"', manifest)

    def test_changed_added_or_deleted_source_prevents_promotion(self):
        for mode in ['changed', 'added', 'deleted']:
            with self.subTest(mode=mode):
                # Restore only this task-owned fixture between cases.
                if mode == 'changed':
                    self.create(); self.install_manifest()
                    (self.source / 'core.rs').write_text('changed')
                elif mode == 'added':
                    self.git('checkout', '--', 'core.rs'); (self.source / 'added.rs').write_text('new')
                else:
                    (self.source / 'added.rs').unlink(); (self.source / 'core.rs').unlink()
                self.commit(mode)
                with self.assertRaisesRegex(ValueError, 'source inventory'): self.verify()

    def test_dirty_source_cannot_be_certified(self):
        (self.source / 'core.rs').write_text('uncommitted source')
        with self.assertRaisesRegex(ValueError, 'clean source'): self.create()

    def test_changed_archive_or_unlisted_file_rejects(self):
        self.create(); self.install_manifest()
        (self.artifacts / 'extra').write_text('unlisted')
        with self.assertRaisesRegex(ValueError, 'artifact inventory'): self.verify()
        (self.artifacts / 'extra').unlink()
        (self.artifacts / 'native/HoyaNative.xcframework.zip').write_bytes(b'changed archive')
        with self.assertRaisesRegex(ValueError, 'artifact inventory'): self.verify()

    def test_modified_manifest_and_pointer_reject(self):
        self.create(); self.install_manifest()
        (self.source / 'Package.swift').write_text('different manifest')
        self.commit('changed manifest')
        with self.assertRaisesRegex(ValueError, 'Swift manifest'): self.verify()

    def test_untrusted_or_unsuccessful_workflow_cannot_supply_artifacts(self):
        self.create(); self.install_manifest()
        for field, value in [('event', 'pull_request'), ('path', '.github/workflows/other.yml'),
                             ('head_branch', 'feature'), ('status', 'in_progress'), ('conclusion', 'failure'),
                             ('id', 43), ('head_sha', '0' * 40), ('head_repository', {'full_name': 'other/fork'})]:
            run = copy.deepcopy(self.run); run[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'trusted candidate run'): self.verify(run)

    def test_candidate_cannot_be_overwritten(self):
        self.create()
        with self.assertRaisesRegex(ValueError, 'already exists'): self.create()

    def test_build_intermediates_cannot_be_certified_as_distribution_payload(self):
        path = self.artifacts / 'rust-x86_64/debug/cache'
        path.parent.mkdir(parents=True)
        path.write_text('build intermediate')
        with self.assertRaisesRegex(ValueError, 'artifact inventory'): self.create()


if __name__ == '__main__': unittest.main()
