"""Evidence register with per-lesson mappings; never treat access as a permission to distribute."""
from publish_catalog import *
common={'rules':('FIDE Laws of Chess, in force since 1 January 2023','FIDE','https://handbook.fide.com/chapter/e012023','Arts 3, 5 and 9: legal moves, game endings and the history required for automatic/claim-based draws. Rules restated, official text not copied.'),
'openings':('chess-openings.tsv catalogue','Lichess contributors','https://github.com/lichess-org/chess-openings','ECO names and opening move order; CC0 database, not a source for strategic judgements.'),
'puzzle':('Lichess open database / puzzles','Lichess','https://database.lichess.org/','CC0 puzzle data. Initial listed move is the opponent setup, not the solver’s answer. Uses existing shipped puzzle seed; no full DB downloaded.'),
'london-cn':('伦敦体系中文候选及历史全片识谱记录','experiments/video_screening_v2','experiments/video_screening_v2/LONDON_RESULT.md','6 candidates / 18 frames / 7 windows / 3 candidates tested / 88 nodes, 11 trees, 63 observed moves. Directly observed d4 around 66.8 s and Qb3 around 123.9 s in separate evidence-bearing graph nodes. Not a single verified continuous game; no teacher-voice claims.'),
'london-en':('Queen’s Pawn Game: London System','Lichess','https://lichess.org/opening/Queens_Pawn_Game_London_System','Verified name/structural motif; independent d4,d5,Bf4 demonstration.'),
'london-study':('The London System: Complete Guide for White','public Lichess study','https://lichess.org/study/9vXwwRbP','Independent English candidate; do not attribute the Qb6 line or its textual interpretation to the study. No broadcast/media imported.'),
'italian-cn':('意大利开局走法：新手怎么下，怎么防煎肝攻击','纸上谈兵','https://papergenerals.com/zh/openings/chess/italian-game','3.Bc4; c4–f7 diagonal and alternatives …Bc5 / …Nf6. Facts only, no copied wording.'),
'italian-en':('Italian Game','Lichess','https://lichess.org/opening/Italian_Game','Original opening identity confirmed; own choices, tactical refutation and comments.'),
'caro-en':('Caro-Kann Defense — Exchange Variation','IM Siegfried Baumegger / Modern Chess','https://www.modern-chess.com/opening/caro-kann-defense-exchange-variation/','Public discussion of the exchange pawn structure; source material not distributed.'),
'caro-cn':('卡罗康防御交换变例新手入门','ChessLab Academy','https://chesslab.academy/zh-hans/kaiju/caro-kann-jiaohuan/xinshou-rumen/','Chinese naming and exchange study comparator. No teaching text or imagery imported.'),
'caro-general':('Caro-Kann Defense','Lichess','https://lichess.org/opening/Caro-Kann_Defense','Verify 1.e4 c6. Custom advance and exchange branches; engine checks in qa/logic.json.'),
'voice':('Kokoro-82M-v1.1-zh','hexgrad','https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh','Apache-2.0 weights; card reports permission for professional Chinese data. Synthetic narration, speaker 76, no voice clone or identity claim.'),
'voice-conv':('Kokoro multilang v1.1 conversion','sherpa-onnx','https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html','Offline 103-speaker v1.1 archive. Do not reuse the v1.0 speaker-name mapping for this voice. Do not distribute model archive.'),
'fonts':('Windows Font redistribution FAQ','Microsoft Typography','https://learn.microsoft.com/en-us/typography/fonts/font-faq','Raster captions in videos treated as graphical output, not redistribution of fonts. No TTF/OTF/TTC embedded in site or videos.'),
'art':('First Game original artwork + musical synthesis','Chess Coach','lessons/first-game/tools/art.py','Project-original SVG and procedurally generated board, music and foley. Source palette/score; no Bilibili image, external audio sample or scanned book.')}
openingNotes={'london':'从历史抽帧和候选图识别“固定布阵是否仍合理”这一研究问题。历史实验 88 节点/11 树，各树间有回退、独例和条件性重接；仅用于选题和核对单点，不拼接。用本地原始 PGN 对照 64.8–66.8 秒和 123.9 秒，未听源片音频，不声称原作者这样解释。正式变化从初始局面重新推演，用 …Qb6/b2 对比 …e6，网页另加双马已出的新题。','italian':'比较官网开局命名与中英文教学页后，影片选 …Bc5、…Nf6 和无援 Bxf7+。不照搬煎肝长变：学生会误把白象攻击 f7 等同于必须吃。公开着法已足够复核，没有再下载/识别教学影片；网页新局面考 e4 的保护。','caro':'影片从黑方辨认兵源：推进时先出象与 …c5 挑战兵链；交换时 c 兵回吃，特别对比直接 4.c4。未选大段卡尔斯巴德少数兵进攻，它不是本课目标。公开棋谱与公开中英文结构说明足够，无需全片识谱。网页的转移局面已多出两匹马。'}
def run():
    data=js(WEB/'courses.json')
    for d in data:
        id=d['id'];keys=['rules'];keys+=['openings'] if d['group']=='开局' else [];keys+=['puzzle'] if d.get('relatedPuzzle') else []
        keys+=dict(london=['london-cn','london-en','london-study'],italian=['italian-cn','italian-en'],caro=['caro-general','caro-en','caro-cn']).get(id,[])
        if d['num']:keys+=['art','voice','voice-conv','fonts']
        out=ROOT/'out'/id;dump(out/'sources.json',{'checked':'2026-12-18','sources':[dict(title=common[k][0],author=common[k][1],urlOrLocalPath=common[k][2],contribution=common[k][3]) for k in keys],'puzzle':d.get('relatedPuzzle'),'originalWork':'讲解、问题、分镜、制作均为本项目原创。教学摆例没有实战背景；数据库习题不捏造棋手或比赛。','unresolved':'未经真实学员测评。静态局面有效不等于存在已复原的实际对局历史。'})
        x=d['exercise'];example=d['scenes'][0];design='# '+d['title']+'\n\n## 设计卡\n\n水平：'+d['difficulty']+'。前置：'+d['pre']+'。\n\n可观察目标：'+d['goal']+'\n\n核心问题：'+d['title']+'\n\n示范：'+example['rows'][0]['text']+'\n\n对照/边界：'+(d['scenes'][-1]['rows'][-1]['text'])+'\n\n换题再试：'+x['question']+'\n\n参考：'+' / '.join(x['answers'])+'。'+x['feedback']+'\n\n原始证据、使用条件和本项目推断见 sources.json。'
        if id in openingNotes:design+='\n\n## 开局研究决策\n\n'+openingNotes[id]
        txt(out/'research.md',design)
if __name__=='__main__':run()
