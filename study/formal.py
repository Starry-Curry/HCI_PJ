"""Start a new paired run only after the member reviews are complete."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import argparse

from gate.engine import binding
from gate.reviewer import save, load
from study.participants import collect
from study.run import cases
from study.verify import compute, export, check, E
from study.reproduce import reproduce


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def approve(answers, rulings):
    """Preserve disagreement. Never change the frozen labels automatically."""
    items = cases()
    unresolved = []
    resolved = {}
    for item in items:
        k = item["id"]
        record = answers[k]
        names = set("甲乙" if item["split"]=="dev" else "丙丁")
        if set(record["replies"]) != names or record["status"]=="missing":
            unresolved.append(k)
            continue
        if any(r["head"]!=item["head"] or not r["reason"].strip() or not r.get("at")
               for r in record["replies"].values()):
            unresolved.append(k)
            continue
        if record["status"]=="agree" and all(r["label"]==item["expected"] for r in record["replies"].values()):
            resolved[k]="agreed"
            continue
        decision = rulings.get(k,{})
        if (decision.get("head")==item["head"] and decision.get("label")==item["expected"]
            and all(str(decision.get(f,"")).strip() for f in ("at","reviewer","reason"))):
            resolved[k]="adjudicated"
        else:
            unresolved.append(k)
    if unresolved:
        raise ValueError("Missing independent reviews or unresolved labels in "+", ".join(unresolved))
    return resolved


def start(folder, out, adjudication=None):
    check(folder.is_dir(),"Missing team review directory")
    check(not out.resolve().is_relative_to(E.resolve()) and not out.exists(),"Use a new, non-archival directory")
    collect(folder)
    data = load(folder/"合并结果.json")
    rulings = load(adjudication) if adjudication else {}
    approved = approve(data["answers"],rulings)
    out.mkdir(parents=True)
    receipt=dict(confirmed_utc=timestamp(), reviewers=list("甲乙丙丁"), status=approved,
                 evidence_digest=binding(dict(answers=data["answers"],rulings=rulings)),
                 count=dict(Counter(approved.values())), model_basis="previously archived; no new inference")
    save(out/"precheck.json",receipt)
    result=reproduce(out/"runs",reviews=E/"live/main")
    rows,summary=compute(run_root=out/"runs")
    export(rows,summary,out)
    save(out/"completed.json",dict(finished_utc=timestamp(),precheck=binding(receipt),
                                   verified=len(result["rows"]),source="fresh A/B, archived GPT for C/D"))
    lines=["# 交叉复核后重新执行的配对实验","",
           f"复核记录核对于 {receipt['confirmed_utc']}。共 48 组，每组两份独立记录，其中 {receipt['count'].get('adjudicated',0)} 组经过裁决。",
           "A 与 B 在复核记录核对完成后重新运行。C、D 使用先前归档的同提交模型判断，作为补充分析。所有待复核均计入拦截。","",
           "|分组|流程|通过|阻断|待复核|漏放|误阻|实测中位时间|","|---|---|---|---|---|---|---|---|"]
    for section in ("all","dev","reserved"):
        for g in "ABCD":
            r=summary[section][g]
            time=f"{r['median_seconds']:.3f} s" if g in "AB" else "分段计时"
            lines.append(f"|{section}|{g}|{r['passed']}|{r['blocked']}|{r['reviews']}|{r['FN']}/{r['FN']+r['TP']}|{r['FP']}/{r['FP']+r['TN']}|{time}|")
    (out/"交叉复核后复测.md").write_text("\n".join(lines)+"\n","utf8",newline="\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records",type=Path,default=Path("team/private"))
    parser.add_argument("--rulings",type=Path,help="Adjudication file outside the review directory")
    parser.add_argument("--out",type=Path,default=Path("runtime")/datetime.now().strftime("formal-%Y%m%d-%H%M%S"))
    args=parser.parse_args()
    try:
        start(args.records,args.out,args.rulings)
    except ValueError as error:
        parser.error(str(error))
    print("Re-evaluated all 48 pairs. Results in",args.out)
