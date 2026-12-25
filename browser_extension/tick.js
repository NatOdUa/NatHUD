// Programmatic injection can happen more than once on a paired document.
if (!globalThis.__nathudTickInstalled) {
globalThis.__nathudTickInstalled=true;
let active=false, busy=false, timer=null, rerun=false, generation=0, failures=0;
function schedule(delay){
  if(timer!==null)clearTimeout(timer);
  timer=active?setTimeout(()=>{timer=null;tick();},delay):null;
}
async function tick(){
  if(!active)return {paired:false,connected:false};
  if(busy){rerun=true;return {paired:true,connected:false};}
  if(timer!==null){clearTimeout(timer);timer=null;}
  busy=true;
  const started=generation;
  let delay=400;
  try{
    const r=await chrome.runtime.sendMessage({type:'nathud-tick'});
    // A response from a poll started before explicit Pair must not stop the
    // new loop. The popup may be pairing while the injected script is idle.
    if(started===generation){
      failures=0;
      if(!r?.paired)active=false;
      else if(r.connected===false)delay=2500;
      else if(r.playing===false)delay=1600;
    }
    return started===generation?(r||{paired:false,connected:false}):{paired:true,connected:false};
  }catch{
    // An invalidated extension context cannot be revived by retries.
    if(started===generation){
      if(!chrome.runtime.id)active=false;
      else delay=Math.min(5000,400*2**Math.min(++failures,4));
    }
    return {paired:active,connected:false};
  }finally{
    busy=false;
    const immediately=rerun||started!==generation;
    rerun=false;
    schedule(immediately?0:delay);
  }
}
function start(){active=true;failures=0;generation++;return tick();}
chrome.runtime.onMessage.addListener((m,_sender,reply)=>{
  if(m.type!=='nathud-start')return false;
  (async()=>{
    try{
      reply(await start());
    }catch{
      reply({paired:false,connected:false});
    }
  })();
  return true;
});
// Capturing media events also works for SPA navigation and replaced video elements.
for(const event of ['play','pause','seeked','volumechange','loadedmetadata','ended']){
  document.addEventListener(event,e=>{if(active&&e.target instanceof HTMLMediaElement)tick();},true);
}
start();
}
