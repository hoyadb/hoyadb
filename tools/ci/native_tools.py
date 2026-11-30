"""Install the exact reviewed Kotlin compiler/runtime inputs; execute no tools."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def download(url):
    with urlopen(Request(url, headers={'User-Agent': 'HoyaDB-release-tools'}), timeout=60) as response:
        return response.read()


def checked_download(item, fetch):
    if not item['url'].startswith('https://') or not re.fullmatch(r'[0-9a-f]{64}', item['sha256']):
        raise ValueError('reviewed HTTPS URL and SHA256 are required')
    data = fetch(item['url'])
    if hashlib.sha256(data).hexdigest() != item['sha256']:
        raise ValueError('download digest mismatch: ' + item['url'])
    return data


def safe_relative(name):
    path = PurePosixPath(name)
    if not name or not path.parts or path.is_absolute() or '..' in path.parts or '\\' in name:
        raise ValueError('unsafe compiler archive entry: ' + name)
    return path


def install_kotlin(review, destination, fetch=download):
    destination = Path(destination).absolute()
    if (destination.exists() or destination.is_symlink() or not destination.parent.is_dir()
            or destination.parent != destination.parent.resolve() or '\n' in str(destination)):
        raise ValueError('a fresh output in an existing canonical directory is required')
    data = checked_download(review['compiler_archive'], fetch)
    with tempfile.TemporaryDirectory(prefix='.' + destination.name + '-', dir=destination.parent) as directory:
        staging = Path(directory)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set()
            for entry in archive.infolist():
                path = safe_relative(entry.filename)
                if path.parts[0] != 'kotlinc' or stat.S_ISLNK(entry.external_attr >> 16) or path in names:
                    raise ValueError('unsafe compiler archive entry: ' + entry.filename)
                names.add(path)
            for entry in archive.infolist():
                archive.extract(entry, staging)
                target = staging / entry.filename
                if target.is_file() and (entry.external_attr >> 16) & 0o111:
                    target.chmod(0o755)
        closure = review['installed_tool_closure']
        if not isinstance(closure, dict) or not closure:
            raise ValueError('reviewed compiler closure is missing')
        for name, expected in closure.items():
            path = staging / 'kotlinc' / safe_relative(name)
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError('compiler closure mismatch: ' + name)
        runtime = staging / 'runtime'
        runtime.mkdir()
        for artifact in review['runtime_artifacts']:
            name = Path(artifact['path']).name
            if not name or (runtime / name).exists():
                raise ValueError('duplicate or missing runtime archive name')
            (runtime / name).write_bytes(checked_download(artifact, fetch))
            if 'pom' in artifact:
                (runtime / Path(name).with_suffix('.pom')).write_bytes(checked_download(artifact['pom'], fetch))
        (staging / 'reviewed-inputs.json').write_text(json.dumps(review, indent=2) + '\n')
        if destination.exists() or destination.is_symlink():
            raise ValueError('a fresh output is required')
        staging.rename(destination)
    return {'kotlin_home': destination / 'kotlinc', 'runtime_directory': destination / 'runtime'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review', type=Path, default=ROOT / 'bindings/android/toolchain-review.json')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--github-env', type=Path)
    args = parser.parse_args()
    try:
        review_bytes = args.review.read_bytes()
        result = install_kotlin(json.loads(review_bytes), args.out)
        (args.out / 'TOOLCHAIN_REVIEW_SHA256').write_text(hashlib.sha256(review_bytes).hexdigest() + '\n')
        if args.github_env:
            with args.github_env.open('a') as output:
                output.write('HOYADB_KOTLIN_HOME=' + str(result['kotlin_home']) + '\n')
                output.write('HOYADB_KOTLIN_RUNTIME_DIR=' + str(result['runtime_directory']) + '\n')
        print('Installed reviewed Kotlin compiler and runtime archives:', args.out)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        parser.exit(1, f'Tool installation rejected: {error}\n')


if __name__ == '__main__':
    main()
