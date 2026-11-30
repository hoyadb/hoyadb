"""TC-0056: execute the reviewed compiler; retain API2.1 and strict source warnings.

Run explicitly after native-tools provisioning; ordinary host unit tests do not
require a Kotlin installation. No compiler or dependency download runs here.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import run_kotlin as runner


class CompilerProfile(unittest.TestCase):
    def setUp(self):
        review = json.loads((runner.REPO / 'bindings/android/toolchain-review.json').read_text())
        self.inputs = {runner.KOTLINC / name: digest for name, digest in review['installed_tool_closure'].items()}
        self.runtime = []
        for artifact in review['runtime_artifacts']:
            path = Path(artifact['path'])
            if os.environ.get('HOYADB_KOTLIN_RUNTIME_DIR'):
                path = Path(os.environ['HOYADB_KOTLIN_RUNTIME_DIR']) / path.name
            elif not path.is_absolute():
                path = runner.REPO / path
            self.runtime.append(path)
            self.inputs[path] = artifact['sha256']
        self.check_inputs()
        self.assertFalse(any(os.environ.get(key) for key in ['JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS']))
        self.temp = tempfile.TemporaryDirectory(prefix='hoyadb-compiler-profile-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.addCleanup(self.check_inputs)

    def check_inputs(self):
        for path, digest in self.inputs.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest, str(path))

    def compile(self, source):
        path = self.root / 'Main.kt'
        path.write_text(source)
        output = self.root / 'classes'
        env = dict(os.environ, JAVA_HOME=str(runner.JAVA.parent), JAVACMD=str(runner.JAVA / 'java'),
                   JAVA_OPTS='-Xmx384M -Xms128M', KOTLIN_TOOL='', KOTLIN_RUNNER='',
                   KOTLIN_COMPILER='org.jetbrains.kotlin.cli.jvm.K2JVMCompiler')
        result = subprocess.run([str(runner.KOTLINC / 'bin/kotlinc'), *runner.compiler_flags(),
                                 '-classpath', os.pathsep.join(map(str, self.runtime)), str(path), '-d', str(output)],
                                env=env, text=True, capture_output=True, timeout=120)
        return result, output

    def test_compatible_guide_compiles_strictly_to_java8(self):
        result, output = self.compile('fun main() { println("owned compiler compatibility probe") }\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(int.from_bytes((output / 'MainKt.class').read_bytes()[6:8], 'big'), 52)

    def test_source_warnings_still_fail(self):
        result, _ = self.compile('@Deprecated("owned source warning") fun obsolete() {}\nfun main() { obsolete() }\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('owned source warning', result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
