"""Run Chess Coach offline tests with a temporary application home; no existing database is used."""
from course import *
import subprocess,tempfile,os,shutil
def run():
    with tempfile.TemporaryDirectory(prefix='cc-lesson-pytest-') as temp:
        p=Path(temp)
        env={k:v for k,v in os.environ.items() if not re.match(r'^(OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_|CHESS_COACH_|FENSHOT_MODEL|HF_TOKEN|GITHUB_TOKEN|GH_TOKEN|PYTHONPATH)',k,re.I)}
        env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',HOME=temp,USERPROFILE=temp,APPDATA=temp,LOCALAPPDATA=temp,
            CHESS_COACH_HOME=temp,CHESS_COACH_DB_PATH=str(p/'case.db'),CHESS_COACH_DATA_DIR=str(p/'data'),CHESS_COACH_MODELS_DIR=str(p/'models'),
            CHESS_COACH_KNOWLEDGE_DIR=str(p/'knowledge'),CHESS_COACH_LOG_DIR=str(p/'log'),CHESS_COACH_NO_BROWSER='1')
        deps=REPO/'.tmp'/'test-deps'
        if deps.exists():env['PYTHONPATH']=str(deps)
        (p/'data').mkdir()
        shutil.copyfile(REPO/'desktop-resources/seed/chess_coach.db',p/'case.db')
        with (ROOT/'qa/pytest.log').open('w',encoding='utf8') as out:
            result=subprocess.run([sys.executable,'-B','-m','pytest','-q','-rs','-p','no:cacheprovider','tests'],cwd=REPO,env=env,stdout=out,stderr=subprocess.STDOUT,timeout=300)
        logs=(ROOT/'qa/pytest.log').read_text(encoding='utf8',errors='replace').splitlines()
        print('\n'.join(logs[-14:]))
        raise SystemExit(result.returncode)
if __name__=='__main__':run()

