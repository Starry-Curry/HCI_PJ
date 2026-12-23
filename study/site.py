from study.verify import compute,E,ROOT
from gate.reviewer import load
import json
def render():
    rows,s=compute()
    for row in rows:
        k=row['id'];p=E/'frozen'/k
        log=load(p/'run.json')
        row.update(ev=load(p/'evidence.json'),issues=log['B']['issues'],log=log,
          failures=load(p/'contract.json')['failures'],kind=load(E/'session'/k/'review.json')['kind'],
          diff=(p/'change.diff').read_text('utf8'))
    raw=json.dumps(rows,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    html=(ROOT/'review/dashboard.html.in').read_text('utf8').replace('__DATA__',raw)
    (ROOT/'report/审查工作台.html').write_text(html,encoding='utf8',newline='\n')
if __name__=='__main__':render()
