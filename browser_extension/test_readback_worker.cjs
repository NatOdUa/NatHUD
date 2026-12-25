// Synthetic Chrome worker and page; no real browser or network.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
let count=0;
const eq=(a,b)=>{assert.equal(a,b);count++};
async function scenario({expired=false,changed=false,old=false,seek=false,ad=false,navigation=false,docLost=false}={}){
 const pair={tab:1,token:'test',epoch:'ep'};let epoch=pair.epoch,clock=100,reads=0,executed=0,ack=null;
 const state={track:'a',title:'test',playing:true,muted:false,volume:50,position:10,duration:100,actions:['pause','seek','next'],protocol:2,seeking:false};
 const chrome={runtime:{onMessage:{addListener:()=>{}}},storage:{session:{get:async()=>({pair:{...pair,epoch}})}},scripting:{executeScript:async(o)=>{
    eq(o.target.documentIds[0],'doc');const c=o.args[0];if(!c){reads++;if(docLost&&reads===2)throw new Error('document was replaced'); if(seek&&reads===2)state.seeking=true;if(seek&&reads>=3)state.seeking=false;return [{result:{...state}}];}
    executed++;eq(c.track,'a');if(!old)eq(Number.isFinite(c.expiresAt),true);
    if(navigation){state.track='b';state.title='new video';}
    else if(seek)state.position=55;else state.playing=false;return [{result:'acknowledged'}];
 }}};
 const context={chrome,performance:{now:()=>clock},AbortSignal,Date,URL,setTimeout:(fn)=>{clock+=100;fn()},fetch:async(url,request)=>{
   const payload=JSON.parse(request.body);
   if(payload.ack){ack=payload;return {ok:true,json:async()=>({command:null})};}
   if(expired)clock+=2000;if(changed)epoch='new';
   return {ok:true,json:async()=>({command:{id:'cmd',session:'ep:doc',track:'a',action:navigation?'next':seek?'seek':'pause',args:seek?{seconds:55}:{},...(old?{}:{ttl_ms:1000})}})};
 }};
 vm.createContext(context);vm.runInContext(fs.readFileSync(__dirname+'/worker.js','utf8'),context);
 await context.tick({tab:{id:1},frameId:0,documentId:'doc'});
 eq(executed,expired||changed||old?0:1);
 if(changed||docLost)eq(ack,null);else {eq(ack.ack.id,'cmd');eq(ack.ack.status,expired||old?'rejected':'acknowledged');eq(ack.ack.readback,2);eq(ack.state.playing,expired||old||seek||navigation);if(navigation)eq(ack.state.track,'b');if(seek){eq(ack.state.seeking,false);eq(ack.state.position,55);eq(reads>=3,true);}}
}
// Tick integration: capabilities must be derived from the current document/read.
async function historyTickScenario(){
 const pair={tab:1,token:'test',epoch:'ep'};
 let track='a',watch=true,documentId='doc1',command=null,last=null,passedPrev=null,unexpected=false;
 const chrome={runtime:{onMessage:{addListener:()=>{}}},storage:{session:{get:async()=>({pair})}},scripting:{executeScript:async(o)=>{
   eq(o.target.documentIds[0],documentId);
   const [c,prev]=o.args;
   if(c){passedPrev=prev;track=unexpected?'unexpected':prev;return [{result:'acknowledged'}]}
   return [{result:{track,title:'test',playing:true,muted:false,volume:50,position:10,duration:100,actions:prev&&prev!==track?['prev']:[],protocol:2,seeking:false,watchUrl:watch}}]
 }}};
 const ctx={chrome,performance:{now:()=>100},AbortSignal,Date,URL,setTimeout,fetch:async(url,request)=>{
   last=JSON.parse(request.body);
   return {ok:true,json:async()=>({command:last.ack?null:command})}
 }};
 vm.createContext(ctx);vm.runInContext(fs.readFileSync(__dirname+'/worker.js','utf8'),ctx);
 const tick=()=>ctx.tick({tab:{id:1},frameId:0,documentId});
 await tick();eq(last.state.actions.includes('prev'),false);
 track='b';await tick();eq(last.state.actions.includes('prev'),true);
 track='a';await tick();eq(last.state.actions.includes('prev'),true);
 command={id:'back',session:'ep:doc1',track:'a',action:'prev',args:{},ttl_ms:3000};
 await tick();eq(passedPrev,'b');eq(last.state.track,'b');eq(last.ack.status,'acknowledged');
 // A reported ACK is insufficient if the separate readback proves a different destination.
 command={...command,id:'back2',track:'b'};unexpected=true;
 await tick();eq(passedPrev,'a');eq(last.state.track,'unexpected');eq(last.ack.status,'error');
 command=null;watch=false;await tick();eq(last.state.actions.includes('prev'),false);
 watch=true;documentId='doc2';await tick();eq(last.state.actions.includes('prev'),false);
}
(async()=>{for(const c of [{},{expired:true},{changed:true},{old:true},{seek:true},{navigation:true},{navigation:true,docLost:true}])await scenario(c);
// Verify recordWatchHistory tracks watched /watch?v= videos without touching history.back
const hCtx={chrome:{runtime:{onMessage:{addListener:()=>{}}},storage:{session:{get:async()=>({pair:null})}},scripting:{executeScript:async()=>[]}},performance:{now:()=>0},AbortSignal,Date,URL,setTimeout};
vm.createContext(hCtx);vm.runInContext(fs.readFileSync(__dirname+'/worker.js','utf8'),hCtx);
eq(hCtx.recordWatchHistory(1,'e1',{track:'vid1',protocol:2,watchUrl:true}),null);
eq(hCtx.recordWatchHistory(1,'e1',{track:'vid2',protocol:2,watchUrl:true}),'vid1');
eq(hCtx.recordWatchHistory(1,'e1',{track:'ad',protocol:1,watchUrl:true}),null);
eq(hCtx.recordWatchHistory(1,'e1',{track:'vid1',protocol:2,watchUrl:true},'vid1'),null);
// A manual revisit is a new entry; only an acknowledged explicit Prev pops it.
eq(hCtx.recordWatchHistory(1,'e1',{track:'vid2',protocol:2,watchUrl:true}),'vid1');
eq(hCtx.recordWatchHistory(1,'e1',{track:'vid1',protocol:2,watchUrl:true}),'vid2');
eq(hCtx.recordWatchHistory(1,'e1',{track:'vid2',protocol:2,watchUrl:true},'vid2'),'vid1');
eq(hCtx.recordWatchHistory(1,'e1:other-document',{track:'vid2',protocol:2,watchUrl:true}),null);
await historyTickScenario();
console.log(`PASS: ${count} synthetic browser-worker assertions`);})().catch(e=>{console.error(e);process.exitCode=1});
