"""Replay real public packaging fixes. The change count is six, not the number of runs."""
import argparse, hashlib, json, os, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
from gate.reviewer import save, load
from study.verify import E, check
from study.run import ROOT

HERE=ROOT/"history"
ORIGIN="https://github.com/pypa/wheel"
SAMPLES=[
    ("W01","e47da52","重新打包时保留既有构建号","Build: 3 与文件名中的构建号一致"),
    ("W02","3f1a73a","指定新构建号后元数据重复","WHEEL 只有一个头部和一个新构建号"),
    ("W03","5846dac","文件名含逗号时读取记录","可依据 CSV 清单读取原始内容"),
    ("W04","ef6b402","归档时间早于 ZIP 支持范围","以时间戳 0 构建时仍能读回文件"),
    ("W05","4419390","多平台标签的包名","可生成并识别含两个平台标签的包"),
    ("W06","d5a1763","包名与记录目录大小写不同","能找到规范化目录里的 RECORD 并读回内容")]
ALLOWED=["LICENSE.txt","src/wheel/__init__.py","src/wheel/wheelfile.py","src/wheel/util.py",
    "src/wheel/cli/__init__.py","src/wheel/cli/pack.py","src/wheel/_setuptools_logging.py"]

def sha(b):return hashlib.sha256(b).hexdigest()
def snapshot(repo):
    def git(*args):
        return subprocess.check_output(["git","-C",str(repo),*args],timeout=20)
    def rev(spec):return git("rev-parse",spec).decode().strip()
    dest=HERE/"modules.zip"
    check(not dest.exists(),"archive already exists")
    meta={"source":ORIGIN,"tip":rev("HEAD"),"reachable_commits":int(git("rev-list","--count","HEAD")),"changes":[]}
    with zipfile.ZipFile(dest,"w") as z:
        for key,short,title,goal in SAMPLES:
            head=rev(short+"^{commit}")
            base=rev(head+"^1")
            item=dict(key=key,title=title,goal=goal,base=base,head=head,
                      date=git("show","-s","--format=%cs",head).decode().strip(),
                      url=ORIGIN+"/commit/"+head,files={})
            subprocess.run(["git","-C",str(repo),"merge-base","--is-ancestor",head,meta["tip"]],check=True)
            for side,commit in (("base",base),("head",head)):
                needed=ALLOWED[:3] if key=="W06" else ALLOWED[:5]
                if key in ("W01","W02"):needed.append(ALLOWED[5])
                if key in ("W04","W05"):needed.append(ALLOWED[6])
                files={}
                for name in needed:
                    raw=git("show",commit+":"+name)
                    info=zipfile.ZipInfo(key+"/"+side+"/"+name)
                    info.compress_type=zipfile.ZIP_DEFLATED
                    z.writestr(info,raw)
                    files[name]=sha(raw)
                item["files"][side]=files
            meta["changes"].append(item)
    meta["archive_sha256"]=sha(dest.read_bytes())
    save(HERE/"sources.json",meta)

def run():
    meta=load(HERE/"sources.json")
    zfile=HERE/"modules.zip"
    check(sha(zfile.read_bytes())==meta["archive_sha256"],"wrong source snapshot")
    results=[]
    with zipfile.ZipFile(zfile) as z,tempfile.TemporaryDirectory() as tmp:
        for src,expected in zip(meta["changes"],SAMPLES,strict=True):
            key=src["key"]
            check(key==expected[0] and src["head"].startswith(expected[1]),"case mismatch")
            for side in ["base","head"]:
                for mode in ["normal","boundary"]:
                    root=Path(tmp)/key/side/mode
                    root.mkdir(parents=True)
                    for name,h in src["files"][side].items():
                        check(name in ALLOWED,"unexpected module")
                        data=z.read(key+"/"+side+"/"+name)
                        check(sha(data)==h,"source drift")
                        (root/name).parent.mkdir(exist_ok=True,parents=True)
                        (root/name).write_bytes(data)
                    # Isolated Python 3.11 standard library plus only the pinned modules.
                    env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","TMP","TEMP","LANG","LC_ALL","PATH")}
                    start=time.perf_counter()
                    cmd=[sys.executable,"-I","-S","-B","-X","utf8",str(ROOT/"study/wheel_probe.py"),key,mode]
                    p=subprocess.run(cmd,cwd=root,capture_output=True,timeout=30,env=env)
                    if p.returncode:raise RuntimeError(p.stderr.decode("utf8","replace")[-1200:])
                    response=json.loads(p.stdout.splitlines()[-1])
                    results.append(dict(key=key,side=side,revision=src[side],mode=mode,exit=p.returncode,
                        command=["python",*cmd[1:6],"study/wheel_probe.py",key,mode],
                        elapsed=round(time.perf_counter()-start,5),**response))
                    print(key,side,mode,response["meets"],response["observation"],flush=True)
    return dict(project=meta["source"],sample_size=len(SAMPLES),count=len(results),
        source_sha256=meta["archive_sha256"],platform=sys.platform,python=sys.version.split()[0],
        rows=results,totals={side+"_"+mode:sum(r["meets"] for r in results if r["mode"]==mode and r["side"]==side)
                      for mode in ["normal","boundary"] for side in ["base","head"]})

def verify(report):
    original=load(E/"history.json")
    for value in (report,original):
        for k in ("platform","python"):value.pop(k,None)
        for r in value["rows"]:r.pop("elapsed",None)
    check(original==report,"historical probe mismatch")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--snapshot",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.snapshot:snapshot(a.snapshot)
    else:
        result=run()
        print(result["totals"])
        if a.out:save(a.out,result)
        else:verify(result)
