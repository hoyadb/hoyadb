// TC-0046 APP10: real browser acceptance must not depend on prior output directories.
import assert from 'node:assert/strict';
import {execFile} from 'node:child_process';
import {copyFile,mkdtemp,mkdir,readFile,rm,stat,symlink} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {fileURLToPath} from 'node:url';
import {promisify} from 'node:util';

const repo=fileURLToPath(new URL('../../../',import.meta.url));
test('real browser writes acceptance report without an existing target directory',{timeout:120000},async()=>{
 const root=await mkdtemp(join(tmpdir(),'hoyadb-browser-checkout-'));
 try{
  for(const name of ['tools','examples'])await symlink(join(repo,name),join(root,name),'dir');
  await assert.rejects(stat(join(root,'target')),{code:'ENOENT'});
  const {stdout}=await promisify(execFile)(process.execPath,[join(repo,'tools/javascript/scripts/application-browser.mjs')],{cwd:root,timeout:110000});
  const report=join(root,'target/binding-application/browser.json');
  assert.equal(JSON.parse(await readFile(report,'utf8')).status,'passed');
  process.stdout.write(stdout);
  await mkdir(join(repo,'target/binding-application'),{recursive:true});
  await copyFile(report,join(repo,'target/binding-application/browser.json'));
 }finally{await rm(root,{recursive:true,force:true});}
});
