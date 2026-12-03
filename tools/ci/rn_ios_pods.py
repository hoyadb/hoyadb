"""Portable exact Pod source preparation. Never dispatches a payload.

The caller retains native-provider review, process/network/write confinement,
finite timeout/cleanup, and source pre/post checks before any Ruby/Pod execution.
"""
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tarfile
import urllib.request

import rn_ios_pods_report

DATA = Path(__file__).with_name("rn_ios_pods")
CATALOG_SHA256 = "64e4f0ad40342edf0ec8f40b7891cde8cef57849c9ebc41092ebd09e93968451"
TEMPLATE_SHA256 = "0033115324632f3eb27f5a16f7825d077974efd12fc3de20b8deb0e4a9771c6b"
MAX_ARCHIVE = 8 * 1024 * 1024
MAX_DATA = 32 * 1024 * 1024
FAILURE_MARKER = b"HOYADB_POD_REPORTER_INCOMPLETE\n"


def require(value, problem):
    if not value:
        raise ValueError(problem)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def json_bytes(raw):
    def finite(value):
        number = float(value)
        require(math.isfinite(number), "nonfinite JSON value")
        return number

    def invalid(_value):
        raise ValueError("nonfinite JSON value")

    return json.loads(raw, object_pairs_hook=unique, parse_float=finite, parse_constant=invalid)


def file_record(path, limit=16 * 1024 * 1024):
    """One stable, canonical, nofollow regular-file read; no evaluation."""
    path = Path(path)
    require(path.is_absolute() and path.resolve(strict=True) == path, "noncanonical input")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        before = os.fstat(descriptor)
        require(stat.S_ISREG(before.st_mode) and before.st_size <= limit, "input type or size")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(limit + 1)
        after = os.fstat(descriptor)
        current = path.lstat()
        fields = lambda value: (value.st_dev, value.st_ino, value.st_size,
                                value.st_mtime_ns, value.st_mode)
        require(fields(before) == fields(after) == fields(current)
                and len(raw) == before.st_size, "input changed during read")
        return {"bytes": len(raw), "sha256": sha(raw)}, raw
    finally:
        os.close(descriptor)


def archive_files(raw, max_bytes=MAX_DATA):
    """Validate the entire bounded TAR before returning any member bytes."""
    result, seen, directories = {}, set(), set()
    total = 0
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for member in archive:
            name = member.name
            path = PurePosixPath(name)
            require(name and not path.is_absolute() and ".." not in path.parts
                    and "\\" not in name and "\0" not in name
                    and path.as_posix() == name.rstrip("/")
                    and name not in seen and len(seen) < 10000, "unsafe TAR name")
            seen.add(name)
            require(member.isfile() or member.isdir(), "unsupported TAR member")
            require(not any(str(parent) in result for parent in path.parents), "TAR parent is a file")
            if member.isdir():
                require(name.rstrip("/") not in result, "TAR type collision")
                directories.add(name.rstrip("/"))
                continue
            require(name not in directories
                    and not any(existing.startswith(name + "/") for existing in seen),
                    "TAR file-directory collision")
            total += member.size
            require(0 <= member.size <= 16 * 1024 * 1024 and total <= max_bytes,
                    "TAR byte limit")
            data = archive.extractfile(member).read(member.size + 1)
            require(len(data) == member.size, "TAR member size")
            result[name] = data
    return result


def checked_gem(record, raw, spec):
    require(len(raw) == record["bytes"] and len(raw) <= MAX_ARCHIVE
            and sha(raw) == record["sha256"], "gem archive identity")
    require(sha(spec) == record["gemspec_sha256"] and b"s.extensions =" not in spec,
            "gemspec identity or native build request")
    require(re.fullmatch(r"[A-Za-z0-9_.-]+\.gem", record["filename"]), "gem filename")
    outer = archive_files(raw, max_bytes=MAX_ARCHIVE)
    require("data.tar.gz" in outer and "metadata.gz" in outer
            and set(outer) <= {"metadata.gz", "data.tar.gz", "checksums.yaml.gz",
                               "metadata.gz.sig", "data.tar.gz.sig", "checksums.yaml.gz.sig"},
            "gem envelope")
    return record, archive_files(outer["data.tar.gz"]), spec


def fresh(path):
    path = Path(path)
    require(path.is_absolute() and path.parent.resolve(strict=True) == path.parent
            and not path.exists() and not path.is_symlink(), "fresh owned output required")
    path.mkdir(mode=0o700)
    return path


def write_stage(prepared, out):
    out = fresh(out)
    records = {}
    for record, files, spec in prepared:
        prefix = "gems/" + record["filename"].removesuffix(".gem") + "/"
        staged = {prefix + name: raw for name, raw in files.items()}
        staged["specifications/" + Path(record["gemspec_file"]).name] = spec
        for name, raw in staged.items():
            require(name not in records, "staged gem collision")
            path = out / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(raw)
            records[name] = {"bytes": len(raw), "sha256": sha(raw)}
    return records


def stage_one(record, raw, spec, out):
    return write_stage([checked_gem(record, raw, spec)], out)


def catalog():
    _record, raw = file_record(DATA / "catalog.json")
    require(sha(raw) == CATALOG_SHA256, "portable catalog identity")
    value = json_bytes(raw)
    require(value["format"] == 1 and value["ruby_version"] == "3.4.9"
            and len(value["external_gems"]) == 34 and len(value["target_versions"]) == 44
            and len(value["provider_target_names"]) == 10, "portable catalog scope")
    return value


def acquire_gems(out, opener=urllib.request.urlopen):
    """Only the 34 fixed public archives; no retries or installer dispatch."""
    plan, out, results = catalog(), fresh(out), []
    for gem in plan["external_gems"]:
        url = gem["url"]
        require(url == "https://rubygems.org/gems/" + gem["filename"], "fixed gem URL")
        request = urllib.request.Request(url, headers={"User-Agent": "HoyaDB-public-acceptance"})
        with opener(request, timeout=30) as response:
            require(response.status == 200 and response.geturl() == url, "unexpected gem response")
            raw = response.read(gem["bytes"] + 1)
        with (out / gem["filename"]).open("xb") as stream:
            stream.write(raw)
        require(len(raw) == gem["bytes"] and sha(raw) == gem["sha256"], "downloaded gem identity")
        results.append({"name": gem["name"], "bytes": len(raw), "sha256": sha(raw)})
    return results


def stage_gems(acquisition_root, out):
    plan, prepared = catalog(), []
    for record in plan["external_gems"]:
        _identity, raw = file_record(Path(acquisition_root) / record["filename"], MAX_ARCHIVE)
        _identity, spec = file_record(DATA / record["gemspec_file"])
        prepared.append(checked_gem(record, raw, spec))
    return write_stage(prepared, out)


def render_reporter(path, digest):
    path = Path(path)
    require(path.is_absolute() and re.fullmatch(r"/[A-Za-z0-9_./-]+", str(path))
            and ".." not in path.parts and re.fullmatch(r"[0-9a-f]{64}", digest),
            "reporter input identity")
    _record, raw = file_record(DATA / "pod_reporter.rb.txt")
    require(sha(raw) == TEMPLATE_SHA256, "reviewed reporter template identity")
    source = raw.decode("utf-8")
    require(source.count("__HOYADB_POD_INPUT_PATH__") == 1
            and source.count("__HOYADB_POD_INPUT_SHA256__") == 1, "reporter template tokens")
    source = source.replace("__HOYADB_POD_INPUT_PATH__", str(path))
    source = source.replace("__HOYADB_POD_INPUT_SHA256__", digest)
    source = source.replace("pod_report_entry_paths == [pod_report_input.fetch('gem_home')]",
                            "pod_report_entry_paths == pod_report_input.fetch('gem_paths')")
    require("/private/tmp/hoyadb-" not in source, "nonportable reporter template")
    return source


def read_report(path, data, pod_exit):
    """Classify after the caller has reaped Pod and closed its stderr file."""
    path = Path(path)
    try:
        failure = path.with_name("pod-reporter-failure-local.txt")
        require(not failure.exists() and not failure.is_symlink(), "reporter failure sidefile")
        stderr_record, stderr = file_record(path.with_name("pod-stderr.raw"))
        require(FAILURE_MARKER not in stderr, "reporter failure marker")
        report_record, raw = file_record(path)
        result = rn_ios_pods_report.validate(json_bytes(raw), data, pod_exit=pod_exit)
        require(file_record(path)[0] == report_record
                and file_record(path.with_name("pod-stderr.raw"))[0] == stderr_record
                and not failure.exists() and not failure.is_symlink(), "report observation drift")
        result["report_sha256"] = report_record["sha256"]
        result["stderr_sha256"] = stderr_record["sha256"]
        return result
    except (Exception, KeyboardInterrupt) as error:
        return {"metadata_complete": False, "pod_graph_acceptance": False,
                "platform_acceptance": False, "problems": ["invalid-input-or-report"],
                "error_type": type(error).__name__}


def install_ruby(archive, ruby_root):
    """Inert extraction at the reviewed compiled prefix; never runs Ruby."""
    plan = catalog()
    archive, ruby_root = Path(archive), Path(ruby_root)
    require(str(ruby_root) == plan["ruby_install_prefix"], "fixed Ruby archive prefix")
    archive_record, raw = file_record(archive)
    require(archive_record == plan["ruby_archive"], "Ruby archive identity")
    files, directories, links, seen, total = {}, {}, {}, set(), 0
    with tarfile.open(fileobj=io.BytesIO(raw)) as source:
        for member in source:
            path = PurePosixPath(member.name)
            name = path.as_posix()
            require(name == member.name.rstrip("/") and path.parts[0] == "x64"
                    and not path.is_absolute() and ".." not in path.parts
                    and "\\" not in name and "\0" not in name
                    and name not in seen and len(seen) < 5000, "unsafe Ruby TAR name")
            require(member.mode & ~0o777 == 0, "unsafe Ruby TAR mode")
            seen.add(name)
            relative = str(path.relative_to("x64"))
            if member.isdir():
                directories[relative] = member.mode
            elif member.issym():
                require(relative == "lib/libruby.dylib"
                        and member.linkname == "libruby.3.4.dylib", "unreviewed Ruby TAR link")
                links[relative] = member.linkname
            else:
                require(member.isfile() and relative != ".", "unsupported Ruby TAR member")
                total += member.size
                require(0 <= member.size <= 16 * 1024 * 1024 and total <= 64 * 1024 * 1024,
                        "Ruby TAR byte limit")
                value = source.extractfile(member).read(member.size + 1)
                require(len(value) == member.size, "Ruby TAR member size")
                files[relative] = (value, member.mode)
    require("." in directories and "bin/ruby" in files
            and links == {"lib/libruby.dylib": "libruby.3.4.dylib"}
            and "lib/libruby.3.4.dylib" in files, "Ruby TAR layout")
    for relative in {*files, *directories, *links} - {"."}:
        require(all(str(parent) in directories for parent in PurePosixPath(relative).parents),
                "Ruby TAR parent is not a directory")
    expected_files = {name: {"bytes": len(value), "sha256": sha(value), "mode": mode}
                      for name, (value, mode) in files.items()}

    def integrity():
        require(file_record(archive)[0] == archive_record, "Ruby archive drift")
        require(ruby_root.is_absolute() and not ruby_root.is_symlink()
                and ruby_root.resolve(strict=True) == ruby_root, "Ruby prefix identity")
        actual_files, actual_directories, actual_links = {}, {}, {}
        for parent, child_dirs, children in os.walk(ruby_root, followlinks=False):
            directory = Path(parent)
            relative = str(directory.relative_to(ruby_root))
            actual_directories[relative] = stat.S_IMODE(directory.lstat().st_mode)
            for name in [*child_dirs, *children]:
                path = directory / name
                relative = str(path.relative_to(ruby_root))
                metadata = path.lstat()
                if stat.S_ISLNK(metadata.st_mode):
                    actual_links[relative] = os.readlink(path)
                elif stat.S_ISREG(metadata.st_mode):
                    record, _value = file_record(path)
                    actual_files[relative] = {**record, "mode": stat.S_IMODE(metadata.st_mode)}
                else:
                    require(stat.S_ISDIR(metadata.st_mode), "unsupported Ruby installed member")
        require(actual_files == expected_files and actual_directories == directories
                and actual_links == links, "Ruby installed inventory drift")
        return {"files": len(files), "directories": len(directories), "links": len(links),
                "archive_sha256": archive_record["sha256"], "activation_reviewed": False}

    reused = ruby_root.exists() or ruby_root.is_symlink()
    if not reused:
        fresh(ruby_root)
        for relative in sorted(directories, key=lambda value: len(PurePosixPath(value).parts)):
            if relative != ".":
                (ruby_root / relative).mkdir()
        for relative, (value, mode) in files.items():
            path = ruby_root / relative
            with path.open("xb") as stream:
                stream.write(value)
            path.chmod(mode)
        for relative, target in links.items():
            (ruby_root / relative).symlink_to(target)
        for relative, mode in directories.items():
            (ruby_root / relative).chmod(mode)
    result = integrity()
    return {**result, "reused": reused, "ruby_root": ruby_root, "integrity": integrity}


def prepare(*, ruby_root, acquisition_root, dependency_root, consumer_root, out, ruby_description):
    plan = catalog()
    ruby_root, dependency_root, consumer_root = map(Path, (ruby_root, dependency_root, consumer_root))
    for root in (ruby_root, dependency_root, consumer_root):
        require(root.is_absolute() and root.resolve(strict=True) == root and root.is_dir(),
                "canonical selected tool/source root required")
    require(re.fullmatch(r"ruby 3\.4\.9 \(2026-03-11 revision 76cca827ab\)( \+PRISM)? \[x86_64-darwin24\]",
                         ruby_description), "selected Ruby description")
    require(str(ruby_root) == plan["ruby_install_prefix"], "fixed Ruby archive prefix")
    provider_home = ruby_root / "lib/ruby/gems/3.4.0"
    expected = {}
    for relative, record in plan["expected_provider_files"].items():
        path = ruby_root / relative
        actual, _raw = file_record(path)
        require(actual == record, "hosted Ruby source drift")
        expected[str(path)] = record["sha256"]
    rn_root = dependency_root / "react-native"
    link = consumer_root / "node_modules/react-native"
    require(link.is_symlink() and link.resolve(strict=True) == rn_root
            and rn_root.resolve(strict=True) == rn_root, "exact React Native dependency link")
    rn_files = {}
    for relative, digest in plan["react_native_ruby_files"].items():
        path = rn_root / relative
        record, _raw = file_record(path)
        require(record["sha256"] == digest, "reviewed React Native Ruby source drift")
        rn_files[str(path)] = digest
    out = fresh(out)
    gem_home = out / "gems"
    staged = stage_gems(acquisition_root, gem_home)
    expected.update({str(gem_home / name): row["sha256"] for name, row in staged.items()})
    expected.update(rn_files)
    pod = gem_home / "gems/cocoapods-1.16.2/bin/pod"
    require(str(pod) in expected, "exact CocoaPods dispatcher missing")
    inputs = out / "inputs"
    inputs.mkdir(mode=0o700)
    report_root = out / "pod-install-ordinary"
    report_root.mkdir(mode=0o700)

    def provider_specs(values):
        return {name: {key: str(ruby_root / value) if key != "version" else value
                       for key, value in row.items()} for name, row in values.items()}

    targets = provider_specs(plan["provider_target_specs"])
    for row in plan["external_gems"]:
        targets[row["name"]] = {"version": row["version"],
            "specification_path": str(gem_home / "specifications" / Path(row["gemspec_file"]).name),
            "gem_directory": str(gem_home / "gems" / row["filename"].removesuffix(".gem"))}
    identities = {"target_specs": targets, "stdlib_specs": provider_specs(plan["stdlib_specs"]),
        "bootstrap_specs": provider_specs(plan["bootstrap_specs"]),
        "builtin_features": plan["builtin_features"], "reporter_only_additions": plan["reporter_only_additions"]}
    aliases = {str(link / "sdks/hermes-engine/hermes-utils.rb"):
               str(rn_root / "sdks/hermes-engine/hermes-utils.rb")}

    def write_json(name, value):
        path = inputs / name
        raw = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
        with path.open("xb") as stream:
            stream.write(raw)
        return {"path": str(path), "sha256": sha(raw)}

    base = write_json("metadata-observation-input.json", {"expected_files": expected})
    ids = write_json("reviewed-identities.json", identities)
    rn = write_json("rn-source-catalog.json", {"schema": "hoyadb.pod.rn-source-catalog/1",
        "expected_files": rn_files, "feature_aliases": aliases})
    bundled = write_json("bundled-ruby-source-catalog.json", {
        "schema": "hoyadb.pod.bundled-ruby-source-catalog/1", "expected_files": {},
        "bundled_specs": provider_specs(plan["additional_specs"])})
    reporter = inputs / "pod-observer.rb"
    gem_paths = [str(gem_home), str(provider_home)]
    config = {"purpose": rn_ios_pods_report.PURPOSE, "ruby_path": str(ruby_root / "bin/ruby"),
        "ruby_description": ruby_description, "reporter_path": str(reporter),
        "gem_home": str(gem_home), "gem_paths": gem_paths,
        "baseline_files": {base["path"]: base["sha256"], ids["path"]: ids["sha256"]},
        "baseline_packet": str(inputs), "additional_source_catalog": rn,
        "additional_ruby_catalog": bundled, "output_parent": str(out),
        "report_basename": "pod-loaded-source-raw.json"}
    config_record = write_json("inputs.json", config)
    reporter_source = render_reporter(Path(config_record["path"]), config_record["sha256"])
    with reporter.open("x") as stream:
        stream.write(reporter_source)
    generated = {str(path): file_record(path)[0]["sha256"] for path in inputs.iterdir()}
    plugins = {str(gem_home / "gems" / (name + "-" + version) / "lib/cocoapods_plugin.rb"):
               expected[str(gem_home / "gems" / (name + "-" + version) / "lib/cocoapods_plugin.rb")]
               for name, version in plan["expected_plugin_gems"].items()}
    data = {"_identities": identities, "expected_files": expected,
        "expected_plugins": plugins, "expected_plugin_gems": plan["expected_plugin_gems"],
        "additional_specs": provider_specs(plan["additional_specs"]), "feature_aliases": aliases,
        "ruby_path": config["ruby_path"], "ruby_description": ruby_description,
        "gem_home": str(gem_home), "gem_paths": gem_paths,
        "input_sha256": config_record["sha256"], "identities_sha256": ids["sha256"],
        "reporter_path": str(reporter), "reporter_sha256": generated[str(reporter)]}

    def integrity():
        for path, digest in {**expected, **generated}.items():
            record, _raw = file_record(path)
            require(record["sha256"] == digest, "Pod source/input drift")
        require(link.is_symlink() and link.resolve(strict=True) == rn_root, "React Native link drift")
        return {"source_files": len(expected), "generated_inputs": len(generated),
                "platform_acceptance": False}

    integrity()
    return {"argv": [config["ruby_path"], "--disable-gems", "-r", str(reporter), str(pod), "install", "--no-repo-update"],
        "environment_additions": {"GEM_HOME": str(gem_home), "GEM_PATH": ":".join(gem_paths),
            "HOYADB_POD_REPORT_OUT": str(report_root), "CP_HOME_DIR": str(out / "cp-home"),
            "CP_CACHE_DIR": str(out / "cp-cache"), "COCOAPODS_DISABLE_STATS": "true"},
        "report_path": report_root / config["report_basename"], "report_root": report_root,
        "data": data, "integrity": integrity,
        "read_only_roots": [ruby_root, gem_home, dependency_root, inputs],
        "native_provider_review_required": True, "platform_acceptance": False}
