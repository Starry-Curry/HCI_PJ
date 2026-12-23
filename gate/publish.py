"""Submit a verified PR status from a trusted workstation with GitHub CLI.
A dry run is the default. The verifier checks out no external code.
"""
from pathlib import Path
import argparse,json,subprocess,re
from gate.reviewer import load,save
from gate.check import compute
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--folder",required=True,type=Path)
    p.add_argument("--head",required=True)
    p.add_argument("--review",type=Path)
    p.add_argument("--human",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--pr",type=int)
    p.add_argument("--repo",default="Starry-Curry/HCI_PJ")
    p.add_argument("--post",action="store_true")
    a=p.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}",a.head):p.error("full Git head required")
    report=compute(a.folder,a.head,load(a.review) if a.review else None,load(a.human) if a.human else None)
    state={"review":"pending","block":"failure","pass":"success"}[report["action"]]
    save(a.out,report)
    print("gate:",report["action"],"status:",state)
    if not a.post:return
    if not a.pr or not re.fullmatch(r"[\w.-]+/[\w.-]+",a.repo):p.error("select one PR")
    prefix="repos/"+a.repo
    meta=json.loads(subprocess.check_output(["gh","api",prefix+"/pulls/"+str(a.pr)]))
    if meta["head"]["sha"]!=a.head or meta["base"]["sha"]!=report["base"] or meta["state"]!="open":
        raise SystemExit("changed or closed PR")
    subprocess.run(["gh","api","--method","POST",prefix+"/statuses/"+a.head,
      "-f","state="+state,"-f","context=HCI/release-decision","-f","description=Release evidence: "+report["action"]],check=True)
if __name__=="__main__":main()
