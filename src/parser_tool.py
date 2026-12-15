"""Adapter to the existing parser CLI; no reconstruction algorithm duplication."""
import asyncio,json,os,re
from pathlib import Path
from . import paths
from .video_intake import CACHE,digest
ROOT=paths.app_root()
PARSER=Path(os.environ.get("CHESS_COACH_PARSER_ROOT") or (ROOT.parent/'chess-video-parser-stage1'))

async def parse_video(artifact_id,progress):
    if not re.fullmatch('[a-f0-9]{24}',artifact_id):raise ValueError('无效媒体产物ID')
    python=PARSER/('.venv/Scripts/python.exe' if os.name=='nt' else '.venv/bin/python')
    if not python.is_file():
        raise RuntimeError('当前版本未集成完整视频识谱组件（需要外部解析器）')
    folder=CACHE/artifact_id
    media=json.loads((folder/'media.json').read_text(encoding='utf8'))
    if media.get('media_completeness',{}).get('status')!='duration_verified':raise ValueError('媒体完整性未通过')
    video=folder/media['file']
    if digest(video)!=media['sha256']:raise ValueError('媒体指纹不一致')
    output=paths.data_root()/'video-parses'/media['sha256']
    output.parent.mkdir(parents=True,exist_ok=True)
    command=[str(python),'-u','-X','utf8','-m','chess_video_parser','parse','--source',str(video),'--json']
    command+=['--resume-run',str(output)] if (output/'manifest.json').exists() else ['--output',str(output)]
    progress('status',text='正在识别画面并构建棋谱树')
    process=await asyncio.create_subprocess_exec(*command,cwd=str(PARSER),env={**os.environ,'PYTHONIOENCODING':'utf-8'},stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
    try:
        async with asyncio.timeout(5400):raw,err=await process.communicate()
        if process.returncode:raise RuntimeError((raw+err).decode('utf8',errors='replace')[-3000:])
        result=json.loads(raw.decode('utf8').strip().splitlines()[-1])
        graph=json.loads((output/'result/graph.json').read_text(encoding='utf8'))
        return {'artifact_id':artifact_id,'source_url':media['source_url'],'video_id':media['video_id'],'part':media['part'],'media_sha256':media['sha256'],'status':result['status'],'summary':graph['summary'],'pending_reviews':result.get('pending_reviews',[]),'preview_nodes':graph['nodes'][:8],'preview_moves':[n for n in graph['nodes'] if n.get('parent') is not None][:8],'artifacts':{k:str(output/'result'/v) for k,v in {'graph':'graph.json','pgn':'all.pgn','review':'review.html'}.items()},'note':'保留孤立子树和推断来源；completed_with_pending需要审核，不代表识谱全部正确'}
    finally:
        if process.returncode is None:process.kill();await process.wait()
