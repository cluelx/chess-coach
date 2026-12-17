"""Export a small, secret-free evidence supplement. Never archive profiles, logs or DBs."""
import argparse, hashlib, json, zipfile
from pathlib import Path

def build(root, revision, target):
    root = root.resolve(strict=True)
    gate = root / "gates" / revision
    app = json.loads((gate / "package.json").read_text(encoding="utf-8-sig"))
    if app["commit"] != revision or not (gate / "regression.json").is_file():
        raise ValueError("No matching tested package")
    if target.exists():
        raise FileExistsError(target)
    receipt = {"runtime_commit": revision, "software_version": app["version"], "software_sha256": app["sha256"],
               "software_bytes": app["bytes"], "stages": {}, "model": {}, "screenshots": []}
    for key in ("build", "regression", "new-source", "new-desktop", "source", "desktop"):
        g = json.loads((gate / (key + ".json")).read_text(encoding="utf-8-sig"))
        receipt["stages"][key] = {"state": g["state"], "steps": g["steps"]}
    for kind in ("source", "desktop"):
        g = json.loads((root/"evidence"/("live-deepseek-"+kind+"-intents.json")).read_text(encoding="utf-8-sig"))
        receipt["model"][kind] = {"model": g["model"], "cases": [{k: c.get(k) for k in ("id","deltas","elapsedMs","terminal","errorCode")} for c in g["cases"]]}
    def evidence(stem):
        return json.loads((root/"evidence"/(stem+".json")).read_text(encoding="utf-8-sig"))
    reg=evidence("regression-main")
    receipt["regression"]={kind: {"exit":reg[kind]["status"],"summary":[v for v in reg[kind]["summary"] if any(x in v for x in ("passed","SKIPPED","pass ","fail ","skipped "))]} for kind in ("pytest","node")}
    receipt["sidecars"]=evidence("sidecar-smoke")
    receipt["shipped_files"]=evidence("shipped-file-parity")
    receipt["public_materials"]=evidence("public-material-check")
    receipt["platforms"]={}
    for s in ("source","desktop"):
        suffix="-electron" if s=="desktop" else ""
        media=evidence("media"+suffix)
        receipt["platforms"][s]={
          "broad":evidence("run-selection-"+s),
          "personas":evidence("personas-"+s),
          "cross_day":evidence("calendar-"+s),
          "restart":evidence("restart-learning-"+s),
          "migration":evidence("historical-upgrade-"+s),
          "video":{"passed":media["pass"],"checks":len(media["checks"]),
          "jobs":[{k:j.get(k) for k in ("label","status","nodes","trees","pending")} for j in media["metrics"]["jobs"]]}}
    photos = []
    for group in ("experience", "experience-desktop"):
        photos += [(group, n) for n in ("entry", "restored-lesson", "mixed-plan", "black-playing", "course-return", "versions")]
    photos += [("personas", k + "-" + s) for k in ("beginner","learner","experienced") for s in ("source","desktop")]
    for g in ("after/1440x900-light","after/1440x900-dark","after-electron/default-light","after-electron/default-dark"):
        photos += [(g, n) for n in ("home","agent","first-game")]
    photos += [("flows/media","tutorial-seek-dark"),("flows/media-electron","tutorial-favorite-dark")]
    for g in ("p0","p0-desktop"):
        photos += [(g, n) for n in ("decisions-hidden","decisions-reveal")]
    if not all((root / "screenshots" / g / (n + ".png")).is_file() for g,n in photos):
        raise ValueError("Required synthetic screenshots missing")
    target.parent.mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for g,n in photos:
            path = (root / "screenshots" / g / (n + ".png")).resolve(strict=True)
            path.relative_to(root / "screenshots")
            name = "screenshots/" + g + "/" + n + ".png"
            z.write(path,name)
            receipt["screenshots"].append(name)
        for sheet in ("visual-final.png","visual-learning.png"):
            if (root/sheet).is_file():
                z.write(root/sheet,sheet)
        z.writestr("evidence.json",json.dumps(receipt,ensure_ascii=False,indent=2))
    with zipfile.ZipFile(target) as z:
        if z.testzip() is not None:
            raise OSError("Evidence ZIP CRC error")
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    Path(str(target)+".sha256").write_text(digest+"  "+target.name+"\n",encoding="ascii")
    print(len(photos), "synthetic screenshots;", target.stat().st_size, "bytes;", digest)

if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("report_root",type=Path)
    a.add_argument("tested_revision")
    a.add_argument("out_zip",type=Path)
    p = a.parse_args()
    build(p.report_root,p.tested_revision,p.out_zip)
