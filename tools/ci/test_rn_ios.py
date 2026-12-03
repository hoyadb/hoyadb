"""Pure candidate/provenance controls; no tool, app or device activation."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest
import rn_ios


class CandidateIdentity(unittest.TestCase):
    def setUp(self):
        self.sources = {"public/source": {"mode": "100644", "sha256": "1" * 64}}
        self.artifacts = {"native/HoyaNative.xcframework.zip": "2" * 64}
        self.proof = {"format": 1, "run_id": 47016492367, "repository": "hoyadb/hoyadb",
                      "workflow": ".github/workflows/release-candidate.yml", "tag": "v0.1.0",
                      "source_commit": "874dce5c265363d1dcd8b9088d12209fc292b153",
                      "sources": self.sources, "artifacts": self.artifacts}
        self.run = {"id": 47016492367, "path": self.proof["workflow"], "event": "workflow_dispatch",
                    "head_branch": "main", "head_sha": self.proof["source_commit"],
                    "status": "completed", "conclusion": "success",
                    "repository": {"full_name": "hoyadb/hoyadb"},
                    "head_repository": {"full_name": "hoyadb/hoyadb"}}

    def check(self):
        return rn_ios.check_candidate(self.run, self.proof, self.sources, self.artifacts)

    def test_exact_candidate_has_distinct_source_identity(self):
        self.assertEqual(self.check()["candidate_commit"], self.proof["source_commit"])

    def test_untrusted_or_unfinished_run_rejects(self):
        for field, value in [("id", 47003174954), ("path", ".github/workflows/ci.yml"),
                             ("event", "pull_request"), ("head_branch", "other"),
                             ("head_sha", "3" * 40), ("status", "in_progress"),
                             ("conclusion", "failure")]:
            with self.subTest(field=field):
                original = self.run[field]
                self.run[field] = value
                with self.assertRaises(ValueError): self.check()
                self.run[field] = original

    def test_fork_run_or_head_rejects(self):
        for field in ("repository", "head_repository"):
            with self.subTest(field=field):
                original = self.run[field]
                self.run[field] = {"full_name": "other/hoyadb"}
                with self.assertRaises(ValueError): self.check()
                self.run[field] = original

    def test_old_or_mismatched_candidate_rejects(self):
        for field, value in [("format", True), ("run_id", 47003174954),
                             ("source_commit", "4" * 40), ("repository", "other/hoyadb"),
                             ("workflow", ".github/workflows/ci.yml")]:
            with self.subTest(field=field):
                original = self.proof[field]
                self.proof[field] = value
                with self.assertRaises(ValueError): self.check()
                self.proof[field] = original

    def test_source_or_artifact_drift_rejects(self):
        self.sources = copy.deepcopy(self.sources)
        self.sources["public/source"]["sha256"] = "5" * 64
        with self.assertRaises(ValueError): self.check()
        self.sources = self.proof["sources"]
        self.artifacts = dict(self.artifacts, unexpected="6" * 64)
        with self.assertRaises(ValueError): self.check()


class CandidateBytes(unittest.TestCase):
    def test_self_consistent_rewritten_proof_and_native_bytes_do_not_replace_candidate(self):
        import release_candidate
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();native=root/'native';native.mkdir();javascript=root/'javascript';javascript.mkdir()
            raw=b'{"format":1}';(native/'candidate.json').write_bytes(raw);(native/'SOURCE_REVISION').write_text(rn_ios.CANDIDATE_COMMIT)
            with patch.object(rn_ios,'PROOF_SHA256',hashlib.sha256(raw).hexdigest()),patch.object(rn_ios,'check_candidate',return_value={}),patch.object(release_candidate,'git',return_value=rn_ios.CANDIDATE_COMMIT.encode()),patch.object(release_candidate,'sources',return_value={'known':True}),patch.object(release_candidate,'artifacts',return_value={'known':True}),patch.object(rn_ios,'check_javascript',return_value={}):
                rn_ios.verify_candidate(root,native,javascript,{})
                (native/'candidate.json').write_bytes(b'{"format":1,"rewritten":true}')
                with self.assertRaisesRegex(ValueError,'candidate proof'):rn_ios.verify_candidate(root,native,javascript,{})

    def test_javascript_file_set_and_each_package_hash_are_exact(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();data={'client.tgz':b'client','testing.tgz':b'testing'}
            expected={k:hashlib.sha256(v).hexdigest() for k,v in data.items()}
            for k,v in data.items():(root/k).write_bytes(v)
            with patch.object(rn_ios,'JAVASCRIPT',expected):
                rn_ios.check_javascript(root)
                (root/'testing.tgz').write_bytes(b'changed')
                with self.assertRaises(ValueError):rn_ios.check_javascript(root)
                (root/'testing.tgz').write_bytes(data['testing.tgz']);(root/'extra').write_bytes(b'extra')
                with self.assertRaises(ValueError):rn_ios.check_javascript(root)


if __name__ == "__main__": unittest.main()
