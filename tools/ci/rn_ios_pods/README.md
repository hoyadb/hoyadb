# Exact hosted CocoaPods inputs

`rn_ios_pods.py` prepares source files and a loaded-source reporter. It does not
run Ruby, gem installation hooks, CocoaPods, Codegen, Xcode or a simulator.

`catalog.json` retains the approved Ruby 3.4.9 / CocoaPods 1.16.2 selection:
ten exact target gems supplied by the official Ruby archive and 34 exact public
gem archives. The reviewed generated gemspecs are inert metadata copies. The
preparer checks their bytes and rejects native extension build declarations;
the Darwin x64 FFI gem is already compiled. Every archive file and notice is
retained, without evaluating gem metadata or running installers.

The Ruby archive is pinned by size and SHA-256. Its compiled public recipe uses
`/Users/runner/hostedtoolcache/Ruby/3.4.9/x64`; the helper refuses relocation or
replacement of an existing differing tree. Its only accepted symlink is the
archive's relative libruby link. Full current file, mode, directory and symlink
inventories are checked after extraction and by the returned integrity callback.
Ruby source COPYING, BSDL and LEGAL are retained under `licenses/`, separately
from the binary archive, with exact official source-member hashes in the catalog.

The reporter preserves the prior reviewed V4 source checks and failure signals.
Its two explicit tokens bind exactly one generated input path and hash. The
portable caller supplies two exact gem search roots, keeping the parent's HOME
unchanged. Its Ruby command uses `--disable-gems` before loading the reporter,
preserving the reviewed startup catalog before the reporter activates gems.
Unknown actual specs, files, plugins, aliases, exceptions or collection
drift remain incomplete. Routine Pod warnings are allowed; the exact reporter
failure marker or any failure sidefile makes classification incomplete.

The caller still owns provider and advisory review, verified npm source bytes,
the exact candidate containers, ordinary Pod flags and graph checks, bounded
process cleanup, network and write confinement, and pre/post integrity. Preparation
or a complete source report alone does not establish Pod graph or platform
acceptance. The catalog records review identities, not an activation waiver.

Pure regression checks (no Ruby or native execution):

```sh
python3 -I -B -m unittest discover -s tools/ci -p 'test_rn_ios_pods*.py'
python3 -I -O -B -m unittest discover -s tools/ci -p 'test_rn_ios_pods*.py'
```
