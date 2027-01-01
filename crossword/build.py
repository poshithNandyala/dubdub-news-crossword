"""Static pool builder. Executed separately from the hidden player."""
import sys
from .inputs import load_day
from .storage import ROOT,PRIVATE,read,frozen,save,key
from .calls import Writer,event
from .editor import edit,rules,evidence_in,visibility,title_proof
from .selector import make_pool
from .schema import Board
from .forecast import LIMIT

def check_entry(c,articles):
    idx={a['id']:a for a in articles}
    a=idx[c['id']]
    if rules(c,a):raise ValueError("Editorial gate changed")
    if c['topic']!=a['topic'] or c['source']!={k:a[k] for k in ('published_date','url','title')}:
        raise ValueError("Source substitution")
    if c["review"]["method"]=="independent":
        if c['review']['decision']!="PASS" or not evidence_in(c['review']['proof'],a,c['answer']):
            raise ValueError("Missing reviewer evidence")
        h=title_proof(c,c['review']['headline_judgment'],articles)
    else:
        if '___' not in c['clue'] or c['evidence']!=a['title']:raise ValueError("Incomplete cloze evidence")
        h=c['id']
    v=visibility(c['answer'],articles)
    expected={p:dict(support=bool(h),visible=bool(v)) for p in LIMIT}
    if c["headline_id"]!=h or c["headline"]!=bool(h) or c["views"]!=expected or c["visible_ids"]!=v:
        raise ValueError("Inconsistent headline flags")

def build(priv,day):
    articles=load_day(day)['articles']
    d=priv/'days'/day
    output=d/'editor.json'
    if not output.exists():
        result=edit(articles,Writer(priv,priv/'events.jsonl'))
        frozen(output,result)
    c=read(output)
    for candidate in c['accepted']:check_entry(candidate,articles)
    path=d/'pool.json'
    if not path.exists():
        options=make_pool(day,c['accepted'])
        frozen(path,options)
    options=read(path)
    for option in options["options"].values():Board.model_validate(option['board'])
    record=dict(day=day,output=key(c),pool=key(options),approved=len(c['accepted']),rejected=len(c['rejected']),boards=len(options['options']))
    frozen(d/'pool-lock.json',record)
    print("Created",day,"approved",record['approved'],"eligible boards",record['boards'],flush=True)

if __name__=="__main__":
    build(PRIVATE/sys.argv[1],sys.argv[2])

