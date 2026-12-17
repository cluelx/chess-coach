import argparse,dataclasses,json
from pathlib import Path
from . import parse_chess_video,ParserConfig

def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['parse','extract-images'])
    p.add_argument('--source');p.add_argument('--output');p.add_argument('--resume-run');p.add_argument('--run')
    p.add_argument('--keep-images',choices=['none','all'],default='none');p.add_argument('--cursor',action='store_true')
    p.add_argument('--review-decisions');p.add_argument('--json',action='store_true');a=p.parse_args()
    try:
        if a.command=='extract-images':
            if not a.run:p.error('extract-images requires --run')
            from .artifacts import read,extract_images
            from .pipeline import digest
            run=Path(a.run).resolve();m=read(run/'manifest.json');video=Path(a.source or m['input']['video']).resolve(strict=True)
            if digest(video)!=m['input']['sha256']:raise ValueError('Video fingerprint differs')
            # Reuse resume so pages and cleanup state agree with restored images.
            cfg=ParserConfig(**m['config']);cfg.keep_images='all'
            result=parse_chess_video(video,resume_run=run,config=cfg)
        else:
            if not a.source:p.error('parse requires --source')
            result=parse_chess_video(a.source,output_dir=a.output,resume_run=a.resume_run,
                                    config=ParserConfig(keep_images=a.keep_images,cursor_enabled=a.cursor),review_decisions=a.review_decisions)
        print(json.dumps(dataclasses.asdict(result),ensure_ascii=False))
    except Exception as e:
        print(json.dumps({'status':'failed','error':str(e)},ensure_ascii=False));raise SystemExit(1)

if __name__=='__main__':main()
