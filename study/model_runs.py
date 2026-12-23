"""Schedule explicit external model runs, separate from offline evidence."""
import argparse,random,threading,subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from gate.reviewer import live,load,save
from gate.engine import validate
from study.verify import E,compute,export
from study.run import cases

def main():
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=["compare","main","repeat"])
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--profile",choices=["standard","high"],default="standard")
    p.add_argument("--confirm-live",action="store_true")
    p.add_argument("--workers",type=int,choices=range(1,5),default=1)
    a=p.parse_args()
    profiles={"standard":("gpt-6.1-sol","medium"),"high":("gpt-6.2-sol","high")}
    keys=[r['id'] for r in cases()]
    output=a.run
    if output.resolve().is_relative_to(E.resolve()):p.error("Do not write to archived evidence")
    if a.stage=="compare":
        jobs=[(k,output/"compare"/pr/k,pr) for k in ("R42","R24") for pr in profiles]
    elif a.stage=="main":
        jobs=[(k,output/"main"/k,a.profile) for k in keys]
    else:
        pick=[]
        rng=random.Random(27)
        for label in ["pass","block"]:
            pick+=rng.sample([r["id"] for r in cases() if r["expected"]==label],6)
        jobs=[(k,output/f"repeat-{n}"/k,a.profile) for k in sorted(pick) for n in (2,3)]
    print(a.stage,len(jobs),"review tasks. Pilot items are development diagnostics, excluded from confirmatory reserved analysis.")
    if not a.confirm_live:return
    if a.stage!="compare":
        lock=output/"profile.json"
        config={"profile":a.profile,"model":profiles[a.profile][0],"effort":profiles[a.profile][1]}
        if lock.exists() and load(lock)!=config:raise ValueError("new run directory required for a model change")
        save(lock,config)
    guard=threading.Lock()
    remaining=84-sum(1 for _ in output.rglob("run.json"))
    def run_one(job):
        nonlocal remaining
        key,dest,pr=job
        folder=E/"frozen"/key
        if dest.exists():
            if (dest/"review.json").exists() and load(dest/"run.json")["status"]=="complete" and not validate(load(dest/"review.json"),load(folder/"evidence.json")):return
            raise RuntimeError("Existing incomplete attempt. Preserve before retry: "+str(dest))
        archived=output/"failures"/dest.relative_to(output)
        for attempt in range(1 if archived.exists() else 2):
            with guard:
                if remaining<=0:raise RuntimeError("Review budget reached")
                remaining-=1
            print("Running",key,pr,dest.parent.name,flush=True)
            try:
                live(folder,dest,*profiles[pr])
                return
            except (RuntimeError,ValueError,TimeoutError,subprocess.TimeoutExpired) as exc:
                print("Incomplete",key,type(exc).__name__,str(exc)[:90],flush=True)
                if attempt or archived.exists():raise
                archived.parent.mkdir(parents=True,exist_ok=True)
                dest.rename(archived)
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        list(pool.map(run_one,jobs))
    if a.stage=="main":export(*compute(output/"main"),output/"analysis")
    if a.stage=="repeat":
        checks={}
        for key in sorted(pick):
            trials=[load(output/f/key/"review.json")["risk"] for f in ("main","repeat-2","repeat-3")]
            checks[key]=dict(trials=trials,stable=len(set(trials))==1)
        save(output/"stability.json",dict(cases=checks,stable=sum(r["stable"] for r in checks.values()),total=12))
if __name__=="__main__":main()
