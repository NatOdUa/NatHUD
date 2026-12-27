// Runs only fixed, allowlisted media operations in the explicitly paired document.
function pageOp(command, prevVideoId){
  if (!['www.youtube.com','music.youtube.com'].includes(location.hostname)) return null;
  const v=document.querySelector('video.html5-main-video')||document.querySelector('ytd-reel-video-renderer[is-active] video')||document.querySelector('video');
  if(!v)return null;
  const p=document.getElementById('movie_player');
  const stableTrack=()=>p?.getVideoData?.()?.video_id||new URL(location.href).searchParams.get('v');
  const getTrack=()=>stableTrack()||location.pathname;
  const verifiable=()=>!!stableTrack()&&!p?.classList?.contains('ad-showing')&&!p?.classList?.contains('ad-interrupting');
  const track=getTrack();
  const nativeVolume=typeof p?.setVolume==='function'&&typeof p?.getVolume==='function';
  const vol=()=>nativeVolume?p.getVolume():v.volume*100;
  const muted=()=>typeof p?.isMuted==='function'?p.isMuted():v.muted;
  const next=()=>document.querySelector('ytmusic-player-bar .next-button, .ytp-next-button');
  const prev=()=>document.querySelector('ytmusic-player-bar .previous-button, .ytp-prev-button');
  const upNext=()=>location.hostname==='www.youtube.com'?document.querySelector('ytd-watch-next-secondary-results-renderer a#thumbnail[href*="/watch?v="], ytd-compact-video-renderer a[href*="/watch?v="], ytd-watch-next-secondary-results-renderer yt-lockup-view-model a[href*="/watch?v="]'):null;
  const enabled=b=>!!b&&!b.disabled&&b.getAttribute('aria-disabled')!=='true';
  const safeVideoId=id=>(typeof id==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(id))?id:null;
  // A SPA transition may expose the old player under the new URL (or vice versa).
  // Only record/return to a real watch page when URL and player identity agree.
  const verifiedWatchTrack=()=>{
    if(location.hostname!=='www.youtube.com'||location.pathname!=='/watch'||!verifiable())return null;
    const id=safeVideoId(p?.getVideoData?.()?.video_id);
    return id&&id===new URL(location.href).searchParams.get('v')?id:null;
  };
  const safePrev=verifiedWatchTrack()?safeVideoId(prevVideoId):null;
  const hasSafePrev=!!safePrev&&safePrev!==track;
  const navigateWatch=id=>{
    const href='/watch?v='+encodeURIComponent(id);
    const app=document.querySelector('ytd-app');
    if(app&&typeof app.dispatchEvent==='function'&&typeof CustomEvent==='function'){
      app.dispatchEvent(new CustomEvent('yt-navigate',{bubbles:true,composed:true,detail:{endpoint:{commandMetadata:{webCommandMetadata:{url:href,webPageType:'WEB_PAGE_TYPE_WATCH',rootVe:3832}},watchEndpoint:{videoId:id}}}}));
      return true;
    }
    if(typeof location.assign==='function'){location.assign(href);return true;}
    return false;
  };
  const likeButton=()=>{
    if(!verifiable()||!document.querySelectorAll)return null;
    const selector=location.hostname==='www.youtube.com'
      ?'ytd-watch-metadata #segmented-like-button button, ytd-watch-metadata like-button-view-model button'
      :'ytmusic-player-bar ytmusic-like-button-renderer button.like, ytmusic-player-bar ytmusic-like-button-renderer #button-shape-like button';
    const buttons=Array.from(document.querySelectorAll(selector)).filter(b=>enabled(b)&&
      b.isConnected&&b.getAttribute('aria-hidden')!=='true'&&b.getClientRects().length>0&&
      ['true','false'].includes(b.getAttribute('aria-pressed')));
    return buttons.length===1?buttons[0]:null;
  };
  const liked=()=>{const b=likeButton();return b?b.getAttribute('aria-pressed')==='true':null;};
  const dislikeButton=()=>{
    if(!verifiable()||!document.querySelectorAll)return null;
    const selector=location.hostname==='www.youtube.com'
      ?'ytd-watch-metadata #segmented-dislike-button button, ytd-watch-metadata dislike-button-view-model button'
      :'ytmusic-player-bar ytmusic-like-button-renderer button.dislike, ytmusic-player-bar ytmusic-like-button-renderer #button-shape-dislike button';
    const buttons=Array.from(document.querySelectorAll(selector)).filter(b=>enabled(b)&&
      b.isConnected&&b.getAttribute('aria-hidden')!=='true'&&b.getClientRects().length>0&&
      ['true','false'].includes(b.getAttribute('aria-pressed')));
    return buttons.length===1?buttons[0]:null;
  };
  const disliked=()=>{const b=dislikeButton();return b?b.getAttribute('aria-pressed')==='true':null;};
  function actions(){const a=['play','pause','play_pause','set_volume','adjust_volume','set_mute','set_repeat','set_speed'];if(Number.isFinite(v.duration)&&v.duration>0)a.push('seek','adjust_seek');if(enabled(next())||!!upNext())a.push('next');if(enabled(prev())||hasSafePrev)a.push('prev');if(likeButton())a.push('set_like');if(dislikeButton())a.push('set_dislike');return a;}
  if(!command){return {track,site:location.hostname==='music.youtube.com'?'ytm':'youtube',title:(navigator.mediaSession?.metadata?.title||document.title||'YouTube').slice(0,500),artist:String(navigator.mediaSession?.metadata?.artist||'').slice(0,500),album:String(navigator.mediaSession?.metadata?.album||'').slice(0,500),playing:!v.paused,muted:!!muted(),liked:liked(),disliked:disliked(),loop:!!v.loop,speed:Number.isFinite(v.playbackRate)?v.playbackRate:1,volume:vol(),position:Math.max(0,v.currentTime||0),duration:Number.isFinite(v.duration)?v.duration:null,actions:actions(),protocol:verifiable()?2:1,seeking:!!v.seeking,watchUrl:!!verifiedWatchTrack()};}
  return (async()=>{
    // Navigation must be stable even for local HUD commands without a TTL.
    // (The Remote Bot transition path already enforces this.)
    if((['next','prev'].includes(command.action)&&!verifiable())||(command.require_verified===true&&!verifiable())||(Number.isFinite(command.expiresAt)&&Date.now()>=command.expiresAt)||command.track!==track||!actions().includes(command.action))return 'rejected';
    const a=command.args||{};const finite=(x,lo,hi)=>typeof x==='number'&&Number.isFinite(x)&&x>=lo&&x<=hi;
    switch(command.action){
      case 'play': await v.play();return v.paused?'error':'acknowledged';
      case 'pause':v.pause();return v.paused?'acknowledged':'error';
      case 'play_pause':{const was=v.paused;if(was)await v.play();else v.pause();return v.paused!==was?'acknowledged':'error';}
      case 'seek':case 'adjust_seek':{
        if(!verifiable()||!Number.isFinite(v.duration)||v.duration<=0)return 'rejected';
        if(command.action==='seek'?!finite(a.seconds,0,v.duration):!finite(a.delta,-60,60))return 'rejected';
        const target=command.action==='seek'?a.seconds:Math.max(0,Math.min(v.duration,v.currentTime+a.delta));
        if(typeof p?.seekTo==='function')p.seekTo(target,true);else v.currentTime=target;
        // YouTube may complete seek asynchronously; confirm the actual media element, not setter return.
        for(let i=0;i<18;i++){
          if(getTrack()!==track||!verifiable()||(Number.isFinite(command.expiresAt)&&Date.now()>=command.expiresAt))return 'rejected';
          if(!v.seeking&&Math.abs(v.currentTime-target)<=1.5)return 'acknowledged';
          await new Promise(r=>setTimeout(r,50));
        }
        return 'error';}
      case 'set_volume':case 'adjust_volume':{
        if(command.action==='set_volume'?!finite(a.percent,0,100):!finite(a.delta,-20,20))return 'rejected';
        const n=command.action==='set_volume'?a.percent:Math.min(100,Math.max(0,vol()+a.delta));
        if(nativeVolume)p.setVolume(n);else v.volume=n/100;
        return Math.abs(vol()-n)<=1?'acknowledged':'error';}
      case 'set_mute':if(typeof a.is_muted!=='boolean')return 'rejected';if(typeof p?.mute==='function'&&typeof p?.unMute==='function'){if(a.is_muted)p.mute();else p.unMute();}else v.muted=a.is_muted;return muted()===a.is_muted?'acknowledged':'error';
      case 'set_like':{
        if(typeof a.liked!=='boolean'||!verifiable())return 'rejected';
        const b=likeButton();if(!b)return 'unsupported';
        if(liked()===a.liked)return 'acknowledged';
        b.click();
        for(let i=0;i<16;i++){
          if(!verifiable()||getTrack()!==track||(Number.isFinite(command.expiresAt)&&Date.now()>=command.expiresAt))return 'rejected';
          if(liked()===a.liked)return 'acknowledged';
          await new Promise(r=>setTimeout(r,60));
        }
        return 'error';
      }
      case 'set_dislike':{
        if(typeof a.disliked!=='boolean'||!verifiable())return 'rejected';
        const b=dislikeButton();if(!b)return 'unsupported';
        if(disliked()===a.disliked)return 'acknowledged';
        b.click();
        for(let i=0;i<16;i++){
          if(!verifiable()||getTrack()!==track||(Number.isFinite(command.expiresAt)&&Date.now()>=command.expiresAt))return 'rejected';
          if(disliked()===a.disliked)return 'acknowledged';
          await new Promise(r=>setTimeout(r,60));
        }
        return 'error';
      }
      case 'set_repeat':if(typeof a.enabled!=='boolean')return 'rejected';v.loop=a.enabled;return (!!v.loop)===a.enabled?'acknowledged':'error';
      case 'set_speed':if(!finite(a.speed,0.25,4))return 'rejected';if(typeof p?.setPlaybackRate==='function')p.setPlaybackRate(a.speed);v.playbackRate=a.speed;return Math.abs((v.playbackRate||1)-a.speed)<=0.05?'acknowledged':'error';
      case 'next':case 'prev':{
        const b=command.action==='next'?next():prev();
        let expectedPrev=null;
        if(command.action==='next'){
          const nb=(enabled(b)&&(!b.matches?.('.ytp-next-button')||b.getAttribute('href')||!upNext()))?b:(upNext()||(enabled(b)?b:null));
          if(!nb)return 'unsupported';nb.click();
        }else if(enabled(b))b.click();
        else if(hasSafePrev){expectedPrev=safePrev;if(!navigateWatch(safePrev))return 'error';}
        else return 'unsupported';
        for(let i=0;i<35;i++){
          if(Number.isFinite(command.expiresAt)&&Date.now()>=command.expiresAt)break;
          await new Promise(r=>setTimeout(r,100));
          if(Number.isFinite(command.expiresAt)&&Date.now()>=command.expiresAt)break;
          if(expectedPrev?verifiedWatchTrack()===expectedPrev:getTrack()!==track)return 'acknowledged';
        }
        return 'error';}
      default:return 'unsupported';
    }
  })();
}
// Executed in the extension's isolated world, never exposes credentials to the page.
// One unambiguous HTML media element only; never control every element on a page.
function genericPageOp(command) {
  if(location.protocol!=='https:')return null;
  const pickMedia=()=>{
    const media=Array.from(document.querySelectorAll('audio,video')).filter(m=>m.isConnected&&m.readyState>=1&&typeof m.currentSrc==='string'&&m.currentSrc);
    const playing=media.filter(m=>!m.paused&&!m.ended);
    if(playing.length>1){
      const primary=playing.filter(m=>!(m.defaultMuted===true&&m.muted)&&m.volume>0);
      if(primary.length===1)return primary[0];
    }
    const candidates=playing.length?playing:media.filter(m=>!m.ended);
    return candidates.length===1?candidates[0]:null;
  };
  const v=pickMedia();
  if(!v)return null;
  const store=globalThis.__nathudMediaIdentity||(globalThis.__nathudMediaIdentity={ids:new WeakMap(),next:0});
  if(!store.ids.has(v))store.ids.set(v,++store.next);
  const text=()=>String(navigator.mediaSession?.metadata?.title||document.title||location.hostname).slice(0,500);
  const identity=()=>{
    const raw=[v.currentSrc,text(),navigator.mediaSession?.metadata?.artist||'',navigator.mediaSession?.metadata?.album||''].join('\u0000');
    // Synchronous, non-reversible-in-practice content discriminator, not an auth token.
    let a=2166136261,b=0x9e3779b9;for(let i=0;i<raw.length;i++){a=Math.imul(a^raw.charCodeAt(i),16777619);b=Math.imul(b^raw.charCodeAt(i),2246822519);}
    return 'html:'+store.ids.get(v)+':'+(a>>>0).toString(16)+':'+(b>>>0).toString(16);
  };
  const track=identity();
  const metadataKey=()=>{const m=navigator.mediaSession?.metadata;return m?.title?JSON.stringify([m.title,m.artist||'',m.album||'']):'';};
  const beforeMetadata=metadataKey(),beforeSrc=v.currentSrc;
  // Site-specific navigation placed behind exact domains and a single visible
  // enabled native player button. No synthetic global shortcuts or history.back().
  // These selectors are candidates; unsupported/changed DOM exposes no capability.
  const siteSelectors={
    'open.spotify.com':{site:'spotify',next:'[data-testid="control-button-skip-forward"]',prev:'[data-testid="control-button-skip-back"]',like:'button[data-testid="control-button-heart"], button[data-testid="add-button"]'},
    'www.deezer.com':{site:'deezer',next:'button[data-testid="next_track_button"]',prev:'button[data-testid="previous_track_button"]',like:'button[data-testid="favorite_track_button"]',dislike:'button[data-testid="dislike_track_button"]'},
    'soundcloud.com':{site:'soundcloud',next:'.playControls__next',prev:'.playControls__prev',like:'.playControls__soundBadge .sc-button-like'},
    'music.apple.com':{site:'apple',next:'button[data-testid="skip-forward"]',prev:'button[data-testid="skip-back"]',like:'button[data-testid="favorite-button"]',dislike:'button[data-testid="dislike-button"]'},
    'www.twitch.tv':{site:'twitch',live:true},
    'listen.tidal.com':{site:'tidal',next:'button[data-test="next"]',prev:'button[data-test="previous"]',like:'button[data-test="footer-favorite-button"]',dislike:'button[data-test="footer-block-button"]'},
  };
  const selectors=Object.hasOwn(siteSelectors,location.hostname)?siteSelectors[location.hostname]:null;
  const siteId=selectors?.site||'generic';
  const adVisible=()=>document.querySelector?.('[data-testid="ad-playback"],[data-testid="advertisement"],.playControls__ad') != null;
  const isLiveStream=()=>Boolean(selectors?.live&&(document.querySelector?.('[data-a-target="player-badge-live"], .tw-channel-status-text-indicator')!=null||!Number.isFinite(v.duration)||v.duration<=0));
  const ariaFallbacks={
    next:'button[aria-label*="next" i], button[aria-label*="след" i], button[aria-label*="наступ" i]',
    prev:'button[aria-label*="previous" i], button[aria-label*="prev" i], button[aria-label*="пред" i], button[aria-label*="поперед" i]',
    like:'button[aria-label*="like" i][aria-pressed], button[aria-label*="favorite" i][aria-pressed], button[aria-label*="нравит" i][aria-pressed]',
    dislike:'button[aria-label*="dislike" i][aria-pressed], button[aria-label*="don\'t recommend" i][aria-pressed], button[aria-label*="не нравит" i][aria-pressed], button[aria-label*="не подоба" i][aria-pressed]',
  };
  const pickVisibleBtn=(selector)=>{
    if(!selector)return null;
    const list=Array.from(document.querySelectorAll(selector)).filter(b=>
      b.isConnected&&!b.disabled&&b.getAttribute('aria-disabled')!=='true'&&
      b.getAttribute('aria-hidden')!=='true'&&b.getClientRects().length>0&&
      typeof b.click==='function');
    return list.length===1?list[0]:null;
  };
  const navButton=(action)=>{
    if(!selectors||adVisible()||!selectors[action])return null;
    return pickVisibleBtn(selectors[action])||pickVisibleBtn(ariaFallbacks[action]);
  };
  const likeButton=()=>{
    const b=navButton('like');return b&&['true','false'].includes(b.getAttribute('aria-pressed'))?b:null;
  };
  const liked=()=>{const b=likeButton();return b?b.getAttribute('aria-pressed')==='true':null;};
  const dislikeButton=()=>{
    const b=navButton('dislike');return b&&['true','false'].includes(b.getAttribute('aria-pressed'))?b:null;
  };
  const disliked=()=>{const b=dislikeButton();return b?b.getAttribute('aria-pressed')==='true':null;};
  // Copy pixels only from an already-loaded, metadata-matched image. Tainted
  // canvases fail closed; no fetch to arbitrary artwork URLs, no URL forwarded.
  const readArtwork=()=>{
    try{
      const urls=new Set(Array.from(navigator.mediaSession?.metadata?.artwork||[]).slice(0,12)
        .map(x=>new URL(x.src,location.href)).filter(u=>u.protocol==='https:'&&!u.username&&!u.password).map(u=>u.href));
      if(!urls.size)return null;
      const images=Array.from(document.images||[]).slice(0,400).filter(img=>img.complete&&
        img.naturalWidth>=48&&img.naturalHeight>=48&&urls.has(img.currentSrc||img.src));
      if(!images.length)return null;
      const img=images[0], art=store.art;
      if(art?.track===track&&art.img===img&&art.src===(img.currentSrc||img.src))return art.data;
      const canvas=document.createElement('canvas');canvas.width=canvas.height=112;
      const ctx=canvas.getContext('2d');if(!ctx)return null;
      const size=Math.min(img.naturalWidth,img.naturalHeight);
      ctx.drawImage(img,(img.naturalWidth-size)/2,(img.naturalHeight-size)/2,size,size,0,0,112,112);
      const data=canvas.toDataURL('image/jpeg',.67);
      const prefix='data:image/jpeg;base64,';
      if(!data.startsWith(prefix)||data.length-prefix.length>8192)return null;
      const encoded=data.slice(prefix.length);
      store.art={track,img,src:img.currentSrc||img.src,data:encoded};return encoded;
    }catch{return null;}
  };
  const seekable=()=>!isLiveStream()&&Number.isFinite(v.duration)&&v.duration>0&&v.duration<=864000&&v.seekable?.length>0;
  const actions=()=>['play','pause','play_pause','set_volume','adjust_volume','set_mute','set_repeat','set_speed',...(seekable()?['seek','adjust_seek']:[]),...(['next','prev'].filter(a=>navButton(a))),...(likeButton()?['set_like']:[]),...(dislikeButton()?['set_dislike']:[])];
  const valid=()=>v.isConnected&&identity()===track&&(!Number.isFinite(command?.expiresAt)||Date.now()<command.expiresAt)&&pickMedia()===v;
  if(!command)return {track,site:siteId,title:text(),artist:String(navigator.mediaSession?.metadata?.artist||'').slice(0,500),album:String(navigator.mediaSession?.metadata?.album||'').slice(0,500),playing:!v.paused&&!v.ended,muted:!!v.muted,liked:liked(),disliked:disliked(),loop:!!v.loop,speed:Number.isFinite(v.playbackRate)?v.playbackRate:1,volume:Math.round(v.volume*100),position:Math.max(0,Math.min(864000,v.currentTime||0)),duration:Number.isFinite(v.duration)&&v.duration<=864000?v.duration:null,actions:actions(),protocol:adVisible()?1:2,seeking:!!v.seeking,watchUrl:false,artwork:readArtwork()};
  return (async()=>{
    if(command.track!==track||!actions().includes(command.action)||!valid()||(command.require_verified===true&&adVisible()))return 'rejected';
    const a=command.args||{};const num=(n,min,max)=>typeof n==='number'&&Number.isFinite(n)&&n>=min&&n<=max;
    try {
      switch(command.action){
        case 'play':await v.play();return valid()&&!v.paused?'acknowledged':'error';
        case 'pause':v.pause();return valid()&&v.paused?'acknowledged':'error';
        case 'play_pause':{const was=v.paused;if(was)await v.play();else v.pause();return valid()&&v.paused!==was?'acknowledged':'error';}
        case 'set_mute':if(typeof a.is_muted!=='boolean')return 'rejected';v.muted=a.is_muted;return valid()&&v.muted===a.is_muted?'acknowledged':'error';
        case 'set_like':{
          if(typeof a.liked!=='boolean'||!valid()||adVisible())return 'rejected';
          const b=likeButton();if(!b)return 'unsupported';
          if(liked()===a.liked)return 'acknowledged';
          b.click();
          for(let i=0;i<16;i++){
            if(!valid()||adVisible())return 'rejected';
            if(liked()===a.liked)return 'acknowledged';
            await new Promise(r=>setTimeout(r,60));
          }
          return 'error';
        }
        case 'set_dislike':{
          if(typeof a.disliked!=='boolean'||!valid()||adVisible())return 'rejected';
          const b=dislikeButton();if(!b)return 'unsupported';
          if(disliked()===a.disliked)return 'acknowledged';
          b.click();
          for(let i=0;i<16;i++){
            if(!valid()||adVisible())return 'rejected';
            if(disliked()===a.disliked)return 'acknowledged';
            await new Promise(r=>setTimeout(r,60));
          }
          return 'error';
        }
        case 'set_repeat':if(typeof a.enabled!=='boolean')return 'rejected';v.loop=a.enabled;return valid()&&(!!v.loop)===a.enabled?'acknowledged':'error';
        case 'set_speed':if(!num(a.speed,0.25,4))return 'rejected';v.playbackRate=a.speed;return valid()&&Math.abs((v.playbackRate||1)-a.speed)<=0.05?'acknowledged':'error';
        case 'set_volume':case 'adjust_volume':{
          if(command.action==='set_volume'?!num(a.percent,0,100):!num(a.delta,-20,20))return 'rejected';
          const goal=command.action==='set_volume'?a.percent:Math.min(100,Math.max(0,v.volume*100+a.delta));v.volume=goal/100;return valid()&&Math.abs(v.volume*100-goal)<=1?'acknowledged':'error';}
        case 'next':case 'prev':{
          const button=navButton(command.action);
          if(!button||!valid()||adVisible())return 'unsupported';
          button.click(); // exactly one write; never retry on uncertain outcome
          // Worker performs its own separate full readback. Don't match an ad,
          // an ambiguous player or a new document as the destination.
          for(let i=0;i<30;i++){
            await new Promise(r=>setTimeout(r,100));
            if(Number.isFinite(command.expiresAt)&&Date.now()>=command.expiresAt)return 'error';
            if(adVisible())return 'error';
            const nextState=genericPageOp(null);
            const destination=pickMedia();
            const metadata=metadataKey();
            // A page-title-only change is not proof of a track transition.
            const changed=destination&&(destination.currentSrc!==beforeSrc||
              (metadata&&metadata!==beforeMetadata));
            if(changed&&nextState?.protocol===2&&nextState.track!==track&&!nextState.seeking)return 'acknowledged';
          }
          return 'error';}
        case 'seek':case 'adjust_seek':{
          if(!seekable()||(command.action==='seek'?!num(a.seconds,0,v.duration):!num(a.delta,-60,60)))return 'rejected';
          const goal=command.action==='seek'?a.seconds:Math.min(v.duration,Math.max(0,v.currentTime+a.delta));
          let allowed=false;for(let i=0;i<v.seekable.length;i++)if(goal>=v.seekable.start(i)&&goal<=v.seekable.end(i))allowed=true;
          if(!allowed)return 'unsupported';v.currentTime=goal;
          for(let i=0;i<18;i++){if(!valid())return 'rejected';if(!v.seeking&&Math.abs(v.currentTime-goal)<=1.5)return 'acknowledged';await new Promise(r=>setTimeout(r,50));}return 'error';}
      }
    }catch{return 'error';}return 'unsupported';
  })();
}

const DEFAULT_PORT=51839;
const TOKEN_RE=/^[A-Za-z0-9_-]{43}$/;
const YT_HOSTS=new Set(['www.youtube.com','music.youtube.com']);
const AUTO_MEDIA_HOSTS=new Set(['www.youtube.com','music.youtube.com','open.spotify.com','www.deezer.com','soundcloud.com','music.apple.com','www.twitch.tv','listen.tidal.com']);
function validPort(port){return Number.isInteger(port)&&port>=1024&&port<=65535;}
function bridgeUrl(pair,path){return `http://127.0.0.1:${validPort(pair?.port)?pair.port:DEFAULT_PORT}${path}`;}
function updateBadge(state){
  try{
    if(!chrome?.action?.setBadgeText)return;
    if(state==='connected'){
      chrome.action.setBadgeText({text:'ON'});
      chrome.action.setBadgeBackgroundColor?.({color:'#22c55e'});
    }else if(state==='paired'){
      chrome.action.setBadgeText({text:'...'});
      chrome.action.setBadgeBackgroundColor?.({color:'#f59e0b'});
    }else{
      chrome.action.setBadgeText({text:''});
    }
  }catch{}
}
function isYtMediaUrl(raw){
  try{
    const u=new URL(raw||'');
    return u.protocol==='https:'&&!u.username&&!u.password&&YT_HOSTS.has(u.hostname);
  }catch{return false;}
}
function isAutoMediaUrl(raw){
  try{
    const u=new URL(raw||'');
    return u.protocol==='https:'&&!u.username&&!u.password&&AUTO_MEDIA_HOSTS.has(u.hostname);
  }catch{return false;}
}
async function hasTabHostPerm(raw){
  try{
    const u=new URL(raw||'');
    if(u.protocol!=='https:'||!AUTO_MEDIA_HOSTS.has(u.hostname))return false;
    if(YT_HOSTS.has(u.hostname))return true;
    return await chrome.permissions?.contains?.({origins:[u.origin+'/*']})===true;
  }catch{return false;}
}
async function getPrefs(){
  try{
    const res=await chrome.storage?.local?.get?.(['mode','autoPaused']);
    return {mode:res?.mode==='pin'?'pin':'auto',autoPaused:res?.autoPaused===true};
  }catch{return {mode:'auto',autoPaused:false};}
}
async function disconnectPair(pair){
  if(!pair?.token||!pair?.epoch)return false;
  try{
    const r=await fetch(bridgeUrl(pair,'/disconnect'),{method:'POST',
      headers:{'Content-Type':'application/json','Authorization':'Bearer '+pair.token},
      body:JSON.stringify({epoch:pair.epoch}),signal:AbortSignal.timeout(1200),
      redirect:'error',credentials:'omit'});
    return r.ok;
  }catch{return false;}
}
const autoState={inFlight:false,nextTryAt:0,backoffMs:3000,netErrors:0};
async function hasNativePerm(){
  try{return await chrome.permissions?.contains?.({permissions:['nativeMessaging']})===true;}
  catch{return false;}
}
async function tryAutoPairTab(tabId,url,{forceSwitch=false,respectBackoff=true}={}){
  if(!tabId||!isAutoMediaUrl(url)||autoState.inFlight)return null;
  if(!await hasTabHostPerm(url))return null;
  const now=Date.now();
  if(respectBackoff&&now<autoState.nextTryAt)return null;
  const prefs=await getPrefs();
  if(prefs.mode!=='auto'||prefs.autoPaused)return null;
  if(!await hasNativePerm())return null;
  const {pair:existing}=await chrome.storage.session.get('pair');
  if(existing&&existing.tab===tabId&&(!Number.isFinite(existing.expiresAt)||now<existing.expiresAt)&&!forceSwitch){
    return existing;
  }
  autoState.inFlight=true;
  try{
    const epoch=crypto.randomUUID();
    const request={op:'pair',version:2,epoch};
    const send=()=>Promise.resolve(chrome.runtime?.sendNativeMessage?.('ua.od.nat.nathud',request)).catch(()=>null);
    let native=await send();
    if(native?.error==='bridge_not_ready'){
      await new Promise(r=>setTimeout(r,250));
      native=await send();
    }
    const token=native?.ok?native.token:'';
    if(!TOKEN_RE.test(token)){
      autoState.nextTryAt=Date.now()+autoState.backoffMs;
      autoState.backoffMs=Math.min(30000,autoState.backoffMs*2);
      return null;
    }
    const parsedUrl=new URL(url);
    const port=validPort(native?.port)?native.port:DEFAULT_PORT;
    const paired={tab:tabId,token,epoch,port,expiresAt:Date.now()+24*60*60*1000};
    let docProof=null;
    try{
      const [proof]=await chrome.scripting.executeScript({target:{tabId},func:()=>location.origin});
      if(proof?.result===parsedUrl.origin&&proof.documentId)docProof=proof;
    }catch{}
    if(!isYtMediaUrl(url)){
      if(!docProof)return null;
      Object.assign(paired,{kind:'html',origin:parsedUrl.origin,document:docProof.documentId});
    }
    if(existing&&existing.epoch!==epoch)await disconnectPair(existing);
    await chrome.storage.session.set({pair:paired});
    updateBadge('paired');
    autoState.backoffMs=3000;autoState.nextTryAt=0;autoState.netErrors=0;
    if(docProof){
      try{
        await chrome.scripting.executeScript({target:{tabId,documentIds:[docProof.documentId]},files:['tick.js']});
        await chrome.tabs?.sendMessage?.(tabId,{type:'nathud-start'},{documentId:docProof.documentId}).catch(()=>null);
      }catch{}
    }
    return paired;
  }finally{autoState.inFlight=false;}
}

const busy=new Set();
let historyEpoch=null;
const videoHistory=new Map();
function recordWatchHistory(tabId,epoch,state,expectedBack=null){
  if(historyEpoch!==epoch){videoHistory.clear();historyEpoch=epoch;}
  if(!state||state.protocol!==2||!state.watchUrl||typeof state.track!=='string'||!/^[A-Za-z0-9_-]{1,64}$/.test(state.track))return null;
  const stack=videoHistory.get(tabId)||[];
  if(stack[stack.length-1]!==state.track){
    // A repeated visit is not necessarily Prev: A -> B -> A is real history.
    // Pop only after a successfully acknowledged return to the previous ID.
    if(expectedBack===state.track&&stack.length>=2&&stack[stack.length-2]===state.track)stack.pop();
    else{stack.push(state.track);if(stack.length>50)stack.shift();}
    videoHistory.set(tabId,stack);
  }
  return stack.length>=2?stack[stack.length-2]:null;
}
async function markConnected(pair,connected){
  try{
    updateBadge(connected?'connected':'paired');
    if(!pair||pair.connected===connected)return;
    const cur=(await chrome.storage?.session?.get?.('pair'))?.pair;
    if(cur&&cur.epoch===pair.epoch){
      pair.connected=connected;
      await chrome.storage?.session?.set?.({pair:{...cur,connected}});
    }
  }catch{}
}
async function tick(sender){
  let {pair}=await chrome.storage.session.get('pair');
  const expired=pair&&Number.isFinite(pair.expiresAt)&&Date.now()>=pair.expiresAt;
  if((!pair||expired)&&sender.tab?.id&&sender.frameId===0&&isAutoMediaUrl(sender.url)){
    const renewed=await tryAutoPairTab(sender.tab.id,sender.url,{forceSwitch:!!expired});
    if(renewed)pair=renewed;
  }
  if(!pair||sender.tab?.id!==pair.tab||sender.frameId!==0||!sender.documentId||(Number.isFinite(pair.expiresAt)&&Date.now()>=pair.expiresAt)){
    if(!pair)updateBadge('off');
    return {paired:false};
  }
  const generic=pair.kind==='html';
  if(generic){try{if(new URL(sender.url).origin!==pair.origin||sender.documentId!==pair.document)return {paired:false};}catch{return {paired:false};}}
  const key=sender.documentId;if(busy.has(key))return {paired:true};busy.add(key);
  let session=pair.epoch+':'+key;
  const run=async(command,prevVideoId=null)=>{const results=await chrome.scripting.executeScript({target:{tabId:pair.tab,documentIds:[key]},world:generic?'ISOLATED':'MAIN',func:generic?genericPageOp:pageOp,args:generic?[command]:[command,prevVideoId]});return results[0]?.result;};
  const exchange=async(state,ack)=>{if(!state)return null;const r=await fetch(bridgeUrl(pair,'/exchange'),{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+pair.token},body:JSON.stringify({state:{...state,session,claimVersion:1},ack}),signal:AbortSignal.timeout(900),redirect:'error',credentials:'omit'});if(r.status===403||r.status===410)return {disconnected:true};return r.ok?await r.json():null;};
  try{
    // Derive history capabilities from the fresh read, not the previous poll.
    const state=await run(null);if(!state)return {paired:true,connected:false};
    const nativePrev=Array.isArray(state.actions)&&state.actions.includes('prev');
    const safePrev=recordWatchHistory(pair.tab,session,state);
    if(safePrev&&(!Array.isArray(state.actions)||!state.actions.includes('prev'))){
      state.actions=[...(state.actions||[]),'prev'];
    }
    const before=(await chrome.storage.session.get('pair')).pair;if(!before||before.epoch!==pair.epoch)return {paired:false};
    const sentAt=performance.now();
    let response=null;
    try{
      response=await exchange(state,null);
      autoState.netErrors=0;
      if(response&&!response.disconnected)await markConnected(pair,true);
    }catch{
      autoState.netErrors++;
      await markConnected(pair,false);
      if(autoState.netErrors>=3&&isAutoMediaUrl(sender.url)){
        const rebound=await tryAutoPairTab(pair.tab,sender.url,{forceSwitch:true});
        if(rebound){pair=rebound;session=pair.epoch+':'+key;return {paired:true,connected:false};}
      }
      return {paired:true,connected:false};
    }
    if(response?.disconnected){
      const old=(await chrome.storage.session.get('pair')).pair;
      if(old?.epoch===pair.epoch){await chrome.storage.session.remove('pair');updateBadge('off');}
      if(isAutoMediaUrl(sender.url)){
        const rebound=await tryAutoPairTab(pair.tab,sender.url,{forceSwitch:true,respectBackoff:false});
        if(rebound){pair=rebound;session=pair.epoch+':'+key;return {paired:true,connected:false};}
      }
      return {paired:false};
    }
    const c=response?.command;
    if(c&&c.session===session){
      const current=(await chrome.storage.session.get('pair')).pair;
      if(!current||current.epoch!==pair.epoch||(Number.isFinite(current.expiresAt)&&Date.now()>=current.expiresAt))return {paired:false};
      const deadline=Number.isFinite(c.ttl_ms)&&c.ttl_ms>=0&&c.ttl_ms<=4000?sentAt+c.ttl_ms:sentAt;
      let status='error';
      let granted=true;
      if(c.claim===true){
        granted=false;
        try{
          const r=await fetch(bridgeUrl(pair,'/claim'),{method:'POST',
            headers:{'Content-Type':'application/json','Authorization':'Bearer '+pair.token},
            body:JSON.stringify({id:c.id,session,track:c.track}),
            signal:AbortSignal.timeout(Math.max(1,Math.min(900,deadline-performance.now()))),
            redirect:'error',credentials:'omit'});
          granted=r.ok&&(await r.json()).granted===true;
        }catch{}
      }
      const finalPair=(await chrome.storage.session.get('pair')).pair;
      // The pairing lease may expire during the async claim, even if the command TTL has not.
      const now=Date.now(), remaining=deadline-performance.now();
      const expiresAt=Math.min(now+remaining,Number.isFinite(finalPair?.expiresAt)?finalPair.expiresAt:Infinity);
      if(!granted||finalPair?.epoch!==pair.epoch||remaining<=0||now>=expiresAt)status='rejected';
      else try{status=await run({...c,expiresAt},safePrev)||'error';}catch{}
      // Fresh, separate readback. For asynchronous seek wait until the element settles.
      // Do not replay after navigation or run against a substitute tab.
      let fresh=await run(null).catch(()=>null);
      if(c.action==='seek'&&status==='acknowledged'&&Number.isFinite(c.ttl_ms)){
        while(fresh?.track===c.track&&fresh.seeking&&performance.now()+100<deadline){
          await new Promise(r=>setTimeout(r,100));fresh=await run(null).catch(()=>null);
        }
      }
      if(fresh){
        // A later SPA transition between dispatch and readback is not success.
        if(c.action==='prev'&&status==='acknowledged'&&safePrev&&!nativePrev&&
           (fresh.track!==safePrev||fresh.protocol!==2||!fresh.watchUrl))status='error';
        const freshPrev=recordWatchHistory(pair.tab,session,fresh,c.action==='prev'&&status==='acknowledged'?safePrev:null);
        if(freshPrev&&(!Array.isArray(fresh.actions)||!fresh.actions.includes('prev')))fresh.actions=[...(fresh.actions||[]),'prev'];
      }
      const after=(await chrome.storage.session.get('pair')).pair;
      if(fresh&&after?.epoch===pair.epoch)await exchange(fresh,{id:c.id,status,readback:2});
      return {paired:true,connected:!!response,playing:Boolean(fresh?fresh.playing:state.playing)};
    }
    return {paired:true,connected:!!response,playing:Boolean(state.playing)};
  }catch{return {paired:true,connected:false};}finally{busy.delete(key);}
}
async function syncBadgeFromSession(){
  try{
    const {pair}=await chrome.storage?.session?.get?.('pair')||{};
    if(!pair||(Number.isFinite(pair.expiresAt)&&Date.now()>=pair.expiresAt)){
      updateBadge('off');
      return null;
    }
    updateBadge(pair.connected===true?'connected':'paired');
    return pair;
  }catch{
    updateBadge('off');
    return null;
  }
}
async function listMediaTabs(){
  try{
    const {pair}=await chrome.storage.session.get('pair');
    const tabs=await chrome.tabs?.query?.({});
    if(!Array.isArray(tabs))return [];
    return tabs.filter(t=>t?.id&&((typeof t.url==='string'&&t.url.startsWith('https://')&&(t.audible||isAutoMediaUrl(t.url)))||(pair&&pair.tab===t.id)))
      .slice(0,12)
      .map(t=>{
        const rawUrl=typeof t.url==='string'&&t.url.startsWith('https://')?t.url:(pair?.tab===t.id&&pair?.origin?pair.origin+'/':'');
        let host='';try{if(rawUrl)host=new URL(rawUrl).hostname;}catch{}
        return {
          id:t.id,
          title:String(t.title||host||'Tab').slice(0,90),
          url:rawUrl,
          host,
          favIconUrl:typeof t.favIconUrl==='string'?t.favIconUrl:'',
          audible:!!t.audible,
          paired:!!(pair&&pair.tab===t.id)
        };
      });
  }catch{return [];}
}
async function getStatusSummary(){
  const prefs=await getPrefs();
  const nativePerm=await hasNativePerm();
  let pair=null;
  try{
    const cur=(await chrome.storage?.session?.get?.('pair'))?.pair;
    if(cur&&(!Number.isFinite(cur.expiresAt)||Date.now()<cur.expiresAt))pair=cur;
  }catch{}
  let pairedTab=null;
  if(pair?.tab){
    try{
      const tabs=await chrome.tabs?.query?.({});
      const match=Array.isArray(tabs)?tabs.find(t=>t?.id===pair.tab):null;
      if(match){
        let host='';try{if(match.url)host=new URL(match.url).hostname;}catch{}
        if(!host&&pair.origin)try{host=new URL(pair.origin).hostname;}catch{}
        pairedTab={
          id:match.id,
          title:String(match.title||host||'Tab').slice(0,90),
          host,
          favIconUrl:typeof match.favIconUrl==='string'?match.favIconUrl:'',
          audible:!!match.audible
        };
      }
    }catch{}
  }
  const state=pair?(pair.connected===true?'connected':'paired'):'off';
  const port=pair?(validPort(pair.port)?pair.port:DEFAULT_PORT):DEFAULT_PORT;
  return {state,port,mode:prefs.mode,autoPaused:prefs.autoPaused,nativePerm,pairedTab};
}
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
  if(msg?.type==='nathud-tick'){
    (async()=>{try{reply(await tick(sender));}catch{reply({paired:false});}})();
    return true;
  }
  if(sender?.tab)return false;
  if(msg?.type==='nathud-list-media-tabs'){
    (async()=>{try{reply({tabs:await listMediaTabs()});}catch{reply({tabs:[]});}})();
    return true;
  }
  if(msg?.type==='nathud-status'){
    (async()=>{try{reply(await getStatusSummary());}catch{reply({state:'off',port:DEFAULT_PORT,mode:'auto',autoPaused:false,nativePerm:false,pairedTab:null});}})();
    return true;
  }
  if(msg?.type==='nathud-badge'){updateBadge(msg.state||'off');return false;}
  if(msg?.type==='nathud-auto-resume'){
    (async()=>{try{reply({ok:true,paired:!!(await autoPairBestAudibleTab(null,null))});}catch{reply({ok:false});}})();
    return true;
  }
  return false;
});

chrome.runtime?.onStartup?.addListener(()=>{void syncBadgeFromSession();});
chrome.runtime?.onInstalled?.addListener(()=>{void syncBadgeFromSession();});

async function autoPairBestAudibleTab(excludeTabId=null,originsFilter=null){
  const prefs=await getPrefs();
  if(prefs.mode!=='auto'||prefs.autoPaused)return null;
  if(!await hasNativePerm())return null;
  try{
    const tabs=await chrome.tabs?.query?.({audible:true});
    if(!Array.isArray(tabs))return null;
    for(const t of tabs){
      if(!t?.id||t.id===excludeTabId||!isAutoMediaUrl(t.url))continue;
      if(Array.isArray(originsFilter)&&originsFilter.length){
        let origin='';try{origin=new URL(t.url).origin+'/*';}catch{}
        if(!originsFilter.includes(origin))continue;
      }
      if(!await hasTabHostPerm(t.url))continue;
      return await tryAutoPairTab(t.id,t.url,{forceSwitch:true,respectBackoff:false});
    }
  }catch{}
  return null;
}

chrome.permissions?.onAdded?.addListener(async perms=>{
  const {pair}=await chrome.storage?.session?.get?.('pair')||{};
  if(Array.isArray(perms?.origins)&&perms.origins.length){
    await autoPairBestAudibleTab(null,perms.origins);
    return;
  }
  if(Array.isArray(perms?.permissions)&&perms.permissions.includes('nativeMessaging')&&!pair){
    await autoPairBestAudibleTab(null,null);
  }
});

chrome.permissions?.onRemoved?.addListener(async perms=>{
  if(!Array.isArray(perms?.origins)||!perms.origins.length)return;
  const {pair}=await chrome.storage?.session?.get?.('pair')||{};
  if(!pair||pair.kind!=='html'||!pair.origin)return;
  if(perms.origins.includes(pair.origin+'/*')){
    await chrome.storage?.session?.remove?.('pair');
    updateBadge('off');
    await disconnectPair(pair);
  }
});

// Auto-follow newly audible allowed media tabs and auto-pair on load in 'auto' mode.
chrome.tabs?.onUpdated?.addListener(async(tabId,changeInfo,tab)=>{
  const url=tab?.url||changeInfo?.url;
  if(!isAutoMediaUrl(url))return;
  if(changeInfo?.audible!==true&&changeInfo?.status!=='complete')return;
  const prefs=await getPrefs();
  if(prefs.mode!=='auto'||prefs.autoPaused)return;
  const {pair}=await chrome.storage.session.get('pair');
  if(pair&&pair.tab===tabId)return;
  if(!pair||changeInfo?.audible===true){
    await tryAutoPairTab(tabId,url,{forceSwitch:!!pair&&changeInfo?.audible===true,respectBackoff:changeInfo?.audible!==true});
  }
});

// Closing the bound tab also revokes its server-side pairing and hands off in 'auto' mode.
chrome.tabs?.onRemoved?.addListener(async tabId=>{
  const {pair}=await chrome.storage.session.get('pair');
  if(!pair||pair.tab!==tabId)return;
  await chrome.storage.session.remove('pair');
  updateBadge('off');
  await disconnectPair(pair);
  await autoPairBestAudibleTab(tabId,null);
});
