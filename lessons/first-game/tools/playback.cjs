/* Real, uninterrupted playback. A hidden, disposable Chromium profile does not change system audio. */
'use strict';
const path=require('node:path'),fs=require('node:fs'),url=require('node:url'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),repo=path.resolve(root,'../..');
let chromium;
try{({chromium}=require(process.env.QA_PLAYWRIGHT||'playwright-core'));}catch{({chromium}=require(path.join(repo,'.tmp/test-deps/playwright/driver/package')));}
const movie=path.join(root,'out/first-game.mp4');
const d=JSON.parse(fs.readFileSync(path.join(root,'out/course.zh-CN.json'),'utf8'));
const browserPath=process.env.QA_BROWSER||'C:/Program Files/Google/Chrome/Application/chrome.exe';
(async()=>{
 const browser=await chromium.launch({executablePath:browserPath,headless:true,args:['--disable-background-networking','--disable-renderer-backgrounding','--disable-background-timer-throttling','--autoplay-policy=no-user-gesture-required','--mute-audio']});
 try{
   const page=await browser.newPage({viewport:{width:960,height:540},offline:true});
   await page.goto(url.pathToFileURL(movie).href,{waitUntil:'domcontentloaded'});
   const video=page.locator('video');
   await video.waitFor({state:'attached',timeout:15000});
   await video.evaluate(v=>{v.muted=true;v.controls=false;v.pause();v.currentTime=0;});
   const start=Date.now();
   const result=await video.evaluate(async(v,marks)=>{
     const s={canDecode:v.canPlayType('video/mp4; codecs="avc1.640028, mp4a.40.2"'),events:[],timeline:[],beats:0,maxTimeGap:0};
     for(const name of ['play','pause','ended','waiting','stalled','error','seeking','seeked'])v.addEventListener(name,()=>s.events.push([name,v.currentTime]));
     const ended=new Promise((resolve,reject)=>{
       v.onended=resolve;v.onerror=()=>reject(new Error(v.error?.message||'video failure'));
       setTimeout(()=>reject(new Error('playback timeout')),340000);
     });
     let prev=0;
     const tick=(now,f)=>{
       if(v.ended)return;
       s.beats++;s.maxTimeGap=Math.max(s.maxTimeGap,f.mediaTime-prev);prev=f.mediaTime;
       while(marks.length&&marks[0].at<=f.mediaTime){s.timeline.push([marks.shift().id,f.mediaTime]);}
       v.requestVideoFrameCallback(tick);
     };
     v.requestVideoFrameCallback(tick);
     await v.play();await ended;
     return {...s,duration:v.duration,width:v.videoWidth,height:v.videoHeight,ended:v.ended,currentTime:v.currentTime,
              quality:v.getVideoPlaybackQuality().toJSON?.()||{decoded:v.getVideoPlaybackQuality().totalVideoFrames,dropped:v.getVideoPlaybackQuality().droppedVideoFrames},
              decodedAudioBytes:v.webkitAudioDecodedByteCount,rate:v.playbackRate};
   },d.chapters.flatMap(h=>h.cues.map(c=>({id:c.id,at:c.start}))));
   const report={...result,browser:browser.version(),wallSeconds:(Date.now()-start)/1000,bytes:fs.statSync(movie).size};
   fs.writeFileSync(path.join(root,'qa/playback.json'),JSON.stringify(report,null,2));
   console.log(JSON.stringify({...report,timeline:report.timeline.length}));
   assert.equal(result.timeline.length,d.chapters.reduce((n,h)=>n+h.cues.length,0));
   assert.equal(result.width,1920);assert.equal(result.height,1080);
   assert.ok(Math.abs(result.duration-d.duration)<.06);assert.ok(result.ended&&result.rate===1);
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
