"""Produce one static HTML file directly from the checked games, never from a model."""
from .storage import PUBLIC, ROOT, read, lines, compact, key
from .inputs import DEV
from .referee import replay
from .release import issues

def record(base,day,phase,choices,selected,labels=None):
    d=base/'days'/day
    pool=read(d/'pool.json')
    boards={}
    for bid in dict.fromkeys(choices.values()):
        game=read(d/(bid+'.json'))
        option=pool[bid]
        plays={p['persona']:dict(score=p['words_solved'], stopped=p['gave_up'],
            turns=replay(game['words'],p)) for p in game['plays']}
        info={wid:{k:detail[k] for k in ('headline','visible_ids','method')}
              for wid,detail in option['info'].items()}
        boards[bid]=dict(words=game['words'],grid=game['grid'],info=info,plays=plays,
                         digest=key(game),editorial=option['editorial'])
    return dict(day=day,phase=phase,selected=selected,ids=choices,boards=boards,
                count=len(pool),labels=labels,notes=[f for f in issues() if f["day"]==day])

def dataset(pilot_only=False):
    pilot=PUBLIC/'pilot'
    pick=read(pilot/'days'/DEV/'choice.json')['winner']
    games=[record(pilot,DEV,'Development',dict(pilot=pick),'pilot')]
    if pilot_only:
        return dict(games=games,rounds=[],evaluation=None)
    base=PUBLIC/'official'
    rows=lines(base/'improvement.jsonl')
    for i,row in enumerate(rows,1):
        games.append(record(base,row['day'],f'Round {i}',dict(base=row['board']),'base'))
    summary=read(base/'evaluation.json')
    for i,d in enumerate(summary['days'],1):
        games.append(record(base,d['day'],f'Test {i}',d['ids'],summary['choice']))
    cols=['day','board','updates','after','measured','moved','diagnostic_winner','brier','winner_changed']
    return dict(games=games,rounds=[{c:r[c] for c in cols} for r in rows],evaluation=summary)

def render(pilot_only=False):
    template=(ROOT/'replay/template.html').read_text('utf8')
    data=compact(dataset(pilot_only)).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    return template.replace('<!--DATA-->',data)

