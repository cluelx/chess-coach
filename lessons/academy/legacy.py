"""Exercise actual local application APIs on an isolated seeded database, never call a provider."""
from build import *
import tempfile,shutil,os
def run():
    import sys
    with tempfile.TemporaryDirectory(prefix='cc-fieldguide-existing-') as temp:
        h=Path(temp)
        for k in list(os.environ):
            if re.match(r'^(OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_|CHESS_COACH_|HF_TOKEN|GITHUB_TOKEN|GH_TOKEN)',k,re.I):del os.environ[k]
        os.environ.update(HOME=temp,USERPROFILE=temp,LOCALAPPDATA=temp,APPDATA=temp,CHESS_COACH_HOME=temp,CHESS_COACH_DATA_DIR=str(h/'data'),CHESS_COACH_DB_PATH=str(h/'seed.db'),CHESS_COACH_KNOWLEDGE_DIR=str(h/'kb'),CHESS_COACH_LOG_DIR=str(h/'logs'),CHESS_COACH_MODELS_DIR=str(h/'models'),CHESS_COACH_ENGINE_DIR=str(REPO/'engine/stockfish'),HF_HUB_OFFLINE='1',CHESS_COACH_NO_BROWSER='1')
        shutil.copyfile(REPO/'desktop-resources/seed/chess_coach.db',h/'seed.db');sys.path.insert(0,str(REPO))
        from fastapi.testclient import TestClient
        from src.app import app
        res={}
        with TestClient(app,base_url='http://127.0.0.1') as c:
            pgn='[Event "Local class QA"]\n[White "Case White"]\n[Black "Case Black"]\n[Result "*"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 *'
            def req(method,path,body=None):
                z=c.request(method,path,**({'json':body} if body is not None else {}));assert z.status_code==200,(path,z.status_code,z.text[:240]);res[method+' '+path]=z.status_code;return z.json()
            practice=req('GET','/api/practice?level=1&count=1');pid=practice['puzzles'][0]['id'];req('GET','/api/puzzles/'+pid)
            assert req('POST','/api/attempt',dict(puzzle_id=pid,correct=True,ms=1500,kp_ids=[]))['ok']
            prev=req('POST','/api/game-import/preview',dict(pgn=pgn,player='white'));assert len(prev['games'])==1
            x=req('POST','/api/review',dict(pgn=pgn,color='white',depth=5));rid=x['id'];assert rid>0
            y=req('GET','/api/review/saved/'+str(rid));assert y
            assert req('POST','/api/review/saved/'+str(rid)+'/position',dict(ply=2))['ok']
            pp=req('PUT','/api/academy-courses/progress/london',dict(scene=1,step=2,done=False,solved=True));assert pp['ok'] and req('GET','/api/academy-courses/progress')['london']['step']==2
            # Course persistence uses its own table and should leave the established review untouched.
            assert req('GET','/api/review/saved/'+str(rid))
        dump(ROOT/'qa/legacy-api.json',dict(routes=res,reviewId=rid,puzzle=pid,stockfishDepth=5,learner='isolated seed only',remoteCalls=0));print('legacy',len(res));import logging;logging.shutdown()
if __name__=='__main__':run()
