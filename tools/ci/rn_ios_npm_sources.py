"""Read-only package-source verification. Never installs or executes a payload."""
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import stat
import tarfile


def digest_file(path):
    value=hashlib.sha256();size=0
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            value.update(block);size+=len(block)
    return {'bytes':size,'sha256':value.hexdigest()}


def safe_relative(name):
    if not isinstance(name,str) or not name or '\\' in name:
        raise ValueError('invalid member path')
    parts=name.split('/')
    if any(part in ('','.','..') for part in parts) or PurePosixPath(name).is_absolute():
        raise ValueError('invalid member path')
    return parts


def archive_files(data, *, reviewed_duplicates=None):
    """Npm strips the one archive container component; no extraction occurs."""
    result={};seen=set();prefix=None;types={};observed_names={}
    reviewed_duplicates={} if reviewed_duplicates is None else reviewed_duplicates
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
        for member in archive:
            name=member.name.removesuffix('/') if member.isdir() else member.name
            parts=safe_relative('/'.join(part for index,part in enumerate(name.split('/')) if not(index and part=='.')))
            if prefix is None:prefix=parts[0]
            if parts[0]!=prefix or (not member.isdir() and len(parts)<2):
                raise ValueError('archive container mismatch')
            relative='/'.join(parts[1:])
            if ((relative in seen and relative not in reviewed_duplicates)
                    or (relative in reviewed_duplicates and not member.isfile())
                    or not(member.isfile() or member.isdir())):
                raise ValueError('duplicate or special member')
            observed_names.setdefault(relative,[]).append(member.name)
            seen.add(relative);types[relative]='file' if member.isfile() else 'directory'
            if member.isfile():
                stream=archive.extractfile(member)
                if stream is None:raise ValueError('unreadable archive member')
                digest=hashlib.sha256();size=0
                with stream:
                    for block in iter(lambda:stream.read(1024*1024),b''):
                        digest.update(block);size+=len(block)
                if size!=member.size:raise ValueError('short archive member')
                record={'bytes':size,'sha256':digest.hexdigest()}
                if relative in reviewed_duplicates and record!={key:reviewed_duplicates[relative][key] for key in ('bytes','sha256')}:
                    raise ValueError('reviewed duplicate bytes mismatch')
                result[relative]=record
    for relative,review in reviewed_duplicates.items():
        if observed_names.get(relative)!=review['names']:
            raise ValueError('reviewed duplicate names or count mismatch')
    if not result:raise ValueError('empty source archive')
    for relative in types:
        for ancestor in PurePosixPath(relative).parents:
            if types.get(ancestor.as_posix())=='file':
                raise ValueError('member below file')
    return result


def check_files(root, expected, *, ignored_roots=(), expected_links=None):
    """Exact file bytes/set, with explicit separately checked subtree exclusions."""
    root=Path(root);expected_links={} if expected_links is None else expected_links
    if root.resolve(strict=True)!=root or root.is_symlink() or not root.is_dir():
        raise ValueError('noncanonical source root')
    for name in [*expected,*ignored_roots,*expected_links]:safe_relative(name)
    actual={};links={}
    for directory,dirs,files in os.walk(root,followlinks=False):
        for name in list(dirs):
            path=Path(directory)/name;relative=path.relative_to(root).as_posix()
            if path.is_symlink():raise ValueError('linked source directory')
            if relative in ignored_roots:dirs.remove(name)
        for name in files:
            path=Path(directory)/name;relative=path.relative_to(root).as_posix();mode=path.lstat().st_mode
            if stat.S_ISLNK(mode):
                links[relative]=os.readlink(path)
            elif stat.S_ISREG(mode):
                actual[relative]=digest_file(path)
            else:raise ValueError('special source file')
    if actual!=expected or links!=expected_links:raise ValueError('installed source mismatch')
    return True
