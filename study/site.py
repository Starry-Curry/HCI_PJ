from study.verify import compute,E,ROOT
from gate.reviewer import load
import json
from study.judge import opinions
from study.confirmed import F, read_csv, audit
from study.confirm import protocol


def confirmed_rows():
    """Separate A/B data; no GPT assessment or release authorization for these rows."""
    pairs, _ = audit()
    validations = read_csv(F / "labels.csv")
    followup = load(F / "diagnosis.json")["cases"]
    result = []
    for c, pair, label in zip(protocol()["changes"], pairs, validations):
        key = c["key"]
        path = F / key
        result.append(dict(**pair, family=c["title"], rule=c["rule"], basis=label["basis"],
                           followup=followup[key], ev=load(path / "evidence.json"),
                           log=load(path / "run.json"), probe=load(path / "contract.json"),
                           diff=(path / "change.diff").read_text("utf8")))
    return result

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
    extra=json.dumps(confirmed_rows(),ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    html=html.replace('__CONFIRM__',extra)
    (ROOT/'report/审查工作台.html').write_text(html,encoding='utf8',newline='\n')
if __name__=='__main__':render()
