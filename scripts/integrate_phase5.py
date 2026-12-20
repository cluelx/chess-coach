"""Apply reviewed adapters, remove excluded articles and backfill derived indexes only."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding='utf-8')
from src import db,learning_system as store,knowledge_store as kb
from src.learning_adapters import initialize
from src.coach_extensions import extensions


def analysis_fingerprint():
    rows=db.query('SELECT id,analysis,analysis_depth,analysis_version FROM personal_game ORDER BY id')
    return hashlib.sha256(store.encode([list(r) for r in rows]).encode()).hexdigest()


def main():
    before=analysis_fingerprint();db.init_db();store.migrate()
    from src.collection_import import import_wiki_metadata
    wiki=import_wiki_metadata(Path('chess_kb_collection.zip'))
    capabilities=initialize();cursor='';batches=[]
    while True:
        result=store.backfill_openings(db.local_learner_id(),cursor,100);batches.append(result)
        if not result.get('has_more'):break
        cursor=result['next_cursor']
    report=extensions.tutorials.rebuild()
    audit_path=Path('experiments/phase5_parallel/data_audit/audit.json')
    audit=json.loads(audit_path.read_text(encoding='utf-8'))
    status={'capabilities':capabilities,'wiki_metadata':wiki,'original_articles':db.one("SELECT COUNT(*) n FROM kb_document WHERE source LIKE 'local:knowledge/%'")['n'],
            'opening_backfill':batches,'recognition_coverage':[dict(r) for r in db.query("SELECT json_extract(payload,'$.status') status,COUNT(*) games FROM game_opening GROUP BY status")],
            'recognition_specificity':[dict(r) for r in db.query("SELECT COALESCE(json_extract(payload,'$.specificity'),'recorded_line') specificity,COUNT(*) games FROM game_opening GROUP BY specificity")],
            'tutorial_index':report,'audit':{'version':audit['audit_version'],'mode':audit['archive']['mode'],'recommendations':audit['recommendations'],
                'source_sha256':hashlib.sha256(audit_path.read_bytes()).hexdigest()},
            'analysis_unchanged':before==analysis_fingerprint(),'engine_analysis_started':False}
    Path('bench/legacy/phase5-external-integration.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in status.items() if k not in ('audit','tutorial_index')},ensure_ascii=False,indent=2))
    if not status['analysis_unchanged']:raise RuntimeError('Unexpected change to saved engine analysis')


if __name__=='__main__':main()
