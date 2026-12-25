// Synthetic controlled DOM: one exact button, explicit readback, never arbitrary clicks.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const code=fs.readFileSync(__dirname+'/worker.js','utf8');
let n=0;const eq=(a,b)=>{assert.equal(a,b);n++;};
function setup(host,generic=false){
 const v={isConnected:true,readyState:4,currentSrc:'https://example.test/a.mp4',paused:false,ended:false,duration:120,currentTime:3,volume:.6,muted:false,seeking:false,playbackRate:1,loop:false,seekable:{length:1}};
 let pressed='false', clicks=0, duplicate=false, ad=false, hidden=false, noChange=false, disabled=false;
 const player={getVideoData:()=>({video_id:'a'}),classList:{contains:()=>ad}};
 const b={isConnected:true,get disabled(){return disabled},getClientRects:()=>hidden?[]:[{}],getAttribute:k=>k==='aria-pressed'?pressed:null,click(){clicks++;if(!noChange)pressed=pressed==='true'?'false':'true';}};
 const doc={title:'A',images:[],getElementById:()=>player,
 querySelector:s=>s.startsWith('video')?v:generic&&ad?{}:null,
 querySelectorAll:s=>s==='audio,video'?[v]:/like|heart|favorite/i.test(s)?(duplicate?[b,b]:[b]):[]};
 const ctx={chrome:{runtime:{onMessage:{addListener(){}}}},location:{hostname:host,protocol:'https:',href:'https://'+host+'/watch?v=a',pathname:'/watch'},document:doc,navigator:{mediaSession:{metadata:{title:'A'}}},URL,Date,setTimeout:f=>f()};
 vm.createContext(ctx);vm.runInContext(code,ctx);const op=generic?ctx.genericPageOp:ctx.pageOp;
 return {get:()=>op(null),cmd:(liked,track=op(null).track)=>op({track,action:'set_like',args:{liked}}),clicks:()=>clicks,duplicate:x=>duplicate=x,ad:x=>ad=x,hidden:x=>hidden=x,noChange:x=>noChange=x,disabled:x=>disabled=x,pressed:x=>pressed=x};
}
(async()=>{
 for(const [host,generic] of [['www.youtube.com',false],['music.youtube.com',false],['open.spotify.com',true],['www.deezer.com',true],['soundcloud.com',true],['music.apple.com',true]]){
  const t=setup(host,generic);
  eq(t.get().actions.includes('set_like'),true);eq(t.get().liked,false);
  eq(await t.cmd(true),'acknowledged');eq(t.get().liked,true);eq(t.clicks(),1);
  eq(await t.cmd(true),'acknowledged');eq(t.clicks(),1);
  eq(await t.cmd(false),'acknowledged');eq(t.get().liked,false);eq(t.clicks(),2);
  eq(await t.cmd(true,'old-track'),'rejected');eq(await t.cmd(1),'rejected');eq(t.clicks(),2);
  t.duplicate(true);eq(t.get().actions.includes('set_like'),false);eq(await t.cmd(true),'rejected');t.duplicate(false);
  t.ad(true);eq(t.get().actions.includes('set_like'),false);eq(await t.cmd(true),'rejected');t.ad(false);
  t.hidden(true);eq(t.get().actions.includes('set_like'),false);t.hidden(false);
  t.disabled(true);eq(t.get().actions.includes('set_like'),false);t.disabled(false);
  t.pressed('mixed');eq(t.get().actions.includes('set_like'),false);t.pressed('false');
  t.noChange(true);eq(await t.cmd(true),'error');eq(t.clicks(),3);
 }
 const bad=setup('open.spotify.com.evil',true);eq(bad.get().actions.includes('set_like'),false);eq(await bad.cmd(true),'rejected');eq(bad.clicks(),0);
 console.log('PASS: '+n+' native-like safety and readback assertions (synthetic DOM)');
})().catch(e=>{console.error(e);process.exitCode=1});
