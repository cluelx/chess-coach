"""Small typed MCP bridge. Workflow decisions belong to the SDK model."""
from __future__ import annotations
from dataclasses import dataclass
import asyncio
import hashlib
import inspect
import json
import time
from typing import get_type_hints
from pydantic import ConfigDict, ValidationError, create_model
from . import db,learning_system as store

REGISTRY={}

class Rejected(ValueError):
    def __init__(self,code,message,**fields):
        self.detail={"code":code,"message":message,**fields}
        super().__init__(message)


def expose(fn=None,*,online=False):
    def install(f):
        hints=get_type_hints(f,include_extras=True)
        params=inspect.signature(f).parameters
        fields={k:(hints[k], ... if p.default is p.empty else p.default) for k,p in params.items() if k!="ctx"}
        model=create_model(f.__name__,__config__=ConfigDict(extra="forbid",strict=True,str_max_length=3000,
                           allow_inf_nan=False),**fields)
        if f.__name__ in REGISTRY: raise RuntimeError("重复工具")
        REGISTRY[f.__name__]=(f,model,online)
        return f
    return install(fn) if fn else install


@dataclass(frozen=True)
class Context:
    lid:str
    cid:str
    run:str
    online:bool

    def check(self):
        row=db.one("""SELECT j.status,j.input FROM coach_job j JOIN coach_conversation c
              ON c.id=json_extract(j.input,'$.conversation_id') AND c.learner_id=j.learner_id
              WHERE c.id=? AND j.id=? AND j.learner_id=? AND j.kind='unified_chat'""",(self.cid,self.run,self.lid))
        if not row or row["status"]!="running" or json.loads(row["input"])["online"]!=self.online:
            raise Rejected("NOT_AUTHORIZED","任务已结束或没有访问权限")

    def emit(self,kind,**data):
        store.append_event(self.run,{"type":kind,"at":time.time(),**data})

    def card(self,kind,identifier):
        # Only a trusted service can attach a card. Never parse model prose.
        self.emit("card",kind_name=kind,id=identifier)


def load_tools():
    from . import unified_personal,unified_resources,unified_media,unified_plans
    return REGISTRY


def build(ctx):
    from codebuddy_agent_sdk import tool,create_sdk_mcp_server
    tools=[]
    names=[]
    attempts={}
    def wrap(name,fn,model):
        schema=model.model_json_schema()
        @tool(name,inspect.getdoc(fn),schema)
        async def call(args):
            t=time.monotonic()
            ctx.emit("tool",name=name)
            key=hashlib.sha256(json.dumps([name,args],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            attempts[key]=attempts.get(key,0)+1
            error=None
            payload={}
            try:
                ctx.check()
                if attempts[key]>3:
                    raise Rejected("REPEATED_CALL","同一参数已调用三次，请换方法或说明缺口")
                parsed=model.model_validate(args)
                kwargs={k:getattr(parsed,k) for k in type(parsed).model_fields}
                payload=await asyncio.to_thread(fn,ctx,**kwargs)
            except Rejected as e:error=e.detail
            except ValidationError as e:
                error={"code":"ARGUMENTS","issues":e.errors(include_url=False,include_input=False,include_context=False)[:12]}
            except ValueError as e:
                error={"code":"INVALID","message":str(e)[:240]}
            except Exception as e:
                import traceback
                frames=traceback.extract_tb(e.__traceback__)
                location=[f.name+":"+str(f.lineno) for f in frames[-6:]]
                ctx.emit("service_error",exception=type(e).__name__,stack=location)
                error={"code":"SERVICE","message":type(e).__name__+"，服务执行失败，请检查输入或改用其他资料"}
            duration=round((time.monotonic()-t)*1000)
            # Only public IDs, coverage, and validation errors are persisted in the audit.
            fields={k:payload[k] for k in ("id","version","revision","status","tier","total","sample_count",
                   "episode_count","resource_id","evidence_id","phase","depth","puzzle_id") if isinstance(payload,dict) and k in payload}
            ctx.emit("result",name=name,ok=error is None,ms=duration,ref=fields,error=error)
            return {"content":[{"type":"text","text":store.encode({"ok":False,**error} if error else payload)}],
                    "isError":error is not None}
        return call
    for name,(fn,model,online) in load_tools().items():
        if online and not ctx.online:continue
        tools.append(wrap(name,fn,model))
        names.append("mcp__chess__"+name)
    return create_sdk_mcp_server(name="chess",tools=tools),names
