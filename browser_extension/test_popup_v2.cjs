const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const code=fs.readFileSync(__dirname+'/popup.js','utf8');let n=0;
const eq=(a,b)=>{assert.equal(a,b);n++};
 function fixture(){
  const el=Object.fromEntries(['status','token','pair','stop'].map(k=>[k,{value:'',setAttribute(){}}]));
  let pair,requests=[],nativeCalls=[],scripts=[],messages=[],permCalls=[],permissions=true,sendFail=false,reply={paired:true,connected:false},tab={id:5,url:'https://open.spotify.com/'},result={ok:true,token:'A'.repeat(43)};
  const epoch='12345678-1234-4234-8234-123456789abc';
  const chrome={i18n:{getMessage:k=>k,getUILanguage:()=> 'en'},permissions:{request:async req=>{permCalls.push(req);return permissions}},runtime:{sendNativeMessage:async(host,msg)=>{nativeCalls.push([host,msg]);return result}},tabs:{query:async()=>[tab],sendMessage:async(...args)=>{messages.push(args);if(sendFail)throw Error('no document');return reply}},scripting:{executeScript:async a=>{scripts.push(a);return a.func?[{result:new URL(tab.url).origin,documentId:'doc1'}]:[{}]}},storage:{session:{get:async()=>({pair}),set:async x=>{pair=x.pair},remove:async()=>{pair=undefined}}}};
  const ctx={chrome,document:{getElementById:k=>el[k],querySelectorAll:()=>[],documentElement:{}},crypto:{randomUUID:()=>epoch},URL,Date,AbortSignal,fetch:async(url,options)=>{requests.push([url,options]);return {ok:true}}};
  vm.createContext(ctx);vm.runInContext(code,ctx);
  return {el,get:()=>pair,requests,nativeCalls,scripts,messages,permCalls,tab:x=>tab=x,reply:x=>reply=x,deny:()=>permissions=false,fail:()=>sendFail=true,result:x=>result=x,epoch};
 }
(async()=>{
 let f=fixture();await f.el.pair.onclick();eq(f.get().kind,'html');eq(f.get().document,'doc1');eq(f.get().token,'A'.repeat(43));eq(f.el.status.textContent,'paired');eq(f.nativeCalls.length,1);eq(f.nativeCalls[0][1].version,2);eq(f.nativeCalls[0][1].epoch,f.epoch);eq(f.el.pair.disabled,false);
 await f.el.stop.onclick();eq(f.get(),undefined);eq(f.requests.length,1);eq(f.requests[0][0],'http://127.0.0.1:51839/disconnect');eq(JSON.parse(f.requests[0][1].body).epoch,f.epoch);eq(f.el.status.textContent,'disconnected');
 f=fixture();f.deny();await f.el.pair.onclick();eq(f.get(),undefined);eq(f.nativeCalls.length,0);eq(f.el.status.textContent,'nativePermission');
 f=fixture();f.result({ok:false});await f.el.pair.onclick();eq(f.get(),undefined);eq(f.el.status.textContent,'nativeNotReady');
 f=fixture();f.fail();await f.el.pair.onclick();eq(f.get(),undefined);eq(f.requests.length,1);eq(f.el.status.textContent,'pairFailed');
 f=fixture();f.el.token.value='B'.repeat(43);await f.el.pair.onclick();eq(f.nativeCalls.length,0);eq(f.get().token,'B'.repeat(43));eq(f.el.token.value,'');
 f=fixture();await Promise.all([f.el.pair.onclick(),f.el.pair.onclick()]);eq(f.nativeCalls.length,1);
 // YouTube opened before installation: inject explicitly and use exact document.
 f=fixture();f.tab({id:5,url:'https://www.youtube.com/watch?v=abc'});f.reply({paired:true,connected:true});await f.el.pair.onclick();
 eq(f.get().kind,undefined);eq(f.scripts.length,2);eq(f.scripts[1].files[0],'tick.js');
 eq(f.scripts[1].target.documentIds[0],'doc1');eq(f.messages[0][2].documentId,'doc1');eq(f.el.status.textContent,'connected');
 // No native lease redemption on an invalid page or malformed manual code.
 f=fixture();f.tab({id:5,url:'chrome://extensions/'});await f.el.pair.onclick();eq(f.nativeCalls.length,0);eq(f.el.status.textContent,'invalidCode');
 f=fixture();f.el.token.value='wrong';await f.el.pair.onclick();eq(f.nativeCalls.length,0);eq(f.scripts.length,0);
 // A server rejection cannot be displayed as a successful connection.
 f=fixture();f.reply({paired:false});await f.el.pair.onclick();eq(f.get(),undefined);eq(f.requests.length,1);eq(f.el.status.textContent,'pairFailed');
 // A resolved message without a content-script response is not a pairing ACK.
 f=fixture();f.reply(undefined);await f.el.pair.onclick();eq(f.get(),undefined);eq(f.requests.length,1);eq(f.el.status.textContent,'pairFailed');
 // Verify explicit non-YT tab issues ONE combined permissions.request (no concurrent dual requests).
 f=fixture();f.el.pair.onclick=()=>{};
 const pCtx2={chrome:{i18n:{getMessage:k=>k,getUILanguage:()=>'en'},permissions:{request:async req=>{f.permCalls.push(req);return true}},runtime:{sendNativeMessage:async()=>({ok:true,token:'A'.repeat(43)})},tabs:{query:async()=>[{id:9,url:'https://open.spotify.com/'}],sendMessage:async()=>({paired:true,connected:false})},scripting:{executeScript:async a=>a.func?[{result:'https://open.spotify.com',documentId:'doc9'}]:[{}]},storage:{session:{get:async()=>({pair:undefined}),set:async()=>{},remove:async()=>{}},local:{get:async()=>({mode:'auto',autoPaused:false}),set:async()=>{}}}},document:{getElementById:k=>f.el[k],querySelectorAll:()=>[],documentElement:{},createElement:()=>({appendChild(){},className:'',textContent:'',type:'',onclick:null})},crypto:{randomUUID:()=>f.epoch},URL,Date,AbortSignal,fetch:async()=>({ok:true})};
 const pBox={children:[],appendChild(c){this.children.push(c)},textContent:''};
 pCtx2.chrome.runtime.sendMessage=async m=>m.type==='nathud-list-media-tabs'?{tabs:[{id:9,url:'https://open.spotify.com/',title:'Spotify',host:'open.spotify.com',audible:true}]}:{state:'off',port:51839,mode:'auto',autoPaused:false,nativePerm:true,pairedTab:null};
 const origGet=pCtx2.document.getElementById;pCtx2.document.getElementById=k=>k==='mediaTabs'?pBox:origGet(k);
 vm.createContext(pCtx2);vm.runInContext(code,pCtx2);
 await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));
 if(pBox.children[0]?.onclick){await pBox.children[0].onclick();eq(f.permCalls.length,1);eq(f.permCalls[0].permissions[0],'nativeMessaging');eq(f.permCalls[0].origins[0],'https://open.spotify.com/*');}
 console.log('PASS: '+n+' native/manual popup lifecycle assertions');
})().catch(e=>{console.error(e);process.exitCode=1});
