/* Generate the repository's authored six-frame video and a disposable local spoken
 * test track. No external media, network, account or user video required. */
'use strict';
const {fs,path,temp,desktop,root,assert,clean,output}=require('./fixture.cjs');
const {execFileSync}=require('node:child_process');
const folder=path.join(temp,'media-input');
const bin=path.join(desktop,'resources','backend','_internal','vendor','ffmpeg','bin');
const movie=path.join(folder,'棋谱 样片.mp4'),speech=path.join(folder,'speech.wav');
const line='White plays e four. Black answers e five. Now, white moves the knight to f three, black plays knight c six, and finally white develops the bishop to c four.';
const cmd="Add-Type -AssemblyName System.Speech; $voice=New-Object System.Speech.Synthesis.SpeechSynthesizer; try {$voice.SelectVoice('Microsoft Zira Desktop'); $voice.Rate=-1; $voice.SetOutputToWaveFile($env:QA_SPEECH); $voice.Speak($env:QA_LINE)} finally {$voice.Dispose()}";
assert.ok(desktop.startsWith(temp+path.sep));
fs.mkdirSync(folder,{recursive:true});
const env={...process.env,QA_SPEECH:speech,QA_LINE:line};
const call=(exe,args)=>execFileSync(exe,args,{cwd:folder,env,encoding:'utf8',windowsHide:true,stdio:['ignore','pipe','pipe']});
if(!fs.existsSync(movie)){
 if(!fs.existsSync(path.join(folder,'lecture.srt'))){
  // Invoke the original generator, hiding the isolated Electron window when ready.
  const loader="const e=require('playwright-core')._electron, start=e.launch.bind(e);e.launch=async x=>{const a=await start(x);a.on('window',()=>a.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows().forEach(w=>w.hide())).catch(()=>{}));return a};require(process.argv[1]);";
  console.log(call(process.execPath,['-e',loader,path.join(root,'scripts','qa_media_fixture.cjs'),path.join(desktop,'Chess Coach.exe'),folder]));
 }
 if(!fs.existsSync(speech))call('powershell.exe',['-NoProfile','-NonInteractive','-Command',cmd]);
 const encoder=call(process.env.ACADEMY_PYTHON,['-B','-c','import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())']).trim();
 call(encoder,['-hide_banner','-loglevel','error','-nostdin','-n','-f','concat','-safe','1','-i','frames.txt','-i',speech,
  '-vf','fps=8,format=yuv420p','-c:v','libx264','-threads','2','-preset','fast','-crf','14','-c:a','aac','-b:a','128k','-af','apad','-t','14.4','-movflags','+faststart',movie]);
}
const probe=JSON.parse(call(path.join(bin,'ffprobe.exe'),['-v','error','-show_entries','stream=codec_name,codec_type,width,height,duration','-of','json',movie]));
assert.equal(probe.streams.length,2);assert.equal(probe.streams[0].width,1120);
assert.ok(Number(probe.streams[1].duration)>=14.35);
const metadata={...probe,bytes:fs.statSync(movie).size,sha256:require('crypto').createHash('sha256').update(fs.readFileSync(movie)).digest('hex')};
output('media-fixture',metadata);console.log(metadata);
