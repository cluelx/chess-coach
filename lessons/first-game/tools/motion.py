"""Mechanical layer. Derive board states from the single legal line; no hand-maintained array of men."""
from palette import *
from bisect import bisect_right
from dataclasses import dataclass
from functools import cached_property
CUES=[(i,ch,j,cue) for i,ch in enumerate(data['chapters']) for j,cue in enumerate(ch['cues'])]
STARTS=[cue['frame'] for _,_,_,cue in CUES]
def actor(symbol):
    return ('w' if symbol.isupper() else 'b')+symbol.upper()
@lru_cache(200)
def fenmap(fen):
    b=chess.Board(fen)
    return {chess.square_name(x):actor(p.symbol()) for x,p in b.piece_map().items()}
@lru_cache(80)
def legal_from(fen,square):
    b=chess.Board(fen)
    return {m.uci()[2:4] for m in b.legal_moves if m.uci()[:2]==square}
def hook(t):return 1-abs(1-2*cl(t))
class Film:
    def __init__(self,frame):
        self.frame=frame;self.sec=frame/FPS
        ci=bisect_right(STARTS,frame)-1
        self.i,self.ch,self.j,self.c=CUES[ci]
        self.sid=self.ch['id'];self.fx=self.c['effect'];self.id=self.c['id'];self.step=self.c['step']
        self.t=(frame-self.c['frame'])/FPS
        self.talk=(frame-self.c['voiceFrame'])/FPS
        self.age=(frame-self.ch['frame'])/FPS
        self.duration=(self.c['untilFrame']-self.c['frame'])/FPS
        self.p=cl(self.t/self.duration)
        self.progress=cl(self.age/(self.ch['end']-self.ch['start']))
        self.m=self.ch['moves'][self.step-1] if self.step else None
        self.a=self.m['uci'][:2] if self.m else ''
        self.b=self.m['uci'][2:4] if self.m else ''
        self.mp=cl((frame-self.m['startFrame'])/(self.m['endFrame']-self.m['startFrame'])) if self.m else 0
        self.moved=self.m and self.mp==1
        self.landed=(frame-self.m['endFrame'])/FPS if self.m else -100.
        self.pre=self.ch['moves'][self.step-2]['fen'] if self.step>=2 else self.ch['fen']
        self.fen=self.m['fen'] if self.moved else self.pre
        self.men=fenmap(self.fen)
        self.pulse=.5+.5*sin(self.sec*4.25)
        self.intro=out((self.t+.06)/.48)
        self.draw=between(self.t,.06,.94)
    def zoom(self):
        v=.98+.036*smooth(self.progress)+.003*sin(1.07*self.sec)
        if self.sid in ('king','mate','stalemate','check'):v+=.008
        if self.sid=='hook':v=1.032-.054*between(self.age,.15,3.8)+.018*self.progress
        if self.fx=='end':v=1.013+.01*self.p
        return v
    @property
    def checked(self):
        return chess.Board(self.fen).is_check()
    def fade(self,start=0,end=.56):
        return between(self.t,start,end)
    def after(self,start=0,end=.56):
        return between(self.landed,start,end)
    @property
    def owner(self):
        if not self.m:return ''
        return actor(self.m['piece'])
class BoardFilm(G):
    def __init__(self,c,frame):
        super().__init__(c);self.z=frame;self.over=[]
    def cover(self,s,co=BRASS,a=.65,edge=False):
        x,y=center(s)
        self.box(x-49,y-49,98,98,co,0,a)
        if edge:self.box(x-47,y-47,94,94,edge if edge!=True else co,6,1,5)
    def spark(self,s,co=BRASS,v=1.0):
        if v<=0:return
        x,y=center(s)
        self.dot(x,y,40+12*(1-v),PAPER,.82*v,10)
        self.dot(x,y,40+12*(1-v),co,v,6)
    def mark(self,s,co=JADE,a=1):
        x,y=center(s)
        self.dot(x,y,13*a,WHITE,a)
        self.dot(x,y,10*a,co,a)
    def ring(self,s,co=BRASS,a=1):
        x,y=center(s)
        if a<=0:return
        q=43+(1-a)*14
        self.dot(x,y,q,0xFAF4DF,.9*a,8)
        self.dot(x,y,q,co,a,5)
    def no(self,s,a=1,corner=False):
        x,y=center(s);x+=31 if corner else 0;y+=30 if corner else 0
        r=18 if corner else 23
        if a<=0:return
        r*=cl(a*1.4)
        self.dot(x,y,r+3,WHITE,a)
        self.dot(x,y,r,SEAL,a)
        for k in (1,-1):self.line(x-r*.38,y-r*.38*k,x+r*.38,y+r*.38*k,WHITE,4.5,a)
    def arrow(self,s1,s2,u=1,co=BRASS,width=10,start=31,end=28,a=1,dash=False):
        if u<.003 or a<=0:return
        x,y=center(s1);tx,ty=center(s2)
        l=hypot(tx-x,ty-y);dx=(tx-x)/l;dy=(ty-y)/l
        n=l-start-end
        if n<4:return
        x+=dx*start;y+=dy*start
        tx=x+dx*n*u;ty=y+dy*n*u
        h=min(n*u*.69,width*2.24)
        b=tx-dx*h;d=ty-dy*h
        rad=h*.58
        # An outlined arrow stays visible on either square colour.
        for col,line,alpha in ((INK,width+4,.56*a),(co,width,a)):
            pad=1.6 if col==INK else 0
            if not dash:
                self.line(x,y,b+dx*(h*.3),d+dy*(h*.3),col,line,alpha)
            else:
                for y0 in range(0,max(1,int(n*u-h)),25):
                    y1=min(y0+13,n*u-h+.4*h)
                    self.line(x+dx*y0,y+dy*y0,x+dx*y1,y+dy*y1,col,line,alpha)
            wing=rad+pad
            self.poly([(tx+dx*pad,ty+dy*pad),(b+dy*wing-dx*pad,d-dx*wing-dy*pad),(b-dy*wing-dx*pad,d+dx*wing-dy*pad)],col,alpha)
    def knight_angle(self,s1,s2,p,co=BRASS):
        x,y=center(s1);u,v=center(s2)
        mid=(x,v) if abs(x-u)<abs(y-v) else (u,y)
        pp=cl(p*1.58)
        b,d=blend((x,y),mid,pp)
        if pp>0:
            a1,a2=blend((x,y),mid,.14)
            if pp>.14:
                self.line(a1,a2,b,d,INK,14,.7);self.line(a1,a2,b,d,co,9)
        if p>.633:
            self.dot(*mid,10,INK);self.dot(*mid,7,co)
            self.arrow(mid,(u,v),cl((p-.633)/.367),co,10,0,34)
    def piece_opacity(self,s,pc):
        z=self.z;t=z.t
        if z.sid!='setup' or z.step:return 1.
        i=int(s[1])
        if z.fx=='grid':return .052
        if z.fx=='corner':return .075
        if i in (2,7):
            k=(ord(s[0])-97)*.105
            return .085+.915*between(t,k,k+.42) if z.fx=='pawns' else 1.
        if z.fx=='pawns':return .085
        if pc[1] in 'RNB':
            k=[.27,1.42,2.64]['RNB'.index(pc[1])]
            return .085+.915*between(t,k,k+.49) if z.fx=='flanks' else 1.
        if z.fx=='flanks':return .085
        return .085+.915*between(t,.04,.47)
    def men(self):
        z=self.z
        active=z.m and not z.moved and z.mp>0
        u=z.mp
        captured=('d5' if active and z.m['ep'] else z.b)
        for sq,pc in z.men.items():
            if active and (sq==z.a or (z.m['castle'] and sq=='h1')):continue
            a=self.piece_opacity(sq,pc)
            scale=1.;x,y=center(sq)
            if active and sq==captured:
                f=between(u,.53,.90)
                scale=1-.5*f;a=1-f
            if sq==z.b and z.moved and z.landed<.21:
                scale+=.048*sin(pi*z.landed/.21)
            self.piece(pc,x,y,97*scale,a)
        if active:
            if z.m['castle']:
                # Two parts of ONE move. The focus passes from the king to the rook.
                v=between(u,0,.43);w=between(u,.58,1)
                self.piece('wK',*blend('e1','g1',v),97)
                rx,ry=blend('h1','f1',w)
                self.piece('wR',rx,ry-56*sin(pi*w),97+6*sin(pi*w))
                return
            t=smooth(u);rise=sin(pi*t)
            x,y=blend(z.a,z.b,t)
            horse=z.owner[1]=='N'
            if horse:y-=39*rise
            if len(z.m['uci'])>4:
                # The pawn becomes a queen on b8, not while travelling.
                self.piece(z.owner,x,y,97+8*rise)
            else:self.piece(z.owner,x,y,97+(16 if horse else 6)*rise)
    def board(self,base):
        z=self.z
        self.c.save()
        zoom=z.zoom()
        self.c.translate(MX+3*sin(z.sec*.75),MY+2*cos(z.sec*.51));self.c.scale(zoom,zoom);self.c.translate(-MX,-MY)
        self.c.drawImage(base,0,0)
        # Legal start/end and intermediate markers. No speculative position is ever loaded.
        if z.m:
            fade=1 if z.m['cue']==z.id else .42
            self.cover(z.a,BRASS,.4*fade)
            if z.mp>0 or z.m['cue']==z.id:
                self.cover(z.b,BRASS,fade*(.34+.29*z.mp),0xBB8019 if z.mp==1 and fade==1 else False)
            if z.owner[1] not in ('K','N') and z.m['cue']==z.id:
                self.arrow(z.a,z.b,between(z.t,0,.43),0xE29025,10,32,26,1-z.after(0,.81)*.64)
            if z.m['capture'] and not z.moved:
                self.cover('d5' if z.m['ep'] else z.b,SEAL,.26+z.pulse*.18)
        if z.checked:
            bk=next(s for s,k in z.men.items() if k=='bK')
            self.cover(bk,RED,.58+.22*z.pulse,0xB43129)
        from highlights import under,over
        under(self,z)
        self.men()
        over(self,z)
        if z.moved and z.landed<.55:
            r=z.landed/.55
            self.dot(*center(z.b),19+54*r,WHITE,.85*(1-r),7-5*r)
            self.dot(*center(z.b),15+52*r,GLOW,(1-r),4-2*r)
        self.c.restore()

