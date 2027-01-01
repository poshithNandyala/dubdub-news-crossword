"""Paired, date-level outcomes. Every comparison retains ties and regressions."""
from statistics import mean
from .settings import POLICIES
from .forecast import LIMIT
from .learning import calibrated

def distance(n):return max(5-n,0,n-6)

def brier(rows,model):
    return mean((x['probabilities'][model]-int(x['hit']))**2 for x in rows)

def calibration(rows,model):
    out=[]
    for j in range(5):
        sample=[x for x in rows if min(4,int(5*x['probabilities'][model]))==j]
        if sample:
            out.append(dict(lower=j/5,upper=(j+1)/5,n=len(sample),forecast=mean(x['probabilities'][model] for x in sample),
                observed=mean(int(x['hit']) for x in sample)))
    return out

def performance(plays,forecasts):
    scores={x["persona"]:x['words_solved'] for x in plays}
    hits=[distance(s)==0 for s in scores.values()]
    return dict(scores=scores,hits=sum(hits),all_three=all(hits),distance=mean(distance(x) for x in scores.values()),
                early=sum(len(p["attempts"])<8 for p in plays),
                target_brier=mean((forecasts[p]['target']-int(distance(s)==0))**2 for p,s in scores.items()),
                forecast_target={p:forecasts[p]["target"] for p in scores},
                expected={p:forecasts[p]['expected'] for p in scores})

def summary(days):
    return dict(band=sum(g['hits'] for g in days),all_three=sum(g['all_three'] for g in days),
        distance=mean(g['distance'] for g in days),early=sum(g['early'] for g in days),
        target_brier=mean(g["target_brier"] for g in days),
        expected_band=sum(sum(g['forecast_target'].values()) for g in days))

def paired_delta(vals):
    leave=[mean(vals[:i]+vals[i+1:]) for i in range(len(vals))]
    return dict(by_date=vals,mean=mean(vals),leave_one_out=leave,range=[min(leave),max(leave)])

def evaluate(rows,days):
    lock=calibrated(rows)
    choice=lock['choice']
    totals={m:summary([day["arms"][m] for day in days]) for m in POLICIES}
    obs=[r for d in days for r in d['base_turns']]
    metrics={m:dict(brier=brier(obs,m),bins=calibration(obs,m),
        daily=[brier(d["base_turns"],m) for d in days]) for m in POLICIES}
    diffs=paired_delta([brier(d["base_turns"],'visible')-brier(d["base_turns"],'base') for d in days])
    deltas={}
    for a,b in [('visible','base'),(choice,'R0'),('base','R0')]:
        deltas[a+'_minus_'+b]=dict(distance=paired_delta([d['arms'][a]['distance']-d['arms'][b]['distance'] for d in days]),
            changed=[d['day'] for d in days if d['ids'][a]!=d['ids'][b]])
    return dict(choice=choice,calibration=lock['calibration_brier'],n=len(obs),arms=totals,prediction=metrics,
        brier_delta=diffs,comparisons=deltas,
        days=[{k:v for k,v in d.items() if k!='base_turns'} for d in days])

