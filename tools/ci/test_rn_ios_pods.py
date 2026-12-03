"""Synthetic archives/reports only; never runs Ruby, gem, Pod or a network request."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

import rn_ios_pods as pods

def tar_bytes(rows, mode="w:gz"):
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode=mode) as archive:
        for name,kind,value in rows:
            member=tarfile.TarInfo(name)
            if kind=="link": member.type=tarfile.SYMTYPE;member.linkname=value;archive.addfile(member)
            elif kind=="dir":member.type=tarfile.DIRTYPE;archive.addfile(member)
            else:member.size=len(value);archive.addfile(member,io.BytesIO(value))
    return stream.getvalue()

def fixture():
    data=tar_bytes([("lib/owned.rb","file",b"source"),("LICENSE","file",b"exact notice")])
    raw=tar_bytes([("metadata.gz","file",gzip.compress(b"metadata")),("data.tar.gz","file",data)],"w")
    spec=b'Gem::Specification.new do |s|\n s.name = "owned".freeze\n s.version = "1.0".freeze\nend\n'
    record={"name":"owned","version":"1.0","platform":"ruby","filename":"owned-1.0.gem","bytes":len(raw),
            "sha256":hashlib.sha256(raw).hexdigest(),"gemspec_file":"gemspecs/owned-1.0.gemspec",
            "gemspec_sha256":hashlib.sha256(spec).hexdigest()}
    return record,raw,spec

class Archives(unittest.TestCase):
    def test_exact_files_survive_and_notices_preserved(self):
        record,raw,spec=fixture()
        with tempfile.TemporaryDirectory() as root:
            result=pods.stage_one(record,raw,spec,Path(root).resolve()/"fresh")
            self.assertEqual((Path(root).resolve()/"fresh/gems/owned-1.0/LICENSE").read_bytes(),b"exact notice")
            self.assertEqual((Path(root).resolve()/"fresh/specifications/owned-1.0.gemspec").read_bytes(),spec)
            self.assertIn("gems/owned-1.0/lib/owned.rb",result)
    def test_archive_drift_rejects_before_output(self):
        record,raw,spec=fixture()
        with tempfile.TemporaryDirectory() as root:
            out=Path(root).resolve()/"fresh"
            with self.assertRaises(ValueError):pods.stage_one(record,raw+b"drift",spec,out)
            self.assertFalse(out.exists())
    def test_spec_drift_rejects_before_output(self):
        record,raw,spec=fixture()
        with tempfile.TemporaryDirectory() as root:
            out=Path(root).resolve()/"fresh"
            with self.assertRaises(ValueError):pods.stage_one(record,raw,spec+b"changed",out)
            self.assertFalse(out.exists())
    def test_traversal_absolute_duplicate_and_link_reject(self):
        for rows in [[("../escaped","file",b"bad")],[("/absolute","file",b"bad")],
                     [("a","file",b"first"),("a","file",b"second")],[("a","link","b")]]:
            with self.subTest(rows=rows),self.assertRaises(ValueError):pods.archive_files(tar_bytes(rows))
    def test_parent_file_collision_rejects(self):
        with self.assertRaises(ValueError):pods.archive_files(tar_bytes([("a","file",b"x"),("a/b","file",b"y")]))
    def test_existing_stage_never_overwritten(self):
        record,raw,spec=fixture()
        with tempfile.TemporaryDirectory() as root:
            out=Path(root).resolve()/"fresh";out.mkdir();(out/"keep").write_bytes(b"old")
            with self.assertRaises(ValueError):pods.stage_one(record,raw,spec,out)
            self.assertEqual((out/"keep").read_bytes(),b"old")
    def test_bound_preserves_no_archive_execution(self):
        with self.assertRaises(ValueError):pods.archive_files(tar_bytes([("a","file",b"x"*1024)]),max_bytes=100)

class PortableReporter(unittest.TestCase):
    def test_committed_template_uses_exact_portable_tokens(self):
        text = (pods.DATA / "pod_reporter.rb.txt").read_text()
        self.assertNotIn("/private/tmp/", text)
        self.assertNotIn("/Users/boris", text)
        self.assertEqual(text.count("__HOYADB_POD_INPUT_PATH__"), 1)
        self.assertEqual(text.count("__HOYADB_POD_INPUT_SHA256__"), 1)

    def test_missing_or_duplicate_template_tokens_reject(self):
        from unittest.mock import patch
        raw = (pods.DATA / "pod_reporter.rb.txt").read_bytes()
        for changed in (raw.replace(b"__HOYADB_POD_INPUT_PATH__", b"missing"),
                        raw + b"\n# __HOYADB_POD_INPUT_SHA256__\n"):
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                (root / "pod_reporter.rb.txt").write_bytes(changed)
                with patch.object(pods, "DATA", root), patch.object(
                        pods, "TEMPLATE_SHA256", pods.sha(changed)), self.assertRaisesRegex(
                            ValueError, "reporter template tokens"):
                    pods.render_reporter(Path("/owned/input.json"), "1" * 64)

    def test_template_binds_only_selected_input_and_exact_two_gem_paths(self):
        text=pods.render_reporter(Path("/owned/input.json"),"1"*64)
        self.assertIn("/owned/input.json",text)
        self.assertIn("1"*64,text)
        self.assertIn("pod_report_input.fetch('gem_paths')",text)
        self.assertNotIn("/private/tmp/hoyadb-",text)
    def test_source_pins_use_ruby_string_escaping(self):
        with self.assertRaises(ValueError):pods.render_reporter(Path("relative.json"),"1"*64)


class Context(unittest.TestCase):
    def test_exact_context_binds_reporter_and_live_integrity(self):
        from unittest.mock import patch
        payload = tar_bytes([("bin/pod", "file", b"not executed"), ("LICENSE", "file", b"notice")])
        raw = tar_bytes([("metadata.gz", "file", gzip.compress(b"metadata")),
                         ("data.tar.gz", "file", payload)], "w")
        spec = b'Gem::Specification.new do |s|\n s.name = "cocoapods".freeze\n s.version = "1.16.2".freeze\nend\n'
        record = {"name": "cocoapods", "version": "1.16.2", "platform": "ruby",
                  "filename": "cocoapods-1.16.2.gem", "bytes": len(raw), "sha256": pods.sha(raw),
                  "gemspec_file": "gemspecs/cocoapods-1.16.2.gemspec", "gemspec_sha256": pods.sha(spec)}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            ruby = root / "ruby"
            ruby.mkdir()
            (ruby / "bin").mkdir()
            (ruby / "bin/ruby").write_bytes(b"not executed")
            dependencies = root / "node_modules"
            (dependencies / "react-native/sdks/hermes-engine").mkdir(parents=True)
            helper = dependencies / "react-native/sdks/hermes-engine/hermes-utils.rb"
            helper.write_bytes(b"reviewed source")
            consumer = root / "consumer"
            (consumer / "node_modules").mkdir(parents=True)
            (consumer / "node_modules/react-native").symlink_to(dependencies / "react-native")
            acquisitions = root / "acquisition"
            acquisitions.mkdir()
            (acquisitions / record["filename"]).write_bytes(raw)
            data = {"external_gems": [record], "expected_provider_files": {
                "bin/ruby": {"bytes": 12, "sha256": pods.sha(b"not executed")}},
                "react_native_ruby_files": {"sdks/hermes-engine/hermes-utils.rb": pods.sha(b"reviewed source")},
                "provider_target_specs": {}, "stdlib_specs": {}, "bootstrap_specs": {},
                "additional_specs": {}, "builtin_features": {}, "expected_plugin_gems": {},
                "reporter_only_additions": ["digest"]}
            data_root = root / "data"
            (data_root / "gemspecs").mkdir(parents=True)
            (data_root / record["gemspec_file"]).write_bytes(spec)
            template = pods.DATA / "pod_reporter.rb.txt"
            (data_root / "pod_reporter.rb.txt").write_bytes(template.read_bytes())
            with patch.object(pods, "catalog", return_value=data), patch.object(pods, "DATA", data_root):
                data["ruby_install_prefix"] = str(root / "different-prefix")
                with self.assertRaisesRegex(ValueError, "fixed Ruby archive prefix"):
                    pods.prepare(ruby_root=ruby, acquisition_root=acquisitions,
                        dependency_root=dependencies, consumer_root=consumer, out=root / "wrong-prefix-context",
                        ruby_description="ruby 3.4.9 (2026-03-11 revision 76cca827ab) +PRISM [x86_64-darwin24]")
                self.assertFalse((root / "wrong-prefix-context").exists())
                data["ruby_install_prefix"] = str(ruby)
                context = pods.prepare(ruby_root=ruby, acquisition_root=acquisitions,
                    dependency_root=dependencies, consumer_root=consumer, out=root / "pod-context",
                    ruby_description="ruby 3.4.9 (2026-03-11 revision 76cca827ab) +PRISM [x86_64-darwin24]")
                # The reporter must own the first gem activation so its exact
                # bootstrap-spec catalog remains an observation of startup.
                self.assertEqual(context["argv"][:3], [str(ruby / "bin/ruby"), "--disable-gems", "-r"])
                self.assertEqual(context["argv"][-2:], ["install", "--no-repo-update"])
                self.assertNotIn("HOME", context["environment_additions"])
                self.assertEqual(context["environment_additions"]["GEM_PATH"],
                    str(root / "pod-context/gems") + ":" + str(ruby / "lib/ruby/gems/3.4.0"))
                self.assertEqual(context["integrity"]()["source_files"], len(context["data"]["expected_files"]))
                helper.write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    context["integrity"]()

class ReporterIndicators(unittest.TestCase):
    def setUp(self):
        import test_rn_ios_pods_report
        fixture_case = test_rn_ios_pods_report.ReportTests()
        fixture_case.setUp()
        self.data, self.report = fixture_case.data, fixture_case.report

    def invoke(self, stderr=b"Routine warning\n", sidefile=None, report_raw=None):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            report = root / "pod-loaded-source-raw.json"
            report.write_bytes(report_raw if report_raw is not None else json.dumps(self.report).encode())
            (root / "pod-stderr.raw").write_bytes(stderr)
            if sidefile == "file":
                (root / "pod-reporter-failure-local.txt").write_text("private detail")
            if sidefile == "dangling":
                (root / "pod-reporter-failure-local.txt").symlink_to(root / "absent")
            return pods.read_report(report, self.data, 0)

    def test_routine_warnings_allowed_and_exact_report_complete(self):
        self.assertTrue(self.invoke()["metadata_complete"])

    def test_exact_failure_marker_rejects_valid_report(self):
        self.assertFalse(self.invoke(stderr=b"warning\n" + pods.FAILURE_MARKER)["metadata_complete"])

    def test_failure_file_or_dangling_symlink_rejects_valid_report(self):
        for kind in ("file", "dangling"):
            with self.subTest(kind=kind):
                result = self.invoke(sidefile=kind)
                self.assertFalse(result["metadata_complete"])
                self.assertNotIn("private detail", str(result))

    def test_duplicate_keys_and_nonfinite_numbers_reject(self):
        raw = json.dumps(self.report).encode()
        for changed in (raw[:-1] + b',"schema":"hoyadb.pod.loaded-source/1"}',
                        raw[:-1] + b',"untrusted":NaN}', raw[:-1] + b',"untrusted":1e9999}'):
            with self.subTest(changed=changed[-50:]):
                self.assertFalse(self.invoke(report_raw=changed)["metadata_complete"])

    def test_report_symlink_rejects(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            target = root / "target.json"
            target.write_bytes(json.dumps(self.report).encode())
            path = root / "pod-loaded-source-raw.json"
            path.symlink_to(target)
            (root / "pod-stderr.raw").write_bytes(b"")
            self.assertFalse(pods.read_report(path, self.data, 0)["metadata_complete"])

    def test_template_preserves_failure_and_nonstreaming_json_guards(self):
        text = pods.render_reporter(Path("/owned/input.json"), "1" * 64)
        self.assertIn('HOYADB_POD_REPORTER_INCOMPLETE', text)
        self.assertIn('pod-reporter-failure-local.txt', text)
        self.assertIn('pod_report_serialized = JSON.generate(pod_report)', text)
        self.assertIn('pod_report_original_error = $!', text)

class Acquisition(unittest.TestCase):
    def test_exact_url_hash_and_no_retry_on_drift(self):
        from unittest.mock import patch
        record, raw, _spec = fixture()
        record["url"] = "https://rubygems.org/gems/" + record["filename"]
        calls = []
        class Response(io.BytesIO):
            status = 200
            def geturl(self):
                return record["url"]
        def opener(request, timeout):
            calls.append((request.full_url, timeout))
            return Response(raw + b"wrong")
        with tempfile.TemporaryDirectory() as temporary, patch.object(pods, "catalog", return_value={"external_gems": [record]}):
            root = Path(temporary).resolve() / "download"
            with self.assertRaises(ValueError):
                pods.acquire_gems(root, opener=opener)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0], (record["url"], 30))
            self.assertTrue((root / record["filename"]).is_file())

    def test_nonofficial_url_stops_before_request(self):
        from unittest.mock import Mock, patch
        record, _raw, _spec = fixture()
        record["url"] = "https://unapproved.invalid/payload"
        opener = Mock()
        with tempfile.TemporaryDirectory() as temporary, patch.object(pods, "catalog", return_value={"external_gems": [record]}):
            with self.assertRaises(ValueError):
                pods.acquire_gems(Path(temporary).resolve() / "download", opener=opener)
        opener.assert_not_called()

    def test_redirect_or_failed_status_never_staged(self):
        from unittest.mock import patch
        record, raw, _spec = fixture()
        record["url"] = "https://rubygems.org/gems/" + record["filename"]
        class Response(io.BytesIO):
            status = 200
            def geturl(self):
                return "https://other.invalid/file"
        with tempfile.TemporaryDirectory() as temporary, patch.object(pods, "catalog", return_value={"external_gems": [record]}):
            root = Path(temporary).resolve() / "download"
            with self.assertRaises(ValueError):
                pods.acquire_gems(root, opener=lambda *a, **k: Response(raw))
            self.assertEqual(list(root.iterdir()), [])

if __name__ == "__main__":
    unittest.main()
