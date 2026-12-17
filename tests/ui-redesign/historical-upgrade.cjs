/* Upgrade a COPY of the original, synthetic V2 P0 fixture, never a personal DB. */
const {Run,fs,path,assert,output,python}=require('./fixture.cjs'),{execFileSync}=require('node:child_process');
const baseline=process.env.ACADEMY_OLD_SYNTHETIC_DB,baseqa=process.env.ACADEMY_OLD_SYNTHETIC_QA;
assert.ok(path.isAbsolute(baseqa||'')&&path.isAbsolute(baseline||''));const rel=path.relative(fs.realpathSync(baseqa),fs.realpathSync(baseline)).split(path.sep);assert.ok(rel.length===3&&/^p0-multi-[\w-]+$/.test(rel[0])&&rel[1]==='独立 测试配置'&&rel[2]==='qa.db');
const native=process.argv.includes('--native'),s=new Run('historical-upgrade',{native});const py=(code,...args)=>JSON.parse(execFileSync(python,['-B','-c',code,...args],{encoding:'utf8',windowsHide:true}));
const check=`import sqlite3,json,sys,hashlib
from pathlib import Path
c=sqlite3.connect(Path(sys.argv[1]).as_uri()+'?mode=ro',uri=True);out={}
for table in ['puzzle','training_plan','training_task','training_session','training_credit','training_review','learning_resource','personal_game']:
 rows=c.execute('SELECT * FROM '+table+' ORDER BY rowid');h=hashlib.sha256();n=0
 for r in rows:h.update(repr(r).encode('utf8'));n+=1
 out[table]=[n,h.hexdigest()]
print(json.dumps({'tables':out,'integrity':c.execute('pragma integrity_check').fetchone()[0],'foreignKeys':len(c.execute('pragma foreign_key_check').fetchall())}))
`;
(async()=>{try{
 const pre=py(check,baseline);assert.ok(pre.tables.training_plan[0]&&pre.tables.training_session[0]);assert.equal(pre.tables.training_credit[0],0);fs.mkdirSync(path.dirname(s.db),{recursive:true});
 py("from pathlib import Path;import sys,sqlite3;src=sqlite3.connect(Path(sys.argv[1]).as_uri()+'?mode=ro',uri=True);dst=sqlite3.connect(sys.argv[2]);src.backup(dst);dst.close();src.close();print('true')",baseline,s.db);
 for(let i=0;i<2;i++){await s.launch();assert.ok((await s.call('/api/training/plan')).plan);const x=await s.call('/api/academy/growth');assert.ok(x.practice.attempts>=1);await s.route('growth');await s.page.getByRole('heading',{name:'首次练习与重做'}).waitFor();await s.stop();const after=py(check,s.db);assert.deepEqual(after,pre)}
 assert.deepEqual(py(check,baseline),pre);output('historical-upgrade-'+(native?'desktop':'source'),{originalUntouched:true,boots:2,digestIdentical:Object.keys(pre.tables),rows:Object.fromEntries(Object.entries(pre.tables).map(([k,v])=>[k,v[0]])),integrity:pre.integrity,foreignKeys:pre.foreignKeys});
 }finally{await s.stop()}})().catch(e=>{console.error(e.message);process.exitCode=1});
