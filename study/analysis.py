"""Paired transition tables, isolated recommendations, and an offline scheduling estimate."""
import argparse
from collections import Counter
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from gate.reviewer import load, save
from study.verify import compute, E, metrics, check


def analyze(rows, source):
    data={}
    for split in ("all","dev","reserved"):
        sample=[r for r in rows if split=="all" or r["split"]==split]
        extended=[dict(r,model_only="pass" if r["risk"]=="low" else "review") for r in sample]
        transitions={}
        for a,b in [("A","B"),("B","D"),("C","D")]:
            table={}
            for r in sample:
                name=" ".join((r["expected"],r[a],r[b]))
                table.setdefault(name,[]).append(r["id"])
            transitions[a+"_"+b]=table
        by_family=[]
        for family, group in groupby(sorted(sample,key=itemgetter("family")),key=itemgetter("family")):
            cases=list(group)
            by_family.append({"family":family,**{g:metrics(cases,g) for g in "ABCD"}})
        data[split]=dict(transitions=transitions,by_family=by_family,
                         model_only=metrics(extended,"model_only"),
                         risk_vs_contract=dict(Counter(r["expected"]+" "+r["risk"] for r in sample)),
                         risky_passes=[r["id"] for r in extended if r["expected"]=="block" and r["model_only"]=="pass"],
                         extra_intercepts=[r["id"] for r in extended if r["B"]=="pass" and r["D"]!="pass" and r["expected"]=="block"])
    skipped=[r["id"] for r in rows if r["B"]=="block"]
    check(all(r["D"]=="block" for r in rows if r["id"] in skipped),"pre-filter unexpectedly changes decisions")
    usage=[load(source/key/"run.json")["usage"][0] for key in skipped]
    data["what_if_skip_deterministic_failures"]=dict(skip_ids=skipped,keep=len(rows)-len(skipped),
        skipped_input_tokens=sum(r["input_tokens"] for r in usage), skipped_output_tokens=sum(r["output_tokens"] for r in usage))
    return data


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    rows,_=compute()
    result=analyze(rows,E/"live/main")
    if a.out:save(a.out,result)
    else:check(load(E/"summary/analysis.json")==result,"stale paired analysis")
    print("Model recommendation mapping",result["all"]["model_only"])
    print("Incremental true stops",result["all"]["extra_intercepts"])
    print("Conditional schedule",result["what_if_skip_deterministic_failures"])
