"""Animated type, movement medallions, side diagrams and live scorecard. No recorded screenshots."""
from motion import *
OPTICS={'hook-02':('e8','f7'),'king-02':('e6','d5'),'rook-02':('d6','d7'),'knight-03':('f3','g2'),
        'pawn-03':('e4','e5'),'mate-02':('g7','h8'),'stalemate-02':('g7','h8'),'ep-03':('d5','d6')}
X=1096;R=1814;MID=(X+R)//2
NAMES={'K':'王','Q':'后','R':'车','B':'象','N':'马','P':'兵'}
HERO={'king':'K','queen':'Q','rook':'R','bishop':'B','knight':'N','pawn':'P'}
CAP={'K':'KING','Q':'QUEEN','R':'ROOK','B':'BISHOP','N':'KNIGHT','P':'PAWN'}
HEAD={'hook':'开场','setup':'棋盘与棋子','check':'将军与应将','mate':'胜负与和棋','stalemate':'胜负与和棋','castle':'特别走法 · 1','ep':'特别走法 · 2','promote':'特别走法 · 3','game':'从头走一盘'}
SYMS={'check':('将军','CHECK'),'mate':('将死','CHECKMATE'),'stalemate':('逼和','STALEMATE'),
      'castle':('王车易位','CASTLING'),'ep':('吃过路兵','EN PASSANT'),'promote':('兵升变','PROMOTION')}
def sidecolor(pc):
    return '白' if pc[0]=='w' else '黑'
class Panel(G):
    def __init__(self,c,scene,source=None):
        super().__init__(c);self.z=scene;self.src=source
    def lens(self,x,y,r):
        z=self.z
        if not self.src:return
        # Optical enlargement of the exact same, already rendered board. No second diagram to drift.
        a,b=OPTICS[z.id];u,v=blend(a,b,.5)
        u=MX+(u-MX)*z.zoom()+3*sin(.75*z.sec)
        v=MY+(v-MY)*z.zoom()+2*cos(.51*z.sec)
        k=1.05+.26*z.fade(.05,1.38)+.03*sin(z.age*1.44)
        if z.id in ('hook-02','stalemate-02','mate-02','king-02','knight-03'):k-=.093
        self.orbit(x,y,r+17,z.sec)
        self.c.save()
        p=sk.Path();p.addCircle(x,y,r)
        self.c.clipPath(p,doAntiAlias=True)
        source=rect(u-r/k,v-r/k,2*r/k,2*r/k)
        self.c.drawImageRect(self.src,source,rect(x-r,y-r,2*r,2*r),sk.SamplingOptions(sk.FilterMode.kLinear))
        self.c.restore()
        self.dot(x,y,r,GLOW,.91,4)
    def draw(self):
        z=self.z;sid=z.sid
        self.header()
        self.c.save()
        self.c.translate(0,(1-out(z.age/.63))*29)
        if sid=='hook':self.opening()
        elif sid=='game':self.game()
        elif sid=='setup':self.setup()
        elif sid in HERO:self.portrait()
        elif sid in ('check','mate','stalemate'):self.outcomes()
        else:self.special()
        self.c.restore()
    def header(self):
        z=self.z
        # Original two-tone board mark.
        for i in range(2):
            for j in range(2):self.box(X+i*17,68+j*17,15,15,GLOW if i==j else PAPER,2)
        self.text('国际象棋入门',X+49,98,32,WHITE)
        self.line(X+266,86,X+302,86,MINT,1.7)
        self.text('CHESS COACH',X+318,94,22,WAVE,'grotesk')
        self.text('%02d'%(z.i+1),R-94,98,37,GLOW,'code','r')
        self.text('/ 15',R,98,31,WAVE,'code','r')
        self.line(X,136,R,136,WAVE,1,.51)
    def kicker(self,txt):
        self.diamond(X+7,201,6,GLOW)
        self.text(txt,X+27,212,33,WAVE,'cn')
    def headline(self,txt,y=610,size=62):
        z=self.z
        self.text(txt,X,y+14*(1-z.intro),size,PAPER,'cn','l',z.intro,R-X-5)
    def orbit(self,x,y,r,age=0):
        for k in range(4):
            start=-54+age*3.6+k*90
            self.arc(x,y,r,start,68,WAVE,1.75,.44)
            a=pi/180*(start+78)
            self.diamond(x+r*cos(a),y+r*sin(a),4.6,GLOW,.9)
        self.dot(x,y,r-15,0x3D7B70,.23)
        self.dot(x,y,r-16,MINT,.2,2)
    def floating(self,pc,x,y,size,phase=0,alpha=1):
        z=self.z
        y+=5.7*sin(1.7*z.sec+phase)
        self.piece(pc,x,y,size,alpha)
    def markline(self,y=520):
        self.line(X,y,X+77,y,BRASS,5)
        self.line(X+93,y,R,y,WAVE,1.2,.48)
    def legend(self,txt,y=772):
        self.text(txt,X,y,45,WAVE,'reg','l',self.z.intro,R-X)
    def opening(self):
        z=self.z
        self.kicker('先看最后一步')
        self.text('只吃一个兵，',X,358,97,GLOW,'title')
        self.text('怎么就赢了？',X+18*(1-z.fade(.46,1.03)) if z.j==0 else X,487,100,PAPER,'title','l',1 if z.j else .84+.16*z.fade(.2,.83))
        if z.j==1:
            self.lens(X+161,710,151)
            self.text('黑王',X+373,685,49,WAVE)
            self.text('能吃回去吗？',X+373,772,53,PAPER)
            return
        if z.j==0:pieces=('wQ','bP');symbol='×';label='白后吃兵'
        elif z.j==1:pieces=('bK','wQ');symbol='?';label='能不能吃回去？'
        else:pieces=('wB','wQ');symbol='+';label='记住这条斜线'
        off=14*(1-z.intro)
        for k,pc in enumerate(pieces):
            x=X+131+k*400
            self.orbit(x,681,114,z.sec)
            if pc[0]=='b':self.dot(x,681,98,0x8BB1A2,.87)
            self.floating(pc,x,681+off,181,k,z.intro)
        self.text(symbol,X+330,713,87,GLOW,'cn','m',z.intro)
        self.text(label,X+331,872,44,PAPER,'cn','m',z.intro)
    def setup(self):
        z=self.z;e=z.fx
        self.kicker('棋盘与棋子')
        if z.j<2:
            self.text('8 × 8',X,415,176,GLOW,'title')
            self.text('共六十四格',X,511,66,PAPER,'title')
            self.markline(577)
            x=X+42;y=741
            for i in range(8):
                a=cl((z.t-.083*i+.26)*1.9)
                co=WHITE if i%2 else MINT
                self.box(x-39+85*i,y-116,82,82,co,3,a)
                if e=='corner' and i==7:self.box(x-39+85*i,y-116,82,82,GLOW,3,a,6)
            self.headline('浅深相间' if e=='grid' else '右下角是浅格',829,63)
            return
        if z.j<5:
            self.text('每方十六枚',X,354,88,PAPER,'title')
            self.text('8 + 8',X,465,78,GLOW,'grotesk')
            for k,pc in enumerate('RNBQKBNR'):
                x=X+40+88*k
                # The same files are highlighted on the actual board.
                if e=='pawns':a=.26
                elif e=='flanks':a=.25+.75*z.fade({'R':.27,'N':1.42,'B':2.64}.get(pc,9),{'R':.63,'N':1.78,'B':3.04}.get(pc,9.3))
                else:a=1
                if e=='royals' and pc in 'KQ':
                    self.box(x-41,625,82,82,GLOW,13,.7)
                self.piece('wP',x,549,83,.9 if e=='pawns' else .48)
                self.piece('w'+pc,x,666,85,a)
            self.headline({'pawns':'前排是八个兵','flanks':'车、马、象','royals':'后站同色格'}[e],837)
            return
        self.text('轮流走棋',X,359,97,PAPER,'title')
        for i,pc in enumerate(('wP','bP')):
            x=X+138+i*350
            if z.owner==pc:self.orbit(x,531,112,z.sec)
            if pc=='bP':self.dot(x,531,96,WAVE,.82 if z.owner==pc else .21)
            self.floating(pc,x,530,184,i,.99 if z.owner==pc else .4)
        self.headline(z.c['callout'],755,59)
        self.line(X,798,X+60,798,GLOW,5)
        self.text('白   /   黑' if z.j<7 else ('轮到黑棋' if z.j==7 else '这就是吃子'),X+84,813,36,WAVE)
    def portrait(self):
        z=self.z;code=HERO[z.sid]
        self.kicker('六种棋子  /  '+str(z.i-1))
        self.text(NAMES[code],X-3,412,166,PAPER,'title')
        self.text(CAP[code],X+7,490,47,GLOW,'grotesk')
        x=X+519;y=339
        if self.src:self.lens(x,y,149)
        else:
            self.orbit(x,y,162,z.sec)
            self.floating('w'+code,x,y,249+7*sin(z.age*1.38))
        self.markline(548)
        self.headline(z.c['callout'],671)
        if z.m and z.c['id']==z.m['cue']:self.move_legend(802)
        else:self.diagram(code,802)
    def move_legend(self,y):
        z=self.z;m=z.m;a=z.intro
        p=z.owner
        if p[0]=='b':self.dot(X+41,y-8,45,WAVE,.81*a)
        self.piece(p,X+41,y-8,84,a)
        self.text(sidecolor(p)+NAMES[p[1]],X+106,y+7,39,WAVE,'cn','l',a)
        self.text(z.a,X+275,y+12,56,PAPER,'code','l',a)
        capture=m['capture']
        if capture:self.text('×',X+422,y+10,57,GLOW,'cn','m',a)
        else:
            self.line(X+380,y-6,X+452,y-6,GLOW,5,a)
            self.poly([(X+460,y-6),(X+439,y-18),(X+439,y+6)],GLOW,a)
        self.text(z.b,X+493,y+12,56,GLOW,'code','l',.61+.39*z.mp)
        if capture:
            victim='bP' if m['ep'] else fenmap(z.pre)[z.b]
            self.dot(X+642,y-5,45,WAVE,.71*a)
            self.piece(victim,X+642,y-5,80,a*(1-.38*z.mp))
            self.line(X+617,y+23,X+667,y-31,0xF9715E,5,a*z.mp)
    def diagram(self,code,y):
        z=self.z
        if code in ('K','Q','B','R'):
            if z.fx=='danger':
                self.dot(X+21,y-12,14,0xEB6856)
                self.text('红色格受攻击',X+61,y+4,43,WAVE)
            elif z.fx=='rookBlock':
                self.piece('wR',X+44,y-8,89)
                self.line(X+107,y-4,X+219,y-4,GLOW,6)
                self.piece('wP',X+282,y-8,89)
                self.line(X+344,y-44,X+344,y+35,0xEB6856,7)
                self.text('己方棋子挡路',X+388,y+10,42,WAVE)
            else:
                for i in range(8):
                    if code=='B' and not i%2:continue
                    if code=='R' and i%2:continue
                    a=pi*i/4
                    r=64 if code!='K' else 48
                    x=X+70;u=x+cos(a)*r;v=y-8+sin(a)*r
                    self.line(x,y-8,u,v,GLOW,4.8,z.fade(.07*i,.31+.07*i))
                    self.dot(u,v,6,GLOW,z.fade(.07*i,.31+.07*i))
                self.text({'K':'横、竖、斜都行','Q':'横线、竖线、斜线','R':'不能斜着走','B':'只能走同色格'}[code],X+190,y+4,45,WAVE)
        elif code=='N':
            self.line(X+8,y+40,X+8,y-60,BRASS,7)
            self.line(X+8,y-60,X+58,y-60,BRASS,7)
            self.dot(X+8,y+40,9,WHITE)
            self.dot(X+58,y-60,9,WHITE)
            self.text('两格 + 一格',X+144,y+5,47,WAVE)
        else:
            self.dot(X+16,y-13,11,GLOW)
            self.text('向前走',X+55,y+2,42,WAVE)
            self.dot(X+343,y-13,11,0xEF7362)
            self.text('斜着吃',X+382,y+2,42,WAVE)
    def outcomes(self):
        z=self.z
        title,eng=SYMS[z.sid]
        self.kicker('攻王与胜负')
        asking=z.j==0 and z.sid!='check'
        self.text('将死？' if asking else title,X,385,119,PAPER,'title')
        self.text('' if asking else eng,X+5,469,39,GLOW,'grotesk')
        if self.src:self.lens(X+576,338,139)
        else:
            self.orbit(X+576,338,139,z.sec)
            self.dot(X+576,338,123,WAVE,.81)
            self.floating('bK',X+576,334,211)
        self.markline(525)
        self.headline(z.c['callout'],657)
        if z.sid=='check':
            for i,txt in enumerate('躲吃挡'):
                x=X+63+i*222
                a=cl(z.j-i-1)
                self.dot(x,795,53,BRASS if a else MINT,1 if a else .52,3 if not a else 0)
                self.text(txt,x,813,51,INK if a else WAVE,'cn','m')
                if i<2:self.line(x+73,795,x+151,795,MINT,2,.65)
        elif z.j:
            sub='将军，无法解围' if z.sid=='mate' else ('未被将军，无棋可走' if z.j==1 else '不必等到将死')
            self.legend(sub,790)
        else:self.legend('先看黑王能去哪儿',787)
    def special(self):
        z=self.z;sid=z.sid
        title,eng=SYMS[sid]
        self.kicker(HEAD[sid])
        self.text(title,X,359,94,PAPER,'title')
        self.text(eng,X+4,436,37,GLOW,'grotesk')
        self.markline(495)
        self.headline(z.c['callout'].split(' · ')[-1] if z.j else {'castle':'王和车一起走','ep':'走过的格子也算数','promote':'兵到底线，换新身份'}[sid],604)
        if sid=='castle':
            y=766
            for i,s in enumerate(['e1','f1','g1','h1']):
                x=X+75+i*141
                if z.fx=='castleSafe' and i<3:self.box(x-65,y-65,130,130,0x3A7962,8,z.fade(1.56+i*.38,1.98+i*.38))
                self.box(x-65,y-65,130,130,MINT,8,.51,2)
                self.text(s,x,y+103,31,WAVE,'code','m')
            v=between(z.mp,0,.43);w=between(z.mp,.58,1)
            self.piece('wK',X+75+282*v,y,120)
            self.piece('wR',X+75+423-282*w,y-53*sin(w*pi),120)
            self.text('O-O',R,y+8,55,GLOW,'code','r')
        elif sid=='ep':
            if z.j<2:self.move_legend(769)
            else:
                self.lens(X+135,769,119)
                self.text('白兵落在 d6',X+310,746,46,WAVE)
                self.text('吃掉 d5 的兵',X+310,825,46,PAPER)
        else:
            for j,pc in enumerate('QRBN'):
                a=.37+.63*z.fade(j*.22,j*.22+.38) if z.j else .38+.48*(j==0)
                self.piece('w'+pc,X+62+j*161,742,122,a)
                self.text(NAMES[pc],X+62+j*161,862,32,WAVE,'cn','m',a)
    def game(self):
        z=self.z;e=z.fx
        self.kicker('从第一步，看懂最后一步')
        if e=='end':
            self.text('目标是将死',X,392,103,GLOW,'title')
            self.text('对方的王。',X,533,105,PAPER,'title')
            for j,k in enumerate('BQ'):
                self.orbit(X+129+j*297,727,108,z.sec)
                self.floating('w'+k,X+129+j*297,727,162,j)
            return
        self.headline(z.c['callout'],325,67)
        for j,txt in enumerate(['白方','黑方']):
            self.text(txt,X+231+j*269,429,35,WAVE,'cn','m')
        self.line(X,461,R,461,MINT,1.6,.74)
        for j in range(4):
            y=527+j*87
            self.text(str(j+1)+'.',X,y,41,WAVE,'code')
            for k in range(2):
                n=j*2+k
                if n>=z.step:continue
                move=z.ch['moves'][n]
                last=n==z.step-1;alpha=cl((z.frame-move['startFrame'])/10)
                x=X+231+k*269
                if last:self.box(x-117,y-53,234,72,BRASS,10,alpha)
                self.text(move['san'],x,y,49,INK if last else WHITE,'code','m',alpha)
        if z.step==7 and z.j>=7:self.text('1-0',R,858,45,GLOW,'code','r',z.intro)
def captions(g,z):
    g.box(0,946,W,134,NIGHT)
    g.line(0,946,W,946,MINT,2,.3)
    g.line(0,946,max(1,W*z.frame/data['totalFrames']),946,BRASS,4)
    if z.c['voiceFrame']<=z.frame and z.sec<z.c['end']:
        g.text(z.c['text'],960,1029,47,WHITE,'cn','m',1,1776)

