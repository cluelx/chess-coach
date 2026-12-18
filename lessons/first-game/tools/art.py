"""Draw a complete original set of pieces in a 100-unit artboard. Same SVGs in both products."""
from course import REPO
FOLDER=REPO/'web'/'first-game'/'pieces'
def piece(name):
    w=name[0]=='w'; kind=name[1]
    ink='#122D32'
    dark='#263F44'
    white='#FFFCF2'
    gold='#DBA248' if w else '#F5C46C'
    incision='#354F52' if w else '#F8EDD0'
    shade='#CFC8AF' if w else '#122A31'
    shine='#FFFFFF' if w else '#658088'
    body=white if w else dark
    start='#FFFDF3' if w else '#415F63'
    edge=ink if w else '#0D2429'
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100"><defs><linearGradient id="face" x1="0%" y1="0%" x2="85%" y2="62%"><stop offset="0" stop-color="{start}"/><stop offset="1" stop-color="{body}"/></linearGradient></defs>',
    f'<g stroke="{edge}" stroke-width="3.3" stroke-linecap="round" stroke-linejoin="round" fill="url(#face)">']
    def path(d,f=None,s=None,sw=None):
        a=f' fill="{f}"' if f else ''
        a+=f' stroke="{s}"' if s else ''
        a+=f' stroke-width="{sw}"' if sw else ''
        out.append(f'<path d="{d}"{a}/>')
    def disk(x,y,r,f=None,stroke=None,sw=3):
        out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f or "url(#face)"}" stroke="{stroke or edge}" stroke-width="{sw}"/>')
    def line(d,c=None,s=2.6):path(d,'none',c or incision,s)
    def shadow(d):path(d,shade,'none')
    def base(x=18,y=75):
        path(f'M{x+10} {y} Q{x+1} {y+1} {x} 84 L{x-2} 89 Q{x-2} 92 {x+2} 92 H{98-x} Q{102-x} 92 {102-x} 89 L{100-x} 84 Q{99-x} {y+1} {90-x} {y} Z')
        path(f'M{x+2} 86 H{98-x} L{100-x} 90 H{x} Z',shade,'none')
        line(f'M{x+4} 85.6 H{96-x}',incision,2)
        line(f'M{x+9} {y+5} H{91-x}',gold,2.4)
    def collar(x,y):
        path(f'M{x} {y} Q{x-6} {y+3.5} {x} {y+7} H{100-x} Q{106-x} {y+3.5} {100-x} {y} Z')
        line(f'M{x+2} {y+3.5} H{98-x}',gold,2)
    if kind=='P':
        path('M41 45 C41 59 35 67 29 71 Q23 74 27 79 H73 Q77 74 71 71 C65 67 59 59 59 45 Z')
        shadow('M56 52 Q63 66 70 74 H59 Q55 66 56 52Z')
        disk(50,35,16.8)
        line('M39 35 Q40 26 49 25',shine,3.6)
        collar(36,48);base(23,76)
    elif kind=='R':
        path('M23 15 H35 V25 H44 V15 H56 V25 H65 V15 H77 V37 L68 45 L69 67 Q70 72 74 76 H26 Q30 72 31 67 L32 45 L23 37 Z')
        shadow('M60 44 L66 44 L68 71 H60Z')
        line('M24.5 36H75.5 M33 45H67 M33 68H67')
        line('M38 50V62',shine,3.3)
        line('M33 40.5H67',gold,2)
        base(17,74)
    elif kind=='B':
        path('M40 50 C40 63 34 70 27 75 H73 C66 70 60 63 60 50Z')
        shadow('M55 58 Q56 70 62 74 H69 Q63 70 60 58 Z')
        path('M50 15 C43 23 30 33 31 41 Q32 51 40 54 H60 Q69 50 69 41 C69 33 57 23 50 15 Z')
        disk(50,12.5,4.5,gold,edge,2.6)
        line('M61.5 28L48 43',incision,4.6)
        line('M39 42Q38 38 45 31',shine,3)
        collar(34,52);base(18,74)
    elif kind=='N':
        path('M24 76 C27 65 39 60 45 49 L38 52 L30 59 C25 64 17 58 17 52 L22 42 L32 28 L32 16 L42 21 L50 11 L52 21 Q71 25 77 44 Q81 55 75 75 Z')
        shadow('M55 25 Q74 33 76 45 Q79 58 73 73 H65 Q70 38 55 25Z')
        line('M54 26 Q68 38 63 51 Q61 59 54 65',incision,2.7)
        line('M60 26Q65 26 70 32M67 37L74 39M68 46L76 49',incision,1.9)
        line('M31 36L39 33',incision,3)
        disk(35,37,1.7,incision,'none',1)
        line('M23 50L24 48M21 55Q26 57 31 53',incision,2.2)
        line('M30 71Q44 68 49 53',gold,2.2)
        base(17,74)
    elif kind=='Q':
        path('M33 45 L17 23 L38 36 L34 16 L47 31 L50 13 L54 31 L66 16 L62 36 L83 23 L67 45 L62 53 Q60 65 71 75 H29 Q40 65 38 53 Z')
        shadow('M56 53H61Q59 66 67 73H59Q55 65 56 53Z')
        for x,y in [(17,22),(33,14),(50,10),(67,14),(83,22)]:
            disk(x,y,4.5,gold,edge,2.7)
        line('M34 44 Q50 38 66 44',incision)
        line('M43 59L40 68',shine,3)
        collar(34,47);base(15,74)
    elif kind=='K':
        path('M46 28 V19 H39 V12 H46 V5 H54 V12 H61 V19 H54 V28 Z',gold)
        path('M36 51 C25 45 18 31 24 26 Q31 19 43 29 L50 35 L57 29 Q69 19 76 26 C82 31 75 45 64 51 L62 57 Q61 65 73 75 H27 Q39 65 38 57Z')
        shadow('M56 56H61Q59 66 68 73H59Z')
        line('M50 34V46 M34 46Q50 40 66 46',incision,2.5)
        line('M30 32Q32 30 37 33',shine,3.3)
        collar(33,50);base(15,74)
    else:raise ValueError(name)
    out.append('</g></svg>')
    return ''.join(out)
if __name__=='__main__':
    FOLDER.mkdir(parents=True,exist_ok=True)
    for color in 'wb':
        for kind in 'KQRBNP':
            (FOLDER/(color+kind+'.svg')).write_text(piece(color+kind)+'\n',encoding='utf8',newline='\n')
    print('12 original SVG pieces')

