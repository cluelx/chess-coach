"""Registered SDK tools and application-owned execution traces."""
import asyncio
import hashlib
import json
import time
import uuid
import os

TOOL_DEFINITIONS = [{
    'name': 'parse_pgn_or_fen',
    'description': '用现有棋规工具校验用户提供的PGN或FEN，返回可回放局面。需要验证棋谱或解析局面时调用；不要用于一般知识问答。',
    'input_schema': {'type':'object','properties':{'content':{'type':'string','maxLength':16000}},'required':['content'],'additionalProperties':False},
}, {
    'name': 'acquire_video_transcript',
    'description': '获取用户指定的B站或YouTube单个教学视频与完整字幕。优先原始字幕，其次平台自动字幕，最后faster-whisper全片转写。保留时间戳，返回字幕正文和产物链接。只在用户要求获取或读取该视频/字幕时调用；仅讨论链接不调用。视频须为平面2D棋盘，但本工具不核验画面，board_verified=false，不能冒充已确认。耗时可能较长，请等待工具完成，勿重复调用同一链接。',
    'input_schema': {'type':'object','properties':{'url':{'type':'string','maxLength':2000,'description':'完整HTTPS B站BV链接（可带p分集）或YouTube watch/youtu.be链接'}},'required':['url'],'additionalProperties':False},
}]
TOOL_DEFINITIONS.append({'name':'probe_chess_video','description':'抽样评估视频对现有Fenshot识谱流程的兼容性，不完整解析；返回compatible/incompatible/uncertain。阈值为实验值，不能保证识谱正确。支持URL或本地路径。', 'input_schema':{'type':'object','properties':{'source':{'type':'string','maxLength':2000}},'required':['source'],'additionalProperties':False}})
TOOL_DEFINITIONS.append({'name':'parse_chess_video','description':'对acquire_video_transcript返回的artifact_id运行现有视频转棋谱完整SOP，保留节点ID、来源时间和孤立树；返回前8个节点及完整PGN/graph/review路径。耗时较长，等待结果。','input_schema':{'type':'object','properties':{'artifact_id':{'type':'string'}},'required':['artifact_id'],'additionalProperties':False}})
TOOL_DEFINITIONS[1]['input_schema']['properties']['include_pgn']={'type':'boolean','description':'仅同一视频已探测compatible且用户同时要字幕和棋谱时设为true：共享下载完成后，并行转写字幕与识谱。'}
TOOL_DEFINITIONS[1]['description']+=' 同时需要棋谱时include_pgn=true，返回chess分支结果，无须再串行调用parse_chess_video。'
TOOL_DEFINITIONS.append({'name':'probe_chess_videos','description':'并行探测多个候选视频，最多同时3个；每次传1至6个URL。返回每个候选的独立结果；失败不会丢弃其他候选。整轮最多12个不同视频，优先使用此工具批量筛选。uncertain不影响只取字幕，但不能自动转棋谱。','input_schema':{'type':'object','properties':{'sources':{'type':'array','items':{'type':'string','maxLength':2000},'minItems':1,'maxItems':6}},'required':['sources'],'additionalProperties':False}})
TOOL_DEFINITIONS.append({'name':'build_tutorial_page','description':'把已获取的字幕与已识别的棋谱确定性对齐，生成可在浏览器打开的教程页（棋盘、棋谱树、字幕流三向联动）。前置条件：该视频必须已有parse_chess_video成功结果，本工具不重新下载、不重新识谱；缺失时返回错误，应先获取。只返回页面链接、统计和限制，不返回页面正文，也不由模型写HTML。只在用户要求教程页、讲解页、可浏览课程时调用；只取字幕或只校验棋谱不要调用。','input_schema':{'type':'object','properties':{'artifact_id':{'type':'string','description':'acquire_video_transcript返回的24位媒体产物ID'}},'required':['artifact_id'],'additionalProperties':False}})
TOOL_DEFINITIONS.append({'name':'correct_chess_terms','description':'校对并修正字幕里被语音识别写错的国际象棋术语（棋子名、格子坐标、开局体系名、战术与规则术语、棋手名）。先跑固定词典（同音误写，确定性、零成本），再按设置里配置的模型分批复核；模型的每条建议都要通过校验（不允许整句改写、不允许繁简翻转、数字与坐标数量不得变化），不合格就丢弃并记录。不修改原字幕文件，产出修正版字幕、逐条 diff 与可读报告。只在用户明确要求校对字幕、修术语、改错字时调用；只要字幕原文或只要棋谱不要调用。','input_schema':{'type':'object','properties':{'artifact_id':{'type':'string','description':'acquire_video_transcript 返回的24位媒体产物ID'},'use_llm':{'type':'boolean','description':'是否调用模型复核，默认true；模型不可用时会降级为仅词典并在 warnings 说明'}},'required':['artifact_id'],'additionalProperties':False}})
# Temporarily disabled for tutorial end-to-end acceptance; retain implementation.
DISABLED_TERM_FIX_DEFINITION = TOOL_DEFINITIONS.pop()
TOOL_DEFINITIONS.append({'name':'open_analysis_board','description':'用受控协议打开公共棋盘：FEN/PGN/完整树、已保存历史/复盘、视频产物已有完整树或隐藏解法题目。逐手合法性校验，不能执行代码；视频须已生成教程棋谱，缺失时如实报告。',
    'input_schema':{'type':'object','properties':{'kind':{'type':'string','enum':['fen','pgn','tree','history','review','video','puzzle']},
        'source_id':{'type':'string'},'fen':{'type':'string'},'pgn':{'type':'string'},'tree':{'type':'object'},'tree_id':{'type':'string'},
        'ply':{'type':'integer','minimum':0},'orientation':{'type':'string','enum':['white','black']}},'required':['kind'],'additionalProperties':False}})
TOOLS_VERSION = hashlib.sha256(json.dumps(TOOL_DEFINITIONS, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def register_tools(record, candidates=None, user_message=""):
    from codebuddy_agent_sdk import tool, create_sdk_mcp_server
    definition = TOOL_DEFINITIONS[0]
    @tool(definition['name'], definition['description'], definition['input_schema'])
    async def parse(args):
        call_id = uuid.uuid4().hex
        start = time.monotonic()
        record('tool_started', call_id=call_id, tool=definition['name'], arguments=args)
        try:
            content = args.get('content')
            if not isinstance(content, str) or not content.strip() or len(content) > 16000:
                raise ValueError('content需为1至16000字符的PGN或FEN')
            from .mcp_server import parse_pgn_or_fen
            result = parse_pgn_or_fen(content)
            response = {'content':[{'type':'text','text':json.dumps(result,ensure_ascii=False)}]}
            record('tool_completed', call_id=call_id, tool=definition['name'], result=result, duration_s=round(time.monotonic()-start,4))
            return response
        except asyncio.CancelledError:
            record('tool_cancelled',call_id=call_id,tool=definition['name'],duration_s=round(time.monotonic()-start,4))
            raise
        except Exception as exc:
            error = f'{type(exc).__name__}: {exc}'
            record('tool_failed',call_id=call_id,tool=definition['name'],error=error,duration_s=round(time.monotonic()-start,4))
            return {'isError':True,'content':[{'type':'text','text':error}]}
    definition_video = TOOL_DEFINITIONS[1]
    @tool(definition_video['name'], definition_video['description'], definition_video['input_schema'])
    async def video(args):
        call_id = uuid.uuid4().hex
        start = time.monotonic()
        name = definition_video['name']
        record('tool_started', call_id=call_id, tool=name, arguments=args)
        try:
            url = args.get('url')
            if not isinstance(url,str) or not url.strip() or len(url)>2000:
                raise ValueError('url需为有效视频链接')
            from .video_tool import acquire_video
            def progress(event_type, **data):
                record('tool_progress', call_id=call_id, tool=name, event_type=event_type, **data)
            if args.get('include_pgn',False):
                from .material_tools import acquire_materials
                result=await acquire_materials(url,record,progress)
            else:
                result = await acquire_video(url, progress)
            record('tool_completed', call_id=call_id, tool=name, result=result, duration_s=round(time.monotonic()-start,4))
            return {'content':[{'type':'text','text':json.dumps(result,ensure_ascii=False)}]}
        except asyncio.CancelledError:
            record('tool_cancelled',call_id=call_id,tool=name,duration_s=round(time.monotonic()-start,4))
            raise
        except Exception as exc:
            error = f'{type(exc).__name__}: {exc}'
            record('tool_failed',call_id=call_id,tool=name,error=error,duration_s=round(time.monotonic()-start,4))
            return {'isError':True,'content':[{'type':'text','text':error}]}
    semaphore=asyncio.Semaphore(3)
    probe_tasks={}
    probe_attempts=0
    first_probe=None
    definition_probe=TOOL_DEFINITIONS[2]
    async def execute_probe(args):
        nonlocal probe_attempts,first_probe
        import sys
        call_id=uuid.uuid4().hex;start=time.monotonic();name='probe_chess_video'
        record('tool_started',call_id=call_id,tool=name,arguments=args)
        process=None
        try:
            from pathlib import Path
            binding=candidates.bind(args['source'],user_message) if candidates else {'source':'direct_tool_call'}
            if probe_attempts>=12:raise ValueError('本轮最多探测12个不同视频')
            if first_probe is not None and time.monotonic()-first_probe>600:raise ValueError('本轮探测总时间预算已用尽')
            probe_attempts+=1
            if first_probe is None:first_probe=time.monotonic()
            if candidates and binding.get('url') in candidates.items:candidates.items[binding['url']]['probed']=True
            record('tool_progress',call_id=call_id,tool=name,candidate=binding)
            process=await asyncio.create_subprocess_exec(sys.executable,'-u','-X','utf8','-m','src.probe_chess_video',args['source'],env={**os.environ,'PYTHONIOENCODING':'utf-8'},cwd=str(Path(__file__).resolve().parents[1]),stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
            async with asyncio.timeout(120):raw,diagnostics=await process.communicate()
            if diagnostics:record('tool_progress',call_id=call_id,tool=name,diagnostics=diagnostics.decode('utf-8',errors='replace')[-4000:])
            result=json.loads(raw.decode('utf-8'))
            result['candidate']=binding
            if process.returncode:raise ValueError(result.get('error'))
            record('tool_completed',call_id=call_id,tool=name,result=result,duration_s=round(time.monotonic()-start,3))
            return {'content':[{'type':'text','text':json.dumps(result)}]}
        except asyncio.CancelledError:
            record('tool_cancelled',call_id=call_id,tool=name,duration_s=round(time.monotonic()-start,3))
            raise
        except Exception as exc:
            record('tool_failed',call_id=call_id,tool=name,error=str(exc),duration_s=round(time.monotonic()-start,3))
            return {'isError':True,'content':[{'type':'text','text':str(exc)}]}
        finally:
            if process and process.returncode is None:process.kill();await process.wait()
    @tool(definition_probe['name'],definition_probe['description'],definition_probe['input_schema'])
    async def probe(args):
        from .video_intake import canonical_url
        source=args.get('source','')
        try:key=canonical_url(source) if source.startswith('http') else str(__import__('pathlib').Path(source).resolve())
        except (ValueError,TypeError):key=source
        if key not in probe_tasks:
            async def limited():
                async with semaphore:return await execute_probe(args)
            probe_tasks[key]=asyncio.create_task(limited())
        else:
            record('tool_progress',tool='probe_chess_video',text='复用本轮同一视频/分集探测结果',source=key)
        return await probe_tasks[key]
    batch_definition=TOOL_DEFINITIONS[4]
    @tool(batch_definition['name'],batch_definition['description'],batch_definition['input_schema'])
    async def batch(args):
        call_id=uuid.uuid4().hex;start=time.monotonic()
        record('tool_started',tool='probe_chess_videos',call_id=call_id,arguments=args)
        sources=args.get('sources')
        if not isinstance(sources,list) or not 1<=len(sources)<=6 or not all(isinstance(x,str) and x.strip() for x in sources):
            record('tool_failed',tool='probe_chess_videos',call_id=call_id,error='sources需为1至6个非空视频地址')
            return {'isError':True,'content':[{'type':'text','text':'sources需为1至6个非空视频地址'}]}
        responses=await asyncio.gather(*(probe({'source':source}) for source in sources),return_exceptions=True)
        results=[]
        for source,response in zip(sources,responses):
            if isinstance(response,BaseException):results.append({'source':source,'status':'failed','error':str(response)})
            elif response.get('isError'):results.append({'source':source,'status':'failed','error':response['content'][0]['text']})
            else:results.append({'source':source,'result':json.loads(response['content'][0]['text'])})
        result={'results':results,'budget':{'probed':probe_attempts,'remaining':max(0,12-probe_attempts),'max_concurrent':3}}
        record('tool_completed',tool='probe_chess_videos',call_id=call_id,result=result,duration_s=round(time.monotonic()-start,3))
        return {'content':[{'type':'text','text':json.dumps(result,ensure_ascii=False)}]}
    d=TOOL_DEFINITIONS[3]
    @tool(d['name'],d['description'],d['input_schema'])
    async def parser(args):
        name='parse_chess_video';call_id=uuid.uuid4().hex;start=time.monotonic()
        record('tool_started',call_id=call_id,tool=name,arguments=args)
        try:
            from .parser_tool import parse_video
            result=await parse_video(args['artifact_id'],lambda kind,**data:record('tool_progress',call_id=call_id,tool=name,event_type=kind,**data))
            record('tool_completed',call_id=call_id,tool=name,result=result,duration_s=round(time.monotonic()-start,3))
            return {'content':[{'type':'text','text':json.dumps(result,ensure_ascii=False)}]}
        except asyncio.CancelledError:
            record('tool_cancelled',call_id=call_id,tool=name);raise
        except Exception as exc:
            record('tool_failed',call_id=call_id,tool=name,error=str(exc))
            return {'isError':True,'content':[{'type':'text','text':str(exc)}]}
    tutorial_def=TOOL_DEFINITIONS[5]
    @tool(tutorial_def['name'],tutorial_def['description'],tutorial_def['input_schema'])
    async def tutorial(args):
        name='build_tutorial_page';call_id=uuid.uuid4().hex;start=time.monotonic()
        record('tool_started',call_id=call_id,tool=name,arguments=args)
        try:
            artifact_id=args.get('artifact_id')
            if not isinstance(artifact_id,str) or not artifact_id.strip():
                raise ValueError('artifact_id需为acquire_video_transcript返回的媒体产物ID')
            from .tutorial_page import ensure_page
            result=await asyncio.to_thread(ensure_page,artifact_id.strip())
            record('tool_completed',call_id=call_id,tool=name,result=result,duration_s=round(time.monotonic()-start,3))
            return {'content':[{'type':'text','text':json.dumps(result,ensure_ascii=False)}]}
        except asyncio.CancelledError:
            record('tool_cancelled',call_id=call_id,tool=name,duration_s=round(time.monotonic()-start,3))
            raise
        except Exception as exc:
            error=f'{type(exc).__name__}: {exc}'
            record('tool_failed',call_id=call_id,tool=name,error=error,duration_s=round(time.monotonic()-start,3))
            return {'isError':True,'content':[{'type':'text','text':error}]}
    correct_def=DISABLED_TERM_FIX_DEFINITION
    @tool(correct_def['name'],correct_def['description'],correct_def['input_schema'])
    async def correct(args):
        name='correct_chess_terms';call_id=uuid.uuid4().hex;start=time.monotonic()
        record('tool_started',call_id=call_id,tool=name,arguments=args)
        try:
            artifact_id=args.get('artifact_id')
            if not isinstance(artifact_id,str) or not artifact_id.strip():
                raise ValueError('artifact_id需为acquire_video_transcript返回的媒体产物ID')
            use_llm=args.get('use_llm',True)
            if not isinstance(use_llm,bool):
                raise ValueError('use_llm需为布尔值')
            from .term_fix import fix_terms,TermFixError
            try:
                result=await asyncio.to_thread(fix_terms,artifact_id.strip(),use_llm)
            except TermFixError as exc:
                if use_llm and '未配置模型' in str(exc):
                    result=await asyncio.to_thread(fix_terms,artifact_id.strip(),False)
                    result['warnings'].insert(0,'模型不可用（未配置 API Key），本次仅运行词典层')
                else:
                    raise
            record('tool_completed',call_id=call_id,tool=name,result=result,duration_s=round(time.monotonic()-start,3))
            return {'content':[{'type':'text','text':json.dumps(result,ensure_ascii=False)}]}
        except asyncio.CancelledError:
            record('tool_cancelled',call_id=call_id,tool=name,duration_s=round(time.monotonic()-start,3))
            raise
        except Exception as exc:
            error=f'{type(exc).__name__}: {exc}'
            record('tool_failed',call_id=call_id,tool=name,error=error,duration_s=round(time.monotonic()-start,3))
            return {'isError':True,'content':[{'type':'text','text':error}]}
    board_def=next(d for d in TOOL_DEFINITIONS if d['name']=='open_analysis_board')
    @tool(board_def['name'],board_def['description'],board_def['input_schema'])
    async def open_board(args):
        name='open_analysis_board';call_id=uuid.uuid4().hex;started=time.monotonic()
        record('tool_started',call_id=call_id,tool=name,arguments=args)
        try:
            from .analysis_board import SessionIn,create_session,source_session
            if args['kind'] in ('history','review','video'):
                session=await asyncio.to_thread(source_session,args['kind'],args['source_id'],args.get('ply',0),args.get('tree_id'))
            else:
                session=await asyncio.to_thread(create_session,SessionIn(type=args['kind'],fen=args.get('fen'),pgn=args.get('pgn'),tree=args.get('tree'),
                    puzzle_id=args.get('source_id'),selected_ply=args.get('ply',0),orientation=args.get('orientation','white')))
            session['orientation']=args.get('orientation',session['orientation'])
            result={'action':'open_analysis_board','session':session}
            record('tool_completed',call_id=call_id,tool=name,result=result,duration_s=round(time.monotonic()-started,3))
            return {'content':[{'type':'text','text':json.dumps({'status':'validated_board_command_emitted','nodes':len(session['nodes'])},ensure_ascii=False)}]}
        except Exception as exc:
            record('tool_failed',call_id=call_id,tool=name,error=str(exc),duration_s=round(time.monotonic()-started,3))
            return {'isError':True,'content':[{'type':'text','text':str(exc)}]}
    server = create_sdk_mcp_server('chess-coach', tools=[parse,video,probe,parser,batch,tutorial,open_board])
    return server, [f"mcp__chess-coach__{d['name']}" for d in TOOL_DEFINITIONS]
