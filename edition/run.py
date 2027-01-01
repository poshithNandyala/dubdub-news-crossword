"""One frozen release, one board per date, three isolated games per board."""
from .protocol import *
from .author import raw,dates
from .editorial import build_pool
from crossword.storage import now
from crossword.calls import event
from crossword.experiment import exclusive
from crossword.player import Engine, play, describe, preflight
from crossword.learning import rank
from crossword.settings import LIMIT
from crossword.stats import performance, brier
from crossword.verify import check_files, verify_pool, verify_sources
from crossword.schema import Puzzle
from crossword.evidence import agency

def entry(day,n,state,private=False):
    p=OUT/day
    index=read(p/'sources.json')
    verify_sources(index,day)
    meta=read(OUT/'topics.json')[day]
    require(list(index)==meta['ids'] and meta['digest']==read(p/'review.json')['snapshot'],'news manifest')
    pool=read(p/'pool.json')
    verify_pool(pool,day,index)
    if private:
        rebuilt,original=build_pool(day)
        require(pool==rebuilt and key(original)==read(p/'search.json')['private_digest'],'bounded board reconstruction')
    chosen=rank(pool,state,RULES['selector'])
    require(chosen==read(p/'rankings.json'),'frozen selector')
    winner=chosen[0]['id']
    files=['sources','review','eligibility','pool','rankings','search','checks']
    proofs={k:key(read(p/(k+'.json'))) for k in files}
    checks=read(p/'checks.json')
    words=pool[winner]['board']['words']
    require(set(checks)=={w['id'] for w in words},'missing editorial decision')
    for w in words:
        c=checks[w['id']]
        require(c['word']==key(w) and c['decision']=='pass' and len(c['reason'])>=15,'incomplete scope check')
    return dict(day=day,internal=winner,export=f'final-{n}',snapshot=meta['digest'],files=proofs)

def plan(private=False):
    state=reference()
    selected=[entry(d,n,state,private) for n,d in enumerate(dates(),1)]
    pubs=read(OUT/'publisher-check.json')
    for r in selected:
        check=pubs[r['day']]
        require(check['digest']==r['snapshot'] and set(check['evidence'])==set(read(OUT/r['day']/'sources.json')),'publisher check')
    return dict(protocol=key(RULES),topics=key(read(OUT/'topics.json')),check=key(pubs),
                cohort=key(read(OUT/'dates.json')),r5=key(state),provider=SPEC,
                scripts={p:key((ROOT/'edition'/p).read_text('utf8')) for p in
                         ('protocol.py','capture.py','author.py','editorial.py','publishers.py','run.py')},
                selected=selected)

def lock():
    with exclusive():
        require(not (PRIV/'player').exists() and not SEAL.exists(),'release already started')
        require(not any((FINAL/f'final-{i}.json').exists() for i in (1,2,3)), 'export exists')
        require(not any(x['event']=='submission' for x in lines(LOG)), 'no advance play')
        record=plan(private=True)
        frozen(SEAL,record)
        event(LOG,'release_locked',digest=key(record),config=SPEC)
        print('Locked before play',key(record))

def measure(game,option,state,first):
    turns=describe(option,game['plays'],state)
    return dict(day=game['news_date'],id=game['puzzle_id'],internal=option['board']['puzzle_id'],
                digest=key(game),attempts=turns,metrics=performance(game['plays'],first['predictions']),
                guess_brier=brier(turns,'visible'))

def evaluate():
    with exclusive():
        state=reference()
        record=read(SEAL)
        require(record==plan(), 'manifest drift')
        history=lines(LOG)
        require(any(e['event']=='release_locked' and e['digest']==key(record) for e in history),'lock receipt')
        require(not any(e['event']=='complete' for e in history),'completed release is read-only')
        cmd='resume' if any(e['event']=='start' for e in history) else 'start'
        event(LOG,cmd,config=SPEC,digest=key(record),free=preflight())
        try:
            results=[]
            for item in record['selected']:
                day=item['day']
                p=OUT/day
                opt=read(p/'pool.json')[item['internal']]
                articles=raw(day)
                engine=Engine(LOG)
                games=[]
                try:
                    for who in LIMIT:
                        games.append(play(opt,who,articles,PRIV,engine,LOG))
                        print(day,who,games[-1]['words_solved'],len(games[-1]['attempts']),flush=True)
                finally:
                    engine.release()
                exported=dict(opt['board'],puzzle_id=item['export'],plays=games)
                Puzzle.model_validate(exported)
                filename=FINAL/(item['export']+'.json')
                frozen(filename,exported)
                check_files([filename])
                m=measure(exported,opt,state,read(p/'rankings.json')[0])
                frozen(p/'results.json',m)
                results.append(m)
            require(state==reference() and record==plan(),'experiment changed')
            frozen(OUT/'outcomes.json',dict(lock=key(record),results=results))
            event(LOG,'complete',cmd='release',digest=key(results))
        except BaseException as exc:
            event(LOG,'paused',error=type(exc).__name__)
            raise
    frozen(OUT/'receipts.json',agency('release'))
    print('Three checked release games completed.')

