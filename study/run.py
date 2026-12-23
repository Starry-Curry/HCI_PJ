"""Offline paired experiment. Only execute this project's own trusted fixtures."""
from pathlib import Path
import argparse,csv,difflib,hashlib,json,shutil,subprocess,sys,tempfile,time,zipfile,random,os
from gate.engine import digest,binding,rules,records
from study.oracle import inspect

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"subject"
STUDY=ROOT/"study"

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False,sort_keys=True)+"\n","utf8",newline="\n")

def git(repo,*opts):
    return subprocess.run(["git","-C",str(repo),*opts],capture_output=True,check=True,timeout=40).stdout

def cases():
    with (STUDY/"manifest.csv").open(encoding="utf-8-sig") as f:return list(csv.DictReader(f))

def materialize(repo,base,head,dst):
    if git(repo,"rev-parse",head+"^").decode().strip()!=base:raise ValueError("wrong parent")
    source=git(repo,"show",head+":pipeline.py")
    previous=git(repo,"show",base+":pipeline.py")
    packer=git(repo,"show",head+":scripts/package_submission.py")
    if digest(packer)!="c8fa7f7e61b0e01b4b78cb3de1da21c11f683bd6cf7c52d5e12ef68aae1330f7":raise ValueError("unexpected packager")
    delta="".join(difflib.unified_diff(previous.decode().splitlines(True),source.decode().splitlines(True),
                fromfile="a/pipeline.py",tofile="b/pipeline.py",n=4))
    lines=[j+1 for tag,i1,i2,j1,j2 in difflib.SequenceMatcher(None,previous.splitlines(),source.splitlines()).get_opcodes()
                  if tag!="equal" for j in range(j1,j2)]
    dst.mkdir(parents=True,exist_ok=True)
    (dst/"change.diff").write_text(delta,encoding="utf8",newline="\n")
    return source,packer,lines

def capture(root,base,head,lines):
    def read(f):return json.loads(f.read_text(encoding="utf8"))
    r=read(next(root.glob("runs/*/task1_validation.json")))
    model=(root/"workspaces/self/Yushu-G1-2.glb").read_bytes()
    zpath=root/"submission/HCI_Lab2.zip"
    archive={}
    passed=False
    if zpath.exists():
        with zipfile.ZipFile(zpath) as z:
            name="HCI_Lab2/results/Yushu-G1-2.glb"
            b=z.read(name)
            status=json.loads(z.read("HCI_Lab2/SUBMISSION_STATUS.json"))
            archive={"sha":digest(b),"bytes":len(b),"count":z.namelist().count(name),"complete":status["complete"]}
            passed=status["complete"] is True
    return dict(base=base,head=head,checkout=head,changed={"pipeline.py":lines},
                file_sha=digest(model),size=len(model),manifest=read(root/"manifest.json"),
                record=r,archive=archive,legacy="pass" if passed else "block")

def job(root,base,head,material,extended,version):
    root.mkdir();(root/"scripts").mkdir()
    src,packer,lines=material
    (root/"pipeline.py").write_bytes(src)
    (root/"scripts/package_submission.py").write_bytes(packer)
    trace=[];start=time.perf_counter()
    for command in (["pipeline.py",base,head],
                    ["scripts/package_submission.py","--student-id","HCI","--report","report.md"]):
        before=time.perf_counter()
        proc=subprocess.run([sys.executable,"-I","-B","-X","utf8",*command],cwd=root,
                            capture_output=True,timeout=25)
        def redact(b):return b.decode("utf8","replace").replace(str(root),"<workspace>").replace(str(root).replace("\\","/"),"<workspace>").strip()
        trace.append(dict(command=["python","-I","-B","-X","utf8",*command],exit=proc.returncode,
                          seconds=time.perf_counter()-before,stdout=redact(proc.stdout),stderr=redact(proc.stderr)))
        if proc.returncode and not (proc.returncode==2 and b"Submission is incomplete" in proc.stderr):
            raise RuntimeError(trace[-1])
    ev=capture(root,base,head,lines)
    if proc.returncode:ev["legacy"]="block"
    t=time.perf_counter()
    findings=rules(ev,version) if extended else []
    tr=time.perf_counter()-t
    return ev,dict(log=trace,issues=findings,seconds=time.perf_counter()-start,rule_seconds=tr if extended else None,
                    verdict="block" if findings else ev["legacy"],fingerprint=binding(ev))

def run(out,subset="all",version="1.1"):
    rows=[r for r in cases() if subset in ("all",r["id"],r["split"])]
    if not rows:raise ValueError("unknown selection")
    out=out.resolve()
    out.mkdir(exist_ok=True,parents=True)
    if any((out/r["id"]).exists() for r in rows):raise FileExistsError("Use a new output directory to preserve prior runs.")
    seq=[r['id'] for r in cases()];random.Random(729).shuffle(seq)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        repo=Path(tmp)/"repo.git"
        subprocess.run(["git","clone","--quiet","--bare",str(STUDY/"cases.bundle"),str(repo)],check=True)
        for ix,r in enumerate(sorted(rows,key=lambda r:(r['split'],seq.index(r['id'])))):
            key=r["id"];folder=out/key
            head=r["head"];base=r["base"]
            mat=materialize(repo,base,head,folder)
            result={"id":key,"head":head,"base":base,"version":version,"platform":sys.platform,"python":sys.version.split()[0]}
            order="AB" if seq.index(key)%2==0 else "BA"
            result["order"]=order
            for label in order:
                path=Path(tmp)/(key+label)
                ev,result[label]=job(path,base,head,mat,label=="B",version)
            if result["A"]["fingerprint"]!=result["B"]["fingerprint"]:raise ValueError("paired inputs differ")
            write(folder/"evidence.json",ev)
            write(folder/"run.json",result)
            probe=inspect(path,base,head)
            write(folder/"contract.json",probe)
            print(key,order,result['A']['verdict'],result['B']['verdict'],probe['verdict'],flush=True)
            if probe["verdict"]!=r["expected"]:raise AssertionError((key,probe,r["expected"]))
    print("Completed",len(rows),"pairs")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--subset",default="all")
    p.add_argument("--version",choices=["1.0","1.1"],default="1.1")
    args=p.parse_args()
    run(args.out,args.subset,args.version)
