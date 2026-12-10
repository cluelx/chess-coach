"""HTTP integration checks against a running LOCAL test server; no review writes."""
import argparse
import json
from pathlib import Path
import urllib.request
import urllib.error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8767")
    parser.add_argument("--output", type=Path, default=Path("data/benchmarks/coach-api-result.json"))
    args = parser.parse_args()
    body = {"fen": "4k3/8/8/8/8/8/4q3/4R1K1 w - - 0 1", "recommended": "e1e2", "played": "g1h1", "depth": 10, "reply_counts": [1, 1]}
    def post(path, payload, expected=200):
        request = urllib.request.Request(args.base + path, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                code, result = response.status, json.load(response)
        except urllib.error.HTTPError as exc:
            code, result = exc.code, json.load(exc)
        assert code == expected, (path, code, result)
        return result

    for payload, code in [({**body, "reply_counts": [0, 9]}, 400), ({**body, "depth": 20}, 422),
                          ({**body, "played": "e1e8"}, 400), ({**body, "fen": "invalid"}, 400),
                          ({**body, "initial": body["fen"], "history": ["e1e2"]}, 400)]:
        post("/api/analysis/explain-move", payload, code)
    post("/api/analysis/concept-stability", {**body, "depths": [10], "reply_profiles": [[1, 1]]}, 400)
    print("PASS input validation: six invalid requests rejected", flush=True)
    result = post("/api/analysis/explain-move", body)
    assert result["quality"]["evaluated"] == 30, result["quality"]
    assert len(result["coach"]["overview"]) == 7
    assert len(result["coach"]["concepts"]) == 30
    assert all(not c["moves"][s]["future"]["is_probability"] for c in result["coach"]["concepts"] for s in ("positive", "negative"))
    assert [e["san"][0] for e in result["coach"]["evidence"] if e["group"] == "main"] == ["Rxe2+", "Kh1"]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PASS real explanation: 30 rules, 7 features, distinct replay roles", flush=True)
    same = post("/api/analysis/explain-move", {**body, "played": body["recommended"]})
    assert same["same_move"] and "无需判断两手优劣" in same["coach"]["summary"]["text"]
    print("PASS same move: legal analysis without a superiority claim", flush=True)
    single = post("/api/analysis/decode-position", {"initial": body["fen"], "history": [], "candidate": "Rxe2+", "depth": 10, "reply_counts": [1, 1]})
    assert single["analysis"]["coach"]["schema_version"]
    print("PASS single-position Decode returns coach schema", flush=True)


if __name__ == "__main__":
    main()
