"""Reproducible local engine benchmark against the saved pre-change Git baseline.

Measures actual searches, wall/CPU time and sampled process-tree RSS. Decode
concept evaluation is excluded from both sides; it performs no new engine work.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import types

import chess
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['CHESS_ENGINE_HASH'] = '96'
os.environ['CHESS_COACH_DB_PATH'] = str(ROOT / '.tmp/benchmark-analysis.db')
from src import engine_service as service


def measured(function):
    process = psutil.Process()
    samples, cpu_by_pid = [], {}
    done = threading.Event()
    def sample():
        while not done.wait(.015):
            rss = 0
            for p in [process, *process.children(recursive=True)]:
                try:
                    rss += p.memory_info().rss
                    t = p.cpu_times();cpu_by_pid[p.pid] = t.user + t.system
                except psutil.Error: pass
            samples.append(rss)
    initial_cpu = process.cpu_times();initial_cpu = initial_cpu.user + initial_cpu.system
    thread = threading.Thread(target=sample);thread.start();start = time.perf_counter()
    try: count = function()
    finally: done.set();thread.join()
    return {'searches':count,'wall_seconds':round(time.perf_counter()-start,3),
            'cpu_seconds_sampled':round(sum(cpu_by_pid.values())-initial_cpu,3),
            'peak_process_tree_rss_mb':round(max(samples,default=0)/1024**2,1)}


def main():
    source = subprocess.check_output(['git','show','0ec8045:src/engine.py'],cwd=ROOT).decode('utf8')
    old = types.ModuleType('src.baseline_engine');old.__file__ = str(ROOT/'src/engine.py');old.__package__='src'
    exec(compile(source,old.__file__,'exec'),old.__dict__)
    root = chess.Board()
    for move in ['e2e4','e7e5','g1f3','b8c6']:root.push_uci(move)
    initial = root.fen(); moves=['f1c4','a7a6']
    fens=[initial];probe=root.copy()
    for uci in moves:probe.push_uci(uci);fens.append(probe.fen())
    def before(depth, comparison_depth):
        eng=old._get();count=0; original=eng.analyse
        def wrapped(*a,**k):
            nonlocal count
            count+=1;return original(*a,**k)
        eng.analyse=wrapped
        try:
            old.analyse_positions(fens,depth=depth)
            old.comparison_positions(initial,'f1b5','f1c4',depth=comparison_depth,reply_counts=(1,1))
            return count
        finally:old.shutdown()
    def after(depth):
        r=service.analyse_game(initial,moves,depth=depth,use_cache=False)
        assert r['status']=='ok',r
        return r['metadata']['searches']
    result={'fixture':{'initial':initial,'moves':moves,'comparison':['Bb5','Bc4'],
        'threads':1,'hash_mb':96,'concurrency':1,'baseline':'0ec8045','analysis_version':service.ANALYSIS_VERSION,'classifier_version':service.CLASSIFIER_VERSION,'warm_cache':False,
        'note':'Small controlled fixture; legacy pair uses minimal 1x1 branches. Concept runtime excluded.'},
        'equal_depth_10':{'before':measured(lambda:before(10,10)),'after':measured(lambda:after(10))},
        'default_budgets':{'before_review16_comparison19':measured(lambda:before(16,19)),
                           'after_review20':measured(lambda:after(20))}}
    output=ROOT/'bench/legacy/analysis-overhaul-performance.json';output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
