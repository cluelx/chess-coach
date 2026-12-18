"""Check both inclusion and exclusion against the desktop distribution contract. No file writes outside the specified QA receipt."""
import argparse,hashlib,json,subprocess
from pathlib import Path

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('app',type=Path);parser.add_argument('receipt',type=Path);parser.add_argument('--source-root',type=Path)
    opts=parser.parse_args();root=(opts.source_root or Path(__file__).resolve().parents[2]).resolve();web=root/'web'
    frozen=opts.app.resolve()/'resources'/'backend'/'_internal'/'web'
    assert frozen.is_dir() and opts.receipt.resolve().parent.is_dir()
    source={x.relative_to(web).as_posix():x for x in web.rglob('*') if x.is_file()}
    shipped={x.relative_to(frozen).as_posix():x for x in frozen.rglob('*') if x.is_file()}
    # Same explicit contract stated in the PyInstaller spec: third-party legacy
    # tutorials and a temporary vendor script are NOT distributable web resources.
    excluded=[k for k in source if k.startswith('tutorials/') or k=='vendor/tmp.js' or '__pycache__' in Path(k).parts]
    allowed=set(source)-set(excluded);hashes=[]
    digest=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
    for k in sorted(allowed&set(shipped)):
        a=digest(source[k]);b=digest(shipped[k]);hashes.append(dict(file=k,sha256=a,match=a==b))
    skipped=sorted(allowed-set(shipped));extra=sorted(set(shipped)-allowed)
    passing=not skipped and not extra and all(e['match'] for e in hashes)
    receipt=dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),
        source_files=len(source),distributed_files=len(shipped),matched=sum(x['match'] for x in hashes),pass_check=passing,
        absent_required_files=skipped,unexpected_shipped_files=extra,source_only_by_policy=sorted(excluded),files=hashes)
    opts.receipt.write_text(json.dumps(receipt,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('Web assets:',len(source),'source /',len(allowed),'required /',len(shipped),'packaged /',receipt['matched'],'identical;',len(excluded),'source-only by license/resource policy')
    return 0 if passing else 1
if __name__=='__main__':raise SystemExit(main())
