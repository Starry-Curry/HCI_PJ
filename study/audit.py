"""Archive only final model messages and usage. Independently verify all 76+ trials."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import math
import random
import statistics
import tempfile

from gate.engine import binding, digest
from gate.reviewer import load, save, prompt, signed
from study.context_run import KEYS, SLOTS, prepare
from study.run import cases
from study.verify import E, check, verify_frozen


def repeat_keys():
    rng = random.Random(27)
    selected = []
    for verdict in ("pass", "block"):
        selected.extend(rng.sample([r["id"] for r in cases() if r["expected"]==verdict],6))
    return sorted(selected)


def trials(context):
    for variant in ("standard","high"):
        for key in ("R42","R24"):
            yield "compare/"+variant, key
    for row in cases():
        yield "main", row["id"]
    for slot in ("repeat-2","repeat-3"):
        for key in repeat_keys():
            yield slot, key
    if context:
        for slot in SLOTS:
            for key in KEYS:
                yield slot, key


def read_events(folder):
    return [json.loads(line) for line in (folder/"events.jsonl").read_text("utf8").splitlines() if line.strip()]


def archive(src, dest, context):
    check(not dest.exists(), "choose an empty new archive path")
    requested = list(trials(context))
    check(all((src/slot/key/"review.json").is_file() for slot,key in requested),"incomplete trials")
    save(dest/"profile.json",load(src/"profile.json"))
    for slot,key in requested:
        folder = src/slot/key
        out = dest/slot/key
        raw = read_events(folder)
        events = []
        for event in raw:
            t = event["type"]
            item = event.get("item",{})
            if t=="item.completed" and item.get("type")=="agent_message":
                events.append(dict(type=t,item={"type":"agent_message","text":item["text"]}))
            elif t=="turn.completed":
                events.append(dict(type=t,usage=event["usage"]))
            elif t=="turn.started":
                events.append(dict(type=t))
            elif t=="error" or item.get("type")=="error":
                events.append(dict(type="client_diagnostic"))
            elif t=="item.completed":
                check(item.get("type")=="reasoning","Unexpected tool item "+str(item.get("type")))
        for f in ("review.json","run.json"):
            save(out/f,load(folder/f))
        (out/"input.txt").write_bytes((folder/"input.txt").read_bytes())
        (out/"events.jsonl").write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in events),"utf8",newline="\n")
    failures=sorted((src/"failures").rglob("run.json"))
    for f in failures:
        info=load(f)
        check(info["status"]!="complete", "valid outcome must not be discarded")
        save(dest/f.relative_to(src),info)
    check(len(list(src.rglob("run.json")))==len(requested)+len(failures),"unexpected extra attempts")
    save(dest/"audit.json",audit(dest,context))


def verify_trial(folder, source, high=False):
    info = load(folder/"run.json")
    ev = load(source/"evidence.json")
    answer = load(folder/"review.json")
    text = prompt(source)
    context = str(folder.name)
    check((folder/"input.txt").read_text("utf8")==text, context+" different prompt")
    check(info["prompt_sha256"]==digest(text.encode()),context+" wrong prompt digest")
    check(info["evidence"]==binding(ev) and info["head"]==ev["head"],context+" invalid binding")
    check(info["seconds"]>0 and info["exit_code"]==0 and info["status"]=="complete",context+" failed model task")
    expected=("gpt-6.2-sol","high") if high else ("gpt-6.1-sol","medium")
    check((info["model_requested"],info["effort_requested"])==expected,context+" profile drift")
    events = read_events(folder)
    messages = [e["item"]["text"] for e in events if e.get("item",{}).get("type")=="agent_message"]
    usages = [e["usage"] for e in events if e["type"]=="turn.completed"]
    check(len(messages)==len(usages)==1 and info["usage"]==usages,context+" event mismatch")
    check(signed(json.loads(messages[0]),ev,"live")==answer,context+" mismatched output")
    check(all(usages[0][k]>0 for k in ("input_tokens","output_tokens")),context+" no usage")
    return dict(risk=answer["risk"], seconds=info["seconds"], usage=usages[0],
                diagnostic=any(x["type"]=="client_diagnostic" for x in events))


def totals(rows):
    days=sorted(row["seconds"] for row in rows)
    return dict(n=len(rows), risks=dict(Counter(r["risk"] for r in rows)),
                median_seconds=statistics.median(days), p90_seconds=days[math.ceil(len(days)*0.90)-1],
                diagnostics=sum(r["diagnostic"] for r in rows),
                tokens={k:sum(row["usage"].get(k,0) for row in rows)
                        for k in ("input_tokens","cached_input_tokens","output_tokens","reasoning_output_tokens")})


def audit(root, context=True):
    verify_frozen()
    check(load(root/"profile.json")==dict(profile="standard",model="gpt-6.1-sol",effort="medium"),"wrong locked profile")
    observed=defaultdict(dict)
    with tempfile.TemporaryDirectory() as temp:
        if context:
            prepare(Path(temp))
        for slot,key in trials(context):
            source=(Path(temp) if slot in SLOTS else E/"frozen")/key
            observed[slot][key]=verify_trial(root/slot/key,source,slot=="compare/high")
    checks = {}
    for key in repeat_keys():
        risk=[observed[slot][key]["risk"] for slot in ("main","repeat-2","repeat-3")]
        checks[key]=dict(risks=risk,stable=len(set(risk))==1,
                         stop_stable=len({r=="low" for r in risk})==1)
    extra = {}
    if context:
        for key in KEYS:
            extra[key]=dict(primary=observed["main"][key]["risk"],
                            full=[observed[slot][key]["risk"] for slot in SLOTS])
    batches={slot:totals(list(records.values())) for slot,records in observed.items()}
    all_rows=[r for records in observed.values() for r in records.values()]
    failed=len(list((root/"failures").rglob("run.json")))
    check(len(list(root.rglob("run.json")))==len(all_rows)+failed<=84,"attempt census")
    return dict(batches=batches, total=totals(all_rows), failed=failed, context=extra,
                repeats=dict(cases=checks,n=len(checks),stable=sum(c["stable"] for c in checks.values()),
                             stop_stable=sum(c["stop_stable"] for c in checks.values())))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path)
    p.add_argument("--dest",type=Path,default=E/"live")
    p.add_argument("--no-context",action="store_true")
    a=p.parse_args()
    if a.archive:
        archive(a.archive,a.dest,not a.no_context)
    summary=audit(a.dest,not a.no_context)
    check(load(a.dest/"audit.json")==summary,"archived metrics drift")
    print(summary["total"]["n"],"verified model completions | stable risk",summary["repeats"]["stable"],"/12")
    print("Primary",summary["batches"]["main"])

if __name__=="__main__":
    main()
