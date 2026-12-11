"""Explicit knowledge administration. Original collection auditing is external task one."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src import db,personal,knowledge_store as kb,learning_system as store


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['status','seed-local','purge-project','import-jsonl','import-collection','import-qa','rebuild-tutorials','backfill-openings'])
    parser.add_argument('--file',type=Path)
    parser.add_argument('--max-records',type=int)
    args=parser.parse_args()
    if args.action=='status':
        # No migration side effects for status on an old database.
        with db.db() as c:
            tables={r['name'] for r in c.execute('SELECT name FROM sqlite_master')}
            result={'learning_schema_ready':'learning_schema' in tables,'database':str(db.DB_PATH)}
            if 'kb_document' in tables:result['documents']=[dict(r) for r in c.execute('SELECT kind,COUNT(*) records FROM kb_document GROUP BY kind')]
            if 'kb_import' in tables:result['imports']=[dict(r) for r in c.execute('SELECT id,status,counts,error FROM kb_import ORDER BY updated_at DESC LIMIT 5')]
            print(json.dumps(result,ensure_ascii=False))
        return
    db.init_db();store.migrate()
    if args.action=='seed-local':result=kb.seed_local()
    elif args.action=='purge-project':result=kb.purge_project_content()
    elif args.action=='import-jsonl':
        if not args.file:parser.error('--file is required')
        result=kb.import_jsonl(args.file)
    elif args.action=='import-collection':
        from src.collection_import import import_collection
        if not args.file:parser.error('--file is required')
        result=import_collection(args.file,args.max_records)
    elif args.action=='import-qa':
        from src.qa_import import import_qa
        if not args.file:parser.error('--file is required')
        result=import_qa(args.file)
    else:
        from src.learning_adapters import initialize
        from src.coach_extensions import extensions
        initialize()
        result=extensions.tutorials.rebuild() if args.action=='rebuild-tutorials' else store.backfill_openings(db.local_learner_id())
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
