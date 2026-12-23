"""Sensitivity analysis on two out-of-contract inputs, separate from primary labels."""
from pathlib import Path
from dataclasses import replace
import argparse
import importlib.util
import subprocess
import tempfile

from gate.reviewer import save,load
from study.run import cases, ROOT, git
from study.verify import E, compute, metrics, check


def verify(folder,gitdir,commit,case):
    src=git(gitdir,"show",commit+":pipeline.py")
    f=folder/(case+commit[:12]+".py")
    f.write_bytes(src)
    spec=importlib.util.spec_from_file_location("candidate",f)
    candidate=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(candidate)
    edit={"R19":{"meshes":0.5},"R45":{"height":float("nan")}}[case]
    data=replace(candidate.Model(),**edit)
    return {mode:candidate.validate(data,mode) for mode in ("normal","quick","preview")}


def experiment(rows):
    observed={}
    with tempfile.TemporaryDirectory() as t:
        folder=Path(t)
        repo=folder/"cases.git"
        subprocess.run(["git","clone","--bare","--quiet",str(ROOT/"study/cases.bundle"),str(repo)],check=True)
        for row in cases():
            key=row["id"]
            if key not in ("R19","R45"):continue
            result={k:verify(folder,repo,row[k],key) for k in ("base","head")}
            check(row["expected"]=="pass" and not any(result["base"].values()) and all(result["head"].values()),key+" sensitivity counterexample changed")
            observed[key]=dict(input="meshes=0.5" if key=="R19" else "height=NaN",
                               base=row["base"],head=row["head"],accepted=result)
    varied=[dict(row,expected="block") if row["id"] in observed else row for row in rows]
    return dict(scope="Post-hoc only. Assume non-integer counts and nonfinite heights must be rejected.",
                original_labels_unchanged=True,counterexamples=observed,
                wider_domain={g:metrics(varied,g) for g in "ABCD"})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path)
    p.add_argument("--reviews",type=Path)
    args=p.parse_args()
    rows,_=compute(args.reviews)
    result=experiment(rows)
    if args.out:save(args.out,result)
    else:check(load(E/"summary/boundaries.json")==result,"sensitivity analysis changed")
    print("Counterexamples",list(result["counterexamples"]),"D",result["wider_domain"]["D"])
