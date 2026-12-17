import sqlite3,datetime as dt,json
from src import academy,academy_growth,training,personal,learning_system

def test_growth_retains_first_independent_measure_and_per_learner_provenance():
    c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
    for schema in [training.SCHEMA,personal.SCHEMA,learning_system.SCHEMA,academy.SCHEMA]:c.executescript(schema)
    da=dt.datetime(2026,1,10,tzinfo=dt.timezone.utc).timestamp();db=da+86400
    for sid,owner,pkey,ts,error,correct in [('a','me','one',da,1,0),('b','me','one',db,0,1),('c','me','two',db,0,1),('d','other','other',db,0,1)]:
        c.execute("INSERT INTO training_session(id,learner_id,puzzle_key,puzzle,status,cursor,errors,hints,started_at,finished_at,correct,error_types) VALUES(?,?,?,'{}','completed',1,?,0,?,?,?,'[]')",(sid,owner,pkey,error,ts,ts+1,correct))
    a=academy_growth.snapshot(c,'me','2026-01-11');assert a['practice']==dict(attempts=3,distinct=2,repeated=1,independent=1,assisted=1,first_incomplete=0,review=1)
    assert a['streak']==2 and a['active_days']==2 and a['games']['analysed']==0
    assert academy_growth.snapshot(c,'me','2026-01-13')['streak']==0
    before=c.execute('SELECT count(*) FROM training_session').fetchone()[0];academy.init(c);academy.init(c)
    assert c.execute('SELECT count(*) FROM training_session').fetchone()[0]==before
    assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
