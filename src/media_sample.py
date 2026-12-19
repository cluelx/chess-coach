"""QA-only in-memory decode. Store timing, frame digests and comparison references without images."""
import hashlib,json
def sample(scratch,result,data,page):
    import av
    media=result["media"]
    source=scratch/"video-intake"/result["id"]/media["file"]
    rows=[]
    with av.open(str(source)) as container:
        stream=container.streams.video[0]
        for position in (.06,.50,.94):
            t=media["duration_s"]*position
            container.seek(int(t*1000000))
            for frame in container.decode(stream):
                if frame.time is None or frame.time<t:continue
                closest=min(data["segments"],key=lambda s:abs(s["start_s"]-frame.time))
                rows.append(dict(seconds=frame.time,frame=hashlib.sha256(frame.to_ndarray(format="rgb24").tobytes()).hexdigest(),
                    nearest=closest["start_s"],positions=len(closest["positions"])))
                break
    (page/"samples.json").write_text(json.dumps(rows),encoding="utf8")
