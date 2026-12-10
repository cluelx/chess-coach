"""Small real-Stockfish integration test. Use ONLY an isolated test server."""
import json
import os
import time
import urllib.request
from pathlib import Path

BASE=os.environ.get("COACH_TEST_URL","http://127.0.0.1:8767")
PGNS=[
    '1. e4 e5 2. Qh5 Nc6 3. Qxe5+ Nxe5 4. d4 Nc6 *',
    '1. d4 d5 2. Qd3 Nc6 3. Qe3 e5 4. Qxe5+ Nxe5 *',
    '1. c4 e5 2. Qc2 Nc6 3. Qe4 Nf6 4. Qxe5+ Nxe5 *',
]


def request(path,body=None):
    req=urllib.request.Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,
                              headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=15) as response:return json.load(response)


def wait(job_id):
    start=time.monotonic()
    while time.monotonic()-start<120:
        job=next(j for j in request("/api/coach-v1/jobs")["items"] if j["id"]==job_id)
        if job["status"] in ("failed","cancelled","interrupted"):raise AssertionError(job)
        if job["status"]=="completed":return job
        time.sleep(.4)
    request("/api/coach-v1/jobs/"+job_id+"/cancel",{})
    raise TimeoutError("历史分析超时，已请求取消")


def main():
    text='\n\n'.join('[Event "Profile fixture"]\n\n'+p for p in PGNS)
    imported=request("/api/coach-v1/history/import",{"pgn":text,"player":"white","confirmed":True})
    assert not imported["errors"],imported
    ids=imported["game_ids"]
    job=request("/api/coach-v1/history/analyse",{"game_ids":ids,"depth":10,"confirmed":True})
    done=wait(job["id"])
    profile=request("/api/coach-v1/profile")
    opening=next(m for m in profile["metrics"] if m["name"]=="opening")
    assert opening["status"]=="candidate" and opening["affected_games"]>=3,opening
    assert all(e["game_id"] and e["position_id"] and e["fen"] for e in opening["evidence"])
    duplicate=request("/api/coach-v1/history/import",{"pgn":text,"player":"white","confirmed":True})
    assert duplicate["imported"]==0 and duplicate["duplicates"]==3
    again=request("/api/coach-v1/history/analyse",{"game_ids":ids,"depth":10,"confirmed":True})
    skipped=wait(again["id"])
    assert len(skipped["result"]["skipped"])==3
    assert next(m for m in request("/api/coach-v1/profile")["metrics"] if m["name"]=="opening")["samples"]==opening["samples"]
    positions=request("/api/coach-v1/history/search",{"fen":opening["evidence"][0]["fen"],"phase":"opening","limit":5})
    assert positions["items"][0]["score_components"]["exact"]==10
    output={"job":done,"opening_metric":opening,"duplicate":duplicate,"incremental_job":skipped,"similar_positions":positions}
    Path('.tmp/personal-api-result.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
    print('PASS real multi-game import, depth-10 analysis, traceable repeated weakness, dedup, incremental skip and Top-5 retrieval')


if __name__=='__main__':main()
