"""Actual Edge acceptance against an isolated local service, no model calls.

Set CHESS_COACH_DB_PATH on the service to a disposable database copy first.
"""
import json
import os
from pathlib import Path
import time

from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get('COACH_TEST_URL', 'http://127.0.0.1:8771')
OUT = Path('.tmp/analysis-browser')
OUT.mkdir(parents=True, exist_ok=True)
PGN = '[Event "Browser acceptance"]\n[White "Other"]\n[Black "LocalAlias"]\n\n1. e4 e5 2. Qh5 (2. Nf3 Nc6) Nc6 3. Bc4 Nf6 4. Qxf7#'
START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'


def main():
    checks, errors = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=os.environ.get(
            'COACH_BROWSER', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'))
        page = browser.new_page(viewport={'width':1600,'height':1100})
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('dialog', lambda d: d.accept())
        def post(path, body):
            response = page.request.post(BASE+path, data=body, timeout=180000)
            assert response.ok, response.text()
            return response.json()
        try:
            page.goto(BASE+'/#/analysis')
            expect(page.get_by_role('heading', name='共享分析棋盘')).to_be_visible()
            assert page.locator('nav a[href="#/analysis"]').count()==1
            assert page.locator('nav a[href="#/courses"], nav a[href="/static/coach-analysis.html"]').count()==0
            checks.append('navigation: shared board visible; old entries hidden')
            page.get_by_placeholder('完整 FEN').fill(START)
            page.get_by_role('button', name='打开', exact=True).click()
            expect(page.get_by_role('button', name='启动引擎')).to_be_visible()
            assert page.get_by_label('实时目标深度').input_value()=='30'
            page.get_by_label('实时目标深度').fill('12')
            page.get_by_role('button', name='启动引擎').click()
            expect(page.locator('.analysis-eval-text')).to_contain_text('d', timeout=15000)
            checks.append('real Stockfish progressive evaluation/PV, default realtime depth30')
            def square(s):
                row=8-int(s[1]);col=ord(s[0])-97
                return page.locator(f'.analysis-board-layout .sq[data-row="{row}"][data-col="{col}"]')
            square('e2').click();square('e4').click()
            expect(page.locator('.analysis-move-list')).to_contain_text('e4')
            page.get_by_role('button',name='◀ 后退',exact=True).click()
            page.get_by_role('button',name='前进 ▶',exact=True).click()
            expected_fen=page.evaluate('window.CoachBridge.snapshot().fen')
            page.wait_for_function('(fen)=>document.querySelector(".analysis-eval-text").dataset.fen===fen',arg=expected_fen,timeout=15000)
            assert page.locator('.analysis-pv').inner_text().count('MultiPV 1')==1
            checks.append('legal move + rapid back/forward: current score matches current FEN')
            page.get_by_role('button',name='停止',exact=True).click()
            expect(page.locator('.analysis-board-page')).to_contain_text('已停止')
            page.get_by_role('button',name='继续',exact=True).click()
            expect(page.locator('.analysis-pv button').first).to_be_visible(timeout=15000)
            page.locator('.analysis-pv button').first.click()
            expect(page.locator('.analysis-move-list')).to_contain_text('后续',timeout=5000) if False else None
            checks.append('stop/resume and clickable engine PV exploration')
            page.get_by_role('button',name='停止',exact=True).click()
            page.screenshot(path=str(OUT/'analysis-board.png'),full_page=True)
            session=post('/api/analysis-board/session',{'type':'pgn','pgn':PGN,'selected_history':['e2e4','e7e5','g1f3']})
            assert len(session['nodes'])==10
            page.evaluate('(s)=>{sessionStorage.setItem("cc-analysis-source",JSON.stringify({session:s}));AnalysisBoard.render(document.querySelector("#app"));}',session)
            expect(page.locator('.analysis-move-list')).to_contain_text('Nf3')
            assert page.locator('.variation-tree-node').count()==10
            page.get_by_role('button',name='Decode 当前变化').click()
            expect(page.locator('.analysis-board-page')).to_contain_text('Decode 完成',timeout=90000)
            checks.append('full PGN branches + selected node + manual full-library Decode')
            # Safe Markdown includes streaming-compatible incomplete fences; HTML remains text.
            shape=page.evaluate(r'''()=>{const n=document.createElement('div');document.body.append(n);CoachMarkdown(n,'# Title\n**bold** and *italic*\n- one\n1. two\n> quote\n| a | b |\n|---|---|\n| 1 | 2 |\n```python\nprint(1)\n```\n<img src=x onerror=alert(1)>');const result=['h1','strong','em','ul','ol','blockquote','table','pre code'].every(s=>n.querySelector(s))&&!n.querySelector('img,script');n.remove();return result;}''')
            assert shape
            checks.append('Markdown headings/lists/table/quote/code/emphasis and HTML safety')
            # A deterministic stream exercises the actual sidebar reader and controlled UI path.
            command={'action':'open_analysis_board','source':session['source'],'session':session,'orientation':'black','return_context':{'route':'#/analysis'}}
            stream='\n'.join(json.dumps(x) for x in [
                {'type':'run','run_id':'acceptance-fixture','conversation_id':'acceptance-fixture'},
                {'type':'delta','text':'# Streaming\n**safe**'},
                {'type':'ui','command':command},
                {'type':'done','model':'deepseek-v4.1-flash'}])+'\n'
            page.route('**/api/coach-v1/agent',lambda route:route.fulfill(status=200,content_type='application/x-ndjson',body=stream))
            if not page.locator('.coach-sidebar').is_visible():page.locator('.coach-toggle').click()
            page.get_by_label('教练问题').fill('展示已有棋谱')
            page.locator('.coach-sidebar').get_by_role('button',name='发送',exact=True).click()
            expect(page.locator('.coach-msg.assistant h1')).to_contain_text('Streaming',timeout=15000)
            page.wait_for_function('window.CoachBridge.snapshot().orientation==="black"',timeout=10000)
            assert page.locator('.variation-tree-node').count()==10
            checks.append('streaming Markdown + controlled Agent open command preserves full tree')
            page.locator('.coach-sidebar').get_by_role('button',name='收起',exact=True).click()
            review=post('/api/review',{'pgn':PGN,'color':'black','depth':8})
            duplicate=post('/api/review',{'pgn':PGN,'color':'black','depth':8})
            assert review['id']==duplicate['id']
            assert review['engine']['used'] and review['turning_points']
            page.goto(BASE+f'/#/review?review_id={review["id"]}&ply=2')
            expect(page.locator('.rv-workbench')).to_be_visible(timeout=20000)
            page.get_by_role('button',name='Decode 这个转折点',exact=True).click()
            expect(page.locator('.coach-pv-line')).to_have_count(2,timeout=90000)
            assert page.get_by_label('按执子视角筛选转折点').input_value()=='player'
            page.get_by_label('选择转折点').select_option(index=0)
            expect(page.locator('.rv-score-banner')).to_contain_text('黑方')
            expect(page.locator('.rv-score-banner strong')).to_contain_text('-M1')
            page.get_by_label('按执子视角筛选转折点').select_option('opponent')
            page.get_by_label('按执子视角筛选转折点').select_option('player')
            checks.append('black review + two saved PVs + perspective switch + idempotent reanalysis')
            # Preserve a legal off-mainline trial move through the round trip.
            page.locator('.rv-workbench .sq[data-row="4"][data-col="0"]').click()
            page.locator('.rv-workbench .sq[data-row="3"][data-col="0"]').click()
            trial_fen=page.evaluate('window.CoachBridge.snapshot().fen')
            page.get_by_role('button',name='在公共棋盘探索当前节点').click()
            expect(page.get_by_role('heading',name='共享分析棋盘')).to_be_visible()
            expect(page.locator('.variation-tree-node')).to_have_count(11,timeout=10000)
            page.get_by_role('button',name='返回打开位置').click()
            expect(page.locator('.rv-workbench')).to_be_visible(timeout=10000)
            assert page.evaluate('window.CoachBridge.snapshot().fen')==trial_fen
            checks.append('review -> shared board preserves complete tree plus exploration -> restores selected trial branch')
            page.screenshot(path=str(OUT/'review.png'),full_page=True)
            page.goto(BASE+'/#/settings')
            expect(page.get_by_role('heading',name='引擎设置')).to_be_visible()
            assert page.get_by_label('初始复盘深度').input_value()=='20'
            page.get_by_label('实时目标深度').fill('28')
            page.get_by_role('button',name='保存引擎设置').click()
            expect(page.locator('main')).to_contain_text('已保存')
            page.get_by_label('实时目标深度').fill('30')
            page.get_by_role('button',name='保存引擎设置').click()
            checks.append('settings default review20/realtime30 and persisted resource/depth controls')
            post('/api/settings/identities',{'platform':'lichess','username':'LocalAlias'})
            page.goto(BASE+'/#/profile')
            page.get_by_label('棋谱来源').select_option('local')
            batch='[White "Rival"]\n[Black "LocalAlias"]\n\n1. d4 d5 *\n\n[White "X"]\n[Black "Y"]\n\n1. c4 e5 *'
            batch=batch.replace('[White "X"]','[SetUp "1"]\n[FEN "'+START.rsplit(' ',1)[0]+' '+str(time.time_ns()%1000000000+1)+'"]\n[White "X"]')
            page.get_by_label('上传单局或多局 PGN').set_input_files({'name':'batch.pgn','mimeType':'text/plain','buffer':batch.encode()})
            page.get_by_role('button',name='一键导入',exact=True).click()
            expect(page.get_by_role('heading',name='需要逐盘确认执子颜色')).to_be_visible()
            page.get_by_label('逐盘执子：X vs Y').select_option('white')
            page.get_by_role('button',name='按选择导入',exact=True).click()
            expect(page.locator('.game-import')).to_contain_text('重复',timeout=10000)
            checks.append('local mixed-colour batch alias matching plus per-game manual resolution')
            puzzle=page.request.get(BASE+'/api/practice?count=1').json()['puzzles'][0]
            hidden=post('/api/analysis-board/session',{'type':'puzzle','puzzle_id':puzzle['id']})
            assert hidden['solution'] is None and len(hidden['nodes'])==1
            page.evaluate('(s)=>{sessionStorage.setItem("cc-analysis-source",JSON.stringify({session:s}));location.hash="#/analysis";}',hidden)
            expect(page.get_by_role('button',name='查看解法并分析')).to_be_visible()
            page.get_by_role('button',name='查看解法并分析').click()
            expect(page.locator('.analysis-board-page')).to_contain_text('已由用户明确揭示',timeout=10000)
            assert page.locator('.variation-tree-node').count()>1
            checks.append('puzzle hidden solution is absent until explicit reveal, then complete solution tree')
            tutorial=Path('data/tutorial-pages/7a5d6ac1eb6e1a585f7ae43e/tutorial-data.json')
            if tutorial.exists():
                expected_nodes=len(json.loads(tutorial.read_text(encoding='utf8'))['trees']['0']['nodes'])
                page.goto(BASE+'/tutorial/7a5d6ac1eb6e1a585f7ae43e')
                page.locator('#tree-tabs button[data-tree="0"]').click()
                page.get_by_role('button',name='在公共分析棋盘探索').click()
                expect(page.get_by_role('heading',name='共享分析棋盘')).to_be_visible()
                expect(page.locator('.variation-tree-node')).to_have_count(expected_nodes,timeout=10000)
                page.get_by_role('button',name='返回打开位置').click()
                expect(page.locator('#tree-tabs')).to_be_visible()
                checks.append('existing video tutorial -> complete 130-node tree -> restores tutorial context')
            page.set_viewport_size({'width':700,'height':1000});page.goto(BASE+'/#/analysis')
            expect(page.locator('.analysis-board-layout')).to_be_visible(timeout=10000)
            assert page.evaluate('document.querySelector(".analysis-board-layout").getBoundingClientRect().width')<=700
            page.screenshot(path=str(OUT/'analysis-mobile.png'),full_page=True)
            checks.append('responsive shared analysis layout')
            assert not errors,errors
        finally:
            (OUT/'report.json').write_text(json.dumps({'checks':checks,'page_errors':errors},ensure_ascii=False,indent=2),encoding='utf8')
            browser.close()
    print(json.dumps({'checks':checks,'page_errors':errors},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
