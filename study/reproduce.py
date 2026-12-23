"""Rebuild trusted sample commits and reconcile the decisions to archived evidence."""
import argparse
from collections import Counter
from pathlib import Path
import os, platform, subprocess, sys

from gate.check import compute as gate_check
from gate.engine import binding
from gate.reviewer import load, save
from study.run import run, cases
from study.verify import E, check, verify_frozen, verify_pair


def reconcile(folder, reviews, *, persist=False):
    key = folder.name
    original = E / "frozen" / key
    row, ev, log, behavior = verify_pair(folder)
    _, baseline, reference, expected = verify_pair(original)
    check(log["version"] == reference["version"] == "1.1", key+" version")
    check(ev == baseline, key+" release evidence changed")
    check(behavior == expected, key+" probe outcomes changed")
    check((folder/"change.diff").read_text("utf8") == (original/"change.diff").read_text("utf8"), key+" diff drift")
    for group in "AB":
        check(log[group]["verdict"] == reference[group]["verdict"], key+" decision drift")
    verdict = dict(id=key, split=row["split"], head=row["head"], base=row["base"],
                   fingerprint=binding(ev), checks=behavior["checks"],
                   A=log["A"]["verdict"], B=log["B"]["verdict"])
    if reviews:
        review = load(reviews / key / "review.json")
        result = gate_check(folder, row["head"], review)
        check(result["review_valid"], key+" missing or stale review")
        if persist:
            save(folder / "decision.json", result)
        verdict.update(D=result["action"], risk=review["risk"])
    return verdict


def reproduce(out, subset="all", reviews=None):
    verify_frozen()
    check(not out.resolve().is_relative_to(E.resolve()), "Choose a new output folder outside archived evidence")
    run(out, subset)
    rows = [reconcile(out/r["id"], reviews, persist=True) for r in cases() if subset in ("all",r["id"],r["split"])]
    groups = "ABD" if reviews else "AB"
    totals = {g:dict(Counter(r[g] for r in rows)) for g in groups}
    log = dict(execution=os.environ.get("GITHUB_RUN_ID","local"),
               revision=os.environ.get("GITHUB_SHA"), platform=platform.system(),
               python=sys.version.split()[0], git=subprocess.check_output(["git","--version"],text=True).strip(),
               review_source="archived-live" if reviews else "none",
               rows=rows, totals=totals, checks=sum(r["checks"] for r in rows))
    save(out/"reproduction.json", log)
    print("Matched", len(rows), "reconstructed pairs | probes", log["checks"], "|", totals, flush=True)
    report=os.environ.get("GITHUB_STEP_SUMMARY")
    if report:
        with open(report,"a",encoding="utf8") as stream:
            print("## Rebuilt release evidence\n",file=stream)
            print("All", len(rows), "pairs matched. Behavioral assertions checked:",log["checks"],file=stream)
            print("\n|Case|Candidate|Original|Rules|Combined|\n|---|---|---|---|---|",file=stream)
            for r in rows:
                print("|{id}|{head}|{A}|{B}|".format(**r)+r.get("D","–")+"|",file=stream)
    return log


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--subset", default="all")
    parser.add_argument("--reviews", type=Path)
    args=parser.parse_args()
    reproduce(args.out,args.subset,args.reviews)
