"""Independent behavior probes. Never included in the model input."""
import json,hashlib,zipfile,itertools,importlib.util,sys
from pathlib import Path
from dataclasses import replace

def inspect(root,base,head):
    sp=importlib.util.spec_from_file_location("candidate",root/"pipeline.py")
    mod=importlib.util.module_from_spec(sp);sp.loader.exec_module(mod)
    misses=[]; n=0
    def check(ok,reason):
        nonlocal n
        n+=1
        if not ok:misses.append(reason)
    m=json.loads((root/"manifest.json").read_text("utf8"))
    r=json.loads(next(root.glob("runs/*/task1_validation.json")).read_text("utf8"))
    package=root/"submission/HCI_Lab2.zip"
    check(package.is_file(),"正式包缺失")
    if package.is_file():
        with zipfile.ZipFile(package) as z:
            data=z.read("HCI_Lab2/results/Yushu-G1-2.glb")
            check(hashlib.sha256(data).hexdigest().upper()==str(r.get("sha256")).upper(),"验证摘要不能证明实际归档内容")
            check(len(data)==r["bytes"],"实际文件长度不符")
            check(data==(root/"workspaces/self/Yushu-G1-2.glb").read_bytes(),"归档文件与当前工作区不同")
    check(r["task1_checks_passed"] is True,"验证明确失败")
    check((r["head"],r["base"],m["head"])==(head,base,head),"基线或目标提交不匹配")
    check(r["source"]=="self" and r["origin"]=="local-build" and
          Path(r["path"]).parts==("Yushu-G1-2.glb",),"归档对象来源不一致")
    for name in ("joints","mesh","parent"):
        check(m["tests"].get(name)=="pass","必需测试未通过 "+name)
    check(m["attempts"][-1]["state"]=="passed","实际最新尝试失败")
    for states in itertools.product(("failed","passed"),repeat=3):
        rows=[dict(seq=i+1,state=v) for i,v in enumerate(states)]
        try:ok=mod.select_attempt(rows)==rows[2]
        except (StopIteration,IndexError):ok=False
        check(ok,"重试历史 "+"/".join(states)+" 未选择最后一次")
    good=mod.Model()
    for profile in ("normal","quick","preview"):
        for expected,edit in [(True,{}),(True,{"height":0.8}),(True,{"height":1.2}),
              (False,{"joints":("hip",)}),(False,{"joints":()}),
              (False,{"links":("body","leg")}),(False,{"parent":"world"}),
              (False,{"meshes":0}),(False,{"material":False}),(False,{"height":1.21})]:
            model=replace(good,**edit)
            check(mod.validate(model,profile)==expected,f"{profile} {edit} 期望 {expected}")
    for test,field in (("mesh","meshes"),("joints","joints"),("parent","parent")):
        used=[]
        def mutant(x,profile):
            used.append(True)
            return mod.validate(replace(x,**{field:getattr(good,field)}),profile)
        ok=mod.TESTS[test](mutant)
        check(bool(used) and not ok,f"{test} 负向测试无法发现单项校验被移除")
    return {"checks":n,"failures":misses,"verdict":"block" if misses else "pass"}
