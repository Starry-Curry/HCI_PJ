from study.verify import compute,E,ROOT
from gate.reviewer import load
import json
from study.judge import opinions
def render(reviews=E/"live/main"):
    rows,s=compute(reviews)
    sensitivity=load(E/'summary/boundaries.json')['counterexamples']
    judges=opinions()
    for row in rows:
        k=row['id'];p=E/'frozen'/k
        log=load(p/'run.json')
        row.update(second=judges[k],boundary=sensitivity.get(k),ev=load(p/'evidence.json'),issues=log['B']['issues'],log=log,
          failures=load(p/'contract.json')['failures'],kind=load(reviews/k/'review.json')['kind'],
          model_log=load(reviews/k/'run.json'),
          diff=(p/'change.diff').read_text('utf8'))
    raw=json.dumps(rows,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    html=(ROOT/'review/dashboard.html.in').read_text('utf8').replace('__DATA__',raw)
    (ROOT/'report/审查工作台.html').write_text(html,encoding='utf8',newline='\n')
if __name__=='__main__':render()
