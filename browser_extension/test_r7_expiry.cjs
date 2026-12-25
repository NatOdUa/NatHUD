// R7 synthetic worker protocol test; no real browser.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');let n=0;
const eq=(a,b)=>{assert.equal(a,b);n++};
async function test(action,ttl,latency){
 const pair={tab:1,epoch:'epoch',token:'fixture'},state={track:'a',title:'T',playing:true,muted:false,volume:50,position:10,duration:100,actions:[action],protocol:2,seeking:false};
 let written=0,clock=0,ack=null;
 const chrome={runtime:{onMessage:{addListener(){}}},storage:{session:{get:async()=>({pair})}},scripting:{executeScript:async o=>{
   const c=o.args[0];if(!c)return [{result:{...state}}];
   written++;eq(Number.isFinite(c.expiresAt),true);eq(c.action,action);return [{result:'acknowledged'}];
 }}};
 const ctx={chrome,performance:{now:()=>clock},Date,URL,AbortSignal,setTimeout,fetch:async(u,r)=>{
   const body=JSON.parse(r.body);if(body.ack){ack=body.ack;return {ok:true,json:async()=>({})}}
   clock+=latency;return {ok:true,json:async()=>({command:{id:'c',session:'epoch:doc',track:'a',action,args:{},...(ttl===null?{}:{ttl_ms:ttl})}})};
 }};
 vm.createContext(ctx);vm.runInContext(fs.readFileSync(__dirname+'/worker.js','utf8'),ctx);
 await ctx.tick({tab:{id:1},frameId:0,documentId:'doc'});
 const allowed=typeof ttl==='number'&&ttl>=0&&ttl<=4000&&latency<ttl;
 eq(written,allowed?1:0);eq(ack.status,allowed?'acknowledged':'rejected');
}
(async()=>{for(const a of ['set_volume','next','play_pause','seek','pause'])for(const [ttl,lag] of [[null,0],[150,200],[150,50],[5000,0],[-1,0],[0,0]])await test(a,ttl,lag);console.log('PASS: '+n+' R7 browser expiry assertions')})().catch(e=>{console.error(e);process.exitCode=1});
