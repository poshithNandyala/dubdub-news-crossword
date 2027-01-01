"""A single bounded coverage repair for a structurally empty held-out pool.

This extension was authorized after an incomplete author response, before any
test play. It cannot replace a feasible pool or select a puzzle based on scores.
"""
from .storage import ROOT, PUBLIC, PRIVATE, key, read, lines, frozen, save
from .editor import edit, norm
from .build import check_entry, build
from .calls import event, Writer, StopRun
from .inputs import load_day, days, verify_all
from .selector import make_pool
from .learning import calibrated
from .experiment import exclusive, preflight, specification, execute

SIZE=6

def missing(articles,first):
    covered={x['id'] for x in first['accepted']} | {r['entry']['id'] for r in first['rejected']}
    return [x['id'] for x in articles if x['id'] not in covered]

class OmittedOnly:
    """Leave all original candidates alone. Full context still reaches the headline judge."""
    def __init__(self,writer,omitted):
        self.writer=writer
        self.omitted=omitted
        self.calls=writer.calls
    def ask(self,stage,system,data,schema):
        if stage!='draft':
            return self.writer.ask(stage,system,data,schema)
        rest=[a for a in data if a['id'] in self.omitted]
        results=[]
        for start in range(0,len(rest),SIZE):
            batch=rest[start:start+SIZE]
            response=self.writer.ask('draft',system,batch,schema)
            allowed={a['id'] for a in batch}
            if any(x['id'] not in allowed for x in response):
                raise StopRun('Creator returned source outside coverage batch')
            results.extend(response)
        return results

def extend(articles,first,writer):
    omitted=missing(articles,first)
    if not omitted:
        raise StopRun('No omitted stories')
    more=edit(articles,OmittedOnly(writer,omitted))
    old={norm(x['clue']) for x in first['accepted']}
    if any(norm(x['clue']) in old for x in more['accepted']):
        raise StopRun('Duplicate across batches')
    return {k:first[k]+more[k] for k in ('accepted','rejected','drafts','completions','calls')}

def signature(spec,lock):
    return dict(official=key(spec),calibration=key(lock),
                module=key((ROOT/'crossword/coverage.py').read_text('utf8')),
                rule="Only after no legal board pool. Keep all earlier decisions. One pass on omitted article IDs in stable source order, up to six per batch. Same review, all original headlines and same search. No test play before the common lock.",
                maximum_batch=SIZE)

def repair():
    priv=PRIVATE/'official'
    pub=PUBLIC/'official'
    log=priv/'events.jsonl'
    with exclusive():
        preflight()
        spec=specification()
        lock=calibrated(lines(pub/'improvement.jsonl'))
        if spec!=read(pub/'spec.json') or lock!=read(pub/'calibration-lock.json') or verify_all()!=189:
            raise StopRun('Frozen configuration changed')
        if (pub/'test-lock.json').exists() or any(r['event']=='test_locked' for r in lines(log)):
            raise StopRun('Test choices already locked')
        amendment=signature(spec,lock)
        frozen(pub/'coverage-rule.json',amendment)
        for record in days():
            if record['role']!='test':
                continue
            day=record['day']
            d=priv/'days'/day
            if (d/'pool-lock.json').exists():
                continue
            if not (d/'editor.json').exists():
                build(priv,day)
                continue
            path=d/'first-editor.json'
            first=read(path if path.exists() else d/'editor.json')
            try:
                make_pool(day,first['accepted'])
            except ValueError as exc:
                if not str(exc).startswith('Insufficient legal boards on '):
                    raise
                reason=str(exc)
            else:
                if path.exists():
                    raise StopRun('Feasible board may not use a coverage repair')
                build(priv,day)
                continue
            articles=load_day(day)['articles']
            omitted=missing(articles,first)
            if not omitted or (d/'pool.json').exists():
                raise StopRun('No eligible coverage repair')
            frozen(path,first)
            receipt=dict(day=day,initial=key(first),reason=reason,omitted=omitted,first_calls=first['calls'],
                         initial_drafts=first['drafts'],initial_accepted=len(first['accepted']),
                         initial_rejected=len(first['rejected']),rule=key(amendment))
            frozen(pub/'days'/day/'coverage.json',receipt)
            event(log,'coverage',cmd=day,digest=key(receipt))
            print('One coverage pass',day,'omitted articles',len(omitted),flush=True)
            combined=extend(articles,first,Writer(priv,log))
            for x in combined['accepted']:
                check_entry(x,articles)
            frozen(d/'extended-editor.json',combined)
            # Both original and expanded records are retained independently.
            if read(d/'editor.json') not in (first,combined):
                raise StopRun('Unrecognized source record')
            save(d/'editor.json',combined)
            build(priv,day)
    execute('run')

