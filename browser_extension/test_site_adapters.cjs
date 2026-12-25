// Synthetic isolated DOM fixtures; these are contract tests, not live site tests.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const code=fs.readFileSync(__dirname+'/worker.js','utf8');
let n=0;const eq=(a,b)=>{assert.equal(a,b);n++};
const fixtures=[
 ['open.spotify.com','[data-testid="control-button-skip-forward"]','[data-testid="control-button-skip-back"]'],
 ['www.deezer.com','button[data-testid="next_track_button"]','button[data-testid="previous_track_button"]'],
 ['soundcloud.com','.playControls__next','.playControls__prev'],
 ['music.apple.com','button[data-testid="skip-forward"]','button[data-testid="skip-back"]']
];
function setup(host,next,prev){
 const v={isConnected:true,readyState:4,currentSrc:'https://example.test/a.mp3',paused:false,ended:false,duration:100,currentTime:20,volume:.5,muted:false,seeking:false,seekable:{length:1,start:()=>0,end:()=>100}};
 const metadata={title:'Track A',artwork:[]};
 let clicks=0,ad=false,mode='change',disabled=false,duplicate=false,tainted=false;
 const img={complete:true,naturalWidth:300,naturalHeight:300,currentSrc:'https://example.test/art.jpg'};
 const b={isConnected:true,get disabled(){return disabled},getAttribute:()=>null,getClientRects:()=>[{}],click(){clicks++;if(mode==='change')metadata.title='Track '+clicks;else if(mode==='page')doc.title='Changed page';else if(mode==='ad')ad=true;}};
 const doc={title:'Page A',images:[img],querySelectorAll(s){if(s==='audio,video')return [v];if(s===next||s===prev)return duplicate?[b,b]:[b];return [];},querySelector:()=>ad?{}:null,createElement(){return {getContext:()=>({drawImage(){if(tainted)throw Error('tainted')}}),toDataURL:()=> 'data:image/jpeg;base64,/9j/2Q=='}}};
 const ctx={chrome:{runtime:{onMessage:{addListener(){}}}},location:{protocol:'https:',hostname:host,href:'https://'+host+'/'},document:doc,navigator:{mediaSession:{metadata}},URL,Date,setTimeout:fn=>fn()};
 vm.createContext(ctx);vm.runInContext(code,ctx);
 const get=()=>ctx.genericPageOp(null),command=(action,track=get().track)=>ctx.genericPageOp({action,args:{},track});
 return {get,command,metadata,img,doc,v,clicks:()=>clicks,mode:x=>mode=x,ad:x=>ad=x,disabled:x=>disabled=x,duplicate:x=>duplicate=x,tainted:x=>tainted=x};
}
(async()=>{
 for(const [host,next,prev] of fixtures){
  const t=setup(host,next,prev);
  eq(t.get().actions.includes('next'),true);eq(t.get().actions.includes('prev'),true);
  const before=t.get().track;eq(await t.command('next'),'acknowledged');eq(t.clicks(),1);eq(t.get().track!==before,true);
  eq(await t.command('prev',before),'rejected');eq(t.clicks(),1);eq(await t.command('prev'),'acknowledged');eq(t.clicks(),2);
  t.duplicate(true);eq(t.get().actions.includes('next'),false);eq(await t.command('next'),'rejected');eq(t.clicks(),2);
  t.duplicate(false);t.disabled(true);eq(t.get().actions.includes('prev'),false);t.disabled(false);
  t.mode('none');eq(await t.command('prev'),'error');eq(t.clicks(),3);
  t.mode('page');t.metadata.title='';eq(await t.command('next'),'error');eq(t.clicks(),4);
  t.ad(true);eq(t.get().protocol,1);eq(t.get().actions.includes('next'),false);t.ad(false);
  t.mode('ad');eq(await t.command('next'),'error');eq(t.clicks(),5);
 }
 const wrong=setup('open.spotify.com.evil',fixtures[0][1],fixtures[0][2]);eq(wrong.get().actions.includes('next'),false);eq(await wrong.command('next'),'rejected');eq(wrong.clicks(),0);
 const t=setup(...fixtures[0]);eq(t.get().artwork,null);t.metadata.artwork=[{src:t.img.currentSrc}];eq(t.get().artwork,'/9j/2Q==');
 t.metadata.title='Track B';t.tainted(true);eq(t.get().artwork,null);
 t.tainted(false);t.metadata.artwork=[{src:'https://other.test/art.jpg'}];eq(t.get().artwork,null);
 console.log('PASS: '+n+' site navigation and artwork assertions');
})().catch(e=>{console.error(e);process.exitCode=1});
