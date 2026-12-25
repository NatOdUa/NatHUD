// Synthetic DOM/isolated-world regression, no live websites.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');let n=0;const eq=(a,b)=>{assert.equal(a,b);n++};
function media(src='https://example.test/a.mp3'){return {isConnected:true,readyState:4,currentSrc:src,paused:false,ended:false,loop:false,playbackRate:1,duration:100,currentTime:20,volume:.5,muted:false,seeking:false,seekable:{length:1,start:()=>0,end:()=>100},pause(){this.paused=true},async play(){this.paused=false}}}
const a=media(),b=media('https://example.test/b.mp3');let list=[a];const ctx={chrome:{runtime:{onMessage:{addListener(){}}}},location:{protocol:'https:',hostname:'example.test'},document:{title:'Example',querySelectorAll:()=>list},navigator:{mediaSession:{metadata:{title:'Track A'}}},Date,URL,setTimeout};vm.createContext(ctx);vm.runInContext(fs.readFileSync(__dirname+'/worker.js','utf8'),ctx);
(async()=>{
 const get=()=>ctx.genericPageOp(null);let s=get();eq(s.track.startsWith('html:'),true);eq(s.actions.includes('next'),false);eq(s.actions.includes('prev'),false);eq(s.actions.includes('seek'),true);
 const cmd=(action,args={},track=s.track)=>ctx.genericPageOp({action,args,track});eq(await cmd('set_volume',{percent:70}),'acknowledged');eq(a.volume,.7);eq(await cmd('seek',{seconds:8}),'acknowledged');eq(a.currentTime,8);eq(await cmd('pause'),'acknowledged');eq(a.paused,true);eq(await cmd('play'),'acknowledged');eq(await cmd('set_mute',{is_muted:true}),'acknowledged');eq(a.muted,true);
 list=[a,b];eq(get(),null);eq(a.volume,.7);eq(b.volume,.5);
 b.paused=true;eq(get().track,s.track);eq(await cmd('adjust_volume',{delta:-10}),'acknowledged');eq(a.volume,.6);eq(b.volume,.5);
 a.currentSrc='https://example.test/other.mp3';eq(await cmd('set_volume',{percent:20}),'rejected');s=get();eq(await cmd('next'),'rejected');a.duration=Infinity;eq(get().actions.includes('seek'),false);eq(await cmd('seek',{seconds:20}),'rejected');a.duration=100;a.seekable={length:1,start:()=>10,end:()=>90};eq(await cmd('seek',{seconds:0}),'unsupported');
 eq(await ctx.genericPageOp({action:'set_volume',track:s.track,args:{percent:20},expiresAt:Date.now()-1}),'rejected');eq(a.volume,.6);
 list=[a];s=get();eq(s.actions.includes('set_repeat'),true);eq(s.actions.includes('set_speed'),true);
 eq(await cmd('set_repeat',{enabled:true}),'acknowledged');eq(a.loop,true);eq(get().loop,true);
 eq(await cmd('set_repeat',{enabled:false}),'acknowledged');eq(a.loop,false);
 eq(await cmd('set_speed',{speed:1.25}),'acknowledged');eq(a.playbackRate,1.25);eq(get().speed,1.25);
 eq(await cmd('set_speed',{speed:Number.NaN}),'rejected');eq(a.playbackRate,1.25);
 ctx.location.protocol='http:';eq(get(),null);console.log(`PASS: ${n} generic HTML media assertions`);
})().catch(e=>{console.error(e);process.exitCode=1});
