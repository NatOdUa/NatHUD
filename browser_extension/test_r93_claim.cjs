const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const code=fs.readFileSync(__dirname+'/worker.js','utf8');
const state={track:'a',title:'A',protocol:2,watchUrl:true,seeking:false,actions:['set_like'],liked:false};
async function test(grant,rotate=false){
 let runs=0,claim=0,ack,exchanges=0;
 let pair={tab:1,epoch:'epoch',token:'token',expiresAt:Date.now()+10000};
 const ctx={chrome:{storage:{session:{get:async()=>({pair})}},scripting:{executeScript:async({args})=>{
    if(args[0]){runs++;return [{result:'acknowledged'}];}
    return [{result:{...state}}];
 }},runtime:{onMessage:{addListener(){}}}},URL,Date,performance,AbortSignal,fetch:async(url,opts)=>{
   const data=JSON.parse(opts.body);
   if(url.endsWith('/claim')){
      claim++;
      assert.deepEqual(data,{id:'id',session:'epoch:doc',track:'a'});
      if(rotate)pair={...pair,epoch:'new'};
      return {ok:true,json:async()=>({granted:grant})};
   }
   assert.equal(data.state.claimVersion,1);
   exchanges++;if(data.ack){ack=data.ack;return {ok:true,json:async()=>({})};}
   return {ok:true,json:async()=>({command:{id:'id',session:'epoch:doc',track:'a',action:'set_like',args:{liked:true},ttl_ms:1000,claim:true}})};
 },setTimeout};
 vm.createContext(ctx);vm.runInContext(code,ctx);
 await ctx.tick({tab:{id:1},frameId:0,documentId:'doc',url:'https://www.youtube.com/watch?v=a'});
 assert.equal(claim,1);assert.equal(runs,grant&&!rotate?1:0);if(!rotate)assert.equal(ack.status,grant?'acknowledged':'rejected');
 return 4;
}
(async()=>{let n=0;n+=await test(true);n+=await test(false);n+=await test(true,true);console.log('PASS: '+n+' claim/scope assertions');})().catch(e=>{console.error(e);process.exitCode=1});
