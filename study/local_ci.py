"""Run regression and integration locally, stop on first unexpected result."""
import json,os,subprocess,sys,time,hashlib
from pathlib import Path
from gate.reviewer import save
from study.run import ROOT,git
def main():
    root=ROOT/"runtime"/("ci-"+str(time.time_ns()))
    root.mkdir(parents=True)
    journal={"started_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
       "source":"local CI driver, not hosted Actions","revision":(git(ROOT,"rev-parse","HEAD").decode().strip() if (ROOT/".git").exists() else "archive:"+hashlib.sha256((ROOT/"evidence/freeze.json").read_bytes()).hexdigest()[:16]),"steps":[]}
    def run(args):
        start=time.perf_counter()
        r=subprocess.run([sys.executable,"-B","-X","utf8","-m",*args],cwd=ROOT,capture_output=True,timeout=180)
        def compact(b):
            return b.decode("utf8","replace").replace(str(ROOT),"<project>").replace(str(Path.home()),"~")
        journal["steps"].append(dict(command=["python","-B","-X","utf8","-m",*args],
          seconds=round(time.perf_counter()-start,4),exit=r.returncode,stdout=compact(r.stdout),stderr=compact(r.stderr)))
        print(" ".join(args),r.returncode,flush=True)
        if r.returncode:
            print(compact(r.stderr));raise SystemExit(r.returncode)
    try:
        run(["unittest","discover","-s","tests","-v"]);run(["study.verify"]);run(["study.audit"]);run(["study.boundaries"])
        for module in ("study.history","study.judge","study.history_judge","study.confirm"):
            run([module])
        run(["study.confirmed", "--replay", str(root.relative_to(ROOT) / "confirmation")])
        for key in ("R42","R38","R24"):
            base=str(root.relative_to(ROOT)/key)
            run(["study.reproduce","--subset",key,"--out",base,"--reviews","evidence/live/main"])
            run(["study.verify","--pair",str(Path(base)/key)])
        journal["status"]="passed"
    finally:
        journal.setdefault("status","failed")
        save(root/"local-ci.json",journal)
        print(root)
if __name__=="__main__":main()
