"""Synthetic inert Ruby archive controls; no installed Ruby is activated."""
import io
import os
from pathlib import Path
import stat
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import rn_ios_pods as pods


def archive_bytes(extra=()):
    stream = io.BytesIO()
    rows = [("x64", "directory", b"", 0o755),
            ("x64/bin", "directory", b"", 0o755),
            ("x64/bin/ruby", "file", b"inert ruby", 0o755),
            ("x64/lib", "directory", b"", 0o755),
            ("x64/lib/libruby.3.4.dylib", "file", b"inert library", 0o644),
            ("x64/lib/libruby.dylib", "link", "libruby.3.4.dylib", 0o755),
            ("x64/COPYING", "file", b"retained legal text", 0o644)]
    with tarfile.open(fileobj=stream, mode="w:gz") as archive:
        for name, kind, value, mode in [*rows, *extra]:
            member = tarfile.TarInfo(name)
            member.mode = mode
            if kind == "directory":
                member.type = tarfile.DIRTYPE
                archive.addfile(member)
            elif kind == "link":
                member.type = tarfile.SYMTYPE
                member.linkname = value
                archive.addfile(member)
            else:
                member.size = len(value)
                archive.addfile(member, io.BytesIO(value))
    return stream.getvalue()


class RubyExtraction(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.prefix = self.root / "x64"
        self.archive = self.root / "ruby.tar.gz"
        self.raw = archive_bytes()
        self.archive.write_bytes(self.raw)
        self.plan = {"ruby_install_prefix": str(self.prefix),
                     "ruby_archive": {"bytes": len(self.raw), "sha256": pods.sha(self.raw)}}
        self.patcher = patch.object(pods, "catalog", return_value=self.plan)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_exact_files_link_modes_and_legal_text_survive(self):
        result = pods.install_ruby(self.archive, self.prefix)
        self.assertEqual((self.prefix / "COPYING").read_bytes(), b"retained legal text")
        self.assertEqual(os.readlink(self.prefix / "lib/libruby.dylib"), "libruby.3.4.dylib")
        self.assertEqual((self.prefix / "bin/ruby").stat().st_mode & 0o777, 0o755)
        self.assertEqual(result["files"], 3)
        self.assertEqual(result["links"], 1)
        self.assertFalse(result["activation_reviewed"])
        self.assertEqual(result["integrity"]()["files"], 3)

    def test_changed_archive_rejects_before_output(self):
        self.archive.write_bytes(self.raw + b"drift")
        with self.assertRaisesRegex(ValueError, "Ruby archive identity"):
            pods.install_ruby(self.archive, self.prefix)
        self.assertFalse(self.prefix.exists())

    def test_different_prefix_rejects_before_output(self):
        with self.assertRaisesRegex(ValueError, "fixed Ruby archive prefix"):
            pods.install_ruby(self.archive, self.root / "relocated")
        self.assertFalse((self.root / "relocated").exists())

    def test_exact_existing_prefix_reused_without_replacement(self):
        pods.install_ruby(self.archive, self.prefix)
        inode = (self.prefix / "bin/ruby").stat().st_ino
        result = pods.install_ruby(self.archive, self.prefix)
        self.assertTrue(result["reused"])
        self.assertEqual((self.prefix / "bin/ruby").stat().st_ino, inode)

    def test_existing_different_file_preserved_and_rejected(self):
        self.prefix.mkdir()
        (self.prefix / "keep").write_bytes(b"existing tool")
        with self.assertRaises(ValueError):
            pods.install_ruby(self.archive, self.prefix)
        self.assertEqual((self.prefix / "keep").read_bytes(), b"existing tool")
        self.assertFalse((self.prefix / "bin").exists())

    def test_unsafe_extra_duplicate_and_unapproved_link_reject_before_output(self):
        for row in [("x64/../outside", "file", b"bad", 0o644),
                    ("x64/COPYING", "file", b"duplicate", 0o644),
                    ("x64/lib/other", "link", "libruby.3.4.dylib", 0o755),
                    ("x64/lib/libruby.dylib/child", "file", b"bad", 0o644),
                    ("x64/unsafe", "file", b"bad", 0o4755)]:
            raw = archive_bytes([row])
            self.archive.write_bytes(raw)
            self.plan["ruby_archive"] = {"bytes": len(raw), "sha256": pods.sha(raw)}
            with self.subTest(row=row), self.assertRaises(ValueError):
                pods.install_ruby(self.archive, self.prefix)
            self.assertFalse(self.prefix.exists())

    def test_integrity_rejects_drift_missing_extra_and_link_change(self):
        result = pods.install_ruby(self.archive, self.prefix)
        path = self.prefix / "COPYING"
        path.write_bytes(b"drift")
        with self.assertRaises(ValueError):
            result["integrity"]()
        path.write_bytes(b"retained legal text")
        extra = self.prefix / "extra"
        extra.mkdir()
        with self.assertRaises(ValueError):
            result["integrity"]()
        extra.rmdir()
        link = self.prefix / "lib/libruby.dylib"
        link.unlink()
        link.symlink_to("../COPYING")
        with self.assertRaises(ValueError):
            result["integrity"]()

    def test_integrity_rejects_mode_and_archive_drift(self):
        result = pods.install_ruby(self.archive, self.prefix)
        ruby = self.prefix / "bin/ruby"
        ruby.chmod(0o644)
        with self.assertRaises(ValueError):
            result["integrity"]()
        ruby.chmod(0o755)
        self.archive.write_bytes(self.raw + b"drift")
        with self.assertRaises(ValueError):
            result["integrity"]()

    def test_existing_setuid_mode_never_counts_as_exact(self):
        pods.install_ruby(self.archive, self.prefix)
        # Some task-owned filesystems clear setuid on chmod. Model the actual
        # lstat mode explicitly rather than mistaking that behavior for proof.
        mode = stat.S_IMODE
        def observed_mode(value):
            return mode(value) | (0o4000 if stat.S_ISREG(value) else 0)
        with patch.object(pods.stat, "S_IMODE", side_effect=observed_mode), self.assertRaisesRegex(
                ValueError, "Ruby installed inventory drift"):
            pods.install_ruby(self.archive, self.prefix)


if __name__ == "__main__":
    unittest.main()
