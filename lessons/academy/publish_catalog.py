from build import *
from tactical import write,authored
ORDER='first-game notation movement check ends castle special draw exchange safety mate-one queen-box rook-box ladder fork pin skewer discovery backrank opening-choices italian london caro four-knights qgd'.split()
def intro():
    c=js(REPO/'web/first-game/course.zh-CN.json');d=dict(id='first-game',num='01',title=c['title'],sub=c['description'],group='规则',goal='解释 f7 格上白后与白象为何能够配合将死。',pre='无',keywords='导论 入门 规则 scholar mate',exercise=dict(start='e4 e5 Bc4 Nc6 Qh5 Nf6',question='找出后、象配合的一步将死。',answers=['Qxf7#'],feedback='白象从 c4 保护 f7，黑王不能吃掉将军的后。'),scenes=[])
    for i,s in enumerate(c['chapters']):
        rows=[dict(move='-',marks=[],label=s['label'],text=s['note'])]
        for m in s['moves']:
            rows.append(dict(move=m['san'],marks=[x['from']+'>'+x['to'] for x in m.get('arrows',[])],label=m['san'],text=m['comment']))
        d['scenes'].append(dict(title=s['title'],start=s['fen'],branch=None,rows=rows))
    dump(ROOT/'content/first-game.json',d)
def run():
    intro();courses=[]
    for i,id in enumerate(ORDER):
        d=compile_lesson(ROOT/'content'/(id+'.json'));p=ROOT/'out'/id/'timeline.json'
        ex=js(ROOT/'transfer.json').get(id)
        if ex:
            q=init(ex['start']);ex['fen']=q.fen();ex['uci']=[q.parse_san(a).uci() for a in ex['answers']];d['exercise']=ex
        if id=='first-game':ts=js(REPO/'web/first-game/course.zh-CN.json')['chapters']
        else:ts=js(p)['scenes'] if p.exists() else []
        for n,s in enumerate(d['scenes']):
            s['id']=id+'.scene.'+str(n+1)
            if n<len(ts):s['videoSeconds']=ts[n]['start']
            for k,r in enumerate(s['rows']):
                if n<len(ts):
                    t=ts[n];r['videoSeconds']=(t['start'] if k==0 else t['moves'][k-1]['start']) if id=='first-game' else t['rows'][k]['frame']/30
                if k==0 and n>0:
                    # Only a genuinely matching board can have an inter-scene edge.
                    for a in d['scenes'][:n]:
                        found=next((z for z in a['rows'] if z['fen']==r['before']),None)
                        if found:r['parent']=found['id'];s['branch']=found['id'];break
        d['difficulty']='零基础' if i<8 else ('入门' if i<15 else '入门进阶');d['next']=ORDER[i+1] if i+1<len(ORDER) else None
        d['need']=None if not i else ('first-game' if i<8 else 'notation' if i<15 else 'opening-choices' if i>=20 else 'safety')
        courses.append(d)
    dump(WEB/'courses.json',courses);print('catalog',len(courses),sum(len(s['rows']) for d in courses for s in d['scenes']))
if __name__=='__main__':run()
