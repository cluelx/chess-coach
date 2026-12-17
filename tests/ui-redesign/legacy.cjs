/* Read-only adapter for the repository's pre-existing Playwright scripts.
 * The originals run in a fresh copy of the tiny runtime tree. Resolve only the
 * local Playwright package name and hard-coded service port. Never enable live mode. */
'use strict';
const {Run,fs,path,root,temp,docs,output,assert,clean,python}=require('./fixture.cjs');
const {spawn}=require('node:child_process');
const original=process.argv.includes('--before');
const name=original?'before':'after';
const cases=['check_coach_auth_browser.cjs','check_coach_research_offline.cjs','check_training_browser.cjs','check_analysis_board_browser.py','check_coach_browser.cjs','check_phase5_browser.cjs'];
const picked=process.argv.slice(2).filter(x=>!x.startsWith('-'));
const modules=`
const Module=require("module"),resolve=Module._resolveFilename;
Module._resolveFilename=function(name,...args){
 if(name==='playwright'||name==='../.tmp/test-deps/playwright/driver/package')name='playwright-core';
 return resolve.call(this,name,...args)
};
const file=process.argv[1],src=require('node:fs').readFileSync(file,'utf8');
const mod=new Module(file);mod.filename=file;mod.paths=Module._nodeModulePaths(process.cwd());
mod._compile(src.replaceAll("http://127.0.0.1:8767",process.env.COACH_TEST_URL),file);
`;
const dest=require("./fixture.cjs").replica("historical-"+name,original);
let results=[];
async function check(file){
 const synthetic=file==='check_phase5_browser.cjs';
 const s=new Run('legacy-'+name,{sourceRoot:dest,synthetic});
 const label=file.replace(/\.(py|cjs)$/,'');
 try{
  if(!['check_coach_auth_browser','check_coach_research_offline'].includes(label))await s.launch();
  const env={...s.env,COACH_TEST_URL:s.origin||'http://127.0.0.1:1',COACH_BROWSER:process.env.QA_LEGACY_BROWSER||process.env.QA_BROWSER,PYTHONIOENCODING:'utf-8'};
  // In Windows, relocating LOCALAPPDATA for the Chrome process itself can make its
  // random Playwright --user-data-dir fail validation. Leave OS path discovery
  // intact for the browser only. The actual app and DB still use disposable roots.
  for(const key of ['APPDATA','LOCALAPPDATA','USERPROFILE','HOME'])if(process.env[key])env[key]=process.env[key];else delete env[key];
  if(process.env.QA_PYTHON_PLAYWRIGHT)env.PYTHONPATH=process.env.QA_PYTHON_PLAYWRIGHT;
  const script=path.join(dest,'scripts',file);
  let out='',err='';
  const [exe,args]=file.endsWith('.py')?[python,['-B',script]]:[process.execPath,['-e',modules,script]];
  const code=await new Promise((resolve,reject)=>{
   const child=spawn(exe,args,{cwd:dest,env,windowsHide:true,stdio:['ignore','pipe','pipe']});
   child.stdout.setEncoding('utf8').on('data',x=>out+=x);
   child.stderr.setEncoding('utf8').on('data',x=>err+=x);
   child.on('error',reject);child.on('close',resolve);
  });
  const parse=x=>{try{return JSON.parse(x)}catch{return {}}};let passed=parse(out);
  if(file.endsWith('.py')){
   const report=path.join(dest,'.tmp','analysis-browser','report.json');
   if(fs.existsSync(report))passed=parse(fs.readFileSync(report));
  }
  const failure=clean(err).replace(/\x1b\[[0-9;]*m/g,"").split('\n').filter(l=>/Error|expect|assert|waiting for|Locator|timed|Timeout|does not|expected|actual|failed|Target page|remote debugging/i.test(l)).slice(0,7).map(x=>x.slice(0,170));
  const result={file,code,checks:passed.passed||passed.checks||[],failure};
  results.push(result);
  console.log(label,code,result.checks.length,code?failure.slice(-3):out.slice(0,50));
  fs.writeFileSync(path.join(s.folder,'legacy-output.txt'),clean(out+'\n'+err));
 }catch(e){
  const failure=clean(e.message).slice(0,200);results.push({file,code:'launcher',failure});console.log(file,'launcher:',failure);
 }finally{await s.stop()}
}
(async()=>{
 for(const file of cases){
  if(picked.length&&!picked.some(x=>file.includes(x)))continue;
  await check(file);
  output('legacy-'+name+(picked.length?'-'+picked.join('-'):''),{original,results});
 }
 process.exitCode=results.some(x=>x.code!==0)?1:0;
})().catch(e=>{console.error(clean(e.message).slice(0,400));process.exitCode=1});
