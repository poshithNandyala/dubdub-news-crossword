"""No network or generation. Check the submission independently against its lock."""
import json
from collections import Counter
from .protocol import *
from .author import raw,dates
from .run import plan,measure
from .editorial import public_pairs, reduced
from crossword.build import check_entry
from crossword.evidence import agency,RecordedWriter
from crossword.editor import edit,visibility,norm
from crossword.coverage import extend
from crossword.learning import rank
from crossword.settings import LIMIT,MODEL,CREATOR
from crossword.referee import Referee,replay
from crossword.player import request,validate
from crossword.schema import Puzzle
from crossword.verify import check_files,verify_pool

def verify_choices(day,state,private):
    p=OUT/day
    meta=read(p/'review.json')
    sources=read(p/'sources.json')
    items=read(p/'eligibility.json')
    require(len(items)==meta['approved'] and
            meta['drafts']+meta['title_completions']==len(items)+sum(meta['rejected'].values()),'draft accounting')
    by_key={}
    for i,row in enumerate(items):
        require(i==row['number'] and row['source'] in sources,'candidate source')
        require(row['decision']==('exclude' if row['reason'] else 'eligible'),'editor decision')
        if row['decision']=='eligible':
            by_key[row['source'],row['clue'],row['answer']]=row
    pool=read(p/'pool.json')
    for opt in pool.values():
        for w in opt['board']['words']:
            flags=opt['info'][w['id']]
            r=by_key[flags['id'],w['clue'],w['answer']]
            require(flags['proof_hash']==r['proof_hash'] and flags['headline_id']==r['support'] and
                    flags['visible_ids']==r['visible_ids'] and flags['method']==r['method'],'evidence-to-board link')
    if (p/'proposal').exists():
        q=p/'proposal'
        old=read(q/'eligibility.json')
        amendment=read(q/'revision.json')
        require(key(old)==amendment['old_eligibility'] and key(items)==amendment['revised'],'veto chain')
        prior=read(q/'pool.json')
        verify_pool(prior,day,sources)
        require(rank(prior,state,'visible')==read(q/'rankings.json') and
                key(read(q/'rankings.json'))==amendment['old_rank'] and
                key(read(p/'rankings.json'))==amendment['new_rank'],'historical and current proposal')
        require(len(items)==len(old),'same draft set')
        for i,row in enumerate(old):
            if str(i) in amendment['reasons']:
                require(items[i]==dict(row,decision='exclude',reason=amendment['reasons'][str(i)]),'only exclusions')
            else:
                require(items[i]==row,'unchanged eligibility')
    if private:
        docs=raw(day)
        require(sources=={a['id']:{k:v for k,v in a.items() if k!='body'} for a in docs},'private feed')
        h=read(OUT/'publisher-check.json')[day]
        require(h['evidence']=={a['id']:key(a) for a in docs},'second publisher retrieval')
        original=edit(docs,RecordedWriter(PRIV,None))
        require(key(original)==meta['first'],'cached provider response')
        output=extend(docs,original,RecordedWriter(PRIV,None)) if meta['expanded'] else original
        require(key(output)==meta['full'] and output['calls']==meta['calls'],'review pass')
        for x in output['accepted']:
            check_entry(x,docs)
        require(items==public_pairs(day,output['accepted'],{j:r['reason'] for j,r in enumerate(items) if r['reason']}),'all decisions')
    return meta['calls']

def check_input(who,articles,view,payload):
    """Independently constrain fields and reconstruct the viewer-specific input."""
    require(payload==request(who,articles,view),'raw request')
    raw_prompt=payload['prompt'].split('<|im_start|>user\n')[1].split('<|im_end|>')[0]
    content=json.loads(raw_prompt)
    reading=[]
    for a in articles:
        r={'headline':a['title']}
        if a['topic']==who.removesuffix('_fan'):
            r['body']=a['body']
        reading.append(r)
    allowed=dict(persona=who,reading=reading,turn={'clue':view['clue'],'pattern':view['pattern']},
                 word_length=len(view['pattern']))
    require(content==allowed and not set(payload)&{'context','tools','messages'},'persona isolation')

def journal(data,lock):
    rows=data['events']
    receipts=data['receipts']
    require(rows[-1]['event']=='complete','incomplete run')
    seal=[i for i,x in enumerate(rows) if x['event']=='release_locked']
    require(len(seal)==1 and rows[seal[0]]['digest']==key(lock),'release lock event')
    intents=set()
    accepted=set()
    submits={}
    faults=0
    for i,e in enumerate(rows):
        kind=e['event']
        if kind in ['request','accepted','failure']:
            rid=e.get('instance',e['request'])
            role=e['kind_id']
            require((i>seal[0])==(role=='player'),'data split')
            receipt=receipts[rid]
            trial=e['trial']
            turn=receipt['trials'][trial-1]
            require(1<=trial<=3 and turn['trial']==trial,'bounded service trial')
            if kind=='request':
                require((rid,trial) not in intents,'duplicate trial')
                intents.add((rid,trial))
            else:
                require((rid,trial) in intents,'request before response')
            if kind=='failure':
                faults+=1
                require(all(e[k]==v for k,v in turn['failure'].items()),'service failure')
            if kind=='accepted':
                require(rid not in accepted and receipt['result']==e['result'] and trial==len(receipt['trials']),'single accepted reply')
                require('failure' not in turn and len(turn['sha'])==64,'successful response')
                require(turn['model']==MODEL if role=='player' else turn['model_version']==CREATOR,'provider identity')
                accepted.add(rid)
        if kind=='submission':
            label=e['board'],e['persona'],e['turn']
            require(i>seal[0] and label not in submits and e.get('instance',e['request']) in accepted,'observation chronology')
            submits[label]=e
        if kind in ('source_review','ranked','eligibility','rejected_before_play','authored'):
            require(i<seal[0],'no changes after seal')
        if kind in ('start','resume'):
            require(e['config']==SPEC and e['digest']==key(lock),'fixed role configuration')
    require(accepted==receipts.keys() and len(intents)==len(accepted)+faults,'all requests reconciled')
    return submits,faults

def games(private=False):
    ref=reference()
    lock=read(SEAL)
    require(lock==plan(private),'evidence freeze')
    evidence=read(OUT/'receipts.json')
    if private:
        require(evidence==agency('release'),'service journal')
    pending,failures=journal(evidence,lock)
    recorded=evidence['receipts']
    files=[]
    measured=[]
    used=set()
    actions=0
    for n,item in enumerate(lock['selected'],1):
        day,bid=item['day'],item['internal']
        p=OUT/day
        for call in verify_choices(day,ref,private):
            rid=call['request']
            require(rid not in used and recorded[rid]['result']==call['result'],'writer call')
            used.add(rid)
        option=read(p/'pool.json')[bid]
        f=FINAL/f'final-{n}.json'
        files.append(f)
        obj=read(f)
        Puzzle.model_validate(obj)
        board=dict(option['board'],puzzle_id=f'final-{n}')
        require(obj==dict(board,plays=obj['plays']) and f.stem==item['export'],'only ID alias permitted')
        require([x['persona'] for x in obj['plays']]==list(LIMIT),'three fixed players')
        articles=raw(day) if private else None
        for play in obj['plays']:
            who=play['persona']
            path=PRIV/'player'/bid/who
            refgame=Referee(obj['words'],who)
            for t in replay(obj['words'],play):
                actions+=1
                r=pending.pop((bid,who,t['turn']))
                expected=dict(board=bid,persona=who,turn=t['turn'],entry=t['word'],pattern=t['pattern'],
                              guess=t['guess'],hit=t['hit'],solved=t['score'],streak=t['streak_after'],request=r['request'])
                require(all(r[k]==v for k,v in expected.items()) and t['fits_pattern'],'letter, score or streak')
                rid=r['request']
                instance=r.get('instance',rid)
                require(instance not in used and instance in (rid,key([bid,who,rid])),'one submitted guess')
                used.add(instance)
                require(recorded[instance]['result']==key(t['guess']),'submitted guess matches receipt')
                if private:
                    req=read(path/rid/'request.json')
                    check_input(who,articles,refgame.turn(),req)
                    require(key(req)==rid,'payload hash')
                    trial=len(recorded[instance]['trials'])
                    raw_reply=read(path/rid/f'{trial}.json')['response']
                    require(validate(raw_reply,t['pattern'])==t['guess'],'provider output')
                    require(read(path/f"turn-{t['turn']}.json")==expected,'persisted turn')
                refgame.accept(t['word'],t['guess'])
            require(refgame.result()==play,'complete trace')
            if private:
                require(read(path/'game.json')==play,'private game')
        result=measure(obj,option,ref,read(p/'rankings.json')[0])
        require(result==read(p/'results.json'),'observed outcomes')
        measured.append(result)
    require(not pending and used==recorded.keys(),'no hidden reruns')
    require(sorted(FINAL.glob('*.json'))==files,'exactly three export JSONs')
    require(read(OUT/'outcomes.json')==dict(lock=key(lock),results=measured),'outcome table')
    require(evidence['events'][-1]['digest']==key(measured),'completion digest')
    print(f'PASS — {check_files(files)} original checker files, {len(files)*3} games, {actions} guesses, {failures} technical failures')
    return measured

def verify(private=False):
    games(private)
    from .report import documents
    for path,text in documents().items():
        require(path.read_text('utf8')==text,'derived file '+path.name)
    require((FINAL/'Engineering.pdf').read_bytes().startswith(b'%PDF-'),'one-page brief missing')
    print('PASS — fixed R5, three unseen V2 dates, dates and sources, editorial decisions, rankings, timeline, log and replay')
    print('Additional raw provider, input, full article and grid-search checks passed.' if private else
          'Public evidence checked offline. Article bodies and unfiltered provider responses stay private.')

