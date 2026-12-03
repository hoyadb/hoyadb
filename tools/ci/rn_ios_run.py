"""Fixed hosted ordinary consumer recipe; no import-time activation.

All raw invocations, reports, maps and child logs stay job-local. The only
public receipt is constructed by public_result(), never a directory upload.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import time

import rn_ios
import rn_ios_consumer as consumer
import rn_ios_graph
import rn_ios_host
import rn_ios_host_tools as host_tools
import rn_ios_npm as npm
import rn_ios_npm_installed as installed
import rn_ios_pods as pods
from rn_ios_process import cleanup, record, require, run_phase, write

XCODE = host_tools.XCODE
RUBY = Path('/Users/runner/hostedtoolcache/Ruby/3.4.9/x64')
HERMESC_SHA = '39abc9f6c958f20a16e89916db722a4ec94e1d4a008116c1b837cf35698df154'
PROVIDER_SHA = {'gmp':'31b41d0359fce1c234dcca3104ea937637a56734592f1bd4d51fb14ee25fd30b',
 'yaml':'4ed34ffedb8607a6115207f667979bb3375a819a9f44af6ac7c4c1c5b43cfb17',
 'crypto':'e678f48d942d8cba13cc7544cdbdb053ca190d4c9b378efaaaa4445db289559d',
 'ssl':'48d029437f0131a8dd66a4512f0c0d42cc16890cc9a27aae5f151af0c2c74973'}
ARTIFACT_SHA = {15679462634:'b87fb0b39ce2d3dbc68b73b398cc06f7fbe575ee877f6361aa39cd3cf14f1e5d',
 15678400173:'6b19f2429b89fc00152018d104af39e2d2bc2a453228c9817c839323a8d7fde6'}
METADATA = {
 '/System/Library/CoreServices/SystemVersion.plist':'1639fce90a27e9cb5e160a81b3d329cfba74d676439cb6349531426fd45b9f75',
 '/Applications/Xcode_26.5.app/Contents/version.plist':'14fe47aa50107e5eebb39f6e93acb96c2c81dc39ed9bd51ad1edbcc71488b91f',
 '/Applications/Xcode_26.5.app/Contents/Developer/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator26.5.sdk/SDKSettings.json':'038a8a5fb9ac4ba60db102748ed117bf674cf64545cce8092eec0c6c44048adc'}
CONTAINERS = {
 'reactnative-core-0.86.3-debug.tar.gz': ('https://repo.maven.apache.org/maven2/com/facebook/react/react-native-artifacts/0.86.3/react-native-artifacts-0.86.3-reactnative-core-debug.tar.gz',98779707,'95283572f0d46919c8e208811d7470eca174d47b6152505f205d805867f99e1f','81d9f8430808196fb609ee88e976b8bd03a720692d2028b779ff1d9991d0109cfa812103854b52f88741f3d00f4d6f6f0ccc822548c208630f5295a0fc843d8e'),
 'reactnative-dependencies-0.86.3-debug.tar.gz': ('https://repo.maven.apache.org/maven2/com/facebook/react/react-native-artifacts/0.86.3/react-native-artifacts-0.86.3-reactnative-dependencies-debug.tar.gz',18746275,'fa019419384f6f859655fec80b2d20736bb0441bb911cb1944b91719322ae512','a3b29060d3c2e6d893754a6aa0021ae3a98cfa3b8bebdd9cb6edd0ad871c0ba5f44e5112b6c103fce75fef86af2e23b568c3ade8560657277565d83e04c5feaa'),
 'hermes-ios-250829098.0.17-debug.tar.gz': ('https://repo.maven.apache.org/maven2/com/facebook/hermes/hermes-ios/250829098.0.17/hermes-ios-250829098.0.17-hermes-ios-debug.tar.gz',32748118,'01ff9328903b2d8e4184b6efd9003eb33959ba1c1913c13258fefc42e16c20c2','4b95eb7d29b49f7a9c18050953986e6f25eb8391d83961283d7b2b27e6f8f5c4b2fc787d3248805c11f814d994495d13ffd8550ce55124e6088acbeb798877b1')}


def environment(out, node, ruby):
    require(os.environ.get('HOME'), 'unchanged HOME required')
    return {'HOME':os.environ['HOME'], 'TMPDIR':str(out / 'tmp'), 'LANG':'en_US.UTF-8', 'LC_ALL':'en_US.UTF-8',
      'PATH':':'.join(map(str,[node.parent,ruby / 'bin',XCODE / 'usr/bin',Path('/usr/bin'),Path('/bin'),Path('/usr/sbin'),Path('/sbin')])),
      'DEVELOPER_DIR':str(XCODE), 'RCT_NO_LAUNCH_PACKAGER':'1'}


def configure_openssl(env, config, pins):
    # Ruby's openssl extension uses OpenSSL's ordinary initialization. Keep
    # that configuration within the reviewed local-input operation boundary.
    require(not any(key.startswith('OPENSSL_') for key in env), 'inherited OpenSSL setting')
    path=config/'openssl-empty.cnf'
    with path.open('xb') as stream:stream.write(b'')
    pins[str(path)]=record(path)
    env['OPENSSL_CONF']=str(path)


def literal(path):
    text = str(path)
    require(re.fullmatch('/[A-Za-z0-9_./-]+', text) and '..' not in Path(text).parts, 'literal profile path')
    return '"' + text + '"'


def profile(executables, writes, home, ruby, *, xcode=False):
    permitted = ['(literal '+literal(path)+')' for path in executables]
    if xcode: permitted.append('(subpath '+literal(XCODE)+')')
    value = '(version 1)(allow default)(deny network*)'
    value += '(deny process-exec (require-not (require-any '+''.join(permitted)+')))'
    value += '(deny file-write* (require-all '+''.join('(require-not (subpath '+literal(path)+'))' for path in [*writes,Path('/dev')])+'))'
    value += '(deny file-read* '+''.join('(subpath '+literal(home / path)+')' for path in ['.bundle','.cocoapods','.config/gem','.gem'])
    value += ''.join('(literal '+literal(path)+')' for path in [home/'.gemrc',Path('/etc/gemrc'),Path('/private/etc/gemrc'),ruby/'etc/gemrc',home/'.netrc',home/'.curlrc'])+')'
    return value


def default_temp():
    # Darwin's public confstr _CS_DARWIN_USER_TEMP_DIR; TMPDIR does not route
    # Foundation itemReplacementDirectory. Never overwrite HOME or CF home.
    raw = os.confstr(65537)
    require(type(raw) is str and raw.startswith('/var/folders/'), 'Darwin default temp unavailable')
    path = Path(raw).resolve(strict=True)
    require(path.is_relative_to('/private/var/folders') and path.name == 'T'
            and path.stat().st_uid == os.getuid() and path.is_dir(), 'owned Darwin temp required')
    return path


def cache_boundary(home):
    temp = default_temp()
    root = home / 'Library/Caches/org.swift.swiftpm'
    manifest = root / 'manifests'
    require(not root.is_symlink() and not manifest.is_symlink(), 'SwiftPM cache link')
    if manifest.exists(): require(manifest.is_dir() and not list(manifest.iterdir()), 'prior manifest cache')
    else: manifest.mkdir(parents=True, mode=0o700)
    require(manifest.resolve(strict=True) == manifest and manifest.stat().st_uid == os.getuid(), 'owned manifest cache required')
    return {'default_temp':temp, 'manifest_cache':manifest}


def same_tools(expected, observed):
    require(expected.get('tools_complete') is True and observed.get('tools_complete') is True
            and expected['tools'] == observed['tools'], 'reviewed host tools differ')
    return True


def reviewed_setup_compatibility(reviewed):
    disposition = host_tools.setup_compatibility(reviewed.get('simulator_setup', {}), reviewed)
    require(disposition == 'version-match' or
      (disposition == 'compatibility-test-authorized' and
       reviewed.get('simulator_compatibility') == host_tools.COMPATIBILITY_TEST_AUTHORIZATION),
      'reviewed simulator compatibility missing')
    return disposition


def same_setup(expected, observed, reviewed_tools=None):
    require(expected == observed, 'reviewed CoreSimulator metadata differs')
    if expected.get('installed_version_matches_wrapper') is not True:
        require(reviewed_tools is not None and reviewed_tools.get('simulator_setup') == expected
          and reviewed_setup_compatibility(reviewed_tools) == 'compatibility-test-authorized',
          'reviewed CoreSimulator compatibility missing')
    return True


def check_downloads(rows):
    require(type(rows) is list and len(rows)==2 and {row.get('id') for row in rows}==set(ARTIFACT_SHA),'fixed candidate artifact IDs')
    for row in rows:
        require(type(row['id']) is int and row.get('expired') is False
          and row.get('digest')=='sha256:'+ARTIFACT_SHA[row['id']]
          and row.get('workflow_run',{}).get('id')==rn_ios.CANDIDATE_RUN
          and row['workflow_run'].get('head_sha')==rn_ios.CANDIDATE_COMMIT,'candidate artifact API identity')
    return True


def providers():
    observed = rn_ios_host.observe_providers()
    require(observed['observation_complete'] is True and set(observed['providers']) == set(PROVIDER_SHA), 'provider closure incomplete')
    require(all(row.get('present') is True and row.get('sha256') == PROVIDER_SHA[label]
                and row.get('unclassified_import_count') == 0 for label,row in observed['providers'].items()), 'provider identity differs')
    return rn_ios_host.sanitize(observed)


def check_packaged_bundle(staged, packaged):
    require(record(staged) == record(packaged), 'packaged bytecode differs')
    return True


DIAGNOSTIC_STAGES = {'candidate-verification', 'tool-verification', 'npm-acquisition',
    'npm-staging', 'npm-source-verification', 'ruby-acquisition', 'ruby-installation',
    'gem-acquisition', 'native-containers-acquisition', 'consumer-preparation',
    'ruby-description', 'pod-preparation', 'local-configuration', 'consumer-lock',
    'git-init', 'git-add', 'git-commit', 'project', 'pod-eperm', 'pod', 'graph',
    'native-input-verification', 'metro', 'hermes', 'maps', 'xcode', 'runtime'}


def public_diagnostic(value):
    result = {'stage': value.get('stage') if value.get('stage') in DIAGNOSTIC_STAGES else 'unknown'}
    status = value.get('http_status')
    if type(status) is int and 100 <= status <= 599:
        result['http_status'] = status
    return result


def failure_diagnostic(error, stage):
    from urllib.error import HTTPError
    value = {'stage': stage}
    if isinstance(error, HTTPError):
        value['http_status'] = error.code
    return public_diagnostic(value)


DIAGNOSTIC_ERRORS = {'ValueError', 'RuntimeError', 'OSError', 'FileNotFoundError',
    'PermissionError', 'HTTPError', 'URLError', 'TimeoutExpired', 'CalledProcessError',
    'KeyboardInterrupt', 'SystemExit', 'TypeError', 'KeyError', 'AttributeError',
    'UnicodeDecodeError', 'JSONDecodeError'}


XCODE_SCAN_LIMIT = 1024 * 1024
XCODE_FAMILIES = {
    'permission-denied': rb'permission denied|operation not permitted',
    'package-resolution-failure': rb'could not resolve package dependencies|package resolution failed|failed to resolve package dependencies',
    'sandbox-apply-failure': rb'sandbox_apply:[^\r\n]*Operation not permitted',
    'helper-communication-failure': rb'Error communicating with helper application',
    'process-launch-failure': rb'error while executing\s+[`\x22\x27]|could not find executable for\s+\x27|\bposix_spawnp?(?:\s+(?:failed|error)\b|\s*:)',
    'manifest-compilation-failure': rb'\binvalid manifest \(compiled with:|\bmanifest compilation failed with exit status\b',
    'manifest-evaluation-failure': rb'\binvalid manifest \(evaluation failed\)',
    'logstore-manifest': rb'LogStoreManifest\.plist',
    'manifest-loading': rb'ManifestLoading',
    'Foundation-replacement-temp': rb'itemReplacementDirectory|replacementDirectoryForURL|NSItemReplacementDirectory|TemporaryItems'}
XCODE_COMPONENTS = ('LogStoreManifest.plist','ManifestLoading','TemporaryItems','org.swift.swiftpm')
# Source declarations are pinned in rn_ios_xcode_probe/swiftpm-path-sources.json.
# These are log mentions, not executable identities or permission grants.
XCODE_HELPERS = {'helper-xcrun': ('xcrun', '/usr/bin/xcrun'),
    'helper-sandbox-exec': ('sandbox-exec', '/usr/bin/sandbox-exec'),
    **{'helper-' + name: (name, str(XCODE / 'Toolchains/XcodeDefault.xctoolchain/usr/bin' / name))
       for name in ['swiftc', 'swift-frontend', 'clang']}}


def public_xcode_stream(value):
    """Fixed scalar facts only; malformed identity means unobserved, not empty."""
    value = value if type(value) is dict else {}
    result = {'status':'unknown','classification':'unknown','bytes':None,'sha256':None,
              'scanned_bytes':None,'truncated':None,'codes_truncated':None,'error_type':None}
    for label in [*XCODE_FAMILIES,*XCODE_COMPONENTS,*XCODE_HELPERS]:result[label] = None
    for domain in ['cocoa','posix']:
        for index in range(4):result[domain+'_code_'+str(index)] = None
    error = value.get('error_type')
    if type(error) is str and error in DIAGNOSTIC_ERRORS:result['error_type'] = error
    size = value.get('bytes');scanned = value.get('scanned_bytes');digest = value.get('sha256')
    if not (value.get('status') == 'observed' and type(size) is int and 0 <= size <= 2**63-1
            and type(scanned) is int and scanned == min(size,XCODE_SCAN_LIMIT)
            and type(digest) is str and re.fullmatch('[0-9a-f]{64}',digest)
            and type(value.get('truncated')) is bool and value['truncated'] == (size > XCODE_SCAN_LIMIT)):
        return result
    result.update(status='observed',bytes=size,sha256=digest,scanned_bytes=scanned,truncated=value['truncated'])
    for label in [*XCODE_FAMILIES,*XCODE_COMPONENTS,*XCODE_HELPERS]:
        item = value.get(label)
        result[label] = item if type(item) is bool else None
    # A match describes the scanned prefix, never an inferred cause or absence
    # of another error beyond that prefix.
    if any(result[label] is True for label in XCODE_FAMILIES):result['classification'] = 'matched'
    for domain,low,high in [('cocoa',-2**31,2**31-1),('posix',0,4095)]:
        for index in range(4):
            key = domain+'_code_'+str(index);item = value.get(key)
            result[key] = item if type(item) is int and low <= item <= high else None
    item = value.get('codes_truncated')
    result['codes_truncated'] = item if type(item) is bool else None
    return result


def public_xcode_diagnostic(value):
    value = value if type(value) is dict else {}
    error = value.get('verification_error_type')
    return {'verification_error_type':error if type(error) is str and error in DIAGNOSTIC_ERRORS else None,
            **{name:public_xcode_stream(value.get(name)) for name in ['stdout','stderr']}}


def xcode_diagnostic(command, phase):
    result = {'verification_error_type':phase.get('verification_error_type')}
    for name in ['stdout','stderr']:
        value = {}
        try:
            path = Path(command[name]);before = record(path)
            with path.open('rb') as stream:raw = stream.read(XCODE_SCAN_LIMIT)
            require(record(path) == before and len(raw) == min(before['bytes'],XCODE_SCAN_LIMIT), 'Xcode diagnostic log drift')
            value.update(before,status='observed',scanned_bytes=len(raw),truncated=before['bytes'] > XCODE_SCAN_LIMIT,codes_truncated=False)
            for label,pattern in XCODE_FAMILIES.items():value[label] = re.search(pattern,raw,re.IGNORECASE) is not None
            for label in XCODE_COMPONENTS:value[label] = label.encode() in raw
            for label,tokens in XCODE_HELPERS.items():
                value[label] = any(re.search(rb'(?<![A-Za-z0-9_./:%+~-])' + re.escape(token.encode())
                    + rb'(?=$|[\s\x22\x27`<>):,\]])', raw) is not None for token in tokens)
            for domain,source,low,high in [('cocoa',b'NSCocoaErrorDomain',-2**31,2**31-1),('posix',b'NSPOSIXErrorDomain',0,4095)]:
                codes = sorted({int(item) for item in re.findall(source+rb'\s+(?:Code\s*=\s*|code\s*:\s*|error\s+)(-?\d{1,10})(?!\d)',raw,re.IGNORECASE)
                                if low <= int(item) <= high})
                value['codes_truncated'] |= len(codes) > 4
                for index,item in enumerate(codes[:4]):value[domain+'_code_'+str(index)] = item
        except (Exception,KeyboardInterrupt) as error:
            value = {'error_type':type(error).__name__}
        result[name] = value
    return public_xcode_diagnostic(result)


def retain_phase_facts(result, name, command, value):
    result['phase_results'][name] = {'ok':value['ok'],'pid':value['pid'],'exit':value['exit'],'timed_out':value['timed_out'],
        'cleanup_complete':value['cleanup'] is not None and not value['cleanup']['cleanup_incomplete']}
    if name == 'xcode' and value['ok'] is not True:
        result['xcode_diagnostic'] = xcode_diagnostic(command,value)


def container_phase_facts(index, value):
    require(type(index) is int and 0 <= index < 3, 'fixed container phase index')
    value = value if type(value) is dict else {}
    boolean = lambda item: item if type(item) is bool else None
    result = {'phase_index':index, 'phase':'container-acquisition-'+str(index)}
    for key, low, high in [('pid',1,2**31-1), ('exit',-255,255)]:
        item = value.get(key)
        result[key] = item if type(item) is int and low <= item <= high else None
    for key in ['ok','timed_out','source_prepost_equal','parent_environment_unchanged']:
        result[key] = boolean(value.get(key))
    cleaned = value.get('cleanup')
    if type(cleaned) is dict:
        incomplete = boolean(cleaned.get('cleanup_incomplete'))
        result['cleanup_complete'] = not incomplete if incomplete is not None else None
        result['cli_reaped'] = boolean(cleaned.get('cli_reaped'))
    else:
        for key in ['cleanup_complete','cli_reaped']:result[key] = boolean(value.get(key))
    return result


def console_diagnostics(value):
    """At most six scalar records; never print the public receipt wholesale."""
    value = value if type(value) is dict else {}
    diagnostic = value.get('diagnostic')
    diagnostic = diagnostic if type(diagnostic) is dict else {}
    stage = diagnostic.get('stage')
    status = 'passed' if value.get('ok') is True else 'failed' if value.get('ok') is False else 'unknown'
    if value.get('preparation_incomplete') is True:status = 'incomplete'
    summary = {'kind':'summary', 'stage':stage if type(stage) is str and stage in DIAGNOSTIC_STAGES else 'unknown', 'status':status}
    error = value.get('error_type')
    if type(error) is str and error in DIAGNOSTIC_ERRORS:summary['error_type'] = error
    http = diagnostic.get('http_status')
    if type(http) is int and 100 <= http <= 599:summary['http_status'] = http
    rows = [summary]
    phases = value.get('phase_results')
    if type(phases) is dict:
        for index in range(3):
            name = 'container-acquisition-'+str(index)
            if name in phases:
                rows.append({'kind':'container-phase', **container_phase_facts(index,phases[name])})
    if 'xcode_diagnostic' in value:
        xcode = public_xcode_diagnostic(value['xcode_diagnostic'])
        for name in ['stdout','stderr']:
            rows.append({'kind':'xcode-log','stream':name,'verification_error_type':xcode['verification_error_type'],**xcode[name]})
    return rows


def public_result(value):
    result = {key:value[key] for key in ['format','candidate_run_id','candidate_commit','harness_commit','ok','error_type','source_unchanged','parent_environment_unchanged','phase_results','graph','bundle_sha256','app_sha256'] if key in value}
    if 'diagnostic' in value:
        result['diagnostic'] = public_diagnostic(value['diagnostic'])
    if 'xcode_diagnostic' in value:
        result['xcode_diagnostic'] = public_xcode_diagnostic(value['xcode_diagnostic'])
    if 'runtime' in value:
        runtime = value['runtime']
        result['runtime'] = {key:runtime[key] for key in ['runtime_complete','cleanup_complete','created_device','launches','error_type'] if key in runtime}
        if 'reports' in runtime:
            result['runtime']['reports'] = {key:runtime['reports'][key] for key in ['complete','case_counts','writer_reader_envelope_equal','raw_report_sha256'] if key in runtime['reports']}
    return result


def command(root, phase, argv, cwd, env, policy, seconds, *, outputs=(), inputs=(), predecessors=()):
    return {'argv':list(map(str,argv)), 'cwd':str(cwd), 'environment':dict(env), 'profile':policy, 'seconds':seconds,
      'stdout':str(root/'logs'/(phase+'-stdout.raw')), 'stderr':str(root/'logs'/(phase+'-stderr.raw')),
      'outputs':list(map(str,outputs)), 'input_files':list(map(str,inputs)), 'predecessors':list(predecessors)}


def observe_ruby_description(root, env, integrity):
    # RUBY_DESCRIPTION adds its selected parser suffix at runtime. Observe the
    # exact built-in value once inside this full fixed recipe; never infer it
    # from an archive string or use a metadata result as Pod acceptance.
    name='ruby-description'
    c=command(root,name,[RUBY/'bin/ruby','--disable-gems','-e','STDOUT.write(RUBY_DESCRIPTION)'],root,env,
      profile([RUBY/'bin/ruby'],[root/'tmp'],Path(env['HOME']),RUBY),30)
    value=run_phase(name,{'output_root':str(root),'commands':{name:c}},integrity=integrity,cleanup=cleanup,popen=subprocess.Popen)
    require(value['ok'],'Ruby description unobserved')
    raw=Path(c['stdout']).read_bytes();require(len(raw)<=256,'Ruby description size')
    text=raw.decode('ascii')
    require(re.fullmatch(r'ruby 3\.4\.9 \(2026-03-11 revision 76cca827ab\)( \+PRISM)? \[x86_64-darwin24\]',text),'Ruby description differs')
    return text


def acquire_containers(out, *, integrity, phase_results=None):
    # Input acquisition has network access; every later payload profile still
    # denies network. Use the reviewed system curl's ordinary client behavior.
    from urllib.error import HTTPError
    require(callable(integrity), 'container source integrity callback')
    require(phase_results is None or type(phase_results) is dict, 'container phase facts sink')
    root=out.parent
    consumer.fresh(out)
    curl_home=consumer.fresh(root/'container-curl-home')
    require(os.environ.get('HOME'), 'unchanged HOME required')
    env={'HOME':os.environ['HOME'],'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C',
         'TMPDIR':str(root/'tmp'),'CURL_HOME':str(curl_home)}
    curl=host_tools.TOOLS['curl']
    for index,(name,(url,size,sha,sha512)) in enumerate(CONTAINERS.items()):
        phase='container-acquisition-'+str(index)
        partial=out/(name+'.partial')
        policy='(version 1)(allow default)(deny process-fork)'
        policy+='(deny process-exec (require-not (literal '+literal(curl)+')))'
        policy+='(deny file-write* (require-all (require-not (literal '+literal(partial)+')) (require-not (subpath '+literal(root/'tmp')+')) (require-not (subpath "/dev"))))'
        policy+='(deny file-read* (literal '+literal(Path(env['HOME'])/'.curlrc')+') (literal '+literal(Path(env['HOME'])/'.netrc')+'))'
        argv=[curl,'-q','--fail','--location','--silent','--show-error',
              '--proto','=https','--proto-redir','=https','--connect-timeout','30',
              '--max-time','120','--max-filesize',str(size),'--output',partial,
              '--write-out','%{http_code}\n',url]
        c=command(root,phase,argv,root,env,policy,125,outputs=[partial])
        try:
            if phase_results is not None:phase_results[phase]=container_phase_facts(index,{})
            value=run_phase(phase,{'output_root':str(root),'commands':{phase:c}},
                            integrity=integrity,cleanup=cleanup,popen=subprocess.Popen)
            if phase_results is not None:phase_results[phase]=container_phase_facts(index,value)
            if not value['ok']:
                status=Path(c['stdout']).read_bytes()
                if (value.get('exit')==22 and value.get('timed_out') is False
                        and value.get('cleanup',{}).get('cleanup_incomplete') is False
                        and value.get('source_prepost_equal') is True
                        and value.get('parent_environment_unchanged') is True
                        and re.fullmatch(b'[45][0-9]{2}\n',status)):
                    raise HTTPError('native-container',int(status), 'container HTTP status',None,None)
                raise ValueError('native container acquisition incomplete')
            require(not partial.is_symlink() and partial.is_file()
                    and partial.stat().st_size==size,'container size/type')
            before=record(partial)
            digest=hashlib.sha512()
            with partial.open('rb') as stream:
                for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
            require(before=={'bytes':size,'sha256':sha} and digest.hexdigest()==sha512
                    and record(partial)==before,'container identity')
            final=out/name
            require(not final.exists() and not final.is_symlink(),'prior container')
            partial.rename(final);final.chmod(0o444)
        finally:
            partial.unlink(missing_ok=True)


def installed_native(ios, containers):
    """Bind installed prebuilt native bytes to the three immutable containers.

    This is archive/file identity, not a loaded-image or runtime claim.
    """
    result = {}
    mappings = [
      ('reactnative-core-0.86.3-debug.tar.gz',ios/'Pods/React-Core-prebuilt',lambda name:name),
      ('reactnative-dependencies-0.86.3-debug.tar.gz',ios/'Pods/ReactNativeDependencies/framework',lambda name:name.replace('packages/react-native/third-party/','packages/react-native/',1)),
      ('hermes-ios-250829098.0.17-debug.tar.gz',ios/'Pods/hermes-engine',lambda name:name.removeprefix('./'))]
    magic={b'\xcf\xfa\xed\xfe',b'\xfe\xed\xfa\xcf',b'\xce\xfa\xed\xfe',b'\xfe\xed\xfa\xce',b'\xca\xfe\xba\xbe',b'\xbe\xba\xfe\xca'}
    for archive,base,relocate in mappings:
        count=0
        with tarfile.open(containers/archive) as source:
            for member in source:
                if not member.isfile():continue
                stream=source.extractfile(member);first=stream.read(8)
                if first[:4] not in magic and first!=b'!<arch>\n':continue
                relative=Path(relocate(member.name))
                require(not relative.is_absolute() and '..' not in relative.parts,'native container member path')
                selected=base/relative;canonical=selected.resolve(strict=True)
                require(canonical.is_relative_to(base),'native installed path')
                digest=hashlib.sha256(first);size=len(first)
                for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block);size+=len(block)
                expected={'bytes':size,'sha256':digest.hexdigest()}
                require(record(canonical)==expected,'installed native/container mismatch')
                require(str(canonical) not in result,'duplicate installed native member')
                result[str(canonical)]=expected;count+=1
        require(count>0,'native container payload unobserved')
    return result


def bundle_plan(root, app, dependency_root, node, env):
    for name in ['cache','assets','artifacts','maps']: (root/name).mkdir()
    (root/'cache/file-map').mkdir()
    config=root/'metro.config.cjs'
    config.write_text('const path=require("path");const base=require('+json.dumps(str(app/'metro.config.cjs'))+');'
      +'const {FileStore}=require('+json.dumps(str(dependency_root/'metro-cache'))+');'
      +'module.exports={...base,resolver:{...base.resolver,useWatchman:false},'
      +'hasteMapCacheDirectory:'+json.dumps(str(root/'cache/file-map'))+',cacheStores:[new FileStore({root:'+json.dumps(str(root/'cache/transform'))+'})]};\n')
    hermesc=app/'ios/Pods/hermes-engine/destroot/bin/hermesc'
    require(record(hermesc)['sha256']==HERMESC_SHA,'installed hermesc differs')
    env={**env,'NODE_ENV':'production','BABEL_ENV':'production'}
    js=root/'artifacts/main.metro.jsbundle';bytecode=root/'artifacts/main.jsbundle'
    packager=root/'maps/main.packager.map';hmap=root/'artifacts/main.jsbundle.map';composed=root/'maps/main.composed.map'
    writes=[root/'tmp',root/'cache',root/'assets',root/'artifacts',root/'maps']
    policies={name:profile(paths,writes,Path(env['HOME']),RUBY) for name,paths in {
      'metro':[node,Path('/bin/sh'),Path('/bin/bash')],'hermes':[hermesc],'maps':[node]}.items()}
    return {
      'metro':command(root,'metro',[node,dependency_root/'react-native/scripts/bundle.js','bundle','--config-cmd',str(node)+' '+str(dependency_root/'react-native/cli.js')+' config','--config',config,'--entry-file',app/'index.js','--platform','ios','--dev','false','--minify','false','--max-workers','2','--reset-cache','--bundle-output',js,'--assets-dest',root/'assets','--sourcemap-output',packager],app,env,policies['metro'],300,outputs=[js,packager]),
      'hermes':command(root,'hermes',[hermesc,'-emit-binary','-max-diagnostic-width=80','-O','-output-source-map','-out',bytecode,js],app,env,policies['hermes'],30,outputs=[bytecode,hmap],inputs=[js],predecessors=['metro']),
      'maps':command(root,'maps',[node,dependency_root/'react-native/scripts/compose-source-maps.js',packager,hmap,'-o',composed],app,env,policies['maps'],30,outputs=[composed],inputs=[packager,hmap],predecessors=['metro','hermes'])}


def xcode_plan(root, app, env, boundary, staged):
    for name in ['derived','packages','package-cache','clang','swift','cache-root']: (root/name).mkdir()
    output=root/'derived/Build/Products/Debug-iphonesimulator/HoyaConsumer.app'
    argv=[XCODE/'usr/bin/xcodebuild','-workspace',app/'ios/HoyaConsumer.xcworkspace','-scheme','HoyaConsumer','-configuration','Debug','-destination','generic/platform=iOS Simulator',
      '-derivedDataPath',root/'derived','-clonedSourcePackagesDirPath',root/'packages','-packageCachePath',root/'package-cache',
      '-disableAutomaticPackageResolution','-skipPackageUpdates','-disablePackageRepositoryCache','-jobs','2','-resultBundlePath',root/'build.xcresult',
      'ARCHS=x86_64','ONLY_ACTIVE_ARCH=YES','CODE_SIGNING_ALLOWED=NO','CODE_SIGNING_REQUIRED=NO',
      'CLANG_MODULE_CACHE_PATH='+str(root/'clang'),'SWIFT_MODULECACHE_PATH='+str(root/'swift'),'CACHE_ROOT='+str(root/'cache-root'),'build']
    policy=profile([path.resolve(strict=True) for name,path in host_tools.TOOLS.items() if name not in ['simctl','simctl_wrapper']],
      [*[root/name for name in ['derived','packages','package-cache','clang','swift','cache-root','build.xcresult','tmp','logs']],
       app/'ios',boundary['default_temp'],boundary['manifest_cache']],Path(env['HOME']),RUBY,xcode=True)
    # ManifestLoader consumes this cache override before app build settings.
    env={**env,'SWIFTPM_MODULECACHE_OVERRIDE':str(root/'swift')}
    return command(root,'xcode',argv,app/'ios',env,policy,1800,outputs=[output/name for name in ['HoyaConsumer','Info.plist','main.jsbundle']],inputs=[staged],predecessors=['staged-bundle']),output


def finish_runtime(result, receiver_cleanup, source_equal):
    result = dict(result or {'runtime_complete':False,'cleanup_complete':True,'created_device':None,'launches':[]})
    result['source_prepost_equal'] = source_equal
    result['receiver_cleanup_complete'] = receiver_cleanup is not None and not receiver_cleanup['cleanup_incomplete']
    result['cleanup_complete'] = result['cleanup_complete'] and result['receiver_cleanup_complete']
    result['runtime_complete'] = result['runtime_complete'] and result['cleanup_complete'] and source_equal
    return result


def run_runtime(root, app, source_app, env, integrity):
    """One receiver and one fresh owned device; no foreign process adoption."""
    runtime_source=Path(__file__).with_name('rn_ios_runtime')
    sys.path.insert(0,str(runtime_source))
    import lifecycle
    import report_validator
    receiver_root=consumer.fresh(root/'runtime')
    device_root=consumer.fresh(receiver_root/'devices')
    capture=receiver_root/'capture-reports'
    baseline={str(path.relative_to(app)):record(path.resolve(strict=True)) for path in app.rglob('*') if path.is_file()}
    receiver=None;receiver_cleanup=None;commands=[];result=None
    before=integrity()
    receiver_stdout=receiver_root/'receiver-stdout.raw';receiver_stderr=receiver_root/'receiver-stderr.raw'
    try:
        with receiver_stdout.open('xb') as stdout,receiver_stderr.open('xb') as stderr:
            receiver=subprocess.Popen([sys.executable,'-B',str(runtime_source/'receiver.py'),'--out',str(capture),'--source-root',str(source_app),'--output-root',str(receiver_root)],
              env={**env,'PYTHONDONTWRITEBYTECODE':'1'},stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
            deadline=time.monotonic()+30
            while True:
                require(receiver.poll() is None,'receiver exited before listening')
                raw=receiver_stdout.read_bytes()
                if b'\n' in raw:
                    line=json.loads(raw.splitlines()[0]);require(line=={'listening':True,'host':'127.0.0.1','port':8781},'receiver readiness')
                    break
                require(time.monotonic()<deadline,'receiver readiness timeout');time.sleep(0.05)

            def call(argv,seconds,extra=None):
                label='simctl-'+str(len(commands)+1).zfill(3)
                # simctl dispatches to Apple's selected CoreSimulator service;
                # device ownership is the fresh explicit --set directory + UUID.
                # Do not claim a sandbox on a client confines launchd's app.
                c=command(root,label,[host_tools.TOOLS['simctl_wrapper'],'--set',device_root,*argv],source_app, {**env,**(extra or {})},
                    profile([host_tools.TOOLS[name] for name in ['simctl_wrapper','simctl','bash','sh','plistbuddy']], [device_root,receiver_root,Path(env['TMPDIR'])],Path(env['HOME']),RUBY),seconds)
                phase=run_phase(label,{'output_root':str(root),'commands':{label:c}},integrity=integrity,cleanup=cleanup,popen=subprocess.Popen)
                commands.append({'phase':label,'ok':phase['ok'],'pid':phase['pid'],'cleanup':phase['cleanup']})
                require(phase['ok'],'simctl operation incomplete')
                output=Path(c['stdout']);require(output.stat().st_size<=16*1024**2,'simctl output limit')
                return output.read_bytes()

            def report(mode,pid):
                index=report_validator.MODES.index(mode)+1
                ready=capture/('request-'+str(index).zfill(3)+'.ready')
                raw_path=capture/('request-'+str(index).zfill(3)+'.raw.json')
                deadline=time.monotonic()+180
                while not ready.exists():
                    require(receiver.poll() is None,'receiver exited before report')
                    require(time.monotonic()<deadline,'runtime report timeout');time.sleep(0.05)
                raw=raw_path.read_bytes();require(len(raw)<=report_validator.MAX_BODY,'runtime report size')
                require(json.loads(ready.read_bytes())=={'sha256':hashlib.sha256(raw).hexdigest()},'runtime report readiness identity')
                report_validator.validate_report(raw,mode)
                return {'validated':True}

            def finish():
                receiver.wait(timeout=15)
                require(receiver.returncode==0,'receiver failure')
                outcome=json.loads((capture/'outcome.json').read_bytes())
                require(outcome.get('complete') is True and outcome.get('source_pins_unchanged') is True,'receiver incomplete')
                report_validator.validate_reports([(capture/('request-'+str(n).zfill(3)+'.raw.json')).read_bytes() for n in range(1,4)])
                return outcome

            def verify_app(uuid):
                selected=Path(call(['get_app_container',uuid,lifecycle.BUNDLE,'app'],30).decode().strip())
                require(selected.resolve(strict=True)==selected and selected.is_relative_to(device_root/uuid),'installed app ownership')
                actual={str(path.relative_to(selected)):record(path.resolve(strict=True)) for path in selected.rglob('*') if path.is_file()}
                return actual==baseline

            def pid_gone(pid):
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    try:os.kill(pid,0)
                    except ProcessLookupError:return True
                    time.sleep(0.05)
                return False

            result=lifecycle.run_device(call,report,finish,verify_app,pid_gone,app,'hoyadb-rn-'+os.environ['GITHUB_RUN_ID']+'-'+os.environ['GITHUB_RUN_ATTEMPT'])
    except BaseException as error:
        result=result or {'runtime_complete':False,'cleanup_complete':True,'created_device':None,'launches':[]}
        result.update(runtime_complete=False,error_type=type(error).__name__)
    finally:
        if receiver is not None:receiver_cleanup=cleanup(receiver,receiver.pid)
        execution={'receiver_pid':receiver.pid if receiver else None,'receiver_exit':receiver.returncode if receiver else None,
                   'receiver_cleanup':receiver_cleanup,'simctl_commands':commands}
        write(receiver_root/'execution-local.json',execution)
    try:source_equal=before==integrity()
    except BaseException:source_equal=False
    result=finish_runtime(result,receiver_cleanup,source_equal)
    write(receiver_root/'runtime-outcome-local.json',result)
    return result


def hosted_guard(out):
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_OS')=='macOS'
      and os.environ.get('RUNNER_ARCH')=='X64' and os.environ.get('HOME')=='/Users/runner'
      and os.environ.get('GITHUB_REPOSITORY')=='hoyadb/hoyadb', 'fresh hosted Intel job required')
    require(re.fullmatch('[1-9][0-9]{0,15}',os.environ.get('GITHUB_RUN_ID',''))
      and re.fullmatch('[1-9][0-9]{0,4}',os.environ.get('GITHUB_RUN_ATTEMPT',''))
      and re.fullmatch('[0-9a-f]{40}',os.environ.get('GITHUB_SHA','')), 'hosted job identity')
    require(out.parent==Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
      and re.fullmatch('hoyadb-rn-ios-[A-Za-z0-9_-]+',out.name), 'fresh task output in job temp required')


def run(args):
    parent=dict(os.environ)
    root=args.out
    hosted_guard(root)
    consumer.fresh(root)
    (root/'logs').mkdir();(root/'tmp').mkdir()
    result={'format':1,'candidate_run_id':rn_ios.CANDIDATE_RUN,'candidate_commit':rn_ios.CANDIDATE_COMMIT,
      'harness_commit':os.environ['GITHUB_SHA'],'ok':False,'phase_results':{}}
    active_stage='candidate-verification'
    try:
        proof=rn_ios.verify_candidate(args.candidate_source,args.native,args.javascript,json.loads(args.run_metadata.read_bytes()))
        check_downloads(json.loads(args.artifact_metadata.read_bytes()))
        write(root/'candidate-proof.json',proof)
        active_stage='tool-verification'
        require(record(args.reviewed_tools)['sha256']==args.reviewed_tools_sha256,'independent tool review pin')
        expected_tools=json.loads(args.reviewed_tools.read_bytes())
        require(expected_tools.get('candidate_commit')==rn_ios.CANDIDATE_COMMIT and expected_tools.get('candidate_run_id')==rn_ios.CANDIDATE_RUN,'tool review candidate binding')
        reviewed_setup_compatibility(expected_tools)
        current_tools=host_tools.shared(host_tools.inventory())
        same_tools(expected_tools,current_tools)
        require(all(hashlib.sha256(rn_ios_host.read(Path(path))).hexdigest()==sha for path,sha in METADATA.items()),'reviewed OS/Xcode/SDK metadata differs')
        same_setup(expected_tools['simulator_setup'],host_tools.simulator_setup_facts(),expected_tools)
        provider_before=providers()
        require(len(expected_tools['tools'])==25 and set(expected_tools['tools'])==set(host_tools.TOOLS),'fixed helper scope')
        active_stage='npm-acquisition'
        acquisition=root/'npm-inputs';npm.acquire(acquisition)
        npm.configure(acquisition,expected_tools['tools']['sandbox']['sha256'])
        staging=acquisition/'offline-staging-acceptance'
        active_stage='npm-staging'
        require(npm.run(staging)['status']=='PASS-staging-only','scripts-disabled npm staging incomplete')
        dependency_root=staging/'fixture/node_modules'
        active_stage='npm-source-verification'
        installed.configure(acquisition,staging/'fixture')
        checked,_manifest=installed.verify();require(checked['source_manifest_sha256']=='91631d01e0bdb0f85932b0ce40f51162873be08e3b086787cdb849474fed8dad','npm source manifest differs')
        ruby_inputs=consumer.fresh(root/'ruby-inputs')
        active_stage='ruby-acquisition'
        rn_ios_host.acquire_ruby(ruby_inputs)
        # Only the selected compiled-prefix parent is provisioned. Existing
        # differing content is rejected by install_ruby; no relocation.
        require(RUBY.parent.parent.resolve(strict=True)==RUBY.parent.parent,'hosted toolcache parent')
        RUBY.parent.mkdir(mode=0o755,exist_ok=True)
        active_stage='ruby-installation'
        ruby=pods.install_ruby(ruby_inputs/'ruby-3.4.9-darwin-x64.tar.gz',RUBY)
        active_stage='gem-acquisition'
        gems=root/'gem-inputs';pods.acquire_gems(gems)
        active_stage='native-containers-acquisition'
        def acquisition_integrity():
            tools=host_tools.shared(host_tools.inventory())
            same_tools(expected_tools,tools)
            same_setup(expected_tools['simulator_setup'],host_tools.simulator_setup_facts(),expected_tools)
            require(providers()==provider_before,'external provider drift')
            selected,_=installed.verify()
            require(selected['source_manifest_sha256']==checked['source_manifest_sha256'],'dependency source drift')
            return {'recipe':record(Path(__file__)),'tools':tools,
                    'npm_source_sha256':selected['source_manifest_sha256'],
                    'node_npm_tools_sha256':npm.tree_digest(staging/'tools'),
                    'ruby':ruby['integrity']()}
        containers=root/'containers';acquire_containers(containers,integrity=acquisition_integrity,phase_results=result['phase_results'])
        active_stage='consumer-preparation'
        context=consumer.prepare(args.candidate_source,args.native,args.javascript,dependency_root,root/'consumer')
        app=context['app'];node=staging/'tools/node/bin/node'
        def bootstrap_integrity():
            same_tools(expected_tools,host_tools.shared(host_tools.inventory()))
            same_setup(expected_tools['simulator_setup'],host_tools.simulator_setup_facts(),expected_tools)
            require(providers()==provider_before,'external provider drift')
            ruby['integrity']()
            return context['integrity']()
        active_stage='ruby-description'
        description=observe_ruby_description(root,environment(root,node,RUBY),bootstrap_integrity)
        active_stage='pod-preparation'
        pod=pods.prepare(ruby_root=RUBY,acquisition_root=gems,dependency_root=dependency_root,consumer_root=app,out=root/'pod',
          ruby_description=description)
        tool_digest=npm.tree_digest(staging/'tools')
        container_records={str(path):record(path) for path in containers.iterdir()}
        archive_records={str(path):record(path) for directory in [gems,ruby_inputs] for path in directory.iterdir()}
        source_before=proof['candidate_proof_sha256']
        extra_pins={}
        graph_ready=False
        def integrity():
            same_tools(expected_tools,host_tools.shared(host_tools.inventory()))
            same_setup(expected_tools['simulator_setup'],host_tools.simulator_setup_facts(),expected_tools)
            require(providers()==provider_before,'external provider drift')
            require(all(hashlib.sha256(rn_ios_host.read(Path(path))).hexdigest()==sha for path,sha in METADATA.items()),'OS/Xcode/SDK metadata drift')
            require(npm.tree_digest(staging/'tools')==tool_digest,'selected Node/npm tool drift')
            require({path:record(path) for path in container_records}==container_records,'container drift')
            require({path:record(path) for path in archive_records}==archive_records,'Ruby/gem archive drift')
            require({path:record(path) for path in extra_pins}==extra_pins,'generated input drift')
            if graph_ready:rn_ios_graph.check(app/'ios',containers,dependency_root)
            selected,_=installed.verify()
            require(selected['source_manifest_sha256']==checked['source_manifest_sha256'],'dependency source drift')
            ruby['integrity']();pod_source=pod['integrity']();consumer_source=context['integrity']()
            require(record(args.native/'candidate.json')['sha256']==source_before,'candidate proof drift')
            return {'consumer':consumer_source,'pod':pod_source,'npm_source_sha256':checked['source_manifest_sha256'],'tools_sha256':tool_digest}
        active_stage='local-configuration'
        env=environment(root,node,RUBY)
        config=consumer.fresh(root/'config')
        for name in ['git-global','git-system','npm-user','npm-global']: (config/name).write_bytes(b'')
        configure_openssl(env,config,extra_pins)
        specs=consumer.fresh(root/'spec-source');(specs/'Specs').mkdir();(specs/'Specs/.gitkeep').write_bytes(b'');(specs/'README').write_text('Owned empty public-spec fixture.\n')
        empty=consumer.fresh(root/'git-template')
        env.update(pod['environment_additions'])
        for name in ['CP_HOME_DIR','CP_CACHE_DIR']:consumer.fresh(Path(env[name]))
        curl=consumer.fresh(root/'curl-home')
        env.update({'CURL_HOME':str(curl),'GIT_CONFIG_GLOBAL':str(config/'git-global'),'GIT_CONFIG_SYSTEM':str(config/'git-system'),'COCOAPODS_NO_BUNDLER':'true',
          'HOYA_POD_SPEC_SOURCE':str(specs),'RCT_USE_PREBUILT_RNCORE':'1','RCT_TESTONLY_RNCORE_TARBALL_PATH':str(containers/'reactnative-core-0.86.3-debug.tar.gz'),
          'RCT_USE_RN_DEP':'1','RCT_USE_LOCAL_RN_DEP':str(containers/'reactnative-dependencies-0.86.3-debug.tar.gz'),
          'HERMES_ENGINE_TARBALL_PATH':str(containers/'hermes-ios-250829098.0.17-debug.tar.gz'),'RCT_BUILD_HERMES_FROM_SOURCE':'false',
          'RCT_SYMBOLICATE_PREBUILT_FRAMEWORKS':'0','RCT_NEW_ARCH_ENABLED':'1','RCT_HERMES_V1_ENABLED':'1'})
        execs=[node,RUBY/'bin/ruby',*[path.resolve(strict=True) for name,path in host_tools.TOOLS.items() if name not in ['sandbox','clang','swiftc','simctl','simctl_wrapper','plistbuddy']]]
        policy=profile(execs,[root/'tmp',root/'pod',root/'spec-source',app/'ios',root/'logs',staging/'cache'],Path(env['HOME']),RUBY)
        policy+='(deny file-write* (subpath '+literal(config)+')(subpath '+literal(curl)+')(subpath '+literal(root/'pod/inputs')+')(subpath '+literal(root/'pod/gems')+'))'
        def execute(name,c):
            nonlocal active_stage
            active_stage=name
            value=run_phase(name,{'output_root':str(root),'commands':{name:c}},integrity=integrity,cleanup=cleanup,popen=subprocess.Popen)
            retain_phase_facts(result,name,c,value)
            require(value['ok'],'ordinary phase incomplete')
            return value
        npm_env={**env,'npm_config_ignore_scripts':'true','npm_config_offline':'true','npm_config_audit':'false','npm_config_fund':'false'}
        npm_cli=staging/'tools/npm/bin/npm-cli.js'
        lock_argv=[node,npm_cli,'install','--package-lock-only','--offline','--ignore-scripts','--no-audit','--no-fund','--no-update-notifier','--cache='+str(staging/'cache'),'--userconfig='+str(config/'npm-user'),'--globalconfig='+str(config/'npm-global')]
        lock_policy=profile([node],[app/'package-lock.json',staging/'cache',root/'tmp'],Path(env['HOME']),RUBY)
        execute('consumer-lock',command(root,'consumer-lock',lock_argv,app,npm_env,lock_policy,180))
        consumer.check_lock(app,context['expected_lock'])
        context['bind_lock']()
        git=host_tools.TOOLS['git']
        for name,argv in [('git-init',[git,'-C',specs,'init','--initial-branch=main','--template='+str(empty)]),('git-add',[git,'-C',specs,'add','README','Specs/.gitkeep']),
          ('git-commit',[git,'-C',specs,'-c','user.name=HoyaDB owned fixture','-c','user.email=fixture@example.invalid','-c','core.hooksPath=/dev/null','commit','-m','Owned empty spec fixture'])]:
            execute(name,command(root,name,argv,app,env,policy,30))
        # Both the preparatory project and ordinary Pod keep independent raw
        # source reports; only the full Pod report is the plugin/graph gate.
        project_report=consumer.fresh(root/'pod/pod-install-project')
        project_env={**env,'HOYADB_POD_REPORT_OUT':str(project_report)}
        ruby_prefix=pod['argv'][:pod['argv'].index('-r')+2]
        execute('project',command(root,'project',[*ruby_prefix,app/'ios/create-project.rb',app,context['swift']],app/'ios',project_env,policy,30,
          outputs=[app/'ios/HoyaConsumer.xcodeproj/project.pbxproj']))
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen(1)
            port=listener.getsockname()[1]
            program="const s=require('net').connect({host:'127.0.0.1',port:"+str(port)+"});s.on('connect',()=>process.exit(3));s.on('error',e=>process.exit(e.code==='EPERM'?0:4));setTimeout(()=>process.exit(5),5000);"
            execute('pod-eperm',command(root,'pod-eperm',[node,'-e',program],app/'ios',env,policy,10))
        pod_command=command(root,'pod',pod['argv'],app/'ios',env,policy,300)
        pod_command['stderr']=str(pod['report_root']/'pod-stderr.raw');pod_command['stdout']=str(pod['report_root']/'pod-stdout.raw')
        outcome=execute('pod',pod_command)
        metadata=pods.read_report(pod['report_path'],pod['data'],outcome['exit'])
        require(metadata.get('metadata_complete') is True and metadata.get('metadata_known') is True,'ordinary Pod loaded source incomplete')
        write(root/'pod-source-result-local.json',metadata)
        active_stage='graph'
        result['graph']=rn_ios_graph.check(app/'ios',containers,dependency_root)
        graph_ready=True
        active_stage='native-input-verification'
        extra_pins.update(installed_native(app/'ios',containers))
        # Source-bound descriptors/codegen become explicit build inputs only
        # after actual successful Pod + exact graph, never a future baseline.
        for path in (app/'ios').rglob('*'):
            if path.is_file() and not path.is_symlink() and (path.suffix in ['.pbxproj','.xcconfig','.sh','.h','.mm','.m','.cpp','.swift','.json','.plist','.xcworkspacedata','.xcscheme'] or path.name.startswith('.xcode.env') or path.name=='contents.xcworkspacedata'):
                extra_pins[str(path)]=record(path)
        bundle=bundle_plan(root,app,dependency_root,node,environment(root,node,RUBY))
        extra_pins[str(root/'metro.config.cjs')]=record(root/'metro.config.cjs')
        for phase in ['metro','hermes','maps']:execute(phase,bundle[phase])
        staged=app/'main.jsbundle';shutil.copyfile(root/'artifacts/main.jsbundle',staged)
        require(record(staged)==record(root/'artifacts/main.jsbundle'),'bundle stage drift')
        require(not list((root/'assets').iterdir()),'unexpected fixture assets')
        extra_pins[str(staged)]=record(staged)
        write(root/'staged-bundle-outcome.json',{'ok':True,'output_files':{str(staged):record(staged)}})
        boundary=cache_boundary(Path(env['HOME']))
        write(root/'cache-boundary-local.json',{key:str(path) for key,path in boundary.items()})
        c,app_bundle=xcode_plan(root,app,environment(root,node,RUBY),boundary,staged)
        execute('xcode',c);check_packaged_bundle(staged,app_bundle/'main.jsbundle')
        result.update(bundle_sha256=record(staged)['sha256'],app_sha256=record(app_bundle/'HoyaConsumer')['sha256'])
        active_stage='runtime'
        result['runtime']=run_runtime(root,app_bundle,app,environment(root,node,RUBY),integrity)
        require(result['runtime']['runtime_complete'] is True and result['runtime']['cleanup_complete'] is True,'actual runtime incomplete')
        result['source_unchanged']=True
        result['ok']=True
    except BaseException as error:
        result['error_type']=type(error).__name__
        result['diagnostic']=failure_diagnostic(error,active_stage)
        (root/'failure-local.txt').write_text(repr(error))
    finally:
        result['parent_environment_unchanged']=parent==dict(os.environ)
        if not result['parent_environment_unchanged']:result['ok']=False
        write(root/'acceptance-local.json',result)
        write(root/'acceptance.json',public_result(result))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['candidate-source','native','javascript','run-metadata','artifact-metadata','reviewed-tools','out']:
        parser.add_argument('--'+name,required=True,type=Path)
    parser.add_argument('--reviewed-tools-sha256',required=True)
    args=parser.parse_args()
    return 0 if run(args)['ok'] else 1


if __name__=='__main__':raise SystemExit(main())
