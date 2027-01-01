"""Same estimator and control flow for all arms. Only prior observations vary."""
from .forecast import LIMIT, GROUPS, Rates, snapshot, learn, enumerate_game
from .referee import public_slots
from .settings import DECISIONS

def initial():
    return dict(groups=snapshot(Rates()),bins={k:{h:dict(n=0,hits=0) for h in ['yes','no']} for k in GROUPS.values()})

def rate(state,group,visible,model):
    if model=='R0':return .5
    if model not in ('base','visible'):raise ValueError(model)
    p=state['groups'][group]['p']
    parts=state['bins'][group]
    if model=='base' or any(c['n']==0 for c in parts.values()):return p
    cell=parts['yes' if visible else 'no']
    strength=DECISIONS["shrink"]
    return (cell['hits']+strength*p)/(cell['n']+strength)

def update(state,attempts):
    import copy
    nxt=copy.deepcopy(state)
    nxt['groups']=learn(state['groups'],attempts)
    for r in attempts:
        if type(r.get('guess'))!=str or type(r.get('visible'))!=bool:raise ValueError("Missing submission")
        b=nxt['bins'][r['group']]['yes' if r['visible'] else 'no']
        b['n']+=1
        b['hits']+=int(r['hit'])
    for name,d in nxt['groups'].items():
        cells=nxt['bins'][name].values()
        if sum(b["n"] for b in cells)!=d["attempts"] or sum(b['hits'] for b in cells)!=d['hits']:
            raise ValueError("Group/split totals diverged")
    return nxt

def rank(pool,state,model):
    scores=[]
    for pid,option in pool.items():
        slots=public_slots(option['board']['words'])
        forecasts={}
        for who in LIMIT:
            chances={}
            for s in slots:
                f=option['info'][s.id]['views'][who]
                group=GROUPS[s.topic==who.removesuffix('_fan'), f['support']]
                chances[s.id]=rate(state,group,f['visible'],model)
            forecasts[who]=enumerate_game(slots,who,lambda s,_:chances[s.id])
        qs=[z["target"] for z in forecasts.values()]
        scores.append(dict(id=pid,worst=round(min(qs),10),mean=round(sum(qs)/3,10),
                           editorial=option['editorial']['score'],predictions=forecasts))
    return sorted(scores,key=lambda r:(-r['worst'],-r['mean'],-r['editorial'],r['id']))

def calibrated(rows):
    if len(rows)!=5:raise ValueError("Need all five calibration rounds")
    from .stats import brier
    attempts=[r for g in rows[1:] for r in g['attempts']]
    scores={m:brier(attempts,m) for m in ('base','visible')}
    chosen='visible' if scores['visible']<scores['base']-1e-12 else 'base'
    return dict(choice=chosen,calibration_brier=scores,n=len(attempts),state=rows[-1]['after'])

