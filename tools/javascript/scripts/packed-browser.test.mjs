// DEF-0080 / TC-0036: exercise the served import map with real installed modules.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {mkdtemp,readFile,rm} from 'node:fs/promises';
import {createServer} from 'node:net';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {fileURLToPath} from 'node:url';

const repo=fileURLToPath(new URL('../../../',import.meta.url));
const pause=()=>new Promise(resolve=>setTimeout(resolve,50));
test('packed browser resolves the testing package application dependency',{timeout:120000},async()=>{
 const port=createServer();
 await new Promise((resolve,reject)=>{port.once('error',reject);port.listen(8878,'127.0.0.1',resolve);});
 await new Promise(resolve=>port.close(resolve));
 const profile=await mkdtemp(join(tmpdir(),'hoyadb-packed-imports-'));
 const server=spawn(process.execPath,[join(repo,'tools/javascript/scripts/packed-consumer.mjs'),'--serve'],{cwd:repo,detached:true});
 let output='';
 const capture=bytes=>{output=(output+bytes).slice(-1048576);};
 server.stdout.on('data',capture);server.stderr.on('data',capture);
 let browser,socket;
 try{
  for(let n=0;n<1000&&!output.includes('PACKED_BROWSER_SERVER');n++){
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
  await c('Page.enable');await c('Page.navigate',{url:'http://127.0.0.1:8878/browser.html'});
  for(let n=0;n<100;n++){
   const ready=await c('Runtime.evaluate',{expression:'document.readyState==="complete"&&!!document.querySelector("script[type=importmap]")',returnByValue:true});
   if(ready.result.value)break;await pause();
  }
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
  try{process.kill(-server.pid,'SIGTERM');}catch(error){if(error.code!=='ESRCH')throw error;}
  if(server.exitCode===null&&server.signalCode===null)await once(server,'exit');
  await rm(profile,{recursive:true,force:true});
  assert.equal(server.exitCode,0,output);
 }
});
