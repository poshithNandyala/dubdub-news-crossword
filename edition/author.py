"""Prepare new evidence and candidate pairs. No access to any release outcomes."""
from collections import Counter
from .protocol import *
from crossword.inputs import validate
from crossword.calls import Writer,event
from crossword.build import check_entry
from crossword.editor import edit
from crossword.player import preflight
from crossword.experiment import exclusive
from crossword.coverage import missing, extend

def dates():
    require(read(OUT/'protocol.json')==RULES,'rules')
    manifest=read(OUT/'dates.json')
    ordered=validate_dates(manifest['days'])
    skipped=manifest['skipped']
    require(sorted(ordered[:2]+[x['day'] for x in skipped])==[f'2026-12-{i}' for i in range(17,1+int(ordered[1][-2:]))],'eligible chronology')
    return ordered

def raw(day):
    meta=read(OUT/'topics.json')[day]
    path=PRIV/'news'/(day+'.json')
    return validate(read(path),dict(day=day,counts=meta['counts'],digest=meta['digest']))['articles']

def prepare(day):
    meta=read(OUT/'topics.json')[day]
    x=read(PRIV/'collection'/(day+'.json'))
    validate(x,x)
    require(meta['capture']==x['digest'],'original publisher pack')
    require(set(meta['excluded'])|set(meta['ids'])=={a['id'] for a in x['articles']},'topic review')
    kept=[a for a in x['articles'] if a['id'] not in meta['excluded']]
    require([a['id'] for a in kept]==meta['ids'],'feed order')
    frozen(PRIV/'news'/(day+'.json'),dict(x,articles=kept,digest=key(kept),
           counts=dict(Counter(a['topic'] for a in kept))))
    articles=raw(day)
    frozen(OUT/day/'sources.json',{a['id']:{k:v for k,v in a.items() if k!='body'} for a in articles})
    d=PRIV/'days'/day
    if not (d/'first.json').exists():
        first=edit(articles,Writer(PRIV,LOG))
        frozen(d/'first.json',first)
    first=read(d/'first.json')
    result=first
    omitted=missing(articles,first)
    coverage=len({c['event'] for c in first['accepted']})
    if coverage<8 and omitted:
        if not (d/'expanded.json').exists():
            event(LOG,'coverage',day=day,missing=omitted)
            frozen(d/'expanded.json',extend(articles,first,Writer(PRIV,LOG)))
        result=read(d/'expanded.json')
    for c in result['accepted']:
        check_entry(c,articles)
    frozen(d/'editor.json',result)
    frozen(OUT/day/'review.json',dict(snapshot=key(articles),drafts=result['drafts'],approved=len(result['accepted']),
        title_completions=result['completions'],rejected=dict(Counter(x['reason'] for x in result['rejected'])),
        first=key(first),full=key(result),calls=result['calls'],expanded=first!=result))
    print(day,'entries',len(result['accepted']),'peer reviews',len(result['calls']),'events',len({c['event'] for c in result['accepted']}),flush=True)

def author():
    with exclusive():
        reference()
        require(not SEAL.exists(),'unlocked inputs required')
        event(LOG,'author',config=key(RULES),free=preflight(),topics=key(read(OUT/'topics.json')))
        for day in dates():
            prepare(day)
        event(LOG,'authored')

