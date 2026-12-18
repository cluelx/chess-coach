"""Teaching layer: trace legal rays, protection, and danger. The position itself is never modified."""
from motion import *
from functools import lru_cache
@lru_cache(48)
def rays(fen,sq):
    # Partition legal destinations by direction; stop at the last legal square on each ray.
    a,b=center(sq);groups={}
    for s in sorted(legal_from(fen,sq)):
        x,y=center(s);dx=x-a;dy=y-b
        d=hypot(dx,dy)
        key=(int(np.sign(dx)),int(np.sign(dy)))
        groups.setdefault(key,[]).append((d,s))
    return [sorted(k) for k in groups.values()]
def under(g,z):
    e=z.fx;t=z.t;p=z.pulse;f=z.fade;h=z.after;m=z.moved
    if e=='grid':
        for i in range(8):
            j=chr(i+97)+'4'
            q=between(t,1+i*.134,1.35+i*.134)
            g.cover(j,GLOW,q*.79)
            if q:g.text(str(i+1),center(j)[0],center(j)[1]+15,44,INK,'code','m',q)
            s='d'+str(i+1)
            k=between(t,2.26+i*.116,2.61+i*.116)
            if k:
                g.cover(s,0x1D7460,k*.94)
                g.text(str(i+1),center(s)[0],center(s)[1]+15,44,WHITE,'code','m',k)
    if e=='corner':
        g.cover('h1',WHITE,1,0xAC6916)
        g.cover('a8',WHITE,.73,0xAC6916)
    if e=='pawns':
        for r in '27':
            for i,b in enumerate('abcdefgh'):
                a=f(i*.105,.42+i*.105);g.cover(b+r,GLOW,.61*a)
    if e=='flanks':
        for i,files in enumerate(['ah','bg','cf']):
            a=f([.27,1.42,2.64][i],[.63,1.78,3.04][i])
            for j in files:
                for r in '18':g.cover(j+r,BRASS,(.29+.31*(1-f([1.42,2.64,8.][i],[1.87,3.04,8.5][i])))*a)
    if e=='royals':
        for s in ['d1','d8','e1','e8']:
            if s[0]=='d':g.cover(s,WHITE if s=='d1' else JADE,.36,GLOW)
            else:g.cover(s,GLOW,.46*(1-f(1.56,2.06)))
    if e in ('kingSteps','danger'):
        safe=legal_from(z.ch['fen'],'d4')
        for i,s in enumerate(['d5','e5','e4','e3','d3','c3','c4','c5']):
            if s not in safe:continue
            a=f(i*.109,i*.109+.33) if e=='kingSteps' else 1-.65*f(1,1.6)
            g.cover(s,0x168765,.29*a)
            g.mark(s,JADE,a)
        if e=='danger':g.cover('d5',RED,.71*f(1.24,2.01))
    if e in ('queenRay','rookRay','bishopRays'):
        origin={'queenRay':'d4','rookRay':'d4','bishopRays':'c1'}[e]
        groups=rays(z.ch['fen'],origin)
        for i,group in enumerate(groups):
            t0=.27+i*.119
            u=f(t0,t0+.88)
            last=group[-1][1]
            for r,(distance,s) in enumerate(group):
                g.cover(s,BRASS,.53*f(t0+.11*r,t0+.11*r+.38))
            g.arrow(origin,last,u,0xFFBC32,9,34,25 if last in z.men else 11)
        g.cover(origin,0xFFF1BB,.74)
    if e=='rookBlock':
        g.cover('d5',GLOW,.56)
        g.cover('d6',0xDA7445,.7)
        g.arrow('d4','d6',f(0,.82),GLOW,12,38,53)
        g.cover('d7',RED,.25*f(1.5,1.9))
    if z.sid=='bishop' and e in ('slide','bishopTake'):
        for i in range(8):
            for j in range(8):
                if (i+j)%2==1:
                    x=L+50+100*i;y=T+50+100*j
                    g.dot(x,y,4.7,INK,.32*f(.42+(8-j)*.05,.99+(8-j)*.05))
    if e=='horseLine':
        for i,j in enumerate('abcdefgh'):
            g.cover(j+'2',WAVE,.38*f(i*.11,i*.11+.31))
        g.cover('g1',BRASS,.89*f(1.42,2.01))
    if e=='pawnPath':
        g.cover('e2',GLOW,.51)
        g.cover('e3',0x18826B,.43*f(.76,1.45))
        g.arrow('e2','e3',f(.68,1.56),GLOW,10,29,13)
        for s in ('d3','f3'):
            g.cover(s,RED,.37*f(1.93,2.46))
            g.ring(s,RED,f(1.99,2.54)*.88)
    if z.id=='pawn-02' and not m:
        for j,s in enumerate(('e3','e4')):
            g.mark(s,JADE,f(.3+1.15*j,.69+1.15*j))
    if e=='pawnBlock':
        g.cover('e5',RED,.68);g.cover('e4',BRASS,.51)
    if e=='opposite' and m:
        g.arrow('d5','d6',h(.15,.65),GLOW,10,39,13)
        g.arrow('e4','e3',h(.92,1.5),GLOW,10,39,13)
    if z.sid=='check' and (m or e=='defend'):
        if e=='defend':
            # The line can never extend past the shielding bishop.
            stop='e6' if z.mp>.83 else 'e8'
            g.arrow('e1',stop,1,JADE if m else RED,10,37,37)
        else:
            g.arrow('e1','e8',h(.04,.65),RED,11,38,42)
        if e=='runKing':g.cover('f8',GLOW,.7*f(.16,.64));g.arrow('e8','f8',f(.18,.79),GLOW,10,35,11)
        if e=='eatRook':g.arrow('h1','e1',f(.17,.91),GLOW,12,34,34)
    if e in ('mateCover','mateWin','drawCover','otherEnds'):
        exits=('g8','h7','g7') if z.sid=='stalemate' else ('g8','h7')
        for i,s in enumerate(exits):
            g.cover(s,RED,.44*f(i*.39,.44+i*.39))
        if z.sid=='stalemate':
            g.cover('h8',0x2FAE90,.64,JADE)
    if e.startswith('castle'):
        if e=='castlePrep':
            for s in ('e1','h1'):g.cover(s,GLOW,.75*f(.85,1.25))
        elif e=='castleSafe':
            for i,s in enumerate(('e1','f1','g1')):
                a=f(1.87+i*.34,2.28+i*.34)
                g.cover(s,0x2BAC7A,.53*a)
                if i:g.mark(s,JADE,a)
        elif e=='castleMove':
            g.cover('f1',GLOW,.66*f(1.61,2.12))
            if z.mp<.43:g.arrow('e1','g1',f(0,.37),GLOW,11,31,21)
            if m:g.cover('h1',BRASS,.2)
    if e.startswith('enPass'):
        g.cover('d6',0x43CB91,.6)
        if e=='enPassPrep':g.mark('d6',JADE,1)
        if e=='enPassAfter':
            g.ring('d5',SEAL,.76)
            g.ring('d6',JADE,.95)
    if e=='promotion':
        for i,s in enumerate('abcdefgh'):
            g.cover(s+'8',BRASS,.67*f(.11*i,.11*i+.31))
    if e=='promotionChoice':
        for s in ('b8','a1'):g.cover(s,GLOW,.64)
    if z.sid=='game' and z.step<=2:
        for s in ('d4','d5','e4','e5'):g.cover(s,BRASS,.28*z.after())
    if z.sid=='game' and z.step in (3,4,5,6):
        g.cover('f7',RED,.29+.19*p)
def over(g,z):
    e=z.fx;t=z.t;p=z.pulse;f=z.fade;h=z.after;m=z.moved
    ring=lambda s,a=1,co=BRASS:g.ring(s,co,a*(.85+.15*p))
    aim=lambda s,b,a=1,co=BRASS:g.arrow(s,b,a,co,10,39,34)
    if e in ('kingNo','gameMate') and m:
        a=f(.27,.74) if e=='kingNo' else h(.68,1.33)
        ring('f7',a);g.no('f7',a,True)
    if e in ('bishopRay','gameFinish','gameGoal','end'):
        u=f(.04,1.16) if e not in ('end','gameGoal') else 1.
        aim('c4','f7',u,GLOW)
        ring('c4');ring('f7',u)
    if e=='corner':
        g.ring('h1',0xC78928,.94)
        g.text('h1',*blend('h1',(866,831),1),38,INK,'code','m')
        g.arrow((717,675),'h1',f(.31,.96),GLOW,11,0,41)
    if e=='royals':
        ring('d1',f(.87,1.42));ring('d8',f(2.37,3.01))
    if e=='danger':
        aim('e6','d5',f(1.74,2.34),RED);g.no('d5',f(2.29,2.68))
    if z.id=='king-04' and m:ring('e5',h(.31,.73))
    if z.id=='king-05' and m:ring('e5',h())
    if e=='rookBlock':
        g.no('d6',f(.93,1.46),True);ring('d7',f(1.6,2.16),RED)
    if e=='horseLine':ring('g1',f(2.09,2.74))
    if e in ('jump','horseTrace','jumpTake','gameKnight','gameAttack'):
        if e=='jump':a=f(1.19,3)
        elif e=='horseTrace':a=f(0,1.11)
        else:a=f(.28,1.06)
        if z.id in ('game-04','game-06') and h(.39,.82)>.95:a=0
        g.knight_angle(z.a,z.b,a,GLOW)
        if e=='horseTrace':ring('g2',f(1.1,1.56),JADE)
    if z.id=='knight-04' and m:g.knight_angle('f3','e5',h(.1,.89))
    if e=='pawnBlock':g.no('e5',f(.12,.61),True)
    if z.id=='pawn-04' and m:
        ring('d5',h(.14,.52),SEAL);aim('e4','d5',h(.51,1.11))
    if e=='defend' and m:ring('e6',h(.01,.53),JADE)
    if e in ('mateCover','mateWin','drawCover','otherEnds'):
        exits=('g8','h7','g7') if z.sid=='stalemate' else ('g8','h7')
        for i,s in enumerate(exits):g.no(s,f(i*.39,.54+i*.39))
        if not z.sid=='stalemate':
            a=f(1.85,2.56) if e=='mateCover' else 1
            aim('f6','g7',a,GLOW);ring('f6',a)
        else:ring('h8',f(1.7,2.32),JADE)
    if e=='castlePrep':
        ring('e1',f(.84,1.41));ring('h1',f(1.29,1.77))
    if e=='castleMove' and m:
        ring('g1',h(.11,.51));ring('f1',h(.34,.79))
    if e=='enPassPrep' and m:aim('e5','d6',h(.37,1.02),JADE)
    if e=='enPassAfter':
        g.no('d5',.8)
        ring('d6',1,JADE)
    if e=='promotionChoice':
        for i,s in enumerate(('b8','a1')):ring(s,f(1.57+.6*i,2.18+.6*i))
    if e=='gameBishop':
        aim('c4','f7',h(.18,1.06),GLOW);ring('f7',h(.74,1.16))
    if e=='gameKnight':
        aim('c6','e5',h(.6,1.16),GLOW);ring('e5',h(.57,1.18))
    if e in ('gameQueen','gameAttack'):
        if e=='gameQueen':
            aim('h5','f7',h(.12,.84),GLOW);aim('c4','f7',h(.61,1.38),GLOW)
        if e=='gameAttack':
            if h(.87,1.6)<.99:g.knight_angle('f6','h5',h(.04,.66),0xF66B52)
            aim('h5','f7',h(1.09,1.72),GLOW);aim('c4','f7',h(1.32,2.02),GLOW)
        ring('f7',h(1.18,1.7),RED)

