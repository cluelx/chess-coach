"""Download the public bilingual Kokoro-82M-v1.1 zh export, under a temporary cache, never the application."""
from pathlib import Path
from hashlib import sha256
import tarfile, tempfile, sys, requests, os, shutil

BASE=Path(os.getenv('CHESS_LESSON_CACHE') or Path(tempfile.gettempdir())/'chess-first-game-v1')
MODEL=BASE/'kokoro-multi-lang-v1_1'
URL='https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_1.tar.bz2'
# Digests of files from csukuangfj/kokoro-multi-lang-v1_1 @423bfb9ccd6a66115a76602a9630ffea265ae176.
CHECKS={
    'model.onnx':'99db0bc8fd0c5033d249fe922db16768b71b4a6b26cfd93d206fbf66c76efb5f',
    'voices.bin':'e64a5a581d8c2a350d848f51c3121657cd83aa07ed6109172177345874a7244c',
    'lexicon-zh.txt':'fea060803db3e59193987f1a3436f56917bda09f3b3595b6588e46ae60cebf93',
    'lexicon-us-en.txt':'7daaab53a181be9885b853a8582bf1838186317e5dadacbcef9c426d6fa0da14',
}
def digest(file):
    h=sha256()
    with file.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''): h.update(b)
    return h.hexdigest()
def validate():
    for k,v in CHECKS.items():
        if not (MODEL/k).is_file() or digest(MODEL/k)!=v: return False
    return (MODEL/'tokens.txt').is_file()
def ensure():
    if validate(): return MODEL
    BASE.mkdir(parents=True,exist_ok=True)
    archive=BASE/'kokoro-multi-lang-v1_1.tar.bz2'
    if not archive.exists() or archive.stat().st_size != 364855331:
        partial=archive.with_suffix('.part')
        with requests.get(URL,stream=True,timeout=(12,90)) as res:
            res.raise_for_status()
            if not res.url.startswith('https://'): raise ValueError('not HTTPS')
            with partial.open('wb') as out:
                for b in res.iter_content(chunk_size=1024*256):
                    if out.tell()+len(b)>364855331: raise ValueError('unexpected size')
                    out.write(b)
        if partial.stat().st_size!=364855331: raise ValueError('truncated model')
        partial.replace(archive)
    if digest(archive)!='b78e1ac42b852e839cceaafbe88f66806bf5860992d1d7b9a3f2ad1198427aed': raise ValueError('unexpected archive hash')
    with tarfile.open(archive,'r:bz2') as tf:
        for item in tf:
            fp=Path(item.name)
            if not item.isfile() or len(fp.parts)<2 or fp.parts[0]!=MODEL.name: continue
            if (fp.parts[1] not in ('tokens.txt','LICENSE','README.md','espeak-ng-data',*CHECKS)): continue
            if not ((BASE/fp).resolve().is_relative_to(MODEL.resolve())): raise ValueError('unsafe path')
            tf.extract(item,BASE,filter='data')
    if not validate(): raise ValueError('unexpected voice files, please compare digests')
    return MODEL
if __name__=='__main__':
    print(ensure())
