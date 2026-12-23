"""Separate prospective A/B confirmation. Never manufacture missing member opinions."""
import argparse, collections, datetime, json, math, random, statistics, subprocess, tempfile
from pathlib import Path
from gate.engine import binding, digest
from gate.reviewer import load, save
from study.verify import E,check,verify_frozen,metrics,export
from study.run import ROOT,cases,git,materialize,job
from study.oracle import inspect

TEAM=ROOT/"team"
NAMES="甲乙丙丁"
SELECTION=["R01","R38","R24","R07","R11","R02","R09","R12"]
BUNDLE=TEAM/"confirmation.bundle"

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
def protocol():
    verify_frozen()
    plan=load(TEAM/"confirmation.json")
    rows=plan["changes"]
    check(plan["bundle_sha256"]==digest(BUNDLE.read_bytes()),"frozen bundle mismatch")
    check(len({r["key"] for r in rows})==len({r["head"] for r in rows})==len(rows)==12,"incomplete set")
    check(all(len(set(r["pair"]))==2 and set(r["pair"])<=set(NAMES) for r in rows),"pair")
    check(all(sum(n in r["pair"] for r in rows)==6 for n in NAMES),"allocation")
    check(collections.Counter((r["split"],r["expected"]) for r in rows)==
          {("dev","pass"):4,("dev","block"):4,("reserved","pass"):2,("reserved","block"):2},"strata")
    return plan

def verify_sources():
    """Read-only Git comparison. Do not run any F candidate before approval."""
    with tempfile.TemporaryDirectory() as t:
        d=Path(t)/"git"
        subprocess.run(["git","clone","-q","--bare",str(BUNDLE),str(d)],check=True)
        raw=(ROOT/"subject/pipeline.py").read_text("utf8")
        for r in protocol()["changes"]:
            h=r["head"]
            check(git(d,"rev-parse",h+"^").decode().strip()==r["base"]==cases()[0]["base"],"wrong baseline")
            check(git(d,"diff","--name-only",r["base"],h).decode().strip()=="pipeline.py","scope")
            check(raw.count(r["before"])==1 and raw.replace(r["before"],r["after"])==git(d,"show",h+":pipeline.py").decode(),"change mismatch")

def ux_rows():
    result=[]
    for i,key in enumerate(SELECTION):
        ev=load(E/"frozen"/key/"evidence.json")
        flags=load(E/"frozen"/key/"run.json")["B"]["issues"]
        risk=load(E/"live/main"/key/"review.json")["risk"]
        result.append(dict(id=i+1,head=ev["head"][:10],tested=ev["manifest"]["head"][:10],
             file=ev["record"]["sha256"][:10],archived=ev["archive"]["sha"][:10],
             tests=ev["manifest"]["tests"],issues=[x["code"] for x in flags],risk=risk))
    return result

def assignment(who,plan):
    n=NAMES.index(who)
    rows=[r["key"] for r in plan["changes"] if who in r["pair"]]
    random.Random(64+n).shuffle(rows)
    tasks=[(1+(j+4*(n%2))%8,"raw" if (n<2)==(j<4) else "summary") for j in range(8)]
    return dict(cases=rows,ux=tasks)

def packet():
    plan=protocol()
    return dict(version="team-v3.1",study=binding(dict(plan=plan,ux=ux_rows(),version="team-v3.1")),
          roles={w:assignment(w,plan) for w in NAMES},ux=ux_rows(),
          items={r["key"]:{k:r[k] for k in ("head","title","rule","description","guide","before","after")} for r in plan["changes"]})
def build():
    data=json.dumps(packet(),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    return (TEAM/"tasks.html.in").read_text("utf8").replace("__PAYLOAD__",data)

def score_ux(answers):
    scored={}
    correct={i+1:("yes" if load(E/"frozen"/key/"run.json")["B"]["verdict"]=="pass"
              and load(E/"live/main"/key/"review.json")["risk"]=="low" else "no") for i,key in enumerate(SELECTION)}
    for who,rows in answers.items():
        if not rows:continue
        expected=assignment(who,protocol())["ux"]
        check(len(rows)<=8,"too many UX rows")
        for item,(idx,mode) in zip(rows,expected):
            check(item["id"]==idx and item["view"]==mode and item["answer"] in ("yes","no")
                  and item["action"].strip() and type(item["interrupted"]) is bool
                  and math.isfinite(item["seconds"]) and item["seconds"]>0,"invalid UX record")
        if len(rows)!=8:
            scored[who]={"status":"incomplete","count":len(rows)}
            continue
        scored[who]={"status":"complete"}
        for mode in ["raw","summary"]:
            part=[x for x in rows if x["view"]==mode]
            times=[x["seconds"] for x in part if not x["interrupted"]]
            scored[who][mode]=dict(correct=sum(x["answer"]==correct[x["id"]] for x in part),count=len(part),
                       timed=len(times),median_s=statistics.median(times) if times else None)
    return scored

def collect(folder,rulings=None):
    check(folder.is_dir(),"请将每人最新一份任务 JSON 放入 team/private/v3")
    pkt=packet()
    participants={}
    for f in sorted(folder.glob("*.json")):
        data=load(f)
        who=data.get("reviewer")
        check(data.get("study")==pkt["study"] and data.get("version")==pkt["version"] and who in list(NAMES)
            and data.get("source")=="member_form" and who not in participants,"wrong version, non-member data or duplicate export")
        check(set(data["answers"])<=set(pkt["roles"][who]["cases"]),"assigned IDs only")
        participants[who]=data
    outcomes={}
    for row in protocol()["changes"]:
        key=row["key"]
        pair=[participants.get(n,{}).get("answers",{}).get(key) for n in row["pair"]]
        if not all(pair):outcomes[key]="missing";continue
        for answer in pair:
            check(answer["head"]==row["head"] and answer["label"] in ("pass","block","unsure") and
                  answer["reason"].strip() and answer["at"] and answer["assistance"] in ("self","assisted"),"invalid member data")
        if all(x["label"]==row["expected"] for x in pair):outcomes[key]="agree";continue
        ruling=(rulings or {}).get(key,{})
        if ruling.get("head")==row["head"] and ruling.get("label")==row["expected"] and all(
            ruling.get(f,"").strip() for f in ("by","reason","at")):outcomes[key]="resolved"
        else:outcomes[key]="discuss"
    return dict(participants=len(participants),items=outcomes,
         assisted=sum(1 for p in participants.values() for row in p["answers"].values() if row.get("assistance")=="assisted"),
         ux=score_ux({w:p.get("ux",[]) for w,p in participants.items()}),
         evidence_digest=binding(dict(participants=participants,rulings=rulings or {})))

def evaluate(folder,out,rulings=None):
    check(not out.exists() and out.resolve().is_relative_to((ROOT/"runtime").resolve()),"use a fresh directory under runtime")
    summary=collect(folder,rulings)
    save(out/"review-check.json",summary)
    unresolved=[k for k,v in summary["items"].items() if v not in ("agree","resolved")]
    if unresolved:
        print("仍缺真实记录或需要组员讨论，未开始正式运行",unresolved)
        return False
    verify_sources()
    save(out/"start.json",dict(utc=now(),approval=binding(summary),study=packet()["study"]))
    rows=[]
    with tempfile.TemporaryDirectory() as temp:
        tmp=Path(temp)
        repo=tmp/"objects"
        subprocess.run(["git","clone","-q","--bare",str(BUNDLE),str(repo)],check=True)
        for i,case in enumerate(protocol()["changes"]):
            k,base,head=case["key"],case["base"],case["head"]
            sub=out/k
            mat=materialize(repo,base,head,sub)
            order="BA" if i%2 else "AB"
            log=dict(base=base,head=head,id=k,version="1.1",order=order)
            for group in order:
                path=tmp/(k+group)
                ev,log[group]=job(path,base,head,mat,group=="B","1.1")
            check(log["A"]["fingerprint"]==log["B"]["fingerprint"]==binding(ev),k+" evidence differs")
            behavior=inspect(path,base,head)
            save(sub/"run.json",log);save(sub/"evidence.json",ev);save(sub/"contract.json",behavior)
            check(behavior["verdict"]==case["expected"],k+" behavior disagrees, preserve and discuss")
            rows.append(dict(id=k,base=base,head=head,split=case["split"],expected=case["expected"],order=order,
                A=log["A"]["verdict"],B=log["B"]["verdict"],A_seconds=log["A"]["seconds"],B_seconds=log["B"]["seconds"]))
    metrics_by_split={s:{g:metrics([r for r in rows if s=="all" or r["split"]==s],g) for g in "AB"}
                      for s in ("dev","reserved","all")}
    export(rows,metrics_by_split,out)
    save(out/"end.json",dict(utc=now(),n=len(rows),outcomes=binding(rows)))
    return True

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",action="store_true")
    p.add_argument("--records",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--rulings",type=Path)
    args=p.parse_args()
    if args.build:(TEAM/"组员任务.html").write_text(build(),"utf8",newline="\n")
    elif args.records:
        out=args.out or ROOT/"runtime"/datetime.datetime.now().strftime("confirm-%Y%m%d-%H%M%S")
        print("结果目录",out)
        if not evaluate(args.records,out,load(args.rulings) if args.rulings else None):raise SystemExit(2)
    else:
        verify_sources()
        check((TEAM/"组员任务.html").read_text("utf8")==build(),"stale participant form")
        print("12 Git snapshots and allocation verified only. No new experiment or votes.")
