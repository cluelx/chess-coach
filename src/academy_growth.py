"""Provenance-aware local learning calendar. Counts attempts without rewarding retries."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from . import db,training
from .academy import init,router

def snapshot(c,lid,day=None):
    asof=date.fromisoformat(day or training.today())
    days=defaultdict(Counter);counts=Counter();games=Counter();first={};reviewed=set()
    def mark(ts,kind):
        if ts is not None:days[training.today(ts)][kind]+=1
    for row in c.execute("SELECT id,puzzle_key,status,correct,errors,hints,started_at,finished_at FROM training_session WHERE learner_id=? ORDER BY started_at,id",(lid,)):
        puzzle=row['puzzle_key']
        if row['status']=='active':continue
        mark(row['finished_at'] or row['started_at'],'puzzle')
        counts['attempts']+=1
        if row['errors'] or row['hints'] or row['status']!='completed':reviewed.add(puzzle)
        if puzzle not in first:first[puzzle]=('independent' if row['status']=='completed' and row['correct'] else 'assisted' if row['status']=='completed' else 'incomplete')
        if row['status']=='completed':counts['completions']+=1
    for row in c.execute("SELECT created_at,analysis,player FROM personal_game WHERE learner_id=?",(lid,)):
        games['imported']+=1;games['analysed']+=int(bool(row['analysis']));mark(row['created_at'],'import')
    for row in c.execute("SELECT kind,happened FROM academy_event WHERE learner=?",(lid,)):
        mark(row['happened'],row['kind'])
        if row['kind']=='game':games['computer']+=1
    for row in c.execute("SELECT created_at FROM learning_activity WHERE learner_id=?",(lid,)):
        mark(row['created_at'],'resource')
    for row in c.execute("SELECT created_at FROM learning_resource WHERE learner_id=?",(lid,)):
        mark(row['created_at'],'saved')
    for row in c.execute("SELECT DISTINCT date(updated,'unixepoch','+8 hours') AS day,kind FROM academy_note WHERE learner=? AND kind IN ('diagnosis','position','practice','reading')",(lid,)):days[row['day']][row['kind']]=max(1,days[row['day']][row['kind']])
    s=asof if asof.isoformat() in days else asof-timedelta(days=1);streak=0
    while s.isoformat() in days:streak+=1;s-=timedelta(days=1)
    cc=Counter(first.values());days_sorted=sorted(d for d in days if d<=asof.isoformat())
    milestones=[x for ok,x in [(bool(first),'完成首次答题尝试'),(bool(games['computer']),'保存首盘电脑对局'),(bool(games['analysed']),'复盘首盘个人棋谱'),(cc['independent']>=10,'十题首次独立完成'),(streak>=3,'连续学习三天')] if ok]
    return {'asof':asof.isoformat(),'zone':'UTC+08:00','streak':streak,'active_days':len(days_sorted),'calendar':[{'day':d,'sources':dict(days[d])} for d in reversed(days_sorted[-180:])],'practice':dict(attempts=counts['attempts'],distinct=len(first),repeated=counts['attempts']-len(first),independent=cc['independent'],assisted=cc['assisted'],first_incomplete=cc['incomplete'],review=len(reviewed)),'games':dict(imported=games['imported'],analysed=games['analysed'],computer=games['computer']),'milestones':milestones}
@router.get('/growth')
def growth():
    with db.db() as c:
        init(c);return snapshot(c,db.local_learner_id())
