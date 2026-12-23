"""Development follow-up. Expand only diff context on three observed false stops."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import difflib
from pathlib import Path
import subprocess
import tempfile

from gate.reviewer import live, load, save
from study.run import ROOT, cases, git
from study.verify import E, check, verify_frozen

KEYS = ("R06", "R18", "R19")
SLOTS = ("context-1", "context-2")


def prepare(dest):
    """Derive the expanded diff from the exact two Git objects, without labels."""
    with tempfile.TemporaryDirectory() as temp:
        repo = Path(temp)/"fixtures.git"
        subprocess.run(["git","clone","-q","--bare",str(ROOT/"study/cases.bundle"),str(repo)],check=True)
        for row in cases():
            key = row["id"]
            if key not in KEYS:
                continue
            check(row["split"]=="dev", key+" is not in development")
            original = E/"frozen"/key
            folder = dest/key
            save(folder/"evidence.json", load(original/"evidence.json"))
            parts = [git(repo,"show",row[k]+":pipeline.py").decode().splitlines(True) for k in ("base","head")]
            diff = "".join(difflib.unified_diff(*parts,fromfile="a/pipeline.py",tofile="b/pipeline.py",n=10000))
            (folder/"change.diff").write_text(diff,"utf8",newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--confirm-live", action="store_true")
    args = parser.parse_args()
    out = args.run
    verify_frozen()
    if out.resolve().is_relative_to(E.resolve()):
        parser.error("Archived evidence is read only")
    jobs = [(key,out/slot/key) for key in KEYS for slot in SLOTS]
    print("6 development-only checks. Same model, commit and contract. Full-file diff context.")
    if not args.confirm_live:
        return
    check(load(out/"profile.json") == {"model":"gpt-6.1-sol","effort":"medium","profile":"standard"}, "profile mismatch")
    check(len(list((out/"main").glob("*/review.json"))) == 48 and (out/"stability.json").exists(), "finish primary runs first")
    todo = [(k,p) for k,p in jobs if not (p/"review.json").exists()]
    check(len(list(out.rglob("run.json")))+len(todo)<=84, "exceeds experiment budget")
    if not todo:
        return
    with tempfile.TemporaryDirectory() as temp:
        sources = Path(temp)
        prepare(sources)
        def call(job):
            k,p=job
            print(k,p.parent.name,flush=True)
            live(sources/k,p,"gpt-6.1-sol","medium")
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(call,todo))

if __name__=="__main__":
    main()
