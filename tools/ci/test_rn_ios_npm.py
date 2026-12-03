"""Mocked launcher controls. Never invoke Node, npm, or sandbox-exec."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch, Mock

import rn_ios_npm as stage


class Controls(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def archive(self, entries):
        path = self.root / "input.tgz"
        with tarfile.open(path, "w:gz") as archive:
            for name, value in entries:
                member = tarfile.TarInfo(name)
                if isinstance(value, tuple):
                    member.type = tarfile.SYMTYPE
                    member.linkname = value[0]
                    archive.addfile(member)
                else:
                    member.size = len(value)
                    archive.addfile(member, io.BytesIO(value))
        return path

    def test_portable_acquisition_plan_is_exact_public_closure_without_local_paths(self):
        plan=stage.acquisition_plan()
        self.assertEqual(len(plan),453)
        self.assertEqual(sum(row['url'].startswith('https://registry.npmjs.org/') for row in plan),452)
        self.assertFalse(any('/private/tmp' in str(row) for row in plan))
        self.assertEqual(len({row['name'] for row in plan}),453)

    def test_wrong_acquired_bytes_or_unreviewed_url_never_write_a_file(self):
        path=self.root/'archive.tgz'
        with self.assertRaises(stage.Reject):stage.acquire_file(path,'https://registry.npmjs.org/a/-/a.tgz','0'*64,lambda _u:b'wrong')
        self.assertFalse(path.exists())
        for url in ['http://registry.npmjs.org/a','https://user:pass@registry.npmjs.org/a','https://registry.npmjs.org/a?q=secret','https://private.example/a']:
            with self.subTest(url=url):
                fetch=Mock(return_value=b'wrong')
                with self.assertRaises(stage.Reject):stage.acquire_file(path,url,'0'*64,fetch)
                fetch.assert_not_called()

    def test_exact_acquired_bytes_are_created_without_extraction_or_payload(self):
        raw=b'inert archive';path=self.root/'archive.tgz'
        stage.acquire_file(path,'https://registry.npmjs.org/a/-/a.tgz',hashlib.sha256(raw).hexdigest(),lambda _u:raw)
        self.assertEqual(path.read_bytes(),raw)
        with self.assertRaises(FileExistsError):stage.acquire_file(path,'https://registry.npmjs.org/a/-/a.tgz',hashlib.sha256(raw).hexdigest(),lambda _u:raw)

    def test_hash_drift_rejects(self):
        path = self.root / "input"
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(stage.Reject, "input identity"):
            stage.verify_file(path, hashlib.sha256(b"approved").hexdigest())

    def test_unsafe_member_rejects(self):
        path = self.archive([("../escape", b"not allowed")])
        with self.assertRaisesRegex(stage.Reject, "archive path"):
            stage.member_plan(path, 0)

    def test_symlink_parent_and_escaping_link_reject(self):
        for entries in [[("a", ("../escape",))],
                        [("a", ("target",)), ("a/file", b"x")]]:
            path = self.archive(entries)
            with self.assertRaises(stage.Reject):
                stage.member_plan(path, 0)

    def test_duplicate_and_special_members_reject(self):
        path = self.archive([("a", b"x"), ("./a", b"y")])
        with self.assertRaises(stage.Reject):
            stage.member_plan(path, 0)
        with tarfile.open(path, "w:gz") as archive:
            member = tarfile.TarInfo("pipe")
            member.type = tarfile.FIFOTYPE
            archive.addfile(member)
        with self.assertRaises(stage.Reject):
            stage.member_plan(path, 0)

    def test_full_extraction_keeps_notices_and_internal_link(self):
        path = self.archive([("package/LICENSE-MIT.txt", b"notice"),
                             ("package/bin/cli.js", b"inert"),
                             ("package/bin/link", ("cli.js",))])
        destination = self.root / "unpacked"
        stage.unpack(path, destination, 1)
        self.assertEqual((destination / "LICENSE-MIT.txt").read_bytes(), b"notice")
        self.assertEqual((destination / "bin/link").read_bytes(), b"inert")

    def test_pinned_archive_drift_rejects_before_any_extraction(self):
        path = self.archive([("LICENSE", b"notice")])
        destination = self.root / "unpacked"
        with patch.dict(stage.PINS, {path: hashlib.sha256(b"different").hexdigest()}):
            with self.assertRaisesRegex(stage.Reject, "input identity"):
                stage.unpack(path, destination, 0)
        self.assertFalse(destination.exists())

    def test_fresh_immediate_child_only(self):
        with patch.object(stage, "SELECTED", self.root):
            out = self.root / "offline-staging-control"
            stage.reserve_output(out)
            with self.assertRaises(stage.Reject):
                stage.reserve_output(out)
            with self.assertRaises(stage.Reject):
                stage.reserve_output(self.root / "nested" / "offline-staging-control")
            (self.root / "alias").symlink_to(out, target_is_directory=True)
            with self.assertRaises(stage.Reject):
                stage.reserve_output(self.root / "alias")

    def test_minimal_child_environment_does_not_inherit(self):
        with patch.dict("os.environ", {"HOME": "/parent", "NODE_OPTIONS": "bad",
                                       "NPM_CONFIG_IGNORE_SCRIPTS": "false",
                                       "DYLD_INSERT_LIBRARIES": "bad"}):
            environment = stage.child_environment(self.root)
        self.assertEqual(set(environment), {"HOME", "TMPDIR", "PATH", "LANG"})
        self.assertEqual(environment["HOME"], "/parent")
        self.assertTrue(environment["PATH"].startswith(str(self.root / "tools/node/bin")))

    def test_exact_cli_versions_batches_budgets_and_no_hook_commands(self):
        paths = [Path(f"/verified/archive-{i}.tgz") for i in range(451)]
        commands = stage.command_plan(self.root, paths)
        self.assertEqual(len(commands), 32)
        self.assertEqual(commands[0][1], [str(self.root / "tools/node/bin/node"), "--version"])
        self.assertEqual(commands[0][2], 30)
        self.assertEqual(commands[1][1][1], str(self.root / "tools/npm/bin/npm-cli.js"))
        self.assertEqual(commands[1][2], 30)
        batches = commands[2:-1]
        self.assertEqual([sum(a.startswith("/verified/") for a in c[1]) for c in batches], [16] * 28 + [3])
        for _, argv, budget in commands[1:]:
            for flag in ["--offline", "--ignore-scripts", "--no-audit", "--no-fund", "--no-update-notifier"]:
                self.assertIn(flag, argv)
            self.assertNotIn("install", argv)
            self.assertNotIn("run", argv)
            self.assertNotIn("--global", argv)
        self.assertTrue(all(c[2] == 90 for c in batches))
        self.assertEqual(commands[-1][2], 180)
        self.assertIn("ci", commands[-1][1])

    def test_profile_only_owned_writes_and_exact_node_exec(self):
        profile = stage.sandbox_profile(self.root)
        for guard in ["(deny network-outbound)", "(deny process-fork)", "(deny mach-lookup)", "(deny process-exec", "(deny file-write* (require-all"]:
            self.assertIn(guard, profile)
        for directory in ["cache", "logs", "tmp", "home", "fixture/node_modules"]:
            self.assertIn('(require-not (subpath ' + json.dumps(str(self.root / directory)) + '))', profile)
        self.assertIn('(require-not (subpath "/dev"))', profile)
        self.assertIn('(literal ' + json.dumps(str(self.root / "tools/node/bin/node")) + ')', profile)
        self.assertNotIn('(subpath ' + json.dumps(str(self.root / "tools")) + ')', profile)
        self.assertNotIn('(subpath ' + json.dumps(str(self.root / "fixture")) + ')', profile)

    def test_timeout_kills_and_reaps_only_owned_pid(self):
        (self.root / "logs").mkdir()
        (self.root / "fixture").mkdir()
        process = Mock(pid=1234, returncode=-9)
        process.wait.side_effect = [subprocess.TimeoutExpired("owned", 30), -9]
        with patch.object(stage.subprocess, "Popen", return_value=process) as launch:
            result = stage.run_one(self.root, ("node-version", ["/owned/node", "--version"], 30))
        process.kill.assert_called_once_with()
        self.assertEqual(process.wait.call_args_list[-1].kwargs, {"timeout": 5})
        self.assertTrue(result["timed_out"])
        self.assertEqual(result["pid"], 1234)
        self.assertEqual(launch.call_args.kwargs["env"], stage.child_environment(self.root))
        self.assertNotIn("argv", result)
        self.assertNotIn("environment", result)

    def test_kill_exit_race_still_reaps(self):
        (self.root / "logs").mkdir()
        (self.root / "fixture").mkdir()
        process = Mock(pid=1234, returncode=0)
        process.wait.side_effect = [subprocess.TimeoutExpired("owned", 30), 0]
        process.kill.side_effect = ProcessLookupError()
        with patch.object(stage.subprocess, "Popen", return_value=process):
            result = stage.run_one(self.root, ("node-version", ["/owned/node"], 30))
        self.assertTrue(result["timed_out"])
        self.assertEqual(process.wait.call_count, 2)
        self.assertEqual(process.wait.call_args_list[-1].kwargs, {"timeout": 5})

    def test_cleanup_reap_timeout_is_bounded_and_cannot_pass_exit_zero(self):
        (self.root / "logs").mkdir()
        (self.root / "fixture").mkdir()
        process = Mock(pid=1234, returncode=0)
        process.wait.side_effect = [subprocess.TimeoutExpired("owned", 30),
                                    subprocess.TimeoutExpired("cleanup", 5)]
        with patch.object(stage.subprocess, "Popen", return_value=process):
            result = stage.run_one(self.root, ("cache-01", ["/owned/node"], 30))
        self.assertTrue(all(call.kwargs.get("timeout") in [30, 5] for call in process.wait.call_args_list))
        self.assertEqual(process.wait.call_args_list[-1].kwargs, {"timeout": 5})
        self.assertFalse(result["reaped"])
        self.assertTrue(result["cleanup_timed_out"])
        self.assertFalse(result["ok"])

    def test_kill_failure_still_bounds_reap_and_preserves_interrupt(self):
        (self.root / "logs").mkdir()
        (self.root / "fixture").mkdir()
        original = KeyboardInterrupt("ORIGINAL INTERRUPTION")
        process = Mock(pid=1234, returncode=0)
        process.wait.side_effect = [original, subprocess.TimeoutExpired("cleanup", 5)]
        process.kill.side_effect = PermissionError("KILL FAILED")
        with patch.object(stage.subprocess, "Popen", return_value=process):
            with self.assertRaises(KeyboardInterrupt) as caught:
                stage.run_one(self.root, ("cache-01", ["/owned/node"], 30))
        self.assertIs(caught.exception, original)
        self.assertEqual(process.wait.call_args_list[-1].kwargs, {"timeout": 5})
        result = json.loads((self.root / "logs/cache-01-status.json").read_text())
        self.assertFalse(result["reaped"])
        self.assertTrue(result["cleanup_timed_out"])
        self.assertEqual(result["kill_error"], "PermissionError")
        self.assertEqual(result["controller_error"], "KeyboardInterrupt")
        self.assertFalse(result["ok"])

    def test_cleanup_error_preserves_original_controller_failure(self):
        (self.root / "logs").mkdir()
        (self.root / "fixture").mkdir()
        original = ValueError("ORIGINAL FAILURE")
        process = Mock(pid=1234, returncode=0)
        process.wait.side_effect = [original, RuntimeError("REAP FAILED")]
        process.kill.side_effect = PermissionError("KILL FAILED")
        with patch.object(stage.subprocess, "Popen", return_value=process):
            with self.assertRaises(ValueError) as caught:
                stage.run_one(self.root, ("cache-01", ["/owned/node"], 30))
        self.assertIs(caught.exception, original)
        self.assertEqual(process.wait.call_args_list[-1].kwargs, {"timeout": 5})
        result = json.loads((self.root / "logs/cache-01-status.json").read_text())
        self.assertFalse(result["reaped"])
        self.assertEqual(result["cleanup_error"], "RuntimeError")
        self.assertEqual(result["controller_error"], "ValueError")
        self.assertFalse(result["ok"])

    def test_warning_stderr_fails_even_with_zero_exit(self):
        (self.root / "logs").mkdir()
        (self.root / "fixture").mkdir()
        process = Mock(pid=1234, returncode=0)
        def launch(*args, **kwargs):
            kwargs["stderr"].write(b"unexpected warning")
            return process
        with patch.object(stage.subprocess, "Popen", side_effect=launch):
            result = stage.run_one(self.root, ("cache-01", ["/owned/node"], 90))
        self.assertFalse(result["ok"])
        self.assertEqual(result["stderr_bytes"], len(b"unexpected warning"))

    def test_launch_failure_stops_and_keeps_detail_local(self):
        (self.root / "logs").mkdir()
        (self.root / "fixture").mkdir()
        with patch.object(stage.subprocess, "Popen", side_effect=OSError("LOCAL DETAIL")):
            result = stage.run_one(self.root, ("cache-01", ["/owned/node"], 90))
        self.assertFalse(result["ok"])
        self.assertIsNone(result["pid"])
        self.assertNotIn("LOCAL DETAIL", json.dumps(result))
        self.assertEqual((self.root / "logs/cache-01-launch-error-local.txt").read_text(), "LOCAL DETAIL")

    def test_failures_stop_without_second_call_or_retry(self):
        with patch.object(stage, "check_all", return_value=[]), \
             patch.object(stage, "tree_digest", return_value="tree"), \
             patch.object(stage, "verify_file", return_value=b"original"), \
             patch.object(stage, "run_one", return_value={"ok": False}) as run:
            with self.assertRaises(stage.Reject):
                stage.run_sequence(self.root, [("one", [], 30), ("two", [], 30)], "tree")
        run.assert_called_once()

    def test_profile_rejects_redirected_writable_directory(self):
        outside = self.root / "elsewhere"
        outside.mkdir()
        (self.root / "cache").symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(stage.Reject, "redirected boundary"):
            stage.sandbox_profile(self.root)

    def test_copied_fixture_drift_stops_before_payload(self):
        with patch.object(stage, "check_all", return_value=[]), \
             patch.object(stage, "tree_digest", return_value="tree"), \
             patch.object(stage, "verify_file", side_effect=stage.Reject("input identity")), \
             patch.object(stage, "run_one", return_value={"ok": True}) as run:
            with self.assertRaises(stage.Reject):
                stage.run_sequence(self.root, [("one", [], 30)], "tree")
        run.assert_not_called()

    def inventory_fixture(self, entries, actual, hidden=None):
        fixture = self.root / "fixture"
        fixture.mkdir()
        (fixture / "node_modules").mkdir()
        (fixture / "package-lock.json").write_text(json.dumps({"packages": {"": {}, **entries}}))
        for key, package in actual.items():
            directory = fixture / key
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "package.json").write_text(json.dumps(package))
        (fixture / "node_modules/.package-lock.json").write_text(json.dumps({"packages": entries if hidden is None else hidden}))

    def test_actual_inventory_and_explicit_platform_optional_omission(self):
        a = {"name": "a", "version": "1.0.0", "resolved": "https://registry.npmjs.org/a/-/a.tgz", "integrity": "sha512-test"}
        b = {"name": "b", "version": "2.0.0", "optional": True, "os": ["linux"]}
        self.inventory_fixture({"node_modules/a": a, "node_modules/b": b}, {"node_modules/a": {"name": "a", "version": "1.0.0"}}, {"node_modules/a": a})
        result = stage.installed_inventory(self.root)
        self.assertEqual(result["installed_count"], 1)
        self.assertEqual(result["platform_optional_omissions"], [{"name": "b", "version": "2.0.0", "reason": "os"}])

    def test_installed_lock_integrity_mismatch_rejects(self):
        a = {"version": "1.0.0", "resolved": "https://registry.npmjs.org/a/-/a.tgz", "integrity": "sha512-original"}
        self.inventory_fixture({"node_modules/a": a}, {"node_modules/a": {"name": "a", "version": "1.0.0"}}, {"node_modules/a": {**a, "integrity": "sha512-changed"}})
        with self.assertRaisesRegex(stage.Reject, "installed lock identity"):
            stage.installed_inventory(self.root)

    def test_unexplained_optional_omission_rejects(self):
        self.inventory_fixture({"node_modules/a": {"version": "1", "optional": True}}, {})
        with self.assertRaisesRegex(stage.Reject, "unexplained installed omission"):
            stage.installed_inventory(self.root)


if __name__ == "__main__":
    unittest.main()
