/* Unmodified original Python & Node suites, in a small disposable source replica.
 * NEVER run these against the regular learner DB. Required opening archive is read
 * from the verified desktop package. No files are copied out of users' data dirs. */
'use strict';
const {fs,path,assert,desktop,python,Run,output,clean,replica}=require('./fixture.cjs');
const {spawnSync}=require('node:child_process'),{createHash}=require('node:crypto');
const name='main',qa=new Run('regression-'+name),wd=replica('python-regression');
const hash=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const archive=path.join(desktop,'resources','knowledge','chess_kb_collection.zip');
assert.equal(hash(archive),'412672d121d2d6bf11d9d5af6be866c0e82c954bdbe5e27b194a16c89b85f0e6');
fs.copyFileSync(archive,path.join(wd,'chess_kb_collection.zip'),fs.constants.COPYFILE_EXCL);
const env={...qa.env,CHESS_COACH_HOME:qa.profile,CHESS_COACH_DB_PATH:qa.db,
 CHESS_COACH_DATA_DIR:path.join(qa.profile,'data'),CHESS_COACH_ENGINE_DIR:path.join(desktop,'resources','engine'),
 CHESS_COACH_KNOWLEDGE_DIR:path.join(qa.profile,'knowledge'),CHESS_COACH_LOG_DIR:path.join(qa.profile,'logs'),
 PYTHONPATH:process.env.QA_PYTHON_PLAYWRIGHT||'',PYTHONUTF8:'1',PYTEST_DISABLE_PLUGIN_AUTOLOAD:'1'};
const receipt={scope:'clean isolated application and test fixture copy'};
function check(kind,exe,args){
 const r=spawnSync(exe,args,{cwd:wd,env,windowsHide:true,encoding:'utf8',maxBuffer:1024*1024*8,timeout:600000});
 if(r.error)throw r.error;
 const logs=r.stdout+'\n'+r.stderr;
 fs.writeFileSync(path.join(qa.folder,kind+'.txt'),logs);
 receipt[kind]={status:r.status,summary:logs.trim().split(/\r?\n/).slice(-11).map(x=>clean(x).slice(0,210))};
 console.log(kind,r.status,receipt[kind].summary.slice(-4));output('regression-'+name,receipt);
 if(r.status!==0)process.exitCode=1;
}
check('pytest',python,['-B','-c','from src import db,personal; db.init_db(); personal.migrate(); import pytest; raise SystemExit(pytest.main(["tests","-q","-rs","--disable-warnings","-p","no:cacheprovider"]))']);
check('node',process.execPath,['--test','tests/coach_research.test.js']);
