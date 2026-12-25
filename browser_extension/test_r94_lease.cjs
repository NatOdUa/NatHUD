// Pair lease expiry can occur while a command awaits the one-shot claim.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const code=fs.readFileSync(__dirname+'/worker.js','utf8');
let assertions=0;
const eq=(a,b)=>{assert.equal(a,b);assertions++;};
async function test({lag,lease,ttl,claim=true,expected}){
 let clock=10000,runs=[],ack;
 const pair={tab:1,epoch:'epoch',token:'fixture',expiresAt:clock+lease};
 const state={track:'a',title:'T',protocol:2,watchUrl:true,seeking:false,actions:['set_like'],liked:false};
 const ctx={chrome:{storage:{session:{get:async()=>({pair})}},scripting:{executeScript:async({args})=>{
   if(args[0]){runs.push(args[0]);return [{result:'acknowledged'}];}
   return [{result:{...state}}];
 }},runtime:{onMessage:{addListener(){}}}},URL,Date:{now:()=>clock},performance:{now:()=>clock-10000},AbortSignal,setTimeout,
 fetch:async(url,opts)=>{
   const data=JSON.parse(opts.body);
   if(url.endsWith('/claim')){clock+=lag;return {ok:true,json:async()=>({granted:true})};}
   if(data.ack){ack=data.ack;return {ok:true,json:async()=>({})};}
   return {ok:true,json:async()=>({command:{id:'id',session:'epoch:doc',track:'a',action:'set_like',args:{liked:true},ttl_ms:ttl,claim}})};
 }};
 vm.createContext(ctx);vm.runInContext(code,ctx);
 await ctx.tick({tab:{id:1},frameId:0,documentId:'doc',url:'https://www.youtube.com/watch?v=a'});
 eq(runs.length,expected===null?0:1);
 eq(ack.status,expected===null?'rejected':'acknowledged');
 if(expected!==null)eq(runs[0].expiresAt,expected);
}
(async()=>{
 await test({lag:150,lease:100,ttl:1000,expected:null});
 await test({lag:100,lease:100,ttl:1000,expected:null});
 await test({lag:20,lease:100,ttl:1000,expected:10100});
 await test({lag:20,lease:1000,ttl:100,expected:10100});
 await test({lag:0,lease:100,ttl:1000,claim:false,expected:10100});
 console.log('PASS: '+assertions+' R9.4 pair lease boundary assertions');
})().catch(e=>{console.error(e);process.exitCode=1});
