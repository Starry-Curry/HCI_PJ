"""Recompute decisions from primary evidence. Do not infer model calls from offline notes."""
import argparse,csv, json, sys,statistics,zipfile,hashlib
from collections import Counter
from pathlib import Path
from gate.engine import records,validate,digest,binding,rules
from gate.reviewer import load,save
from study.run import ROOT,cases

E=ROOT/"evidence"

def check(cond,message):
    if not cond:raise ValueError(message)

def verify_pair(folder):
    key=folder.name
    r=next(r for r in cases() if r['id']==key)
    ev=load(folder/"evidence.json"); log=load(folder/"run.json"); labels=load(folder/"contract.json")
    check(r["head"]==ev["head"]==log["head"] and r["base"]==ev["base"]==log["base"],key+" commit")
    check(log["A"]["fingerprint"]==log["B"]["fingerprint"]==binding(ev),key+" binding")
    check(log["A"]["verdict"]==ev["legacy"] and log["A"]["log"][-1]["exit"]==(0 if ev["legacy"]=="pass" else 2),key+" baseline")
    check(all(log[g]["seconds"]>0 and len(log[g]["log"])==2 for g in ("A","B")),key+" missing measurements")
    check(labels["verdict"]==r["expected"]==("block" if labels["failures"] else "pass"),key+" behavioral contract")
    derived=records(ev,None,log["version"])
    check(derived["B"]==log["B"]["verdict"] and derived["violations"]==log["B"]["issues"],key+" rule drift")
    return r,ev,log,labels

def rate(n,d):return None if not d else n/d
def metrics(rows,group):
    cnt=Counter((r["expected"],r[group]) for r in rows)
    fn=cnt["block","pass"];tp=cnt["block","block"]+cnt["block","review"]
    tn=cnt["pass","pass"];fp=cnt["pass","block"]+cnt["pass","review"]
    n=sum(cnt.values());wait=sum(r[group]=="review" for r in rows)
    return dict(n=n,TP=tp,TN=tn,FP=fp,FN=fn,miss=rate(fn,fn+tp),false_stop=rate(fp,fp+tn),
                passed=tn+fn,blocked=n-tn-fn-wait,reviews=wait,review_rate=rate(wait,n),
                median_seconds=statistics.median(r[group+"_seconds"] for r in rows)
                     if group in ("A","B") else None)

def verify_frozen():
    frozen=load(E/"freeze.json")
    for k,v in frozen["sha256"].items():
        raw=(ROOT/k).read_bytes()
        if k=="study/manifest.csv":raw=raw.replace(b"\r\n",b"\n").replace(b"\n",b"\r\n")
        check(digest(raw)==v,k+" changed since rules-v1.1")
    items=cases()
    check(len(items)==len({x['head'] for x in items})==len({x['id'] for x in items})==48,"not 48 changes")
    check(Counter((i["split"],i["expected"]) for i in items)==
          Counter({("dev","pass"):16,("dev","block"):16,("reserved","pass"):8,("reserved","block"):8}),"split mismatch")
    for p in sorted((E/"paired").glob("R*")):
        r,ev,log,lab=verify_pair(p);check(r["split"]=="dev" and log["version"]=="1.0","calibration split")
    check(len(list((E/"paired").glob("R*")))==32,"calibration cases")
    return frozen

def compute(reviewdir=None, *, run_root=None):
    verify_frozen()
    if reviewdir is None:reviewdir=E/"live/main"
    if run_root is None:run_root=E/"frozen"
    rows=[]; interactive=reviewdir.resolve()==(E/"session").resolve()
    for r in cases():
        key=r["id"]
        folder=run_root/key
        _,ev,log,labels=verify_pair(folder)
        check(log["version"]=="1.1",key+" version")
        review=load(reviewdir/key/"review.json")
        check(not validate(review,ev),key+" invalid review")
        check(review["source"]==("interactive-unblinded" if interactive else "live"),key+" source")
        if not interactive:
            info=load(reviewdir/key/"run.json")
            check(info["status"]=="complete" and info["evidence"]==binding(ev) and info.get("usage"),key+" missing usage")
            check(info["head"]==ev["head"] and info["exit_code"]==0 and info["seconds"]>0,key+" bad model log")
        d=records(ev,review)
        rows.append(dict(**r,order=log["order"],**{g:d[g] for g in "ABCD"},
          A_seconds=log["A"]["seconds"],B_seconds=log["B"]["seconds"],
          rule_seconds=log["B"]["rule_seconds"],checks=labels["checks"],
          model_seconds=None if interactive else info["seconds"],
          review_status="pending" if d["D"]=="review" else "not_requested",
          model=None if interactive else info["model_requested"],
          rule_hits=" | ".join(e["code"] for e in d["violations"]),source=review["source"],
          risk=review["risk"],file=review["file"],line=review["line"],reason=review["reason"],action=review["action"]))
    results={"source":rows[0]["source"],"behavior_probes":sum(r["checks"] for r in rows),
             "elapsed_delta_median":statistics.median(r['B_seconds']-r['A_seconds'] for r in rows),
             "order":dict(Counter(r["order"] for r in rows))}
    for split in ("all","dev","reserved"):
        subset=[r for r in rows if split=="all" or r['split']==split]
        results[split]={g:metrics(subset,g) for g in "ABCD"}
        if not interactive:
            for group,base in [("C","A"),("D","B")]:
                results[split][group]["median_component_sum_seconds"]=statistics.median(
                    r[base+"_seconds"]+r["model_seconds"] for r in subset)
    results["missed_by_B"]=[r["id"] for r in rows if r["expected"]=="block" and r["B"]=="pass"]
    results["missed_by_D"]=[r["id"] for r in rows if r["expected"]=="block" and r["D"]=="pass"]
    results["false_stops_D"]=[r["id"] for r in rows if r["expected"]=="pass" and r["D"]!="pass"]
    return rows,results

def export(rows,results,out):
    out.mkdir(parents=True,exist_ok=True)
    save(out/"metrics.json",results)
    with (out/"pairs.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");w.writeheader();w.writerows(rows)
    print("saved",out)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--pair",type=Path)
    p.add_argument("--live",type=Path);p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.pair:
        r,ev,log,_=verify_pair(a.pair)
        original=load(E/"frozen"/a.pair.name/"run.json")
        for g in "AB":check(original[g]["verdict"]==log[g]["verdict"],g+" verdict changed")
        print("reproduced",r["id"],r["head"],log["A"]["verdict"],log["B"]["verdict"])
    else:
        rows,s=compute(a.live)
        print("48 verified pairs | C/D source",s["source"]," | behavioral checks",s["behavior_probes"])
        for k in "ABCD":print(k,s["all"][k])
        if a.out:export(rows,s,a.out)
        elif not a.live and (E/"summary/metrics.json").exists():check(load(E/"summary/metrics.json")==s,"stale summary")
