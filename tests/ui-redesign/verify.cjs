/* One sequential process at a time. Requires a fresh, isolated unpacked Windows build.
 * No failure exemptions: a frozen endpoint error or geometry flag returns code 1.
 * independent scripts are still executed so the evidence shows all outcomes. */
'use strict';
const {fs,path,root,docs,temp,desktop,assert,output}=require('./fixture.cjs');
const {spawnSync}=require('node:child_process');
const shared=['navigation','board','study','review','trees','profile','archive','authorization','stream','faults','media','lab'];
const browser=[...shared,'coach','session'],args=process.argv.slice(2);
const target=(args.find(x=>x.startsWith('--only='))||'').slice(7).split(',').filter(Boolean);
assert.ok(target.every(x=>[...browser,'matrix','performance'].includes(x)));
assert.ok(!args.includes('--native')||!args.includes('--web'));
const name=target.length||args.length?'run-selection-'+(args.includes('--native')?'desktop':args.includes('--web')?'source':'both'):'run-log',log=[];
function execute(task,argv=[]){
 const nameTag=task+(argv.includes('--native')?'-electron':''),t=Date.now();
 console.log('>>>',nameTag);
 const r=spawnSync(process.execPath,[path.join(__dirname,task+'.cjs'),...argv],{cwd:root,env:process.env,
  windowsHide:true,stdio:['ignore','inherit','inherit']});
 let issues=[];
 if(r.status!==0)issues.push('exit '+(r.status??'launcher error'));
 const native=argv.includes('--native'),id=task==='matrix'?'matrix-after'+(native?'-electron':''):nameTag;
 if(task==='matrix'||browser.includes(task)){
   const evidence=path.join(docs,'evidence',id+'.json');
   if(!fs.existsSync(evidence)||fs.statSync(evidence).mtimeMs<t-1200)issues.push('Missing current result');
   else{
     const result=JSON.parse(fs.readFileSync(evidence));
     if(result.pass===false)issues.push('Incomplete test');
     if(task==='matrix'&&result.shots?.length!==(native?38:114))issues.push('Missing screenshots');
     for(const key of ['errors','notFound','flags'])if(result[key]?.length)issues.push(key+': '+result[key].length);
     for(const x of result.shots||[]){
       if(x.x||x.clip?.length||x.unnamed?.length||x.violations?.length||x.boards?.some(([w,h])=>Math.abs(w-h)>1))
        issues.push(x.shot||x.group+'/'+x.route);
     }
   }
 }
 const row={id:nameTag,code:r.status,ms:Date.now()-t,issues};log.push(row);output(name,log);
 if(issues.length)process.exitCode=1;
 return !issues.length;
}
function room(dir,gb){
 const x=fs.statfsSync(dir);
 assert.ok(x.bavail*x.bsize>gb*1024**3,'Not enough room in the QA location');
}
assert.ok(desktop.startsWith(temp+path.sep)&&path.basename(desktop)==='Chess Coach','Use a separately unpacked candidate inside the isolated QA directory');
room(temp,2.5);
const allow=n=>!target.length||target.includes(n);
assert.ok(fs.existsSync(path.join(desktop,'Chess Coach.exe')), 'Extract the exact built ZIP; no static overlay');
if(allow('media'))assert.ok(execute('media-input'));
if(!args.includes('--native')&&allow('performance'))execute('performance',['after']);
for(const native of [false,true]){
 if(native?args.includes('--web'):args.includes('--native'))continue;
 const extra=native?['--native']:[];
 if(allow('matrix'))execute('matrix',['after',...extra]);
 // Slow session goes last, after the native runs.
 for(const n of (native?shared:browser))if(n!=='session'&&allow(n))execute(n,n==='media'?[...extra,'--verify-pause']:extra);
}
if(!args.includes('--native')&&allow('session'))execute('session');
console.log('Finished',log.length,'runs. Issues:',log.filter(x=>x.issues.length));
