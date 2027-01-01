"""Build a body-free audit trail. Never call a service, even with the raw cache."""
from collections import Counter
from .storage import read, key, frozen, lines, PUBLIC, PRIVATE
from .inputs import DEV, days, load_day
from .settings import LIMIT
from .editor import edit
from .calls import Writer
from .build import check_entry

def require(test, where):
    if not test:
        raise ValueError(f"Evidence mismatch: {where}")

class RecordedWriter(Writer):
    """Reconstruct the candidate decisions from the actual provider returns."""
    def ask(self, stage, system, data, schema):
        from .settings import CREATOR, WRITER_OPTIONS
        from .storage import compact
        req = dict(model=CREATOR, user=compact(data), config=dict(system_instruction=system,
                   response_json_schema=schema.model_json_schema(), **WRITER_OPTIONS))
        ident = key(req)
        path = self.priv / 'writer' / ident
        receipt = read(path/'accepted.json')
        require(req == read(path/'request.json'), 'editor prompt')
        raw = read(path/f"{receipt['trial']}.json")['response']
        require(raw['model_version'] == CREATOR, 'creator identity')
        cand = raw['candidates'][0]
        require(cand['finish_reason'] == 'STOP', 'unfinished author reply')
        text = ''.join(p.get('text','') for p in cand['content']['parts'] if not p.get('thought'))
        obj = schema.model_validate_json(text).model_dump()
        require(key(obj) == receipt['result'], 'editor receipt')
        self.calls.append(dict(stage=stage, request=ident, result=key(obj)))
        return obj['items']

def agency(name):
    """Project service events, not prompts, bodies, model context or tracebacks."""
    priv = PRIVATE / name
    journal = lines(priv/'events.jsonl')
    require(journal and journal[-1]['event']=='complete', 'incomplete '+name)
    if name=='official':
        require(journal[-1].get('cmd')=='run', 'missing final test')
    fields = set('at event kind_id request trial result cause status board persona turn entry '
                 'pattern guess hit solved streak config digest cmd count free error'.split())
    public = [{k:v for k,v in item.items() if k in fields} for item in journal]
    # A repeated clue can yield the same payload on two *different* boards.
    # In that case the service request hash alone is not an observation ID.
    # Bind each physical receipt to the board and persona of its submission.
    frequency = Counter(e['request'] for e in public if e['event']=='submission')
    scopes = {}
    for e in reversed(public):
        rid=e.get('request')
        if frequency[rid] < 2:
            continue
        if e['event']=='submission':
            scopes[rid]=key([e['board'],e['persona'],rid])
        e['instance']=scopes[rid]
    receipts = {}
    for folder in (priv/'writer', priv/'player'):
        for req in sorted(folder.rglob('request.json')):
            path, rid = req.parent, req.parent.name
            require(key(read(req))==rid, 'request id')
            ack = read(path/'accepted.json')
            require(ack['request']==rid, 'request linkage')
            trials = []
            for n in range(1, ack['trial']+1):
                item = {'trial':n, 'start':read(path/f'{n}-start.json')['at']}
                if (path / f'{n}-failure.json').exists():
                    item['failure'] = read(path / f'{n}-failure.json')
                raw = path/f'{n}.json'
                if raw.exists():
                    r = read(raw)
                    require(r['request']==rid, 'reply id')
                    body = r['response']
                    item.update(end=r['at'], elapsed=r['elapsed'], sha=key(body))
                    for field in ['model_version','model','prompt_eval_count','eval_count','memory_floor_mib']:
                        if field in body:
                            item[field] = body[field]
                trials.append(item)
            require('failure' not in trials[-1] and 'sha' in trials[-1], 'accepted failure')
            instance=key([path.parent.parent.name,path.parent.name,rid]) if frequency[rid]>1 else rid
            require(instance not in receipts, 'nonunique request instance')
            receipts[instance] = dict(trials=trials, result=ack['result'])
    return dict(events=public, receipts=receipts)

def editorial_check(name, day, pool, build, sources):
    """This check needs the original bodies, which stay in the private workspace."""
    priv = PRIVATE/name
    d = priv/'days'/day
    articles = load_day(day)['articles']
    require(build['snapshot']==key(articles), 'snapshot digest')
    require({a['id']:{k:v for k,v in a.items() if k!='body'} for a in articles}==sources, 'sources')
    recorded = read(d/'editor.json')
    require(key(recorded)==build['output'], 'editor digest')
    original=edit(articles, RecordedWriter(priv,None))
    if (d/'first-editor.json').exists():
        from .coverage import extend,missing
        from .selector import make_pool
        evidence=read(PUBLIC/name/'days'/day/'coverage.json')
        require(original==read(d/'first-editor.json') and evidence['initial']==key(original), 'first incomplete draft')
        require(evidence['omitted']==missing(articles,original),'omitted story IDs')
        try:
            make_pool(day,original['accepted'])
        except ValueError as exc:
            require(str(exc)==evidence['reason'],'infeasibility evidence')
        else:
            raise ValueError('Coverage retry on a feasible first pool')
        original=extend(articles,original,RecordedWriter(priv,None))
        require(original==read(d/'extended-editor.json'),'bounded coverage expansion')
    require(original==recorded, 'editor decisions')
    require(build['calls']==recorded['calls'], 'editor requests')
    entries = recorded['accepted']
    require(len(entries)==build['approved'] and len(recorded['rejected'])==build['rejected'], 'review counts')
    for candidate in entries:
        check_entry(candidate,articles)
    from .selector import make_pool
    raw = read(d/'pool.json')
    require(key(make_pool(day,entries))==key(raw),'exact private grid search replay')
    require(key(raw)==build['pool'] and raw['search']==build['search'], 'private pool')
    require(pool.keys()==raw['options'].keys(), 'common pool')
    for bid, opt in raw['options'].items():
        for word in opt['board']['words']:
            full = opt['info'][word['id']]
            short = {k:v for k,v in full.items() if k not in ('review','evidence')}
            short.update(proof_hash=key([full['review'],full['evidence']]), method=full['review']['method'])
            require(short==pool[bid]['info'][word['id']], 'review linkage')
            combined = dict(full, **{k:word[k] for k in ('answer','clue','topic','source')})
            require(combined in entries, 'unapproved word')
        for field in ('board','editorial'):
            require(pool[bid][field]==opt[field], 'board linkage')
    return articles

def public_summary(name):
    priv=PRIVATE/name
    stats={}
    dates=[DEV] if name=='pilot' else [x['day'] for x in days()]
    for day in dates:
        raw=read(priv/'days'/day/'editor.json')
        stats[day]=dict(drafts=raw['drafts'],completions=raw['completions'],
                        reasons=dict(sorted(Counter(r['reason'] for r in raw['rejected']).items())),
                        accepted_after_dispute=sum(x['review'].get('second_pass', False) for x in raw['accepted']))
    return dict(**agency(name), reviews=stats)

def export(name):
    frozen(PUBLIC/name/'receipts.json',public_summary(name))

