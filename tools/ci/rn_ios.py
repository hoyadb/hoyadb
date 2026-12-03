"""Hosted RN iOS acceptance; candidate and harness revisions stay separate."""

CANDIDATE_RUN = 47016492367
CANDIDATE_COMMIT = "874dce5c265363d1dcd8b9088d12209fc292b153"
REPOSITORY = "hoyadb/hoyadb"
WORKFLOW = ".github/workflows/release-candidate.yml"


def require(value, problem):
    if not value:
        raise ValueError(problem)


def check_candidate(run, proof, sources, artifacts):
    """Check trusted API metadata and the separate clean candidate checkout.

    Acceptance never writes the tag or generated release files. The workflow
    records its harness revision independently of this immutable candidate.
    """
    require(type(proof.get("format")) is int and proof["format"] == 1
            and type(proof.get("run_id")) is int and proof["run_id"] == CANDIDATE_RUN
            and proof.get("repository") == REPOSITORY and proof.get("workflow") == WORKFLOW
            and proof.get("tag") == "v0.1.0" and proof.get("source_commit") == CANDIDATE_COMMIT,
            "candidate identity mismatch")
    require(type(run.get("id")) is int and run["id"] == CANDIDATE_RUN
            and run.get("path") == WORKFLOW and run.get("event") == "workflow_dispatch"
            and run.get("head_branch") == "main" and run.get("head_sha") == CANDIDATE_COMMIT
            and run.get("status") == "completed" and run.get("conclusion") == "success"
            and run.get("repository", {}).get("full_name") == REPOSITORY
            and run.get("head_repository", {}).get("full_name") == REPOSITORY,
            "trusted candidate run required")
    require(bool(sources) and proof.get("sources") == sources, "candidate source inventory differs")
    require(bool(artifacts) and proof.get("artifacts") == artifacts, "candidate artifact inventory differs")
    return {"candidate_commit": CANDIDATE_COMMIT, "candidate_run_id": CANDIDATE_RUN}


PROOF_SHA256 = '550097d03fba0b211e5a62582d1f0b9d16b939f8fd90db2c084807116006bdcf'
JAVASCRIPT = {
    'hoyadb-client-0.1.0.tgz': '386e7a1a9d530c8e74ccbdf0e31e8b08e83a759ff61c35e91352591980720907',
    'hoyadb-testing-0.1.0.tgz': '83fe36b44cc9027a6b38fe09b892017132ff47031ec782e97b73eea8a70b5c42',
    'SHA256SUMS': 'f94736bc3b8af2850dfe5eff49b03c09b7935816751631bd2fd8c3eb55793a5d',
    'SOURCE_REVISION': '38fcd7616050eb3e4a4926390e3286c4d73fc7cbc18f0f4a9c1bf85d8e928384',
}


def check_javascript(root):
    from rn_ios_process import record
    files = list(root.iterdir())
    require({path.name for path in files} == set(JAVASCRIPT), 'JavaScript artifact file set')
    actual = {path.name: record(path)['sha256'] for path in files}
    require(actual == JAVASCRIPT, 'JavaScript artifact bytes differ')
    return actual


def verify_candidate(source_root, native, javascript, run):
    import hashlib
    import json
    import release_candidate
    from rn_ios_process import record
    # An attacker cannot replace the payload AND its self-consistent manifest.
    # This raw proof hash was independently checked with this immutable run.
    require(record(native / 'candidate.json')['sha256'] == PROOF_SHA256, 'candidate proof bytes differ')
    proof = json.loads((native / 'candidate.json').read_bytes())
    result = check_candidate(run, proof, release_candidate.sources(source_root), release_candidate.artifacts(native))
    require(release_candidate.git(source_root, 'rev-parse', 'HEAD').decode().strip() == CANDIDATE_COMMIT,
            'candidate source commit differs')
    require((native / 'SOURCE_REVISION').read_text().strip() == CANDIDATE_COMMIT, 'candidate source revision differs')
    result['javascript_artifacts'] = check_javascript(javascript)
    result['candidate_proof_sha256'] = PROOF_SHA256
    return result
