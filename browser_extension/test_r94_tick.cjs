const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const code=fs.readFileSync(__dirname+'/tick.js','utf8');
const jobs=new Map(),pending=[];let id=0,handler;
const context={chrome:{runtime:{id:'ext',sendMessage:()=>new Promise((resolve,reject)=>pending.push({resolve,reject})),onMessage:{addListener:f=>handler=f}}},document:{addEventListener(){}},HTMLMediaElement:class{},setTimeout:(fn,delay)=>{jobs.set(++id,{fn,delay});return id;},clearTimeout:i=>jobs.delete(i)};
vm.createContext(context);vm.runInContext(code,context);
let n=0;
const check=(a,b)=>{assert.equal(a,b);n++};
const flush=()=>new Promise(r=>setImmediate(r));
const next=()=>{const [i,j]=jobs.entries().next().value;jobs.delete(i);j.fn();return j.delay};
(async()=>{
 check(pending.length,1);
 let startReply;check(handler({type:'nathud-start'},null,r=>startReply=r),true);
 await flush();check(startReply.paired,true);
 // An old poll gets unpaired while the popup has already requested start.
 pending.shift().resolve({paired:false});await flush();
 check(jobs.size,1);check(next(),0);check(pending.length,1);
 pending.shift().resolve({paired:true,connected:false});await flush();
 check(jobs.size,1);check(next(),2500);
 pending.shift().resolve({paired:true,connected:true});await flush();
 check(jobs.size,1);check(next(),400);
 pending.shift().reject(Error('temporary worker failure'));await flush();
 check(jobs.size,1);check(next(),800);
 pending.shift().resolve({paired:false});await flush();
 check(jobs.size,0);
 // Explicit restart of an idle loop succeeds; disconnect stops it again.
 handler({type:'nathud-start'},null,r=>startReply=r);
 pending.shift().resolve({paired:true,connected:true});await flush();
 check(startReply.connected,true);check(next(),400);
 pending.shift().resolve({paired:false});await flush();check(jobs.size,0);
 // Repeated injection is safe.
 vm.runInContext(code,context);check(pending.length,0);
 console.log('PASS: '+n+' content-script lifecycle assertions');
})().catch(e=>{console.error(e);process.exitCode=1});
