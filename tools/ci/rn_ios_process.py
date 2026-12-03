"""Reviewed finite owned-process phases; raw invocations/logs remain job-local.

Promoted unchanged function bodies from ordinary bundle V2 and the reviewed
owned-group cleanup. No subprocess starts during import or pure mocked tests.
"""
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import time

def require(value,name):
 if not value:raise ValueError(name)

def record(path):
 path=Path(path);before=path.lstat()
 require(stat.S_ISREG(before.st_mode) and path.resolve(strict=True)==path,'canonical-artifact-required')
 identity=lambda s:(s.st_dev,s.st_ino,s.st_mode,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
 digest=hashlib.sha256()
 with path.open('rb') as stream:
  require(identity(os.fstat(stream.fileno()))==identity(before),'artifact-open-drift')
  while block:=stream.read(1024*1024):digest.update(block)
  require(identity(os.fstat(stream.fileno()))==identity(before),'artifact-read-drift')
 require(identity(path.lstat())==identity(before),'artifact-path-drift')
 return {'bytes':before.st_size,'sha256':digest.hexdigest()}

def write(path,value):
 with Path(path).open('x') as stream:stream.write(json.dumps(value,sort_keys=True,indent=2)+'\n')

def run_phase(phase,inputs,*,integrity,cleanup,popen):
 root=Path(inputs['output_root']);c=inputs['commands'][phase];parent=dict(os.environ)
 for output in c['outputs']:
  require(not Path(output).exists() and not Path(output).is_symlink(),'prior-output-exists')
 required={}
 for previous in c['predecessors']:
  outcome=json.loads((root/(previous+'-outcome.json')).read_bytes())
  require(outcome.get('ok') is True,'prerequisite-incomplete');required.update(outcome['output_files'])
 before_inputs={path:record(path) for path in c['input_files']}
 require(all(required.get(path)==value for path,value in before_inputs.items()),'prerequisite-artifact-drift')
 pre=integrity();write(root/(phase+'-source-before.json'),pre)
 write(root/(phase+'-actual-invocation-local.json'),{'command':c})
 p=None;failure=None;timed=False;code=None;cleaned=None
 with Path(c['stdout']).open('xb') as out,Path(c['stderr']).open('xb') as err:
  try:
   p=popen(['/usr/bin/sandbox-exec','-p',c['profile'],*c['argv']],cwd=c['cwd'],env=c['environment'],stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True)
   try:p.wait(timeout=c['seconds'])
   except subprocess.TimeoutExpired:timed=True
   except BaseException as error:failure=type(error).__name__
   finally:cleaned=cleanup(p,p.pid);code=p.returncode
  except BaseException as error:failure=type(error).__name__
 execution={'phase':phase,'pid':p.pid if p else None,'exit':code,'timed_out':timed,'error_type':failure,'cleanup':cleaned,
            'operation_verified':False,'stdout':record(c['stdout']),'stderr':record(c['stderr'])}
 write(root/(phase+'-execution-outcome.json'),execution)
 post=None;verification_error=None;outputs={};after_inputs={}
 try:
  post=integrity()
  after_inputs={path:record(path) for path in c['input_files']}
  outputs={path:record(path) for path in c['outputs']}
  require(all(value['bytes']>0 for value in outputs.values()),'empty-output')
 except (Exception,KeyboardInterrupt) as error:verification_error=type(error).__name__
 result={**execution,'platform_acceptance':False,'verification_error_type':verification_error,
         'source_prepost_equal':post is not None and pre==post,'artifact_inputs_equal':before_inputs==after_inputs,
         'parent_environment_unchanged':parent==dict(os.environ),'output_files':outputs}
 result['ok']=(code==0 and not timed and failure is None and cleaned is not None and not cleaned['cleanup_incomplete']
               and verification_error is None and result['source_prepost_equal'] and result['artifact_inputs_equal'] and result['parent_environment_unchanged'])
 write(root/(phase+'-outcome.json'),result)
 return result

def group_exists(group):
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    return True

def cleanup(process, group):
    result = {'cli_reaped': False, 'cleanup_incomplete': False,
              'term_wait_timed_out': False, 'cleanup_errors': []}
    try:
        os.killpg(group, signal.SIGTERM)
    except ProcessLookupError:
        pass
    except BaseException as error:
        result['cleanup_errors'].append(type(error).__name__)
    try:
        process.wait(timeout=5)
        result['cli_reaped'] = True
    except subprocess.TimeoutExpired:
        result['term_wait_timed_out'] = True
    except BaseException as error:
        result['cleanup_errors'].append(type(error).__name__)
    try:
        if group_exists(group):
            os.killpg(group, signal.SIGKILL)
        if not result['cli_reaped']:
            try:
                process.wait(timeout=5)
                result['cli_reaped'] = True
            except BaseException as error:
                result['cleanup_errors'].append(type(error).__name__)
        deadline = time.monotonic() + 5
        while group_exists(group):
            if time.monotonic() >= deadline:
                result['cleanup_incomplete'] = True
                break
            time.sleep(0.025)
    except BaseException as error:
        result['cleanup_errors'].append(type(error).__name__)
    result['cleanup_incomplete'] |= not result['cli_reaped'] or bool(result['cleanup_errors'])
    return result
