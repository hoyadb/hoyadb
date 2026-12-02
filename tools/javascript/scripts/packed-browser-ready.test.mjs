import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {test} from 'node:test';
import {waitForPackedPage} from './packed-browser-ready.mjs';
import * as readiness from './packed-browser-ready.mjs';

async function fixture(t,handler){
 const server=createServer(handler);
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
 t.after(()=>new Promise((resolve,reject)=>server.close(error=>error?reject(error):resolve())));
 return 'http://127.0.0.1:'+server.address().port+'/browser.html';
}

test('HTTP admission retains the last unsuccessful response without its body',async t=>{
 const url=await fixture(t,(_request,response)=>{response.writeHead(503);response.end('<script type="importmap">{}</script>owned-fixture-private-body');});
 const result=await waitForPackedPage(url,Date.now()+500,()=>{});
 assert.equal(result.ready,false);
 assert.ok(result.attempts>0);
 assert.deepEqual(result.lastResponse,{kind:'response',status:503,importMap:null});
 assert.ok(!JSON.stringify(result).includes('owned-fixture-private-body'));
});

test('HTTP admission reports a successful wrong page as unready',async t=>{
 const url=await fixture(t,(_request,response)=>response.end('<html>wrong fixture</html>'));
 const result=await waitForPackedPage(url,Date.now()+500,()=>{});
 assert.equal(result.ready,false);
 assert.deepEqual(result.lastResponse,{kind:'response',status:200,importMap:false});
});

test('HTTP admission requires the actual import map after a delayed response',async t=>{
 const url=await fixture(t,(_request,response)=>setTimeout(()=>response.end('<script type="importmap">{}</script>'),100));
 let runningChecks=0;
 const result=await waitForPackedPage(url,Date.now()+2000,()=>runningChecks++);
 assert.equal(result.ready,true);
 assert.ok(runningChecks>0);
 assert.deepEqual(result.last,{kind:'response',status:200,importMap:true});
});

test('HTTP admission retains bounded connection failure facts without extending the deadline',async t=>{
 const server=createServer();
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const url='http://127.0.0.1:'+server.address().port+'/browser.html';
 await new Promise(resolve=>server.close(resolve));
 const started=Date.now();
 const result=await waitForPackedPage(url,started+500,()=>{});
 assert.equal(result.ready,false);
 assert.ok(result.attempts>0);
 assert.equal(result.last.kind,'error');
 assert.equal(result.firstError.name,'TypeError');
 assert.equal(result.firstError.code,'ECONNREFUSED');
 assert.ok(Date.now()-started<2000,'existing bounded request and poll budget');
});

test('HTTP admission propagates an owned-process failure',async()=>{
 const failure=Error('owned child exited');
 await assert.rejects(waitForPackedPage('http://127.0.0.1:1/browser.html',Date.now()+500,()=>{throw failure;}),error=>error===failure);
});

test('HTTP admission does not probe after the original deadline',async()=>{
 const result=await waitForPackedPage('http://127.0.0.1:1/browser.html',Date.now()-1,()=>{throw Error('expired probe');});
 assert.deepEqual(result,{ready:false,attempts:0,last:null,lastResponse:null,firstError:null});
});

test('HTTP diagnostics preserve the existing catch behavior for non-Error failures',async t=>{
 t.mock.method(globalThis,'fetch',async()=>{throw null;});
 const result=await waitForPackedPage('http://127.0.0.1:1/browser.html',Date.now()+500,()=>{});
 assert.equal(result.ready,false);
 assert.deepEqual(result.last,{kind:'error',name:null,code:null});
});

test('HTTP diagnostics cap error facts and exclude arbitrary messages',async t=>{
 t.mock.method(globalThis,'fetch',async()=>{const error=Error('owned-fixture-private-message');error.name='x'.repeat(200);error.cause={code:'y'.repeat(200)};throw error;});
 const result=await waitForPackedPage('http://127.0.0.1:1/browser.html',Date.now()+500,()=>{});
 assert.equal(result.ready,false);
 assert.equal(result.last.name,'x'.repeat(80));
 assert.equal(result.last.code,'y'.repeat(80));
 assert.ok(!JSON.stringify(result).includes('owned-fixture-private-message'));
});

test('independent HTTP observation records a complete response without its body',async t=>{
 const url=await fixture(t,(_request,response)=>response.end('<script type="importmap">{}</script>owned-private-control-body'));
 const result=await readiness.observePackedHTTP(url);
 assert.equal(result.kind,'complete');assert.equal(result.connected,true);
 assert.equal(result.status,200);assert.equal(result.importMap,true);
 assert.ok(!JSON.stringify(result).includes('owned-private-control-body'));
});

test('independent HTTP observation distinguishes headers from a stalled body',async t=>{
 const url=await fixture(t,(_request,response)=>{response.writeHead(200);response.flushHeaders();});
 const started=Date.now(),result=await readiness.observePackedHTTP(url);
 assert.equal(result.kind,'timeout');assert.equal(result.connected,true);
 assert.equal(result.status,200);assert.equal(result.importMap,null);
 assert.ok(Date.now()-started<2500,'one-second observation bound');
});

test('independent HTTP observation distinguishes a connection with no response',async t=>{
 const url=await fixture(t,()=>{});
 const result=await readiness.observePackedHTTP(url);
 assert.equal(result.kind,'timeout');assert.equal(result.connected,true);assert.equal(result.status,null);
});

test('independent HTTP observation caps response buffering',async t=>{
 const url=await fixture(t,(_request,response)=>response.end('owned-private-control-body'.repeat(5000)));
 const result=await readiness.observePackedHTTP(url);
 assert.equal(result.kind,'body-limit');assert.equal(result.status,200);assert.equal(result.importMap,null);
 assert.ok(!JSON.stringify(result).includes('owned-private-control-body'));
});

test('independent HTTP observation records refusal without a message or URL',async()=>{
 const server=createServer();await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const url='http://127.0.0.1:'+server.address().port+'/owned-private-control-url';
 await new Promise(resolve=>server.close(resolve));
 const result=await readiness.observePackedHTTP(url);
 assert.equal(result.kind,'error');assert.equal(result.connected,false);assert.equal(result.error.code,'ECONNREFUSED');
 assert.ok(!JSON.stringify(result).includes('owned-private-control-url'));
});
