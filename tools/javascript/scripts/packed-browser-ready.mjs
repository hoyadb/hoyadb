// DEF-0080: retain the packed fixture's existing HTTP admission and deadline.
const pause=()=>new Promise(resolve=>setTimeout(resolve,50));

export async function waitForPackedPage(url,deadline,assertRunning){
 const result={ready:false,attempts:0,last:null,lastResponse:null,firstError:null};
 const fact=value=>typeof value==='string'?value.slice(0,80):null;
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
