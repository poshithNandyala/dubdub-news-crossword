"""Pre-play release vetoes. The only editable decision is to exclude a draft with a reason."""
from .protocol import *
from .author import raw,dates
from crossword.editor import contains, norm
from crossword.build import check_entry
from crossword.calls import event
from crossword.selector import make_pool
from crossword.verify import verify_pool,verify_sources
from crossword.learning import rank
from crossword.coverage import missing
import re

def scope_risk(item):
    """Suppress a partial geographic name or an invented name classification."""
    review=item['review']
    if review['method']=='exact headline completion':
        return ''
    full=review.get('full_name','').strip()
    clue=item['clue']
    answer=item['answer']
    if review.get('kind')=='ENTITY' and contains(full,answer) and norm(full)!=norm(answer):
        parts=[s for s in re.findall(r'\w+',full) if norm(s)!=norm(answer)]
        if re.search(r'\b(country|state|city|district|province|region|island|capital|territory|parliament|temple|association|institution)\b',clue,re.I):
            if not all(contains(clue,x) for x in parts):
                return 'Incomplete place or entity name for the type requested'
    if re.search(r'\b(first name|given name|surname|last name)\b',clue,re.I) and (
       len(full.replace('.',' ').split())<2 or not contains(full,answer)):
        return 'Article does not establish a complete personal name'
    return ''

def public_pairs(day,items,notes):
    """Link each exclusion to the original draft. Never rewrite its text or eligibility features."""
    require(isinstance(notes,dict) and set(notes)<=set(range(len(items))), 'veto indices')
    rows=[]
    for i,c in enumerate(items):
        reason=scope_risk(c) or notes.get(i,'')
        require(type(reason)==str and (not reason or len(reason.strip())>=8),'editorial reason')
        rows.append(dict(number=i,source=c['id'],answer=c['answer'],clue=c['clue'],digest=key(c),
                         support=c['headline_id'],visible_ids=c['visible_ids'],event=c['event'],
                         method=c['review']['method'],proof_hash=key([c['review'],c['evidence']]),
                         decision='exclude' if reason else 'eligible',reason=reason))
    return rows

def approve(day,notes):
    require(day in dates() and not SEAL.exists() and not (PRIV/'player').exists(),'pre-play eligibility')
    items=read(PRIV/'days'/day/'editor.json')['accepted']
    aa=raw(day)
    for c in items:
        check_entry(c,aa)
    rows=public_pairs(day,items,notes)
    output=OUT/day/'eligibility.json'
    frozen(output,rows)
    event(LOG,'eligibility',cmd=day,digest=key(rows))
    print(day,'eligible',sum(x['decision']=='eligible' for x in rows),'of',len(rows))

def reduced(option):
    info={}
    for wid,d in option['info'].items():
        fields={k:v for k,v in d.items() if k not in ('review','evidence')}
        fields.update(method=d['review']['method'],proof_hash=key([d['review'],d['evidence']]))
        info[wid]=fields
    return dict(board=option['board'],info=info,editorial=option['editorial'])

def build_pool(day):
    rows=read(OUT/day/'eligibility.json')
    items=read(PRIV/'days'/day/'editor.json')['accepted']
    require([x['digest'] for x in rows]==[key(c) for c in items],'original candidate order')
    accepted=[c for c,r in zip(items,rows) if r['decision']=='eligible']
    raw_pool=make_pool(day,accepted)
    return {bid:reduced(v) for bid,v in raw_pool['options'].items()},raw_pool

def make_day(day):
    require(not SEAL.exists() and not (PRIV/'player').exists(),'no changes once locked')
    require(day in dates(),'date')
    p=OUT/day
    index=read(p/'sources.json')
    verify_sources(index,day)
    pool,expanded=build_pool(day)
    verify_pool(pool,day,index)
    frozen(p/'pool.json',pool)
    frozen(p/'search.json',dict(discovered=expanded['discovered'],trace=expanded['search'],private_digest=key(expanded)))
    ranking=rank(pool,reference(),RULES['selector'])
    frozen(p/'rankings.json',ranking)
    event(LOG,'ranked',cmd=day,digest=key(ranking))
    print(day,len(pool),'ranked',ranking[0]['id'],flush=True)
    return pool[ranking[0]['id']]


def final_veto(day, positions):
    """Additional pre-lock evidence check. Preserve the proposal and its complete ranking."""
    from crossword.storage import save
    require(not SEAL.exists() and not (PRIV/'player').exists(), 'no post-play corrections')
    p=OUT/day
    earlier=p/'proposal'
    require(not earlier.exists() and not (p/'checks.json').exists(),'proposal already resolved')
    drafts=read(PRIV/'days'/day/'editor.json')['accepted']
    old=read(p/'eligibility.json')
    withheld={x['number']:x['reason'] for x in old if x['decision']=='exclude'}
    require(positions and all(old[i]['decision']=='eligible' for i in positions),'review must exclude a new item')
    revised=public_pairs(day,drafts,{**withheld,**positions})
    more=make_pool(day,[c for c,r in zip(drafts,revised) if r['decision']=='eligible'])
    pool={k:reduced(v) for k,v in more['options'].items()}
    verify_pool(pool,day,read(p/'sources.json'))
    result=rank(pool,reference(),RULES['selector'])
    for name in ('eligibility','pool','search','rankings'):
        frozen(earlier/(name+'.json'),read(p/(name+'.json')))
    frozen(earlier/'revision.json',dict(reasons={str(k):v for k,v in positions.items()},
        old_eligibility=key(old),revised=key(revised),old_rank=key(read(p/'rankings.json')),new_rank=key(result)))
    save(p/'eligibility.json',revised)
    save(p/'pool.json',pool)
    save(p/'search.json',dict(discovered=more['discovered'],trace=more['search'],private_digest=key(more)))
    save(p/'rankings.json',result)
    event(LOG,'rejected_before_play',cmd=day,digest=key(read(earlier/'revision.json')))
    return pool[result[0]['id']]

