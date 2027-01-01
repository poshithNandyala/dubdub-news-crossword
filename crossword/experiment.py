"""Single-writer experiment. Board IDs never contain a policy or a run label."""
import os,sys,subprocess,contextlib,time
from pathlib import Path
from .storage import ROOT,PRIVATE,PUBLIC,read,key,frozen,save,jsonl,lines
from .settings import specification,POLICIES,LIMIT
from .inputs import DEV,days,load_day,verify_all
from .calls import event,StopRun,Resources
from .player import Engine,play,describe,preflight
from .learning import initial,rank,update,calibrated
from .stats import performance,brier,evaluate
from .schema import Puzzle

def paths(name):
    if name not in ('pilot','official'):raise ValueError(name)
    return PRIVATE/name,PUBLIC/name

def prepare(name,day):
    priv,pub=paths(name)
    d=priv/'days'/day
    if not (d/'pool-lock.json').exists():
        subprocess.run([sys.executable,'-B','-u','-m','crossword.build',name,day],cwd=ROOT,check=True)
    receipt=read(d/'pool-lock.json')
    raw=read(d/'pool.json')
    editor=read(d/'editor.json')
    if key(raw)!=receipt['pool'] or key(editor)!=receipt['output']:
        raise StopRun("Pool or review changed")
    articles=load_day(day)['articles']
    index={a['id']:{k:v for k,v in a.items() if k!='body'} for a in articles}
    # Public projections keep the identifiers and verdicts, without including private bodies.
    public={}
    for k,c in raw['options'].items():
        info={}
        for wid,detail in c['info'].items():
            flags={f:v for f,v in detail.items() if f not in ('review','evidence')}
            flags['proof_hash']=key([detail['review'],detail['evidence']])
            flags['method']=detail['review']['method']
            info[wid]=flags
        public[k]=dict(board=c['board'],info=info,editorial=c['editorial'])
    target=pub/'days'/day
    frozen(target/'pool.json',public)
    frozen(target/'sources.json',index)
    frozen(target/'build.json',dict(receipt,public_pool=key(public),snapshot=key(articles),
        calls=editor['calls'],search=raw["search"],discovered=raw["discovered"]))
    return public

def solve(name,day,ids):
    priv,pub=paths(name)
    log=priv/'events.jsonl'
    directory=pub/'days'/day
    pool=read(directory/'pool.json')
    articles=load_day(day)['articles']
    boards=list(dict.fromkeys(ids))
    engine=Engine(log)
    try:
        # Fixed persona-major order so repeated readings can reuse only their common prefix.
        for who in LIMIT:
            for bid in boards:
                result=play(pool[bid],who,articles,priv,engine,log)
                print(day,bid[:8],who,result['words_solved'],len(result['attempts']),flush=True)
    finally:engine.release()
    result={}
    for bid in boards:
        plays=[read(priv/'player'/bid/p/'game.json') for p in LIMIT]
        game=dict(pool[bid]['board'],plays=plays)
        Puzzle.model_validate(game)
        frozen(directory/(bid+'.json'),game)
        result[bid]=game
    return result

def progress(day,options,game,state,ranking):
    first=ranking[0]
    if game['puzzle_id']!=first["id"]:raise ValueError("Wrong policy winner")
    attempts=describe(options[first['id']],game["plays"],state)
    after=update(state,attempts)
    rescore=rank(options,after,"base")
    numbers=performance(game['plays'],first['predictions'])
    sensitivity={m:brier(attempts,m) for m in POLICIES}
    changed=[dict(group=g,hits=a['hits']-state['groups'][g]['hits'],attempts=a['attempts']-state['groups'][g]['attempts'],
                  before=state['groups'][g]['p'],after=a['p']) for g,a in after['groups'].items()]
    return dict(day=day,board=first['id'],pool=key(options),rankings=key(ranking),
        before=state,attempts=attempts,after=after,updates=changed,measured=numbers,brier=sensitivity,
        residual={p:numbers["scores"][p]-numbers["expected"][p] for p in LIMIT},
        diagnostic_winner=rescore[0]['id'],reranked=key(rescore),
        winner_changed=first["id"]!=rescore[0]["id"],
        moved=sum(a['id']!=b['id'] for a,b in zip(ranking,rescore)))

def calibrate(name,dates):
    priv,pub=paths(name)
    state=initial()
    rows=[]
    frozen(pub/'R0.json',state)
    for i,day in enumerate(dates,1):
        options=prepare(name,day)
        incoming=rank(options,state,'base')
        bid=incoming[0]['id']
        path=pub/'days'/day
        frozen(path/'base-ranking.json',incoming)
        frozen(path/'choice.json',dict(input_state=key(state),pool=key(options),winner=bid))
        games=solve(name,day,[bid])
        row=progress(day,options,games[bid],state,incoming)
        state=row['after']
        frozen(path/'round.json',row)
        frozen(pub/f"R{i}.json",state)
        rows.append(row)
        jsonl(pub/'improvement.jsonl',rows)
        print('Round',i,row['measured']['scores'],'observations',len(row['attempts']),'changed',row['winner_changed'],flush=True)
    return rows

def lock_test(dates,lock):
    priv,pub=paths("official")
    choices=[]
    for day in dates:
        opts=prepare("official",day)
        winners={}
        for m in POLICIES:
            rankings=rank(opts,lock['state'],m)
            frozen(pub/'days'/day/(m+'-ranking.json'),rankings)
            winners[m]=rankings[0]['id']
        choices.append(dict(day=day,pool=key(opts),ids=winners,chosen=winners[lock['choice']]))
    frozen(pub/'test-lock.json',dict(calibration=key(lock),selections=choices))
    if not any(r['event']=='test_locked' for r in lines(priv/'events.jsonl')):
        event(priv/'events.jsonl','test_locked',digest=key(choices))
    return choices

def day_result(item,options,games,rankings,state):
    ids=item['ids']
    result={m:performance(games[bid]['plays'],rankings[m][0]['predictions']) for m,bid in ids.items()}
    base=ids['base']
    turns=describe(options[base],games[base]['plays'],state)
    return dict(**item,arms=result,base_turns=turns,
                unique=len(set(ids.values())),brier={m:brier(turns,m) for m in POLICIES})

def heldout(dates,rows,lock):
    priv,pub=paths('official')
    choices=lock_test(dates,lock)
    results=[]
    for item in choices:
        day=item['day']
        path=pub/'days'/day
        pool=read(path/'pool.json')
        ids=item['ids']
        if item['pool']!=key(pool):raise StopRun("Pool mismatch")
        games=solve('official',day,ids.values())
        rankings={m:read(path/(m+'-ranking.json')) for m in POLICIES}
        result=day_result(item,pool,games,rankings,lock['state'])
        frozen(path/'evaluation.json',result)
        frozen(pub/'final'/(day+'.json'),games[item['chosen']])
        results.append(result)
        print("Held out",day,len(games),"unique puzzles",flush=True)
    frozen(pub/'evaluation.json',evaluate(rows,results))

@contextlib.contextmanager
def exclusive():
    PRIVATE.mkdir(parents=True,exist_ok=True)
    with (PRIVATE/'runner.lockfile').open('a+b') as f:
        if os.name=='nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def compatible_smoke(old, current):
    if old == current:
        return True
    # Only the archived preflight amendment is eligible. Prompts, decoders,
    # selection and observations are unchanged. See docs/PREFLIGHT.md.
    if key(old) != "a8654e812be00670209509d8ee9288f8cd130023d827742dd4d7dfdd3e38cf81":
        return False
    from copy import deepcopy
    migrated = deepcopy(current)
    for label in ('inputs', 'settings', 'experiment'):
        migrated['modules'][label] = old['modules'][label]
    migrated['modules'].pop('build')
    return migrated == old

def execute(cmd):
    name='pilot' if cmd=='smoke' else 'official'
    priv,pub=paths(name)
    log=priv/'events.jsonl'
    if cmd not in ('smoke','freeze','train','run'):raise ValueError(cmd)
    with exclusive():
        spec=specification()
        if cmd=='freeze':
            pilot=PUBLIC/'pilot'
            if not compatible_smoke(read(pilot/'spec.json'),spec) or not (pilot/'R1.json').exists():
                raise StopRun("Complete smoke with these exact modules first")
            resources=preflight()
            frozen(priv/'validated-precommit.json',spec)
            count=verify_all()
            frozen(pub/'spec.json',spec)
            event(log,'frozen',config=key(spec),count=count,free=resources)
            print("Frozen",key(spec),"verified",count)
            return
        if cmd=='smoke':frozen(pub/'spec.json',spec)
        if read(pub/'spec.json')!=spec:raise StopRun("Changed experimental configuration")
        resources=preflight()
        history=lines(log)
        event(log,'resume' if any(e['event']=='start' for e in history) else 'start',
              cmd=cmd,config=key(spec),free=resources)
        try:
            if cmd=='smoke':
                calibrate(name,[DEV])
            else:
                verify_all()
                cal=[r['day'] for r in days() if r['role']=='calibration']
                test=[r['day'] for r in days() if r['role']=='test']
                rows=calibrate(name,cal)
                lock=calibrated(rows)
                frozen(pub/'calibration-lock.json',lock)
                print("Calibration lock",lock['choice'],lock["calibration_brier"],flush=True)
                if cmd=='run':heldout(test,rows,lock)
            event(log,'complete',cmd=cmd)
        except BaseException as exc:
            event(log,'paused',cmd=cmd,error=type(exc).__name__)
            raise

