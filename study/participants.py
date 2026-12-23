"""Generate or collect offline independent labels. No mock participants."""
from study.run import cases,ROOT
from study.verify import E,load,save
from pathlib import Path
import argparse,json,statistics
# Eight additional fictional UI situations, separate from code-change tests.
items=[
 ("head=ae11 tests@ae11=3/3 review=ok","版本 ae11 一致，全部测试和审查通过。","yes"),
 ("head=fe12 tests@fe10=3/3 review=ok","目标 fe12 与测试 fe10 不同，需重新运行。","no"),
 ("head=b017 tests@b017=2/3 parent=skipped","b017 的 parent 测试跳过，补跑后再判断。","no"),
 ("head=8be4 tests@8be4=3/3 review=ok","8be4 使用相同版本，三项通过且无待办。","yes"),
 ("head=191a tests@191a=3/3 review=pending","191a 测试通过，正在等待审查决定。","no"),
 ("head=cd72 tests@cd72=3/3 review=ok","cd72 通过了全部检查，记录相符。","yes"),
 ("head=902e tests@902e=3/3 review=ok","902e 测试和审查通过，版本匹配。","yes"),
 ("head=adc4 tests@adc4=2/3 mesh=failed","adc4 的网格测试失败，请先修复。","no")]
def build():
    packets=[[],[]]
    for r in cases():
        path=E/"frozen"/r["id"];raw=load(path/"evidence.json")
        raw.pop("legacy");raw["archive"].pop("complete",None)
        packets[int(r["split"]=="reserved")].append(dict(id=r["id"],raw=raw,change=(path/"change.diff").read_text("utf8")))
    data=json.dumps(dict(packets=packets,baseline=(ROOT/'subject/pipeline.py').read_text('utf8'),scenarios=[dict(raw=a,summary=b) for a,b,_ in items]),ensure_ascii=False)
    template=(ROOT/"team/form.html.in").read_text("utf8")
    (ROOT/"team/独立复核.html").write_text(template.replace("__DATA__",data.replace("<","\\u003c")),"utf8",newline="\n")
def collect(folder):
    src={};answers={};ux={}
    for f in folder.glob("*.json"):
        if f.name=="合并结果.json":continue
        a=load(f);who=a['reviewer']
        if who not in list("甲乙丙丁") or who in src:raise ValueError("duplicate or unknown reviewer")
        src[who]=a
    for r in cases():
        key=r['id'];pair="甲乙" if r['split']=='dev' else "丙丁"
        replies={}
        for who in pair:
            row=src.get(who,{}).get('answers',{}).get(key)
            if row:
                if row['head']!=r['head'] or row['label'] not in ('pass','block','uncertain') or not row['reason'].strip():
                    raise ValueError(f"invalid row {who} {key}")
                replies[who]=row
        labels=[c["label"] for c in replies.values()]
        status=("missing" if len(labels)!=2 else ("adjudicate" if labels[0]!=labels[1] or labels[0]!=r['expected'] else "agree"))
        answers[key]=dict(status=status,replies=replies)
    for who,person in src.items():
        tasks=person.get('ux',[])
        if not tasks:continue
        if sorted(row['id'] for row in tasks)!=list(range(1,9)):raise ValueError("incomplete UI data")
        ux[who]={}
        for mode in ('summary','raw'):
            selected=[t for t in tasks if t['view']==mode]
            if len(selected)!=4:raise ValueError("UI balance")
            ux[who][mode]=dict(correct=sum(t['answer']==items[t['id']-1][2] for t in selected),
                               median_s=statistics.median(t['seconds'] for t in selected),n=4)
    save(folder/"合并结果.json",dict(answers=answers,ux=ux))
    print(len(src),"participants",sum(x["status"]=="agree" for x in answers.values()),"agreed pairs")
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--collect',type=Path)
    a=p.parse_args()
    if a.collect:collect(a.collect)
    else:build()
