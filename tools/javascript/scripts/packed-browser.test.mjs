// DEF-0080 / TC-0036: exercise the served import map with real installed modules.
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {mkdir,mkdtemp,readFile,rm,writeFile} from 'node:fs/promises';
import {createServer} from 'node:net';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {fileURLToPath} from 'node:url';

const repo=fileURLToPath(new URL('../../../',import.meta.url));
const pause=()=>new Promise(resolve=>setTimeout(resolve,50));
test('packed browser resolves installed modules after delayed server startup',{timeout:120000},async t=>{
 const port=createServer();
 await new Promise((resolve,reject)=>{port.once('error',reject);port.listen(8878,'127.0.0.1',resolve);});
 await new Promise(resolve=>port.close(resolve));
 const profile=await mkdtemp(join(tmpdir(),'hoyadb-packed-imports-'));
 let output='';
 const capture=bytes=>{output=(output+bytes).slice(-1048576);};
 let server,browser,socket;
 try{
  const python=spawnSync('python3',['-c','import sys; print(sys.executable)'],{encoding:'utf8'});
  assert.equal(python.status,0,python.stderr);
  const bin=join(profile,'fixture-bin'),start=join(profile,'start-server');
  await mkdir(bin);
  await writeFile(join(bin,'python3'),'#!/bin/sh\nif [ "${1##*/}" = consumer_server.py ]; then\n while [ ! -f "$HOYADB_FIXTURE_START" ]; do /bin/sleep 0.05; done\n /bin/sleep 8\nfi\nexec "$HOYADB_FIXTURE_PYTHON" "$@"\n',{mode:0o755});
  server=spawn(process.execPath,[join(repo,'tools/javascript/scripts/packed-consumer.mjs'),'--serve'],{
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
  await c('Page.enable');await writeFile(start,'start the owned delayed server\n');
  const url='http://127.0.0.1:8878/browser.html';let serving=false;
  // Share the original 50-second server budget: a printed URL is not readiness.
  while(Date.now()<serverDeadline){
   assert.equal(server.exitCode,null,output);
   try{
    const response=await fetch(url,{signal:AbortSignal.timeout(Math.max(1,Math.min(1000,serverDeadline-Date.now())))});
    if(response.ok&&(await response.text()).includes('<script type="importmap">')){serving=true;break;}
   }catch{/* The owned server can still be starting; the deadline stays fixed. */}
   await pause();
  }
  assert.ok(serving,'owned packed-consumer HTTP server did not become ready: '+output);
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
