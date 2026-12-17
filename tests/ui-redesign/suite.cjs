/* Shared assertion log and guarded screenshots for the disposable UI runs. */
'use strict';
const base=require('./fixture.cjs'),{run,fs,path,assert,output,clean,delay}=base;
const native=process.argv.includes('--native');
const short=e=>clean(String(e.message||e)).split('\n').slice(0,7).join(' ').replace(/\x1b\[[0-9;]*m/g,'').slice(0,550);
async function auditAccessibility(p){
 if(!p.url().startsWith('http://127.0.0.1'))throw Error('Only inspect this loopback fixture');
 if(!await p.evaluate(()=>!!window.axe))await p.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
 return p.evaluate(async()=>{
   const rules=['color-contrast','button-name','link-name','label','select-name','aria-allowed-attr','aria-valid-attr-value','aria-required-attr','aria-hidden-focus','image-alt','aria-dialog-name','duplicate-id-aria'];
   const r=await axe.run(document,{runOnly:{type:'rule',values:rules}});
   return r.violations.map(v=>[v.id,v.nodes.length,v.nodes.slice(0,8).map(n=>[n.target.join(','),n.failureSummary?.split('\n').at(-1).slice(0,160)])]);
 });
}
async function suite(name,test,options={}){
 const id=name+(native?'-electron':''),result={id,native,checks:[],shots:[],metrics:{},pass:false};
 const start=Date.now(),save=()=>output(id,result);
 try{
 await run(id,async(s,p)=>{
   const pass=(test,detail)=>{result.checks.push(detail?[test,detail]:[test]);console.log('+',test);save()};
   const capture=async (key,opts={})=>{
     const page=s.page;
     await page.mouse.move(1,1);await delay(195);
     const shape=await s.inspect();
     const violations=opts.axe===false||native?[]:await auditAccessibility(page);
     const theme=shape.theme||'static',shot=key+'-'+theme;
     await s.shot('flows/'+id,shot,!!opts.full);
     result.shots.push({shot,...shape,violations});save();
     if(!opts.inspectOnly){
       assert.equal(shape.x,0,'viewport overflow on '+shot);
       assert.ok(shape.boards.every(([w,h])=>Math.abs(w-h)<=1),'non-square board on '+shot);
     }
   };
   const observe=async(label,read,timeout=30000,interval=220)=>{
     const t=Date.now();
     while(Date.now()-t<timeout){const value=await read();if(value)return value;await delay(interval)}
     throw Error('timeout: '+label);
   };
   try{
    await test({s,p,pass,capture,observe,metrics:result.metrics,result,id,native});
    assert.deepEqual(s.errors,[],'unhandled script error');
    assert.deepEqual(s.notFound,[],'static resource error');
    pass('脚本异常及静态资源加载错误均为零');
    result.pass=true;
   }finally{
     result.window=s.nativeSize;result.apiErrors=s.requests.filter(([,path,code])=>code>=400).map(([method,path,code])=>[method,path.replace(/[a-f0-9]{24,}/g,':id'),code]).slice(0,14);
     result.console=[...new Set(s.warnings)].slice(0,15);result.errors=s.errors;result.notFound=s.notFound;
   }
 },{native,...options});
 }catch(e){
  result.failure=short(e);
  result.location=String(e.stack).split('\n').filter(x=>x.includes('ui-redesign')&&!x.includes('node_modules')).slice(0,3).map(x=>x.split(/ui-redesign[\\/]/).at(-1).slice(0,125));
  console.error(result.failure,result.location);process.exitCode=1;
 }finally{
  result.durationMs=Date.now()-start;save();console.log(id,result.checks.length,'checks',result.shots.length,'screens',result.pass);
 }
}
module.exports={...base,native,suite,auditAccessibility,short};
