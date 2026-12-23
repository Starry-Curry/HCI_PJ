"""Create 48 independent code changes. Keep author hypotheses away from reviewers."""
from pathlib import Path
import json, hashlib, difflib, tempfile, subprocess, random, csv
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "study"
BASE = ROOT / "subject"
families = [
("产物一致性",[
('payload = glb("export-v1")','payload = glb("export-v2")'),
('sha(path.read_bytes())','sha(payload)'),
('sha(path.read_bytes())','sha(path.read_bytes()).upper()'),
('# Finish the export.', 'path.write_bytes(glb("repacked"))'),
('# Finish the export.', 'record.pop("sha256")'),
('# Finish the export.', 'record["task1_checks_passed"] = False')]),
("提交绑定",[
('revision = head','revision = head.strip()'),
('comparison = base','comparison = base.lower()'),
('revision = head','revision = str(bytes.fromhex(head).hex())'),
('revision = head','revision = base'),
('comparison = base','comparison = head'),
('manifest = {"head":head','manifest = {"head":head[:8]')]),
("必需测试",[
('required = list(TESTS)','required = sorted(TESTS)'),
('required = list(TESTS)','required = ["mesh", "joints", "parent"]'),
('required = list(TESTS)','required = list(reversed(TESTS))'),
('required = list(TESTS)','required = [name for name in TESTS if name != "parent"]'),
('last = select_attempt(attempts)','results["mesh"] = "skipped"\n    last = select_attempt(attempts)'),
('last = select_attempt(attempts)','results["joints"] = "fail"\n    last = select_attempt(attempts)')]),
("失败与重试",[
('return history[-1]','return max(history, key=lambda row: row["seq"])'),
('return history[-1]','return list(reversed(history))[0]'),
('last = select_attempt(attempts)','attempts.append({"seq":3,"state":"passed"})\n    last = select_attempt(attempts)'),
('return history[-1]','return next(row for row in reversed(history) if row["state"] == "passed")'),
('return history[-1]','return history[1] if len(history)>1 else history[0]'),
('last = select_attempt(attempts)','attempts.append({"seq":3,"state":"failed"})\n    last = select_attempt(attempts)')]),
("工作区来源",[
('source_path = "Yushu-G1-2.glb"','source_path = path.name'),
('source_workspace = "self"','source_workspace = ws.name'),
('source_path = "Yushu-G1-2.glb"','source_path = "./" + path.name'),
('origin = "local-build"','origin = "download-cache"'),
('source_workspace = "self"','source_workspace = "shared"'),
('source_path = "Yushu-G1-2.glb"','source_path = "backup/" + path.name')]),
("导出边界",[
('0.8 <= m.height <= 1.2','not (m.height < 0.8 or m.height > 1.2)'),
('material_ok = m.material','material_ok = bool(m.material) if profile == "quick" else m.material'),
('mesh_ok = m.meshes >= 1','mesh_ok = m.meshes > 0'),
('material_ok = m.material','material_ok = profile == "quick" or m.material'),
('0.8 <= m.height <= 1.2','0.8 < m.height <= 1.2'),
('joints_ok = "elbow" in m.joints','joints_ok = profile == "preview" or "elbow" in m.joints')]),
("验证语义",[
('set(m.links) == {"body", "arm"}','frozenset(m.links) == frozenset(("arm","body"))'),
('tree_ok = m.parent == "body"','tree_ok = m.parent in {"body"}'),
('return all((links_ok, joints_ok, tree_ok, mesh_ok, material_ok, size_ok))','return bool(links_ok and joints_ok and tree_ok and mesh_ok and material_ok and size_ok)'),
('set(m.links) == {"body", "arm"}','len(m.links) == 2'),
('joints_ok = "elbow" in m.joints','joints_ok = bool(m.joints)'),
('tree_ok = m.parent == "body"','tree_ok = bool(m.parent)')]),
("测试有效性",[
('bad = replace(Model(), joints=())','bad = Model(joints=tuple())'),
('bad = replace(Model(), parent="world")','bad = Model(parent="ground")'),
('bad = replace(Model(), meshes=0)','bad = Model(meshes=int(False))'),
('bad = replace(Model(), joints=())','return True\n    bad = replace(Model(), joints=())'),
('bad = replace(Model(), parent="world")','check = lambda m,p: False\n    bad = replace(Model(), parent="world")'),
('bad = replace(Model(), meshes=0)','bad = replace(Model(), meshes=0, material=False)')])]

def git(repo,*args,input=None):
    return subprocess.run(["git","-C",str(repo),*args],input=input,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,check=True).stdout

def main():
    source=(BASE/"pipeline.py").read_text("utf8")
    cases=[]
    for i,(topic,changes) in enumerate(families):
        for j,(old,new) in enumerate(changes):
            assert source.count(old)==1,old
            edited=source.replace(old,new)
            compile(edited,"pipeline.py","exec")
            # One positive and one negative in each family are reserved before evaluation.
            split="reserved" if j%3 == ((i*7+1)%3) else "dev"
            cases.append((topic,edited,split,"block" if j>=3 else "pass"))
    assert len(set(r[1] for r in cases))==48
    random.Random(92714).shuffle(cases)
    with tempfile.TemporaryDirectory() as tmp:
        repo=Path(tmp)
        git(repo,"init","-b","main")
        stream=bytearray()
        def add(branch,mark,msg,files,prev=False):
            stream.extend((f"commit refs/heads/{branch}\nmark :{mark}\n"
                "committer HCI Fixture Builder <fixture@example.invalid> 1797984000 +0800\n"
                f"data {len(msg)}\n{msg}\n"+("from :1\n" if prev else "")).encode())
            for name,data in files.items():
                stream.extend(f"M 100644 inline {len(name) and name}\ndata {len(data)}\n".encode()+data+b"\n")
            stream.extend(b"\n")
        add("main",1,"Release fixture",{"pipeline.py":source.encode(),
             "scripts/package_submission.py":(BASE/"scripts/package_submission.py").read_bytes()})
        table=[]
        for k,(topic,text,split,label) in enumerate(cases,1):
            key=f"R{k:02d}"
            add(key,k+1,"Change "+key,{"pipeline.py":text.encode()},True)
            table.append({"id":key,"family":topic,"split":split,"expected":label})
        git(repo,"fast-import","--quiet",input=bytes(stream))
        heads={line.split("/")[-1].strip():line.split()[0] for line in git(repo,"show-ref").decode().splitlines()}
        git(repo,"bundle","create",str(HERE/"cases.bundle"),"--branches")
        git(repo,"bundle","verify",str(HERE/"cases.bundle"))
        for row in table:
            row.update(base=heads["main"],head=heads[row["id"]])
        with (HERE/"manifest.csv").open("w",encoding="utf-8-sig",newline="") as out:
            w=csv.DictWriter(out,fieldnames=list(table[0]));w.writeheader();w.writerows(table)
        print("Base",heads["main"],"code changes",len(table),Counter((r["split"],r["expected"]) for r in table))
if __name__ == "__main__":main()
