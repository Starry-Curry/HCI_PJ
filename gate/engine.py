"""Fail-closed checks for release artifacts and commit-bound reviews."""
import re, hashlib, json, time
from pathlib import Path, PurePosixPath

def digest(data): return hashlib.sha256(data).hexdigest()

def rules(ev,version="1.1"):
    """No dependence on scenario IDs, labels, reference patches, or solutions."""
    out=[]
    def require(ok,code,where,reason,action):
        if not ok: out.append(dict(code=code,at=where,reason=reason,action=action))
    target=ev.get("head")
    base=ev.get("base")
    m,r,arc=ev.get("manifest") or {},ev.get("record") or {},ev.get("archive") or {}
    require(bool(re.fullmatch("[0-9a-f]{40}",str(target))) and bool(re.fullmatch("[0-9a-f]{40}",str(base)))
            and base!=target and ev.get("checkout")==target and r.get("head")==target
            and m.get("head")==target and r.get("base")==base,
            "BIND","manifest.head / validation.head,base","验证、检出和目标提交没有完全对应","重新检出目标提交，重新生成测试与验证记录")
    require(r.get("task1_checks_passed") is True and ev.get("legacy")=="pass",
            "LEGACY","SUBMISSION_STATUS.json","验证未通过或未生成完整包","查看打包日志并修复阻断条件")
    raw=r.get("sha256")
    normalized=str(raw).lower() if version=="1.1" else str(raw)
    require(bool(re.fullmatch("[a-f0-9]{64}",normalized)) and
            normalized==ev.get("file_sha")==arc.get("sha") and
            r.get("bytes")==arc.get("bytes")==ev.get("size") and arc.get("count")==1,
            "FILE","task1_validation.sha256 / ZIP","文件摘要缺失、不一致或包内条目异常","重新验证同一个 GLB，比较包内字节")
    name=r.get("path")
    validpath=name in ("Yushu-G1-2.glb","./Yushu-G1-2.glb") if version=="1.1" else name=="Yushu-G1-2.glb"
    require(r.get("source")=="self" and r.get("origin")=="local-build" and validpath,
            "SOURCE","validation.source / path","来源或工作区不符合发布契约","使用当前工作区的本地产物，核对相对路径")
    for test in ("mesh","joints","parent"):
        result=(m.get("tests") or {}).get(test)
        require(result=="pass","TEST","manifest.tests."+test,f"必需测试 {test} 状态为 {result}","去掉过滤条件，修复并重跑该测试")
    h=m.get("attempts") or []
    seq=[x.get("seq") for x in h]
    valid=bool(seq) and all(type(i) is int and i>0 for i in seq) and seq==sorted(set(seq))
    require(valid and m.get("selected")==seq[-1] and h[-1].get("state")=="passed",
            "ATTEMPT","manifest.attempts","最近一次尝试未成功或选中了旧结果","确认最后一次运行的状态，不可回退到旧成功")
    return out

def binding(e):
    return digest(json.dumps(e,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode())

def validate(review,ev):
    if not review:return "审查记录缺失"
    if review.get("head")!=ev["head"] or review.get("evidence")!=binding(ev):return "审查记录已过期"
    if review.get("risk") not in ("low","high","uncertain"):return "风险字段无效"
    if not all(isinstance(review.get(k),str) and review[k].strip() for k in ("kind","reason","action","file")):return "审查字段不完整"
    if review["file"] not in ev["changed"] or type(review.get("line"))!=int or review["line"] not in ev["changed"][review["file"]]:
        return "审查位置无法绑定到本次新增行"
    return ""

def decide(ev,findings,review,approval=None):
    if ev.get("legacy")!="pass" or findings:return "block"
    if validate(review,ev):return "review"
    if review["risk"]=="low":return "pass"
    if approval and approval.get("head")==ev["head"] and approval.get("review")==binding(review) and \
       all(str(approval.get(k,"")).strip() for k in ("reviewer","reason","at")) and approval.get("decision") in ("pass","block"):
        return approval["decision"]
    return "review"

def records(ev,review,version="1.1"):
    errors=rules(ev,version)
    return dict(A=ev["legacy"],B="block" if errors else ev["legacy"],
                C=decide(ev,[],review),D=decide(ev,errors,review),
                violations=errors,review_error=validate(review,ev),version=version)
