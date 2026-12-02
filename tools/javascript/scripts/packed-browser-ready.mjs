// DEF-0080: retain the packed fixture's existing HTTP admission and deadline.
import {get} from 'node:http';
const pause=()=>new Promise(resolve=>setTimeout(resolve,50));
const fact=value=>typeof value==='string'?value.slice(0,80):null;

export async function waitForPackedPage(url,deadline,assertRunning){
 const result={ready:false,attempts:0,last:null,lastResponse:null,firstError:null};
 while(Date.now()<deadline){
  assertRunning();
  result.attempts++;
  try{
   const response=await fetch(url,{signal:AbortSignal.timeout(Math.max(1,Math.min(1000,deadline-Date.now())))});
   const importMap=response.ok?(await response.text()).includes('<script type="importmap">'):null;
   result.last={kind:'response',status:response.status,importMap};
   result.lastResponse=result.last;
   if(importMap){result.ready=true;break;}
  }catch(error){
   result.last={kind:'error',name:fact(error?.name),code:fact(error?.cause?.code)};
   result.firstError??=result.last;
  }
  await pause();
 }
 return result;
}

// Diagnostic only: this observation cannot satisfy the fetch admission above.
export function observePackedHTTP(url){
 return new Promise(resolve=>{
  const result={connected:false,status:null,importMap:null,bytes:0,error:null};
  let request,finished=false;
  const timer=setTimeout(()=>finish('timeout'),1000);
  function finish(kind,error){
   if(finished)return;
   finished=true;clearTimeout(timer);
   if(error)result.error={name:fact(error?.name),code:fact(error?.code)};
   request?.destroy();resolve({...result,kind});
  }
  try{
   request=get(url,{agent:false},response=>{
    result.status=response.statusCode;const chunks=[];
    response.on('data',chunk=>{
     result.bytes+=chunk.length;
     if(result.bytes>65536)finish('body-limit');else chunks.push(chunk);
    });
    response.on('end',()=>{result.importMap=Buffer.concat(chunks).toString('utf8').includes('<script type="importmap">');finish('complete');});
    response.on('error',error=>finish('error',error));
   });
   request.on('socket',socket=>socket.once('connect',()=>{result.connected=true;}));
   request.on('error',error=>finish('error',error));
  }catch(error){finish('error',error);}
 });
}
