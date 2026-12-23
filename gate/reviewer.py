"""Read-only model bridge and offline import. No secrets or credentials are stored."""
from pathlib import Path
import argparse, json, os, subprocess, shutil, tempfile, time, re
from gate.engine import validate,binding,digest
ROOT=Path(__file__).resolve().parents[1]
def load(path):return json.loads(path.read_text("utf8"))
def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+"\n","utf8",newline="\n")

def prompt(folder):
    ev=load(folder/"evidence.json")
    req=(ROOT/"review/SKILL.md").read_text("utf8")
    spec=(ROOT/"subject/SPEC.md").read_text("utf8")
    return "\n".join([req,spec,"Changed lines (new):",json.dumps(ev["changed"]),
      (folder/"change.diff").read_text("utf8"),"Raw release evidence:",json.dumps(ev,sort_keys=True,ensure_ascii=False)])

def signed(raw,ev,source):
    copy=dict(raw,head=ev["head"],evidence=binding(ev),source=source)
    error=validate(copy,ev)
    if error: raise ValueError(error)
    return copy

def live(folder,out,model="gpt-6.1-sol",effort="medium",timeout=180):
    """One isolated review. Never pass grading files, credentials or working tree to a model."""
    if out.exists():raise FileExistsError(out)
    out.mkdir(parents=True)
    ev=load(folder/"evidence.json")
    raw=prompt(folder)
    (out/"input.txt").write_text(raw,"utf8",newline="\n")
    settings={"model_requested":model,"effort_requested":effort,"head":ev["head"],
              "evidence":binding(ev),"prompt_sha256":digest(raw.encode()),"mode":"isolated",
              "review_version":"1.0.0","started_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}
    cli=shutil.which("codex.cmd" if os.name=="nt" else "codex")
    start=time.perf_counter()
    errors=[]
    try:
        if not cli:raise RuntimeError("Model CLI not installed")
        with tempfile.TemporaryDirectory() as work:
            output=Path(work)/"answer.json"
            pro=subprocess.run([cli,"exec","--ephemeral","--skip-git-repo-check","-s","read-only",
                 "-m",model,"-c","model_reasoning_effort='"+effort+"'","--json",
                 "--output-schema",str(ROOT/"review/schema.json"),"-o",str(output),"-"],
                 input=raw.encode(),capture_output=True,timeout=timeout,cwd=work)
            def clean(x):
                x=x.decode("utf8","replace").replace(str(Path.home()),"~").replace(str(Path.home()).replace("\\","\\\\"),"~")
                return re.sub(r"(?i)(Bearer\s+|sk-)[A-Za-z0-9._-]+","[filtered]",x)
            text=clean(pro.stdout)
            (out/"events.jsonl").write_text(text,encoding="utf8",newline="\n")
            (out/"stderr.log").write_text(clean(pro.stderr),encoding="utf8",newline="\n")
            settings["exit_code"]=pro.returncode
            if pro.returncode!=0:raise RuntimeError("Model process failed; see local stderr.log")
            events=[json.loads(l) for l in text.splitlines() if l.strip()]
            settings["usage"]=[event.get("usage") for event in events if event.get("type")=="turn.completed"]
            if not settings["usage"]:raise ValueError("missing turn.completed")
            data=signed(load(output),ev,"live")
            save(out/"review.json",data)
            settings["status"]="complete"
            return data
    except Exception as e:
        settings.update(status="unavailable",error=type(e).__name__)
        raise
    finally:
        settings["seconds"]=time.perf_counter()-start
        save(out/"run.json",settings)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--model",default="gpt-6.1-sol",choices=("gpt-6.1-sol","gpt-6.2-sol"))
    p.add_argument("--effort",default="medium",choices=("medium","high"))
    args=p.parse_args();print(json.dumps(live(args.folder,args.out,args.model,args.effort),ensure_ascii=False))
