"""Source-backed catalog. A search result, a page read, and a checked episode are distinct."""
from __future__ import annotations
import hashlib
import json
import re
import time
from typing import Annotated
from urllib.parse import urlsplit, urljoin, quote, unquote
from pydantic import BaseModel, ConfigDict, Field
from fastapi import APIRouter, HTTPException
from . import db,learning_system as store,coach_media
from .unified_net import normalize,fetch,bili_api,addresses
from .unified_tools import expose,Rejected
from .learning_sources import search_sources

router=APIRouter(prefix="/api/coach")
Id=Annotated[str,Field(min_length=1,max_length=2048)]
SCHEMA="""
CREATE TABLE IF NOT EXISTS unified_origin(
 learner TEXT, cid TEXT, run TEXT, rid TEXT, source TEXT, observed TEXT, created REAL,
 PRIMARY KEY(learner,cid,run,rid,source));
CREATE INDEX IF NOT EXISTS unified_by_rid ON unified_origin(learner,rid);
CREATE TABLE IF NOT EXISTS unified_list(
 id TEXT PRIMARY KEY, learner TEXT, cid TEXT, run TEXT, version INTEGER, items TEXT, created REAL,
 UNIQUE(learner,cid,version));
CREATE TABLE IF NOT EXISTS unified_favorite(
 learner TEXT, rid TEXT, created REAL, PRIMARY KEY(learner,rid));
"""

def init():
    with db.db() as c:c.executescript(SCHEMA)

def public_query(query):
    return isinstance(query,str) and 1<=len(query)<=220 and not re.search(
        r"(?:https?://|[A-Za-z]:[\\/]|[/\\](?:Users|home|etc)[\\/]|[\w.-]+@[\w.-]+|"
        r"[0-9a-f]{20,}|\d{10,}|(?:[rnbqkpRNBQKP1-8]+/){3,}|\[(White|Black|Site)\s|"
        r"\b(?:bearer|api_key|token|sessionid|password|cookie)\b|[\r\n])",query,re.I)

def digest(text):return hashlib.sha256(text.encode()).hexdigest()
def clip(text,n=500):return re.sub(r"\s+"," ",str(text or "")).strip()[:n]

def canonical(url):
    url=normalize(url)
    link=coach_media.video_link(url)
    return link["url"] if link else url

def watch_url(r,part,start=0):
    link=coach_media.video_link(r["url"])
    if not link:raise Rejected("NOT_VIDEO","该网址不是已验证视频")
    if link["supported"]:
        return "https://www.bilibili.com/video/"+link["native_id"]+"?p="+str(part)+"&t="+str(start)
    return link["url"]+"&t="+str(start)+"s"

def remember(ctx,rows,source):
    records={}
    for row in rows:
        try:
            observed=row["url"]
            if source=="WebSearch":
                # Some aggregated snippets append prose immediately after an actual BV link.
                p=urlsplit(observed)
                if p.hostname in ("www.bilibili.com","m.bilibili.com","bilibili.com"):
                    m=re.fullmatch(r"(/video/BV[A-Za-z0-9]{10})/?[\u3000-\u9fff\uff00-\uffef].*",unquote(p.path))
                    if m:observed=p._replace(path=m[1]).geturl()
            url=canonical(observed)
            host=urlsplit(url).hostname
            data=store.resource(ctx.lid,"web",clip(row.get("title") or host,250),url,persist=False,
                                summary=clip(row.get("summary"),650),author=clip(row.get("author"),80),
                                source=source,observed=time.time(),tier="discovered",host=host)
            previous=records.get(data["id"])
            if not previous or (data["title"]!=host and len(data["title"])>=len(previous["title"])):
                records[data["id"]]=data
        except (ValueError,TypeError,KeyError):continue
    with db.db() as c:
        for rid,r in records.items():
            c.execute("""INSERT INTO learning_resource VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE
                      SET title=excluded.title,payload=excluded.payload WHERE json_extract(learning_resource.payload,'$.tier')='discovered'
                      AND learning_resource.title=json_extract(learning_resource.payload,'$.host')
                      AND excluded.title<>json_extract(excluded.payload,'$.host')""",
                     (rid,ctx.lid,r["kind"],r["title"],r["url"],store.encode(r),time.time()))
            c.execute("INSERT OR IGNORE INTO unified_origin VALUES(?,?,?,?,?,?,?)",
                      (ctx.lid,ctx.cid,ctx.run,rid,source,r["url"],time.time()))
    return [{"id":rid,"host":r["host"]} for rid,r in records.items()]

def capture(ctx,response):
    if not ctx.online:raise Rejected("LOCAL","本轮仅本地")
    return remember(ctx,search_sources(response,limit=60),"WebSearch")

def register_user_links(ctx,message):
    rows=[]
    for url in re.findall(r'https?://[^\s"<>\\，。；！？、（）【】\u4e00-\u9fff]+',message):
        rows.append({"url":url.rstrip("]),.;")})
    return remember(ctx,rows,"learner")

def resolve(lid,key):
    field="id"
    if key.startswith(("https://","http://")):
        key=canonical(key)
        field="url"
    row=db.one(f"""SELECT r.payload FROM learning_resource r WHERE r.{field}=? AND r.learner_id=?
            AND EXISTS(SELECT 1 FROM unified_origin o WHERE o.learner=r.learner_id AND o.rid=r.id)""",(key,lid))
    if not row:raise Rejected("UNOBSERVED","找不到真实出处。请用 get_search_results 查回本次对话已发现的原链接和 resource_id，不要猜测。")
    return json.loads(row[0])

def public_citations(lid,cid,text):
    """Only observed, learner/conversation-owned URLs become clickable. No network requests."""
    found={}
    for raw in re.findall(r"https?://[^\s<>()\[\]`【】，。；！？]{1,1600}",text)[:32]:
        url=raw.rstrip('.,;!?\"\'')
        try:
            source=canonical(url)
            row=db.one("""SELECT r.payload FROM learning_resource r JOIN unified_origin o ON o.rid=r.id AND r.learner_id=o.learner
                        WHERE r.learner_id=? AND o.cid=? AND r.url=? LIMIT 1""",(lid,cid,source))
            if not row:continue
            rsrc=json.loads(row[0]);target=rsrc.get("final_url") or rsrc["url"]
            anchor=unquote(urlsplit(url).fragment)
            if anchor and any(s.get("anchor")==anchor for s in rsrc.get("sections",[])):target+="#"+quote(anchor)
            found[url]=target
        except (ValueError,KeyError,TypeError):continue
    return found

def details(r,limit=12,offset=0):
    data={k:r[k] for k in ("id","kind","url","title","author","summary","tier","checked","source","final_url",
                         "host","episode_count","section_count","convertible","restriction","error","collection",
                         "published","default_part","duration_s","language") if k in r}
    data["resource_id"]=data["id"]
    if "sections" in r:
        data["sections"]=[{**s,"text":s["text"][:420]} for s in r["sections"][offset:offset+limit]]
    if "episodes" in r:
        data["episodes"]=[{k:v for k,v in e.items() if k in {"part","title","duration_s","subtitle","subtitle_count","evidence_id"}}
                          for e in r["episodes"][offset:offset+limit]]
    return data

def _web(ctx,r):
    from bs4 import BeautifulSoup
    url,body,_=fetch(r["url"])
    soup=BeautifulSoup(body,"html.parser")
    title=clip(soup.title.get_text(" ") if soup.title else r["title"],250)
    if re.search(r"just a moment|checking your browser|access denied|captcha|403 forbidden|404 not found|安全验证|访问受限|人机验证|页面不存在",title,re.I):
        raise Rejected("RESTRICTED","站点返回验证或错误页，未当作正文")
    for tag in soup.select("script,style,header,footer,nav,aside,noscript,form,iframe,[hidden],[aria-hidden=true]"):tag.decompose()
    main=soup.find("article") or soup.find("main") or soup.body or soup
    blocks=[]
    heading=title
    anchor=None
    seen=set()
    for tag in main.select("h1,h2,h3,h4,h5,p,li,dd,blockquote"):
        text=clip(tag.get_text(" ",strip=True),1600)
        if not text:continue
        if tag.name.startswith("h"):
            heading=text[:150]
            anchor=tag.get("id")
            continue
        if text in seen or len(text)<32 or tag.find(["p","li","blockquote"]):continue
        if len(clip(" ".join(a.get_text(" ") for a in tag.find_all("a"))))>.75*len(text):continue
        if re.search(r"cookie policy|enable javascript|please log in|privacy policy|需要登录|同意.*隐私",text,re.I):continue
        seen.add(text)
        section_id=digest(heading+"\n"+text)[:12]
        # Section IDs keep their historical text; the fragment uses browser-visible spacing.
        fragment_text=" ".join(tag.get_text(separator="",strip=False).split())[:280]
        blocks.append({"section_id":section_id,"heading":heading,"text":text,"anchor":clip(anchor,120),
                       "fragment_text":fragment_text})
        if len(blocks)>=160:break
    if not blocks or sum(len(b["text"]) for b in blocks)<120:
        raise Rejected("NO_BODY","未取得可定位正文。可能为动态页面、登录墙或短摘要，不能列作阅读任务。")
    # Register only links actually found in the article, never a model-supplied arbitrary URL.
    related=[{"url":urljoin(url,t["href"]),"title":clip(t.get_text(" "),200)} for t in main.select("a[href]")[:36] if t["href"].startswith(("http","/"))]
    if ctx and related:remember(ctx,related,"article")
    author=soup.select_one('meta[name="author"]')
    return {**r,"tier":"read","final_url":url,"title":title,"sections":blocks,
            "section_count":len(blocks),"author":clip(author.get("content"),100) if author else r.get("author",""),
            "summary":blocks[0]["text"][:320],"language":clip(soup.html.get("lang","") if soup.html else "",28)}

def bili_metadata(bv):
    data=bili_api("/x/web-interface/view",bvid=bv)
    if data.get("bvid")!=bv or data.get("state",0)!=0:raise Rejected("MISMATCH","视频标识不一致")
    flags=data.get("rights") or {}
    if data.get("is_upower_exclusive") or any(flags.get(k) for k in ("pay","ugc_pay","ugc_pay_preview","arc_pay")):
        raise Rejected("RESTRICTED","付费、试看或充电专属内容，不支持处理")
    return data

def _video(ctx,r):
    link=coach_media.video_link(r["url"])
    if not link or not link["supported"]:
        if not link or link["platform"]!="YouTube":
            raise Rejected("UNSUPPORTED","仅有原链接，无法验证分集")
        _,raw,_=fetch("https://www.youtube.com/oembed?url="+quote(r["url"],safe="")+"&format=json",
                      accept="application/json",hosts={"www.youtube.com","youtube.com"})
        meta=json.loads(raw)
        return {**r,"tier":"metadata","title":clip(meta["title"],200),"author":clip(meta.get("author_name"),120),
                "convertible":False,"restriction":"仅核验标题作者，时长和内容未核实"}
    data=bili_metadata(link["native_id"])
    episodes=[]
    for p in data["pages"]:
        if not all(type(p.get(k)) is int and p[k]>0 for k in ("page","cid","duration")): continue
        identity=f"bilibili:{data['bvid']}:{p['cid']}:{p['page']}:{p['duration']}"
        ep={"part":p["page"],"title":clip(p.get("part"),210),"duration_s":p["duration"],"cid":p["cid"],
            "evidence_id":digest(identity)[:16]}
        previous=next((item for item in r.get("episodes",[]) if item["evidence_id"]==ep["evidence_id"]),{})
        episodes.append({**previous,**ep})
    if not any(e["part"]==link["part"] for e in episodes):
        raise Rejected("EPISODE","原站没有该分集",actual=link["part"])
    collection=[]
    for group in (data.get("ugc_season") or {}).get("sections",[]):
        for e in group.get("episodes",[]):
            if re.fullmatch(r"BV[a-zA-Z0-9]{10}",e.get("bvid") or "") and len(collection)<30:
                collection.append({"url":"https://www.bilibili.com/video/"+e["bvid"],"title":clip(e.get("title"),120)})
    if ctx and collection:remember(ctx,collection,"collection")
    return {**r,"tier":"metadata","title":clip(data["title"],250),"author":clip(data.get("owner",{}).get("name"),80),
            "summary":clip(data.get("desc"),760),"published":data.get("pubdate"),"default_part":link["part"],
            "episodes":episodes,"episode_count":len(episodes),"convertible":True,"collection":collection[:8],
            "restriction":"公开目录与时长，尚未证明棋盘兼容或已观看。合集中的其他 BV 并非本视频分集。"}

def check(lid,r,ctx=None):
    try:
        updated=(_video if r["kind"]=="video" else _web)(ctx,r)
        updated.pop("error",None)
        updated["checked"]=time.time()
        return store.save_resource(lid,updated)
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        err=exc if isinstance(exc,Rejected) else Rejected("PARSE","原站数据不完整")
        r={**r,"tier":"unavailable","checked":time.time(),"error":err.detail,"convertible":False}
        store.save_resource(lid,r)
        raise err

def part_info(r,part):
    if r["tier"]!="metadata":raise Rejected("VIDEO_EVIDENCE","需要重新核实原视频目录",field="resource_id")
    ep=next((e for e in r.get("episodes",[]) if e["part"]==part),None)
    if not ep:raise Rejected("EPISODE","无该分集，请使用已查到的真实分集号",field="part",actual=part,
                            available=[e["part"] for e in r.get("episodes",[])][:40])
    if not ep.get("title") or not r.get("title") or type(ep.get("duration_s")) is not int or ep["duration_s"]<=0 or not ep.get("cid") or not ep.get("evidence_id"):
        raise Rejected("EPISODE","分集身份、标题或时长缺失",field="part")
    return ep

def _tracks(r,e):
    link=coach_media.video_link(r["url"])
    meta=bili_api("/x/player/v2",bvid=link["native_id"],cid=e["cid"])
    tracks=(meta.get("subtitle") or {}).get("subtitles") or []
    for t in tracks:
        url=t.get("subtitle_url")
        if not url:continue
        if url.startswith("//"):url="https:"+url
        if not (urlsplit(url).hostname or "").endswith((".hdslb.com",".bilibili.com")):continue
        _,raw,_=fetch(url,accept="application/json",hosts={urlsplit(url).hostname})
        lines=json.loads(raw).get("body",[])
        segments=[{"start_s":a["from"],"end_s":a["to"],"text":clip(a["content"],250)}
                  for a in lines if a.get("content") and 0<=a["from"]<a["to"]<=e["duration_s"]+3]
        if segments:
            e.update(subtitle=clip(t.get("lan_doc") or t.get("lan"),60),subtitle_count=len(segments),segments=segments)
            return
    e.update(subtitle="未取得公开字幕，只有目录信息",subtitle_count=0)

Offset=Annotated[int,Field(ge=0,le=2000)]
Limit=Annotated[int,Field(ge=1,le=30)]

@expose
def get_search_results(ctx,domain:Annotated[str,Field(max_length=180)]="",video_only:bool=False,
                       offset:Offset=0,limit:Limit=18):
    """找回本对话已观察的真实来源（含搜索摘要内原链接、网页引用及合集）。可传 domain 如 bilibili.com 或 video_only=true。按发现时间倒序，返回原链接供核验，不代表已读。"""
    rows=db.query("""SELECT r.id,r.title,r.url,r.kind,json_extract(r.payload,'$.tier') tier,
                     json_extract(r.payload,'$.episode_count') episode_count,MAX(o.created) t
                     FROM unified_origin o JOIN learning_resource r ON o.rid=r.id AND o.learner=r.learner_id
                     WHERE o.learner=? AND o.cid=? AND (?=0 OR r.kind='video') GROUP BY r.id ORDER BY t DESC""",
                     (ctx.lid,ctx.cid,video_only))
    host=domain.strip(".").lower()
    found=[{k:r[k] for k in r.keys() if k!="t"} for r in rows if not host or
           ("."+urlsplit(r["url"]).hostname).endswith("."+host)]
    return {"total":len(found),"items":found[offset:offset+limit]}

@expose(online=True)
def search_bilibili(ctx,query:Annotated[str,Field(min_length=1,max_length=110)],
                    page:Annotated[int,Field(ge=1,le=20)]=1):
    """在 B 站公开搜索页面按关键词找视频，逐页返回真实标题和 BV 链接。关键词只用公开棋类主题。未核实分集，用 inspect_video_catalogs 查候选目录。"""
    from bs4 import BeautifulSoup
    if not public_query(query):raise Rejected("QUERY","仅限公开棋类主题")
    url="https://search.bilibili.com/all?keyword="+quote(query)+"&page="+str(page)
    _,body,_=fetch(url,hosts={"search.bilibili.com"})
    items={}
    for a in BeautifulSoup(body,"html.parser").select('a[href*="/video/BV"]'):
        link=coach_media.video_link(urljoin(url,a.get("href","")))
        if not link or not link["supported"]:continue
        title=clip(a.get("title") or a.get_text("",strip=True),180)
        if not title or not re.search(r"[a-zA-Z\u4e00-\u9fff]",title):continue
        items[link["url"]]={"url":link["url"],"title":title}
    if not items:raise Rejected("NO_SEARCH_RESULTS","公开搜索页未提供视频，不可推断原站有结果")
    remember(ctx,items.values(),"bilibili_search")
    ctx.emit("search",query=query,platform="Bilibili",page=page,count=len(items))
    return {"source":url,"total":len(items),"items":list(items.values())}

@expose(online=True)
def inspect_video_catalogs(ctx,urls:Annotated[list[Id],Field(min_length=1,max_length=8)]):
    """批量核对候选视频的真实分集数量、前几集标题及时长。urls 传 1 至 8 个已查到的原链接或 resource_id。检查失败逐项返回，不下载。"""
    out=[]
    for key in dict.fromkeys(urls):
        try:
            r=resolve(ctx.lid,key)
            if r["kind"]!="video":raise Rejected("NOT_VIDEO","需要具体视频链接")
            data=inspect_resource(ctx,key,0,4)
            out.append({k:v for k,v in data.items() if k in ("resource_id","url","title","author","episodes","episode_count","restriction")})
        except Rejected as exc:out.append({"source":key,"error":exc.detail})
    return {"items":out}

@expose(online=True)
def inspect_resource(ctx,url:Id,offset:Offset=0,limit:Limit=12):
    """实读网页正文和小节，或核验视频目录、作者和时长。url 必须是 WebSearch 查到的原始链接、用户发的链接或已有 resource_id。offset 按段或分集分页。返回的 id 用于推荐和计划。"""
    r=resolve(ctx.lid,url)
    if not r.get("checked") or r["tier"]=="unavailable" or time.time()-r["checked"]>900:
        r=check(ctx.lid,r,ctx)
    return details(r,limit,offset)

@expose(online=True)
def inspect_video(ctx,url:Id,part:Annotated[int,Field(ge=1,le=9999)]|None=None,
                  offset:Offset=0,limit:Limit=15,start_s:Annotated[int,Field(ge=0)]=0):
    """检查公开视频系列。传真实网址或 resource_id。省略 part 只查目录，指定实际 part 再查对应分集和公开字幕片段。不会下载媒体。"""
    data=inspect_resource(ctx,url,offset,limit)
    if data["kind"]!="video":raise Rejected("NOT_VIDEO","请使用具体分集视频原链接")
    if part is None:return data
    r=resolve(ctx.lid,data["id"])
    e=part_info(r,part)
    if "subtitle" not in e:
        try:_tracks(r,e)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            e.update(subtitle="未取得公开字幕",subtitle_count=0,subtitle_error=getattr(exc,"detail",{}).get("code","UNAVAILABLE"))
        store.save_resource(ctx.lid,r)
    data["selected"]={k:v for k,v in e.items() if k not in ("segments","cid")}
    data["transcript"]=[s for s in e.get("segments",[]) if s["end_s"]>start_s][:24]
    return data

@expose
def get_resource(ctx,resource_id:Id,offset:Offset=0,limit:Limit=10):
    """从学员目录读取已有资源证据等级、原始链接、可用小节或真实分集。不会联网。"""
    return details(resolve(ctx.lid,resource_id),limit,offset)

class Pick(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    resource_id:Id
    reason:str=Field(min_length=3,max_length=650)
    limitation:str=Field(min_length=2,max_length=500)

def listing(lid,*,cid=None,version=None,identifier=None):
    sql="SELECT * FROM unified_list WHERE learner=?"
    args=[lid]
    for k,v in (("cid",cid),("version",version),("id",identifier)):
        if v is not None:
            sql+=" AND "+k+"=?"
            args.append(v)
    row=db.one(sql+" ORDER BY created DESC LIMIT 1",args)
    if not row:raise Rejected("NO_LIST","没有该推荐版本，不能猜测序号")
    return {"id":row["id"],"version":row["version"],"items":json.loads(row["items"]),"created":row["created"]}

@expose
def get_recommendations(ctx,version:Annotated[int,Field(ge=1)]|None=None):
    """找回本对话按当时顺序保存的推荐。默认最新，version 可指定第几版。order 从 1 开始。"""
    return listing(ctx.lid,cid=ctx.cid,version=version)

@expose
def save_recommendations(ctx,items:Annotated[list[Pick],Field(min_length=1,max_length=15)]):
    """一次保存有序完整推荐。每项为 resource_id（或原链接）、reason（教学匹配及证据）、limitation（未核实内容）。替换或追加时也传整份，按返回 order 展示。"""
    rows=[]
    seen=set()
    for idx,p in enumerate(items,1):
        r=resolve(ctx.lid,p.resource_id)
        key=r.get("final_url",r["url"])
        if r["kind"]=="video":key=coach_media.video_link(r["url"])["native_id"]
        if key in seen:raise Rejected("DUPLICATE","同一来源及分集重复",index=idx)
        if r["source"]=="learner" and not r.get("checked"):
            raise Rejected("UNVERIFIED","用户链接须先核验",index=idx)
        if r["tier"] in ("discovered","unavailable") and ctx.online:
            addresses(r["host"])
        seen.add(key)
        rows.append({"order":idx,"resource_id":r["id"],**{k:r.get(k) for k in
             ("kind","title","url","tier","author","host","episode_count","section_count","checked","error")},
             "reason":p.reason,"limitation":p.limitation})
    payload=store.encode(rows)
    with db.db() as c:
        c.execute("BEGIN IMMEDIATE")
        prev=c.execute("SELECT * FROM unified_list WHERE learner=? AND cid=? ORDER BY version DESC LIMIT 1",(ctx.lid,ctx.cid)).fetchone()
        if prev and prev["items"]==payload:
            rid=prev["id"]
        else:
            version=(prev["version"] if prev else 0)+1
            rid=digest(store.encode([ctx.lid,ctx.cid,version,payload]))[:32]
            c.execute("INSERT INTO unified_list VALUES(?,?,?,?,?,?,?)",(rid,ctx.lid,ctx.cid,ctx.run,version,payload,time.time()))
    ctx.card("recommendations",rid)
    return listing(ctx.lid,identifier=rid)

@router.get("/recommendations/{rid}")
def get_list(rid:str):
    return listing(db.local_learner_id(),identifier=rid)

@router.get("/resources/{rid}")
def view_resource(rid:str,offset:int=0):
    return details(resolve(db.local_learner_id(),rid),30,max(0,offset))

@router.get("/favorites")
def favorites():
    lid=db.local_learner_id()
    return {"items":[details(resolve(lid,r["rid"]),3) for r in db.query(
        "SELECT rid FROM unified_favorite WHERE learner=? ORDER BY created DESC",(lid,))]}

@router.post("/favorites/{rid}")
def favorite(rid:str):
    lid=db.local_learner_id()
    row=resolve(lid,rid)
    db.execute("INSERT OR IGNORE INTO unified_favorite VALUES(?,?,?)",(lid,row["id"],time.time()))
    return {"saved":True}

@router.delete("/favorites/{rid}")
def unfavorite(rid:str):
    db.execute("DELETE FROM unified_favorite WHERE learner=? AND rid=?",(db.local_learner_id(),rid))
    return {"saved":False}
