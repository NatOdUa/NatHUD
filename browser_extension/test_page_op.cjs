// Synthetic DOM/YouTube API test, NOT a real browser or YouTube session.
const assert=require('node:assert/strict'), vm=require('node:vm'),fs=require('node:fs');
const v={volume:.6,muted:false,paused:false,loop:false,playbackRate:1,duration:120,currentTime:20,play:async()=>{v.paused=false},pause:()=>{v.paused=true}};
let actual=60,track='a',native=true,muted=false,nav=true,lastAssigned=null,watchHref=null;
const p={getVideoData:()=>({video_id:track}),getVolume:()=>actual,setVolume:n=>{actual=n},isMuted:()=>muted,mute:()=>{muted=true},unMute:()=>{muted=false}};
const btn={disabled:false,getAttribute:()=>null,click:()=>{track='b'}};
const doc={title:'Song',querySelector:s=>s.startsWith('video')?v:nav?btn:null,getElementById:()=>native?p:null};
const ctx={location:{hostname:'www.youtube.com',get href(){return watchHref||'https://www.youtube.com/watch?v='+track},pathname:'/watch',assign:u=>{lastAssigned=u;const m=/[?&]v=([^&]+)/.exec(u);if(m)track=decodeURIComponent(m[1]);}},history:{length:5,back:()=>{throw new Error('history.back must NEVER be called');}},document:doc,navigator:{},URL,setTimeout:(f,ms)=>setTimeout(f,0),chrome:{runtime:{onMessage:{addListener:()=>{}}}}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(__dirname+'/worker.js','utf8'),ctx);
(async()=>{
 let count=0;const run=(action,args={},t=track,prevId=null)=>ctx.pageOp({action,args,track:t},prevId);
 const eq=(a,b)=>{assert.equal(a,b);count++};
 eq(ctx.pageOp(null).volume,60);eq(await run('adjust_volume',{delta:5}),'acknowledged');eq(actual,65);eq(v.volume,.6);
 eq(await run('set_volume',{percent:23}),'acknowledged');eq(actual,23);eq(await run('set_mute',{is_muted:true}),'acknowledged');eq(muted,true);
 eq(await run('seek',{seconds:55}),'acknowledged');eq(v.currentTime,55);eq(await run('adjust_seek',{delta:5}),'acknowledged');eq(v.currentTime,60);eq(await run('adjust_seek',{delta:-5}),'acknowledged');eq(v.currentTime,55);eq(await run('adjust_seek',{delta:Infinity}),'rejected');eq(await run('play_pause'),'acknowledged');eq(v.paused,true);
 eq(await run('next'),'acknowledged');eq(track,'b');eq(await run('seek',{seconds:10},'a'),'rejected');eq(v.currentTime,55);
 // Without safePrevId, history.length=5 must NOT enable 'prev' (no accidental exit to Google/home)
 nav=false;eq(ctx.pageOp(null).actions.includes('prev'),false);eq(await run('prev'),'rejected');
 // Invalid or identical safePrevId is also rejected
 eq(ctx.pageOp(null,'b').actions.includes('prev'),false);
 eq(ctx.pageOp(null,'../bad').actions.includes('prev'),false);
 // Valid tracked previous video navigates strictly to /watch?v=<id>
 eq(ctx.pageOp(null,'a').actions.includes('prev'),true);eq(await run('prev',{},track,'a'),'acknowledged');eq(track,'a');eq(lastAssigned,'/watch?v=a');
 // With ytd-app SPA router, Prev dispatches yt-navigate strictly with watchEndpoint videoId
 let spaNavId=null;
 const ytdApp={dispatchEvent:e=>{spaNavId=e?.detail?.endpoint?.watchEndpoint?.videoId||null;if(spaNavId)track=spaNavId;}};
 doc.querySelector=s=>s.startsWith('video')?v:s==='ytd-app'?ytdApp:null;
 ctx.CustomEvent=class CustomEvent{constructor(t,o){this.type=t;this.detail=o?.detail;}};
 track='b';eq(await run('prev',{},'b','a'),'acknowledged');eq(spaNavId,'a');eq(track,'a');
 // No historical Prev outside watch pages or while URL/player are out of sync.
 track='b';ctx.location.pathname='/results';eq(ctx.pageOp(null,'a').actions.includes('prev'),false);eq(await run('prev',{},'b','a'),'rejected');
 ctx.location.pathname='/watch';watchHref='https://www.youtube.com/watch?v=c';
 eq(ctx.pageOp(null,'a').watchUrl,false);eq(ctx.pageOp(null,'a').actions.includes('prev'),false);
 eq(await run('prev',{},'b','a'),'rejected');watchHref=null;
 // An unrelated SPA destination must not count as a successful historical Prev.
 ytdApp.dispatchEvent=()=>{track='unexpected'};
 eq(await run('prev',{},'b','a'),'error');eq(track,'unexpected');
 // Also verify Up-Next fallback selector when .ytp-next-button is absent (including 2026 yt-lockup-view-model)
 doc.querySelector=s=>s.startsWith('video')?v:s.includes('watch?v=')?btn:null;
 track='a';eq(ctx.pageOp(null).actions.includes('next'),true);eq(await run('next'),'acknowledged');eq(track,'b');
 doc.querySelector=s=>s.startsWith('video')?v:s.includes('yt-lockup-view-model')?btn:null;
 track='a';eq(ctx.pageOp(null).actions.includes('next'),true);eq(await run('next'),'acknowledged');eq(track,'b');
 doc.querySelector=s=>s.startsWith('video')?v:nav?btn:null;
 native=false;track='a';eq(await run('set_volume',{percent:42}),'acknowledged');eq(v.volume,.42);
 eq(await run('adjust_volume',{delta:Infinity}),'rejected');eq(v.volume,.42);
 eq(ctx.pageOp(null).actions.includes('set_repeat'),true);eq(ctx.pageOp(null).actions.includes('set_speed'),true);
 eq(await run('set_repeat',{enabled:true}),'acknowledged');eq(v.loop,true);eq(ctx.pageOp(null).loop,true);
 eq(await run('set_repeat',{enabled:false}),'acknowledged');eq(v.loop,false);
 eq(await run('set_speed',{speed:1.5}),'acknowledged');eq(v.playbackRate,1.5);eq(ctx.pageOp(null).speed,1.5);
 eq(await run('set_speed',{speed:0.1}),'rejected');eq(v.playbackRate,1.5);
 console.log(`PASS: ${count} synthetic page assertions`);
})().catch(e=>{console.error(e);process.exitCode=1});
