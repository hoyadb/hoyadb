"""TC-0047: JNI linking selects the actual NDK host; fixture compiler never executes."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


class JniHostToolchain(unittest.TestCase):
    def test_platform_selects_the_matching_host_compiler(self):
        for platform, host in [('darwin', 'darwin-x86_64'), ('linux', 'linux-x86_64')]:
            with self.subTest(platform=platform), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                archive = root / 'fixture.a'; archive.write_bytes(b'never activated fixture')
                os.utime(archive, (time.time() + 3600, time.time() + 3600))
                def compile_fixture(command, **kwargs):
                    Path(command[-1]).write_bytes(b'never activated fixture output')
                argv = ['build-jni.py', '--abi', 'x86_64', '--ndk', str(root / 'ndk'),
                        '--archive', str(archive), '--out', str(root / 'out')]
                with patch.object(sys, 'platform', platform), patch.object(sys, 'argv', argv), \
                        patch.object(subprocess, 'run', side_effect=compile_fixture) as compiler:
                    runpy.run_path(str(ROOT / 'crates/hoyadb-native/android/build-jni.py'))
                self.assertEqual(compiler.call_args.args[0][0],
                                 str(root / 'ndk/toolchains/llvm/prebuilt' / host / 'bin/x86_64-linux-android24-clang'))
