#!/usr/bin/env python3
"""Bind a hosted native candidate to its source inventory and remote Swift manifest.

Creation never tags, commits or publishes. Promotion accepts only a successful
main workflow run from this repository, its exact immutable artifact bytes, and
a clean tagged source tree differing only by the two generated release files.
GitHub API run metadata must be obtained by the trusted promotion workflow.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

GENERATED = {'Package.swift', '.github/release-candidate.json'}
PROOF = 'candidate.json'
POINTER = 'release-candidate.json'
ARCHIVE = 'native/HoyaNative.xcframework.zip'
WORKFLOW = '.github/workflows/release-candidate.yml'


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def require(value, message):
    if not value: raise ValueError(message)


def json_bytes(value): return (json.dumps(value, indent=2, sort_keys=True) + '\n').encode()


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE)


def sources(root):
    require(not git(root, 'status', '--porcelain', '--untracked-files=normal').strip(), 'clean source tree required')
    inventory = {}
    for record in git(root, 'ls-tree', '-rz', '--full-tree', 'HEAD').split(b'\0'):
        if not record: continue
        metadata, raw_path = record.split(b'\t', 1)
        path = raw_path.decode()
        if path in GENERATED: continue
        mode, kind, _ = metadata.decode().split()
        require(kind == 'blob' and mode in ['100644', '100755'], 'unsupported source entry')
        file = root / path
        require(file.is_file() and not file.is_symlink(), 'unsupported source entry')
        inventory[path] = {'mode': mode, 'sha256': sha(file)}
    require(inventory, 'source inventory is empty')
    return inventory


def artifacts(directory):
    inventory = {}
    for path in sorted(directory.rglob('*')):
        require(not path.is_symlink(), 'artifact inventory contains a symlink')
        if path.is_file():
            name = path.relative_to(directory).as_posix()
            require(name.split('/')[0] in ['native', 'npm', 'maven', 'central', 'SHA256SUMS', 'SOURCE_REVISION', 'Package.swift', PROOF, POINTER],
                    'artifact inventory contains a file outside the distribution payload')
            if name not in [PROOF, POINTER]: inventory[name] = sha(path)
    return inventory


def swift_manifest(root, tag, repository, checksum):
    require(re.fullmatch(r'v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', tag), 'invalid release tag')
    require(re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository), 'invalid repository')
    require(re.fullmatch(r'[0-9a-f]{64}', checksum), 'invalid archive checksum')
    text = (root / 'bindings/swift/Package.swift').read_text()
    substitutions = {
        '.binaryTarget(name: "HoyaNative", path: "Artifacts/HoyaNative.xcframework")':
            f'.binaryTarget(name: "HoyaNative", url: "https://github.com/{repository}/releases/download/{tag}/HoyaNative.xcframework.zip", checksum: "{checksum}")',
        'name: "HoyaDB", dependencies: ["HoyaNative"],':
            'name: "HoyaDB", dependencies: ["HoyaNative"], path: "bindings/swift/Sources/HoyaDB",',
        '.target(name: "HoyaDBTesting", dependencies: ["HoyaDB"])':
            '.target(name: "HoyaDBTesting", dependencies: ["HoyaDB"], path: "bindings/swift/Sources/HoyaDBTesting")',
        '.testTarget(name: "HoyaDBTests", dependencies: ["HoyaDB"])':
            '.testTarget(name: "HoyaDBTests", dependencies: ["HoyaDB"], path: "bindings/swift/Tests/HoyaDBTests")',
        '.testTarget(name: "HoyaDBTestingTests", dependencies: ["HoyaDB", "HoyaDBTesting"])':
            '.testTarget(name: "HoyaDBTestingTests", dependencies: ["HoyaDB", "HoyaDBTesting"], path: "bindings/swift/Tests/HoyaDBTestingTests")',
    }
    for old, new in substitutions.items():
        require(text.count(old) == 1, 'Swift package layout changed; review manifest generation')
        text = text.replace(old, new)
    return text.encode()


def pointer(proof, proof_sha):
    return {'format': 1, 'run_id': proof['run_id'], 'source_commit': proof['source_commit'],
            'tag': proof['tag'], 'candidate_sha256': proof_sha}


def create(root, directory, tag, repository, run_id):
    root, directory = Path(root), Path(directory)
    require(isinstance(run_id, int) and run_id > 0, 'invalid candidate run ID')
    require(all(not (directory / name).exists() for name in [PROOF, POINTER, 'Package.swift']), 'candidate already exists')
    inventory = sources(root)
    commit = git(root, 'rev-parse', 'HEAD').decode().strip()
    require((directory / 'SOURCE_REVISION').read_text().strip() == commit, 'candidate source revision mismatch')
    checksum = sha(directory / ARCHIVE)
    (directory / 'Package.swift').write_bytes(swift_manifest(root, tag, repository, checksum))
    proof = {'format': 1, 'run_id': run_id, 'repository': repository, 'workflow': WORKFLOW, 'tag': tag,
             'source_commit': commit, 'sources': inventory, 'artifacts': artifacts(directory)}
    (directory / PROOF).write_bytes(json_bytes(proof))
    (directory / POINTER).write_bytes(json_bytes(pointer(proof, sha(directory / PROOF))))
    return proof


def verify(root, directory, run, tag, repository, run_id):
    root, directory = Path(root), Path(directory)
    proof = json.loads((directory / PROOF).read_bytes())
    require(proof.get('format') == 1 and proof.get('tag') == tag and proof.get('repository') == repository
            and proof.get('run_id') == run_id and proof.get('workflow') == WORKFLOW, 'candidate identity mismatch')
    require(run.get('id') == run_id and run.get('path') == WORKFLOW and run.get('event') == 'workflow_dispatch'
            and run.get('head_branch') == 'main' and run.get('head_sha') == proof['source_commit']
            and run.get('status') == 'completed' and run.get('conclusion') == 'success'
            and run.get('repository', {}).get('full_name') == repository
            and run.get('head_repository', {}).get('full_name') == repository, 'trusted candidate run required')
    require(proof.get('sources') == sources(root), 'source inventory differs from the built candidate')
    require(proof.get('artifacts') == artifacts(directory), 'artifact inventory differs from the built candidate')
    expected_manifest = swift_manifest(root, tag, repository, sha(directory / ARCHIVE))
    require((root / 'Package.swift').read_bytes() == expected_manifest
            and (directory / 'Package.swift').read_bytes() == expected_manifest, 'Swift manifest differs from the exact candidate ZIP')
    expected_pointer = json_bytes(pointer(proof, sha(directory / PROOF)))
    require((root / '.github/release-candidate.json').read_bytes() == expected_pointer
            and (directory / POINTER).read_bytes() == expected_pointer, 'candidate pointer mismatch')
    require((directory / 'SOURCE_REVISION').read_text().strip() == proof['source_commit'], 'candidate source revision mismatch')
    return {'source_commit': proof['source_commit'], 'tagged_commit': git(root, 'rev-parse', 'HEAD').decode().strip(),
            'run_id': run_id, 'archive_sha256': sha(directory / ARCHIVE)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['create', 'verify'])
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--directory', required=True, type=Path)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--repository', required=True)
    parser.add_argument('--run-id', required=True, type=int)
    parser.add_argument('--run-json', type=Path)
    args = parser.parse_args()
    if args.action == 'create':
        value = create(args.root, args.directory, args.tag, args.repository, args.run_id)
        print(json.dumps({key: value[key] for key in ['run_id', 'source_commit', 'tag']}))
    else:
        require(args.run_json is not None, '--run-json is required')
        print(json.dumps(verify(args.root, args.directory, json.loads(args.run_json.read_bytes()),
                                args.tag, args.repository, args.run_id)))


if __name__ == '__main__': main()
