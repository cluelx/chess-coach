"""Read-only HTTPS transport. No ambient cookies, environment proxies, or unvalidated redirects."""
import http.client
import ipaddress
import json
import re
import socket
import ssl
from urllib.parse import urlsplit, urlunsplit, urljoin, quote, parse_qsl, urlencode
from .unified_tools import Rejected

def public_address(ip):
    a=ipaddress.ip_address(ip)
    return a.is_global and not (a.is_multicast or a.is_reserved or a.is_unspecified or a.is_loopback or a.is_link_local or
        getattr(a,"ipv4_mapped",None) or getattr(a,"sixtofour",None) or getattr(a,"teredo",None))

def normalize(url):
    if not isinstance(url,str) or len(url)>2048 or re.search(r"[\x00-\x20\x7f\\]",url):
        raise Rejected("URL","链接无效")
    try:
        p=urlsplit(url)
        host=(p.hostname or "").encode("idna").decode("ascii").rstrip(".").lower()
        ok=(p.scheme in ("http","https") and p.port in (None,443 if p.scheme=="https" else 80)
            and p.username is None and p.password is None and "." in host
            and all(re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",x) for x in host.split("."))
            and not host.endswith((".local",".localhost",".internal",".test",".home",".lan",".onion"))
            and not re.fullmatch(r"(?:0x[0-9a-f]+|[0-9.]+)",host))
    except (ValueError,UnicodeError):ok=False
    if not ok:raise Rejected("URL","仅接受公开网站的标准链接，不能含账号或私有地址")
    q=[]
    for k,v in parse_qsl(p.query,keep_blank_values=True):
        if k.lower().startswith(("utm_","spm_","share_")) or k.lower() in {"vd_source","fbclid","gclid","from_source","spm"}:continue
        if re.search("password|session|cookie|token|auth|secret|api_key|signature",k,re.I):
            raise Rejected("URL","禁止在链接中传递凭据")
        q.append((k,v))
    return urlunsplit(("https",host,quote(p.path or "/",safe="/%:@!$&'()*+,;=-._~"),urlencode(q),""))


def addresses(host):
    try:
        infos=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    except OSError as e:raise Rejected("DNS","原站域名暂不可用",host=host) from e
    ips=list(dict.fromkeys(info[4][0] for info in infos))
    if not ips or not all(public_address(ip) for ip in ips):
        raise Rejected("PRIVATE_NETWORK","解析到了非公开地址，访问已拒绝",host=host)
    return sorted(ips,key=lambda a:":" in a)


def fetch(url,*,accept="text/html,application/xhtml+xml,text/plain",limit=2_800_000,hosts=None,timeout=10):
    url=normalize(url)
    for _ in range(6):
        p=urlsplit(url)
        host=p.hostname
        if hosts and host not in hosts:raise Rejected("HOST","跳转超出允许的原站范围",host=host)
        ips=addresses(host)
        conn=http.client.HTTPSConnection(host,port=443,timeout=timeout,context=ssl.create_default_context())
        def pinned(addr,timeout=None,source_address=None):
            # Pass the IP, never resolve the hostname a second time. TLS uses the original host/SNI.
            return socket.create_connection((ips[0],443),timeout=timeout,source_address=source_address)
        conn._create_connection=pinned
        try:
            conn.request("GET",urlunsplit(("","",p.path,p.query,"")),headers={
              "Accept":accept,"Accept-Encoding":"identity","User-Agent":"ChessCoach/1.0 (educational reading)",
              "Accept-Language":"zh-CN,zh;q=0.9,en;q=0.8","Connection":"close"})
            response=conn.getresponse()
            if response.status in (301,302,303,307,308):
                loc=response.getheader("Location")
                if not loc:raise Rejected("REDIRECT","原站缺少跳转目标")
                url=normalize(urljoin(url,loc))
                continue
            if response.status!=200:raise Rejected("HTTP","原站暂时不可读",host=host,actual=response.status)
            mime=response.headers.get_content_type()
            if not (mime.startswith("text/") or mime in {"application/json","application/xhtml+xml","application/x-chess-pgn","application/x-ndjson","application/ld+json"}):
                raise Rejected("CONTENT_TYPE","仅支持网页、JSON 或文本",actual=mime)
            if response.getheader("Content-Encoding","identity") not in ("identity",""):
                raise Rejected("ENCODING","站点未提供可核验的纯文本响应")
            raw=response.read(limit+1)
            if len(raw)>limit:raise Rejected("SIZE","原站内容过大，未作为完整阅读证据")
            try:text=raw.decode(response.headers.get_content_charset() or "utf-8-sig")
            except (UnicodeDecodeError,LookupError,TypeError):text=raw.decode("utf-8","replace")
            return url,text,mime
        except (OSError,http.client.HTTPException) as e:
            raise Rejected("UNREACHABLE","暂时无法访问原站",host=host,reason=type(e).__name__) from e
        finally:conn.close()
    raise Rejected("REDIRECT","原站跳转过多")


def bili_api(endpoint,**params):
    host="api.bilibili.com"
    url="https://"+host+endpoint+"?"+urlencode(params)
    _,raw,_=fetch(url,accept="application/json",hosts={host})
    try:payload=json.loads(raw)
    except ValueError:raise Rejected("PLATFORM","原站未返回视频元数据")
    if payload.get("code")!=0 or not isinstance(payload.get("data"),dict):
        raise Rejected("PLATFORM","B 站未提供公开内容，请更换链接或稍后重试",actual=payload.get("code"))
    return payload["data"]
