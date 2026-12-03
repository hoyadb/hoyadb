"""Prepare only the public packed GeneralConsumer and local Swift provider."""
import base64
import copy
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import stat
import tarfile
import zipfile

from rn_ios_process import record, require

FIXTURE = Path('packages/react-native/Examples/GeneralConsumer')
DATA = Path(__file__).with_name('rn_ios_npm')
NATIVE_SHA = '465a05beeb8d7fb85c971b024f2f78f36bfe28fe8a6b2ea111be18f174c6a140'
RN_SHA = '849ed876a889559ffb2400479962c2cb8614fcda3bd7d2a6645fe26339a8e679'
DERIVED_INFO_SHA = '9354ed2fa74a6f430be7e3589a570917deb3440769a06b304a78e83dc9d83984'


def fresh(path):
    require(path.is_absolute() and path.parent.resolve(strict=True) == path.parent
            and not path.exists() and not path.is_symlink(), 'fresh canonical output')
    path.mkdir(mode=0o700)
    return path


def unzip(raw, out):
    """Validate complete ZIP paths, types, sizes and CRCs before any write."""
    files, seen, directories, total = {}, set(), set(), 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for member in archive.infolist():
            name = member.filename.rstrip('/')
            path = PurePosixPath(name)
            mode = member.external_attr >> 16
            require(name and path.as_posix() == name and not path.is_absolute()
                    and '..' not in path.parts and '\\' not in name and '\0' not in name
                    and path.parts[0] == 'HoyaNative.xcframework'
                    and name not in seen and len(seen) < 1000, 'unsafe ZIP path')
            seen.add(name)
            require(not any(str(parent) in files for parent in path.parents), 'ZIP file parent')
            require(stat.S_IFMT(mode) in (0, stat.S_IFDIR, stat.S_IFREG), 'ZIP special member')
            require(member.is_dir() == stat.S_ISDIR(mode) or stat.S_IFMT(mode) == 0
                    or (not member.is_dir() and stat.S_ISREG(mode)), 'ZIP member type')
            if member.is_dir():
                require(name not in files, 'ZIP type collision')
                directories.add(name)
            else:
                require(name not in directories and not any(existing.startswith(name + '/') for existing in seen), 'ZIP file collision')
                total += member.file_size
                require(0 <= member.file_size <= 256 * 1024**2 and total <= 512 * 1024**2, 'ZIP size')
                value = archive.read(member)
                require(len(value) == member.file_size, 'ZIP member size')
                files[name] = (value, 0o755 if mode & 0o111 else 0o644)
    require(bool(files), 'empty native ZIP')
    fresh(out)
    for name in sorted(directories): (out / name).mkdir(parents=True, exist_ok=True)
    for name, (value, mode) in files.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream: stream.write(value)
        target.chmod(mode)


def copy_tree(source, out):
    fresh(out)
    for path in sorted(source.rglob('*')):
        require(not path.is_symlink(), 'source link')
        target = out / path.relative_to(source)
        if path.is_dir(): target.mkdir()
        else:
            identity = record(path)
            raw = path.read_bytes()
            require(record(path) == identity and hashlib.sha256(raw).hexdigest() == identity['sha256'], 'source read drift')
            target.write_bytes(raw)


def derived_info(raw):
    info = plistlib.loads(raw)
    require('RCTNewArchEnabled' not in info, 'unexpected derived config')
    info['RCTNewArchEnabled'] = True
    return plistlib.dumps(info)


def package_inputs(archives, app):
    """The fixed 477-node graph plus only the three exact packed SDK nodes."""
    require(set(archives) == {'@hoyadb/client', '@hoyadb/react-native', '@hoyadb/testing'}, 'packed package set')
    manifest = json.loads((DATA / 'package.json').read_bytes())
    lock = json.loads((DATA / 'package-lock.json').read_bytes())
    manifest['codegenConfig'] = {'name': 'HoyaConsumerSpec', 'type': 'modules', 'jsSrcsDir': 'src',
        'android': {'javaPackageName': 'dev.hoyadb.consumer'},
        'ios': {'modules': {'HoyaConsumerControl': {'className': 'HoyaConsumerModule'}}}}
    for name, path in archives.items():
        manifest['dependencies'][name] = 'file:' + str(path)
        raw = path.read_bytes()
        row = {'version': '0.1.0', 'resolved': 'file:' + os.path.relpath(path, app),
               'integrity': 'sha512-' + base64.b64encode(hashlib.sha512(raw).digest()).decode(), 'license': 'MIT'}
        if name == '@hoyadb/react-native':
            row['peerDependencies'] = {'@hoyadb/client': '0.1.0', 'react': '19.2.3', 'react-native': '0.86.3'}
        if name == '@hoyadb/testing': row['dependencies'] = {'@hoyadb/client': '0.1.0'}
        lock['packages']['node_modules/' + name] = row
    lock['packages']['']['dependencies'] = copy.deepcopy(manifest['dependencies'])
    return manifest, lock


def check_lock(app, expected):
    actual = json.loads((app / 'package-lock.json').read_bytes())
    require(actual == expected, 'consumer lock graph differs')
    return {'packages': len(actual['packages']) - 1, 'candidate_packages': 3}


def bind_generated_lock(pins, app, expected):
    check_lock(app, expected)
    path = app / 'package-lock.json'
    pins[str(path)] = record(path)


def packed_files(raw):
    # The exact RN tarball contains a reviewed 61 MB static library. Gem
    # envelope limits are intentionally smaller and are not changed here.
    files, seen, directories, total = {}, set(), set(), 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            name = path.as_posix()
            require(name == member.name.rstrip('/') and not path.is_absolute()
                    and path.parts[0] == 'package' and '..' not in path.parts
                    and '\\' not in name and '\0' not in name
                    and name not in seen and len(seen) < 1000, 'packed SDK path')
            seen.add(name)
            require(member.isfile() or member.isdir(), 'packed SDK special member')
            require(not any(str(parent) in files for parent in path.parents), 'packed SDK file parent')
            if member.isdir():
                require(name not in files, 'packed SDK type collision');directories.add(name)
            else:
                require(name not in directories and not any(existing.startswith(name + '/') for existing in seen), 'packed SDK file collision')
                total += member.size
                require(0 <= member.size <= 128 * 1024**2 and total <= 192 * 1024**2, 'packed SDK byte limit')
                value = archive.extractfile(member).read(member.size + 1)
                require(len(value) == member.size, 'packed SDK member size');files[name] = value
    require(bool(files), 'empty packed SDK')
    return files


def link_dependencies(source, out):
    links = []
    for path in sorted(source.iterdir()):
        if path.name == '.package-lock.json': continue
        require(path.is_dir() and not path.is_symlink() and path.resolve(strict=True) == path,
                'dependency root type')
        destination = out / path.name
        destination.symlink_to(path)
        links.append(destination)
    return links


def prepare(source, native, javascript, dependency_root, out):
    """Data-only preparation. No package installer, hook or Ruby is invoked."""
    import rn_ios
    fresh(out)
    app, swift = out / 'app', out / 'swift'
    copy_tree(source / FIXTURE, app)
    fresh(swift)
    (swift / 'Package.swift').write_bytes((source / 'bindings/swift/Package.swift').read_bytes())
    for name in ['Sources', 'Tests']: copy_tree(source / 'bindings/swift' / name, swift / name)
    native_zip = native / 'native/HoyaNative.xcframework.zip'
    require(record(native_zip)['sha256'] == NATIVE_SHA, 'native archive identity')
    raw = native_zip.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == NATIVE_SHA, 'native archive read drift')
    unzip(raw, swift / 'Artifacts')
    derived = derived_info((app / 'ios/Info.plist').read_bytes())
    require(hashlib.sha256(derived).hexdigest() == DERIVED_INFO_SHA, 'derived Info.plist identity')
    (app / 'ios/Info.plist').write_bytes(derived)
    modules = fresh(app / 'node_modules')
    links = link_dependencies(dependency_root, modules)
    archives = {'@hoyadb/client': javascript / 'hoyadb-client-0.1.0.tgz',
                '@hoyadb/react-native': native / 'npm/hoyadb-react-native-0.1.0.tgz',
                '@hoyadb/testing': javascript / 'hoyadb-testing-0.1.0.tgz'}
    expected = {'@hoyadb/client': rn_ios.JAVASCRIPT['hoyadb-client-0.1.0.tgz'],
                '@hoyadb/react-native': RN_SHA, '@hoyadb/testing': rn_ios.JAVASCRIPT['hoyadb-testing-0.1.0.tgz']}
    (modules / '@hoyadb').mkdir(exist_ok=True)
    for name, archive in archives.items():
        require(record(archive)['sha256'] == expected[name], 'packed SDK identity')
        raw_archive = archive.read_bytes()
        require(hashlib.sha256(raw_archive).hexdigest() == expected[name], 'packed SDK read drift')
        files = packed_files(raw_archive)
        target = fresh(modules / name)
        for key, raw in files.items():
            require(key.startswith('package/'), 'SDK archive container')
            destination = target / key.removeprefix('package/')
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open('xb') as stream: stream.write(raw)
    manifest, lock = package_inputs(archives, app)
    for name, value in [('package.json', manifest), ('package-lock.json', lock)]:
        (app / name).write_text(json.dumps(value, indent=2) + '\n')
    fixed = {str(p): record(p) for p in app.iterdir() if p.is_file() and p.name != 'package-lock.json'}
    # Exactly prepared input files. Generated ios/Pods/project outputs are bound
    # separately after successful ordinary installation, never silently enrolled.
    for root in [app / 'android', app / 'ios', app / 'src', swift,
                 *[modules / name for name in archives]]:
        for path in root.rglob('*'):
            require(not path.is_symlink(), 'prepared source link')
            if path.is_file(): fixed[str(path)] = record(path)
    baseline_links = {str(p): str(p.resolve(strict=True)) for p in links}
    module_names = {str(p.relative_to(modules)) for p in modules.rglob('*')}

    def integrity():
        # npm's ordinary lock-only command may normalize serialization. The
        # exact graph is checked before/after; its generated bytes are bound
        # immediately afterward and remain immutable for all payload phases.
        check_lock(app, lock)
        require({path: record(path) for path in fixed} == fixed, 'consumer source drift')
        require({str(p.relative_to(modules)) for p in modules.rglob('*')} == module_names, 'consumer module namespace drift')
        require(all(Path(path).is_symlink() and str(Path(path).resolve(strict=True)) == value
                    for path, value in baseline_links.items()), 'consumer dependency link drift')
        return {'source_files': len(fixed), 'dependency_links': len(links),
                'source_sha256': hashlib.sha256(json.dumps(fixed, sort_keys=True).encode()).hexdigest()}

    return {'app': app, 'swift': swift, 'archives': archives, 'expected_lock': lock,
            'integrity': integrity, 'bind_lock': lambda: bind_generated_lock(fixed, app, lock),
            'derived_info_sha256': DERIVED_INFO_SHA}
