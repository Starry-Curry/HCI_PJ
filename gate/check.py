"""Check one archived run or a candidate diff, fail closed when a verdict is unavailable."""
from pathlib import Path
import argparse,subprocess,tempfile,difflib,json,sys
from gate.engine import records,decide,validate,binding
from gate.reviewer import load,save,live
from study.run import git,job,ROOT

def compute(folder,expected,review=None,human=None):
    ev=load(folder/"evidence.json")
    if ev["head"]!=expected:raise ValueError("expected HEAD disagrees with the evidence")
    r=records(ev,review)
    ok=bool(review and review.get("source")=="live")
    verdict=decide(ev,r["violations"],review if ok else None,human)
    reason = r["review_error"] if ok else "Authenticated review input required"
    if r["violations"]:reason = " / ".join(x["code"] for x in r["violations"])
    elif not reason and verdict=="review":reason = "Human judgment required for "+review["risk"]+" risk"
    elif not reason and human and review["risk"]!="low":reason = human["reason"]
    elif not reason:reason = "Checks passed and review risk is low"
    return {"head":expected,"base":ev["base"],"binding":binding(ev),
            "action":verdict,"issues":r["violations"],"version":r["version"],
            "review_valid":ok and not validate(review,ev),
            "reason":reason,"changed":ev["changed"],"review_source":review.get("source") if review else None,
            "risk":review.get("risk") if review else None,
            "review_record":binding(review) if review else None,
            "human":human or None}

def generate(base,head,folder):
    # Only run in a separate trusted build job without model credentials.
    if git(ROOT,"rev-parse","HEAD").decode().strip()!=head:raise ValueError("checkout mismatch")
    new=git(ROOT,"show",head+":subject/pipeline.py")
    old=git(ROOT,"show",base+":subject/pipeline.py")
    packer=git(ROOT,"show",head+":subject/scripts/package_submission.py")
    diff="".join(difflib.unified_diff(old.decode().splitlines(True),new.decode().splitlines(True),
           fromfile="a/pipeline.py",tofile="b/pipeline.py",n=4))
    added=[x+1 for tag,i,j,k,l in difflib.SequenceMatcher(None,old.splitlines(),new.splitlines()).get_opcodes()
           if tag!="equal" for x in range(k,l)]
    if not added:raise ValueError("No added line in subject/pipeline.py; request manual scope review.")
    folder.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as t:
        evidence,process=job(Path(t)/"build",base,head,(new,packer,added),True,"1.1")
    save(folder/"evidence.json",evidence)
    save(folder/"process.json",process)
    (folder/"change.diff").write_text(diff,"utf8",newline="\n")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--folder",required=True,type=Path)
    p.add_argument("--head",required=True)
    p.add_argument("--build-from",help="Git base SHA. Execute only trusted code.")
    p.add_argument("--review",type=Path)
    p.add_argument("--human",type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    try:
        if a.build_from:generate(a.build_from,a.head,a.folder)
        result=compute(a.folder,a.head,load(a.review) if a.review else None,load(a.human) if a.human else None)
    except Exception as e:
        result={"head":a.head,"action":"review","error":type(e).__name__,"reason":str(e)[:300]}
    save(a.out,result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    sys.exit({"pass":0,"block":1,"review":2}[result["action"]])
if __name__=="__main__":main()
