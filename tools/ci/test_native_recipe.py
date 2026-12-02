"""TC-0054 / DEF-0081: execute release orchestration without native tools."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TARGETS = {
    'x86_64': ('x86_64-linux-android', 'x86_64-linux-android24-clang'),
    'arm64-v8a': ('aarch64-linux-android', 'aarch64-linux-android24-clang'),
    'armeabi-v7a': ('armv7-linux-androideabi', 'armv7a-linux-androideabi24-clang'),
    'x86': ('i686-linux-android', 'i686-linux-android24-clang'),
}

# These tools record only task-owned paths and selected build settings. They do
# not load package code, invoke compilers, download inputs or create real binaries.
TOOL = r'''
import json, os, sys
from pathlib import Path
name = Path(sys.argv[0]).name
args = sys.argv[1:]
record = {'tool': name, 'args': args, 'environment': {
    key: value for key, value in os.environ.items()
    if key.startswith(('CARGO_TARGET_', 'CC_', 'AR_', 'SQLCIPHER_', 'PKG_CONFIG_'))}}
with open(os.environ['HOYADB_RECIPE_LOG'], 'a') as stream:
    stream.write(json.dumps(record) + '\n')
if name == 'uname':
    print('x86_64' if args == ['-m'] else 'Darwin')
elif name == 'git':
    print('fixture-source-cut')
elif name == 'python3' and args[0] == 'bindings/swift/build-artifacts.py':
    out = Path('bindings/swift/Artifacts')
    out.mkdir(parents=True)
    (out / 'native-build.json').write_text('{"fixture": true}\n')
    (out / 'HoyaNative.xcframework').mkdir()
elif name == 'cargo' and args[0] == 'build':
    out = Path(os.environ['CARGO_TARGET_DIR']) / args[args.index('--target') + 1] / 'release'
    out.mkdir(parents=True)
    (out / 'libhoyadb_native.a').write_text('fixture only; not a native archive')
elif name == 'ditto':
    Path(args[-1]).write_text('fixture only; not an XCFramework archive')
'''


class NativeRecipeTests(unittest.TestCase):
    def test_release_recipe_builds_and_packages_each_consumer_abi(self):
        with tempfile.TemporaryDirectory(prefix='hoyadb-native-recipe-') as directory:
            root = Path(directory).resolve()
            recipe = root / 'tools/ci/native.sh'
            recipe.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / 'tools/ci/native.sh', recipe)
            binaries = root / 'fixture-bin'
            binaries.mkdir()
            for name in ['uname', 'git', 'python3', 'cargo', 'rustup', 'swift', 'xcrun', 'ditto']:
                path = binaries / name
                path.write_text('#!' + sys.executable + '\n' + TOOL)
                path.chmod(0o755)
            ndk_bin = root / 'sdk/ndk/27.1.12297006/toolchains/llvm/prebuilt/darwin-x86_64/bin'
            probes = [ndk_bin / 'clang', root / 'jdk/bin/javac',
                      root / 'kotlin/bin/kotlinc', root / 'fixture-nm']
            for path in probes:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('fixture executable-presence probe; never invoked')
                path.chmod(0o755)
            log = root / 'commands.jsonl'
            env = dict(os.environ, PATH=str(binaries) + os.pathsep + os.environ['PATH'],
                       ANDROID_SDK_ROOT=str(root / 'sdk'), JAVA_HOME=str(root / 'jdk'),
                       HOYADB_KOTLIN_HOME=str(root / 'kotlin'), HOYADB_NATIVE_NM=str(probes[-1]),
                       HOYADB_RUST_SYSROOT=str(root / 'rust-sysroot'),
                       GITHUB_REPOSITORY='fixture/repository', HOYADB_RECIPE_LOG=str(log))
            result = subprocess.run(['/bin/bash', str(recipe)], cwd=root, env=env,
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            calls = [json.loads(line) for line in log.read_text().splitlines()]
            target_add = next(c['args'] for c in calls if c['tool'] == 'rustup')
            self.assertEqual(set(target_add[2:]), {
                'x86_64-apple-ios', 'aarch64-apple-ios-sim', 'aarch64-apple-ios',
                *(target for target, _ in TARGETS.values())})
            builds = [c for c in calls if c['tool'] == 'cargo' and c['args'][0] == 'build']
            self.assertEqual(len(builds), len(TARGETS))
            python = [c['args'] for c in calls if c['tool'] == 'python3']
            for abi, (target, compiler) in TARGETS.items():
                with self.subTest(abi=abi):
                    build = next(c for c in builds if c['args'][c['args'].index('--target') + 1] == target)
                    settings = build['environment']
                    upper = target.upper().replace('-', '_')
                    lower = target.replace('-', '_')
                    self.assertEqual(settings['CARGO_TARGET_' + upper + '_LINKER'], str(ndk_bin / compiler))
                    self.assertEqual(settings['CC_' + lower], str(ndk_bin / compiler))
                    self.assertEqual(settings['AR_' + lower], str(ndk_bin / 'llvm-ar'))
                    self.assertEqual(settings['CARGO_TARGET_DIR'], str(root / ('target/github-release/rust-' + abi)))
                    provider = str(root / ('target/github-release/provider-' + abi))
                    self.assertEqual(settings['SQLCIPHER_LIB_DIR'], provider + '/lib')
                    self.assertEqual(settings['SQLCIPHER_INCLUDE_DIR'], provider + '/include')
                    self.assertEqual(settings['SQLCIPHER_STATIC'], '1')
                    self.assertEqual(settings['PKG_CONFIG_ALLOW_CROSS'], '1')
                    self.assertEqual(settings['PKG_CONFIG_LIBDIR'], provider + '/lib/pkgconfig')
                    self.assertEqual(settings['CARGO_TARGET_' + upper + '_RUSTFLAGS'],
                                     '-Clink-arg=-Wl,-z,max-page-size=16384')
                    for script in ['build-provider.py', 'build-jni.py']:
                        matches = [a for a in python if a[0].endswith('/' + script) and a[a.index('--abi') + 1] == abi]
                        self.assertEqual(len(matches), 1)
                    provider_call = next(a for a in python if a[0].endswith('/build-provider.py') and a[a.index('--abi') + 1] == abi)
                    self.assertEqual(provider_call[provider_call.index('--output') + 1], provider)
                    jni = next(a for a in python if a[0].endswith('/build-jni.py') and a[a.index('--abi') + 1] == abi)
                    self.assertEqual(jni[jni.index('--out') + 1], 'target/github-release/jni/' + abi)
                    self.assertEqual(jni[jni.index('--archive') + 1],
                                     str(root / ('target/github-release/rust-' + abi) / target / 'release/libhoyadb_native.a'))
                    self.assertIn(['crates/hoyadb-native/tests/exports.py', str(ndk_bin / 'llvm-nm'),
                                   'target/github-release/jni/' + abi + '/libhoyadb_jni.so'], python)
            historical = [a[a.index('--slice') + 1] for a in python
                          if a[:2] == ['tools/release/compatibility.py', 'exports']]
            self.assertEqual(historical, ['x86_64', 'arm64-v8a'])
            package = next(a for a in python if a[0] == 'bindings/android/tools/package-aar.py')
            self.assertEqual(package[package.index('--abis') + 1:package.index('--jni-root')], list(TARGETS))
            self.assertEqual(package[package.index('--jni-root') + 1], 'target/github-release/jni')
            self.assertNotIn('--development', package)


if __name__ == '__main__':
    unittest.main()
