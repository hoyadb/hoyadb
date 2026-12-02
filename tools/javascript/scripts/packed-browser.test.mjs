// DEF-0080 / TC-0036: exercise the served import map with real installed modules.
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {mkdir,mkdtemp,readFile,rm,writeFile} from 'node:fs/promises';
import {createServer} from 'node:net';
import {tmpdir} from 'node:os';
import {basename,isAbsolute,join} from 'node:path';
import {test} from 'node:test';
import {fileURLToPath} from 'node:url';
import {observePackedHTTP,waitForPackedPage} from './packed-browser-ready.mjs';

const repo=fileURLToPath(new URL('../../../',import.meta.url));
const pause=()=>new Promise(resolve=>setTimeout(resolve,50));
test('packed browser resolves installed modules after delayed server startup',{timeout:120000},async t=>{
 const started=Date.now(),startup={};
 const port=createServer();
 await new Promise((resolve,reject)=>{port.once('error',reject);port.listen(8878,'127.0.0.1',resolve);});
 await new Promise(resolve=>port.close(resolve));
 const profile=await mkdtemp(join(tmpdir(),'hoyadb-packed-imports-'));
 let output='';
 const capture=bytes=>{
  output=(output+bytes).slice(-1048576);
  for(const [name,marker] of Object.entries({markerMs:'PACKED_BROWSER_SERVER',gateWaitingMs:'HOYADB_FIXTURE_GATE waiting',gateOpenMs:'HOYADB_FIXTURE_GATE open',delayDoneMs:'HOYADB_FIXTURE_GATE delay-done',watchdogMs:'HOYADB_FIXTURE_SERVER watchdog',listeningMs:'HOYADB_FIXTURE_SERVER listening'})){
   if(startup[name]===undefined&&output.includes(marker))startup[name]=Date.now()-started;
  }
 };
 let server,browser,socket;
 try{
  const python=spawnSync('python3',['-c','import sys; print(sys.executable)'],{encoding:'utf8'});
  assert.equal(python.status,0,python.stderr);
  startup.python={absolute:isAbsolute(python.stdout.trim()),basename:basename(python.stdout.trim())};
  startup.optionNamesPresent=Object.fromEntries(['HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','NO_PROXY','NODE_USE_ENV_PROXY','PYTHONHOME','PYTHONPATH','PYTHONEXECUTABLE','__PYVENV_LAUNCHER__'].map(name=>[name,Object.hasOwn(process.env,name)]));
  const bin=join(profile,'fixture-bin'),start=join(profile,'start-server');
  await mkdir(bin);
  await writeFile(join(bin,'python3'),'#!/bin/sh\nif [ "${1##*/}" = consumer_server.py ]; then\n echo "HOYADB_FIXTURE_GATE waiting"\n while [ ! -f "$HOYADB_FIXTURE_START" ]; do /bin/sleep 0.05; done\n echo "HOYADB_FIXTURE_GATE open"\n /bin/sleep 8\n echo "HOYADB_FIXTURE_GATE delay-done"\nfi\nexec "$HOYADB_FIXTURE_PYTHON" "$@"\n',{mode:0o755});
  server=spawn(process.execPath,[join(repo,'tools/javascript/scripts/packed-consumer.mjs'),'--serve','--diagnose-server'],{
   cwd:repo,detached:true,env:{...process.env,PATH:bin+':'+process.env.PATH,
    HOYADB_FIXTURE_START:start,HOYADB_FIXTURE_PYTHON:python.stdout.trim()}
  });
  server.stdout.on('data',capture);server.stderr.on('data',capture);
  const serverDeadline=Date.now()+50000;
  while(Date.now()<serverDeadline&&!output.includes('PACKED_BROWSER_SERVER')){
   assert.equal(server.exitCode,null,output);await pause();
  }
  assert.ok(output.includes('PACKED_BROWSER_SERVER'),output);
  browser=spawn(process.env.HOYADB_CHROME??'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',[
   '--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking',
   '--remote-debugging-port=0',`--user-data-dir=${profile}`,'about:blank'
  ],{stdio:'ignore'});
  let endpoint;
  for(let n=0;n<100;n++){
   try{endpoint=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n');break;}
   catch{await pause();}
  }
  assert.ok(endpoint,'installed Chrome starts');
  socket=new WebSocket(`ws://127.0.0.1:${endpoint[0]}${endpoint[1]}`);
  await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
  let id=0;const pending=new Map();
  socket.onmessage=event=>{const value=JSON.parse(event.data);if(value.id&&pending.has(value.id)){pending.get(value.id)(value);pending.delete(value.id);}};
  async function call(method,params={},sessionId){
   const key=++id;let timer;
   const result=new Promise((resolve,reject)=>{pending.set(key,resolve);timer=setTimeout(()=>reject(Error('timeout '+method)),30000);});
   socket.send(JSON.stringify({id:key,method,params,...(sessionId?{sessionId}:{})}));
   try{const value=await result;assert.equal(value.error,undefined,JSON.stringify(value.error));return value.result;}
   finally{clearTimeout(timer);pending.delete(key);}
  }
  const {targetId}=await call('Target.createTarget',{url:'about:blank'});
  const {sessionId}=await call('Target.attachToTarget',{targetId,flatten:true});
  const c=(method,params)=>call(method,params,sessionId);
  await c('Page.enable');startup.chromeAttachedMs=Date.now()-started;await writeFile(start,'start the owned delayed server\n');
  startup.gateReleasedMs=Date.now()-started;
  const url='http://127.0.0.1:8878/browser.html';
  // Share the original 50-second server budget: a printed URL is not readiness.
  const serving=await waitForPackedPage(url,serverDeadline,()=>assert.equal(server.exitCode,null,output));
  startup.http={...serving,finishedMs:Date.now()-started};
  assert.ok(serving.ready,'owned packed-consumer HTTP server did not become ready: '+output);
  const navigation=await c('Page.navigate',{url});
  t.diagnostic('navigation '+JSON.stringify(navigation));
  assert.equal(navigation.errorText,undefined,JSON.stringify(navigation));
  let loaded=false;
  for(let n=0;n<100;n++){
   const ready=await c('Runtime.evaluate',{expression:'location.href==='+JSON.stringify(url)+'&&document.readyState==="complete"&&!!document.querySelector("script[type=importmap]")',returnByValue:true});
   if(ready.result.value){loaded=true;break;}await pause();
  }
  assert.ok(loaded,'packed page and import map were not loaded');
  const result=await c('Runtime.evaluate',{expression:`(async()=>{
   const testing=await import('@hoyadb/testing');
   const application=await import('@hoyadb/client/application');
   return {transport:typeof testing.createFakeTransport,encode:typeof application.encodeJson,decode:typeof application.decodeJson};
  })()`,returnByValue:true,awaitPromise:true});
  assert.equal(result.exceptionDetails,undefined,JSON.stringify(result.exceptionDetails));
  assert.deepEqual(result.result.value,{transport:'function',encode:'function',decode:'function'});
 }finally{
  if(startup.http?.ready===false&&server?.exitCode===null&&server.signalCode===null){
   try{startup.controlHTTP=await observePackedHTTP('http://127.0.0.1:8878/browser.html');}
   catch{startup.controlHTTP={kind:'observer-error'};}
  }
  t.diagnostic('startup '+JSON.stringify(startup));
  socket?.close();
  if(browser){browser.kill('SIGTERM');if(browser.exitCode===null&&browser.signalCode===null)await once(browser,'exit');}
  if(server){
   try{process.kill(-server.pid,'SIGTERM');}catch(error){if(error.code!=='ESRCH')throw error;}
   if(server.exitCode===null&&server.signalCode===null)await once(server,'exit');
  }
  await rm(profile,{recursive:true,force:true});
  if(server)assert.equal(server.exitCode,0,output);
 }
});
