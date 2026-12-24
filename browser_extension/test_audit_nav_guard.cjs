// Independent regression for local HUD (no expiresAt) navigation while an ad plays.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
let id='old',ad=true;
const video={volume:.5,muted:false,paused:false,duration:100,currentTime:20};
const p={classList:{contains:(name)=>ad&&name==='ad-showing'},getVideoData:()=>({video_id:id})};
const button={disabled:false,getAttribute:()=>null,click:()=>{id='new'}};
const doc={title:'Example',querySelector:(sel)=>sel.startsWith('video')?video:button,getElementById:()=>p};
const ctx={location:{hostname:'www.youtube.com',href:'https://www.youtube.com/watch?v=old',pathname:'/watch'},document:doc,navigator:{},URL,setTimeout,chrome:{runtime:{onMessage:{addListener:()=>{}}}}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(__dirname+'/worker.js','utf8'),ctx);
(async()=>{
  assert.equal(ctx.pageOp(null).protocol,1);
  assert.equal(await ctx.pageOp({action:'next',args:{},track:'old'}),'rejected');
  assert.equal(id,'old');
  ad=false;
  assert.equal(ctx.pageOp(null).protocol,2);
  assert.equal(await ctx.pageOp({action:'next',args:{},track:'old'}),'acknowledged');
  assert.equal(id,'new');
  console.log('PASS: 6 local browser navigation safety assertions');
})().catch(e=>{console.error(e);process.exitCode=1});
