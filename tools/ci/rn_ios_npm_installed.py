"""Fixed read-only verification of the already staged public dependency tree."""
import base64
import hashlib
import json
from pathlib import Path
import posixpath
from rn_ios_npm_sources import archive_files, check_files, digest_file, safe_relative

BASE=Path(__file__).resolve().with_name('rn_ios_npm')
REVIEW=BASE
FIXTURE=None
INDEX=BASE/'archives.json'
INDEX_SHA='9f28dab5295b75f87e2389c5e8c9bb337d4ed4c48af894302780066b4e294581'
MANIFEST_SHA='5c4ecd3e46fb9f62d92498e872c7bd04813065aa330d595bce39172ab86828e8'
LOCK_SHA='384b7004e747ca30641114b57e033f7e5f5f1a3b23e52d1f69a390fe0c323aa3'


def configure(acquisition, fixture):
    global BASE, FIXTURE
    require(acquisition.resolve(strict=True)==acquisition and fixture.resolve(strict=True)==fixture,'noncanonical staged root')
    BASE, FIXTURE=acquisition,fixture

REVIEWED_DUPLICATES={
 '7dd4a61668a9a4e8d4e903f1a254f94d53dafd3f316f2b9b597c5ad8c79cb57e':{
  'dist/index.js':{'names':['package/./dist/index.js','package/dist/index.js'],'bytes':7324,'sha256':'c6503bd5e007db8b73fedf07b6eaaf4a94d5541953f0d06c8a17d1644c29a0c5'}},
 '960f89e8e5240882f64249d04a538421dd39d62ffacc138544647cc3251bc0e0':{
  'dist/index.js':{'names':['package/./dist/index.js','package/dist/index.js'],'bytes':7451,'sha256':'30165586fac3becbc9dbf2b7b5bdaa802a77ac34af9926208f6e94a3bd87ef31'}}}


def require(condition,reason):
    if not condition:raise ValueError(reason)


def verify():
    require(digest_file(INDEX)['sha256']==INDEX_SHA,'archive index changed')
    require(digest_file(REVIEW/'package.json')['sha256']==MANIFEST_SHA,'approved manifest changed')
    lock_bytes=(REVIEW/'package-lock.json').read_bytes()
    require(hashlib.sha256(lock_bytes).hexdigest()==LOCK_SHA,'approved lock changed')
    require((FIXTURE/'package-lock.json').read_bytes()==lock_bytes,'installed lock changed')
    require((FIXTURE/'package.json').read_bytes()==(REVIEW/'package.json').read_bytes(),'installed manifest changed')
    lock=json.loads(lock_bytes)['packages']
    records=json.loads(INDEX.read_bytes())['records']
    require(len(records)==451 and len(lock)==478,'unexpected graph size')
    archives={};roots={};file_count=0
    for record in records:
        path=BASE/'archives'/record['filename']
        require(path.parent==BASE/'archives' and path.resolve(strict=True)==path,'unexpected archive path')
        data=path.read_bytes()
        require(hashlib.sha256(data).hexdigest()==record['sha256'],'archive bytes changed')
        require(record['resolved'] not in archives,'duplicate archive identity')
        duplicates=REVIEWED_DUPLICATES.get(record['sha256'],{})
        archives[record['resolved']]={'files':archive_files(data,reviewed_duplicates=duplicates),'sri':'sha512-'+base64.b64encode(hashlib.sha512(data).digest()).decode()}
    expected={};bin_candidates={};packages=[]
    for key,entry in lock.items():
        if not key:continue
        safe_relative(key);require(key.startswith('node_modules/'),'unexpected installed root')
        relative=key.removeprefix('node_modules/');source=archives[entry['resolved']]
        require(source['sri']==entry['integrity'],'archive SRI mismatch')
        for name,record in source['files'].items():
            target=relative+'/'+name
            require(target not in expected,'overlapping package sources')
            expected[target]=record;file_count+=1
        package_path=FIXTURE/key/'package.json'
        require(digest_file(package_path)==source['files']['package.json'],'package manifest byte mismatch')
        package=json.loads(package_path.read_bytes())
        require(package.get('name')==entry.get('name',key.rsplit('node_modules/',1)[-1]) and package.get('version')==entry['version'],'package identity mismatch')
        bins=package.get('bin',{})
        if isinstance(bins,str):bins={package['name'].rsplit('/',1)[-1]:bins}
        require(isinstance(bins,dict),'unexpected bin type')
        modules_parent=key.rsplit('node_modules/',1)[0]+'node_modules'
        for name,target in bins.items():
            require(isinstance(name,str) and '/' not in name and name not in ('','.','..'),'invalid bin name')
            require(isinstance(target,str),'invalid bin target')
            while target.startswith('./'):target=target[2:]
            safe_relative(target);require(target in source['files'],'bin target missing from reviewed source')
            bin_path=modules_parent+'/.bin/'+name
            bin_relative=bin_path.removeprefix('node_modules/')
            value=posixpath.relpath(key+'/'+target,posixpath.dirname(bin_path))
            bin_candidates.setdefault(bin_relative,set()).add(value)
        packages.append({'path':key,'version':entry['version'],'resolved':entry['resolved'],'integrity':entry['integrity']})
    hidden_path=FIXTURE/'node_modules/.package-lock.json';hidden=json.loads(hidden_path.read_bytes())
    require(hidden.get('lockfileVersion')==3 and set(hidden['packages'])==set(lock)-{''},'hidden lock package set changed')
    for key,entry in hidden['packages'].items():
        require(all(entry.get(field)==lock[key].get(field) for field in ('version','resolved','integrity')),'hidden lock identity mismatch')
    expected['.package-lock.json']=digest_file(hidden_path)
    links={}
    for name,candidates in bin_candidates.items():
        path=FIXTURE/'node_modules'/name
        require(path.is_symlink(),'generated bin link missing')
        value=path.readlink().as_posix()
        require(value in candidates,'generated bin link target unreviewed')
        require(path.resolve(strict=True).is_relative_to((FIXTURE/'node_modules').resolve(strict=True)),'generated bin link escapes tree')
        links[name]=value
    check_files(FIXTURE/'node_modules',expected,expected_links=links)
    manifest={'files':expected,'bin_links':links,'packages':packages}
    return {'verified':True,'packages':len(packages),'unique_archives':len(archives),'archive_member_files':file_count,'generated_file_count':1,'bin_links':len(links),'colliding_bin_names':sum(len(v)>1 for v in bin_candidates.values()),'source_manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'payload_execution':False},manifest

if __name__=='__main__':
    result,manifest=verify()
    print(json.dumps(result,sort_keys=True))
