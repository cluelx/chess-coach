"""Small Skia drawing vocabulary for the original chess set, layout surfaces and type."""
from functools import lru_cache
from math import sin,cos,pi,hypot,atan2
from course import *
import skia as sk
import numpy as np
W,H=1920,1080
PAPER=0xF9F1DA;MINT=0x73A99B;INK=0x102F32;BRASS=0xF6B643;GLOW=0xFFCD62;RED=0xDC5545
JADE=0x1A826C;WHITE=0xFFFCF3;WAVE=0xADD3C8;SEAL=0xD85843;NIGHT=0x091F24
S=100
MX,MY=516,465
L=MX-400;T=MY-400
with open(JSONFILE,encoding='utf8') as f: data=json.load(f)
FPS=data['fps']
def cl(t,a=0,b=1): return min(b,max(a,t))
def smooth(t):
    t=cl(t)
    return t*t*(3-2*t)
def out(t):return 1-(1-cl(t))**3
def remap(a,b,t):return a+(b-a)*t
def between(t,start,end):return smooth((t-start)/(end-start))
def center(s):
    if isinstance(s,str):return (L+50+(ord(s[0])-97)*S,T+50+(8-int(s[1]))*S)
    return s
def blend(a,b,t):
    return tuple(remap(x,y,t) for x,y in zip(center(a),center(b)))
def color(m,a=1):
    return (round(255*cl(a))<<24)|m
def paint(m,a=1,w=0):
    b=sk.Paint(Color=color(m,a),AntiAlias=True)
    if w:
        b.setStyle(sk.Paint.kStroke_Style)
        b.setStrokeWidth(w);b.setStrokeJoin(sk.Paint.kRound_Join);b.setStrokeCap(sk.Paint.kRound_Cap)
    return b
def linear(x,y,u,v,*colors):
    return sk.Paint(Shader=sk.GradientShader.MakeLinear([(x,y),(u,v)],[color(c) for c in colors]))
def rect(x,y,w,h):return sk.Rect.MakeXYWH(x,y,w,h)
def surface(w=W,h=H):
    return sk.Surface.MakeRaster(sk.ImageInfo.Make(w,h,sk.ColorType.kBGRA_8888_ColorType,sk.AlphaType.kPremul_AlphaType))
def path(coords,closed=True):
    p=sk.Path()
    for i,(x,y) in enumerate(coords):
        if not i:p.moveTo(x,y)
        else:p.lineTo(x,y)
    if closed:p.close()
    return p
def family(name,bold):
    fm=sk.FontMgr.RefDefault()
    for n in name.split('|'):
        face=fm.matchFamilyStyle(n,sk.FontStyle.Bold() if bold else sk.FontStyle.Normal())
        if face is not None:return face
    raise RuntimeError('Install one of: '+name)
faces={'cn':family('Microsoft YaHei|Noto Sans CJK SC|Noto Sans SC',True),
       'reg':family('Microsoft YaHei|Noto Sans CJK SC|Noto Sans SC',False),
       'title':family('Noto Serif SC|Noto Serif CJK SC|SimSun',True),
       'code':family('Consolas|DejaVu Sans Mono',True),
       'grotesk':family('Bahnschrift|DejaVu Sans',True)}
@lru_cache(320)
def font(size,face='cn'):
    f=sk.Font(faces[face],size)
    f.setSubpixel(True)
    f.setHinting(sk.FontHinting.kNone)
    f.setEdging(sk.Font.Edging.kAntiAlias)
    return f
@lru_cache(1200)
def shape(text,size,face):
    f=font(size,face)
    if 0 in f.textToGlyphs(text):raise ValueError(('unsupported glyph',text,face))
    return sk.TextBlob.MakeFromString(text,f),f.measureText(text),f
class G:
    def __init__(self,c):self.c=c
    def line(self,x1,y1,x2,y2,co,w=2,a=1):
        if a>0:self.c.drawLine(x1,y1,x2,y2,paint(co,a,w))
    def box(self,x,y,w,h,co,r=0,a=1,b=0):
        if a<=0 or w<=0 or h<=0:return
        p=paint(co,a,b) if isinstance(co,int) else co
        if r:self.c.drawRoundRect(rect(x,y,w,h),r,r,p)
        else:self.c.drawRect(rect(x,y,w,h),p)
    def dot(self,x,y,r,co,a=1,w=0):
        if r<=0 or a<=0:return
        self.c.drawCircle(x,y,r,paint(co,a,w))
    def arc(self,x,y,r,offset,degrees,co,width=2,a=1):
        if degrees>0:self.c.drawArc(rect(x-r,y-r,2*r,2*r),offset,degrees,False,paint(co,a,width))
    def poly(self,coords,co,a=1,b=0):
        if a>0:self.c.drawPath(path(coords,not b),paint(co,a,b))
    def text(self,txt,x,y,size,co=PAPER,face='cn',side='l',a=1,maxw=None):
        if a<=0 or not txt:return
        blob,w,f=shape(txt,size,face)
        if maxw and w>maxw:
            return self.text(txt,x,y,max(8,int(size*maxw/w)),co,face,side,a)
        x-=w*(.5 if side=='m' else 1 if side=='r' else 0)
        self.c.drawTextBlob(blob,x,y,paint(co,a))
    def img(self,img,x,y,size,a=1):
        if size<=0 or a<=0:return
        p=sk.Paint(Alphaf=cl(a),AntiAlias=True)
        self.c.drawImageRect(img,rect(x-size/2,y-size/2,size,size),sk.SamplingOptions(sk.FilterMode.kLinear),p)
    def piece(self,name,x,y,size=98,a=1,shadow=True):
        if a<=0 or size<=0:return
        if shadow:
            w=.55*size if name[1]!='P' else .45*size
            self.c.drawOval(rect(x-w/2,y+.391*size,w,.102*size),paint(INK,.23*a))
        self.img(glyph(name,188 if size<137 else 384),x,y,size,a)
    def diamond(self,x,y,s,co=GLOW,a=1):
        self.poly([(x,y-s),(x+s,y),(x,y+s),(x-s,y)],co,a)
@lru_cache(36)
def glyph(name,res):
    svg=(JSONFILE.parent/'pieces'/(name+'.svg')).read_bytes()
    dom=sk.SVGDOM.MakeFromStream(sk.MemoryStream(svg))
    if not dom:raise ValueError('bad SVG: '+name)
    s=surface(res,res);c=s.getCanvas();c.clear(0)
    c.scale(res/100,res/100);dom.render(c)
    return s.makeImageSnapshot()
def field():
    s=surface();c=s.getCanvas();g=G(c)
    g.box(0,0,W,H,linear(65,967,1920,-40,0x1D534D,0x104240,0x0C3336,0x0C2B31))
    # Distant concentric arcs echo the hand-drawn movement guides.
    for j in range(13):
        g.dot(1650,-145,360+26*j,PAPER,.038,1.7)
    for j in range(11):
        g.line(-275+51*j,0,680+51*j,955,WAVE,1.1,.04)
    for i in range(7):
        for j in range(10):g.dot(1590+28*j,682+27*i,2,WAVE,.078)
    # A restrained fibre texture; fixed in time so it doesn't crawl when streamed.
    b=s.makeImageSnapshot().toarray(colorType=sk.ColorType.kBGRA_8888_ColorType)
    noise=np.random.default_rng(7).normal(0,1.0,size=(H,W,1)).astype(np.int16)
    b[:,:,:3]=(b[:,:,:3].astype(np.int16)+noise).clip(0,255)
    return sk.Image.fromarray(b,colorType=sk.ColorType.kBGRA_8888_ColorType,alphaType=sk.AlphaType.kPremul_AlphaType)
def boardbase():
    s=surface(1048,954);c=s.getCanvas();c.clear(0);g=G(c)
    for j in range(1,14):
        g.box(L-35-j*1.7,T-29-j,867+j*3.4,875+j*2,0x06191C,30+j,.025)
    g.box(L-34,T-30,868,871,0x071F24,25)
    g.box(L-34,T-35,868,871,linear(32,10,956,892,0xEAC97E,0x9F7849,0xF4D795),25)
    g.box(L-32,T-33,864,867,linear(66,-2,730,922,0x153F41,0x0B272C),24)
    for i in range(8):
        x=L+50+i*100;y=T+50+i*100
        for y0 in (T-10,T+824):g.text(chr(97+i),x,y0,22,0xE3D1A4,'code','m')
        for x0 in (L-17,L+817):g.text(str(8-i),x0,y+8,22,0xE3D1A4,'code','m')
    for r in range(8):
        for f in range(8):
            x=L+f*100;y=T+r*100
            gradient=linear(x,y,x+80,y+100,*((0xFAF3DF,0xF6EED6) if (r+f)%2==0 else (0x81B6A4,0x76A895)))
            g.box(x,y,100,100,gradient)
    for x in (L-17,L+817):
        for y in (T-17,T+817):g.diamond(x,y,3.5,BRASS)
    g.box(L,T,800,800,0x102724,0,.72,2)
    return s.makeImageSnapshot()
if __name__=='__main__':
    tar=surface();c=tar.getCanvas();g=G(c)
    c.drawImage(field(),0,0);c.drawImage(boardbase(),0,0)
    for j,p in enumerate('KQRBNP'):
        for z,r in enumerate('wb'):g.piece(r+p,258+(j%3)*223,166+392*(j//3)+z*197,174)
    g.text('只吃一个兵，',1080,300,100,GLOW,'title')
    g.text('怎么就赢了？',1080,440,100,PAPER,'title')
    g.piece('wK',1440,696,355)
    tar.makeImageSnapshot().save(str(ROOT/'qa/looks.png'),sk.kPNG)
    print('Image:',tar.makeImageSnapshot().colorType())

