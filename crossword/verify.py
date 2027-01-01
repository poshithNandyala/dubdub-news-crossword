"""Offline verification of the evidence, including reranking every saved board."""
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json, re, sys, subprocess
from urllib.parse import urlsplit
from .storage import ROOT, PUBLIC, PRIVATE, key, read, lines
from .inputs import DEV, days, verify_all
from .news import FEEDS, stamp, IST
from .schema import Board, Puzzle, Source
from .editor import visibility, contains, story_clusters, norm
from .selector import editorial
from .player import validate, request
from .referee import Referee, replay
from .learning import rank, initial, calibrated
from .experiment import compatible_smoke, progress, day_result
from .settings import LIMIT, MODEL, CREATOR, POLICIES, specification
from .stats import evaluate
from .evidence import require, public_summary, editorial_check

CHECKER = 'f58904bcb1d9f8ab0527a071b03c24d5f310ffdf72af5cc2318b51d5abd18d1b'

def verify_sources(index,day):
    allowed = {v for h in FEEDS for v in [h,h.removeprefix("www.")]}
    for aid,a in index.items():
        require('body' not in a and a['id']==aid==key(a['url'])[:12], 'publisher ID')
        u=urlsplit(a['url'])
        require(u.scheme=='https' and u.hostname in allowed and not u.username and not u.password, 'publisher link')
        require(a['published_date']==day and bool(a['event']), 'source date')
        pub,edit = [stamp(a[k]).astimezone(IST) for k in ('published_utc','modified_utc')]
        require(pub.date().isoformat()==day==edit.date().isoformat(), 'source calendar day')
        field=a['publication_field']
        m=re.fullmatch(r'WP posts/\d+ date_gmt and date=(.+)',field)
        if m:
            require(pub.replace(tzinfo=None)==datetime.fromisoformat(m[1]), 'two publication clocks')
        else:
            require(field=='JSON-LD datePublished' and edit>=pub, 'publication evidence')

def verify_pool(pool, day, index):
    articles=list(index.values())
    clusters=story_clusters(articles)
    for bid,option in pool.items():
        board=option['board']
        Board.model_validate(board)
        # No synthetic submissions for candidate boards. The external checker
        # must find exactly the absent games, and no other issue.
        import check_puzzle
        require(check_puzzle.check(dict(board,plays=[]))==['need one play per persona'], 'candidate geometry')
        words=board['words']
        require(day==board['news_date'] and bid==board['puzzle_id']==key([day,board['grid'],words])[:20], 'board identity')
        info=option['info']
        require(info.keys()=={w['id'] for w in words}, 'slot mapping')
        require(len({v['event'] for v in info.values()})==8, 'event diversity')
        require(option['editorial']==editorial(words,info), 'editorial score')
        for word in words:
            item=info[word['id']]
            a=index[item['id']]
            require(word['source']=={k:a[k] for k in ('title','url','published_date')}, 'word attribution')
            require(word['topic']==a['topic'] and clusters[a['id']]==item['event'], 'source topic')
            answer=word['answer']
            require(not any(contains(word['clue'],other['answer']) for other in words), 'answer in clue')
            visible=visibility(answer,articles)
            h=item['headline_id']
            require(item['headline']==bool(h) and (not h or h in visible), 'headline support index')
            require(visible==item['visible_ids'], 'whole-token visibility')
            require(item['views']=={p:dict(visible=bool(visible),support=bool(h)) for p in LIMIT}, 'features')
            require(bool(re.fullmatch('[a-f0-9]{64}',item['proof_hash'])), 'evidence digest')
            if item['method']=='exact headline completion':
                require(h==a['id'] and norm(word['clue'].replace('___',answer))==norm(a['title']), 'headline completion')
            else:
                require(item['method']=='independent' and '___' not in word['clue'], 'review path')

class Journal:
    """Reconcile every actual service attempt, acceptance, failure and game submission."""
    def __init__(self,name,private,spec):
        self.name=name
        self.private=private
        data=read(PUBLIC/name/'receipts.json')
        if private:
            require(data==public_summary(name), 'raw service receipts')
        self.records=data['receipts']
        self.reviews=data['reviews']
        self.submissions={}
        self.used=set()
        self.after_lock=set()
        self.start={}
        declared=[]
        locked=False
        counts=Counter()
        previous=''
        for i,e in enumerate(data['events']):
            require(previous<=e['at'], 'event chronology')
            previous=e['at']
            kind=e['event']
            counts[kind]+=1
            if kind in ('start','resume','frozen'):
                require(e['config']==key(spec), 'frozen parameters')
            if kind in ('request','accepted','failure'):
                rid=e.get('instance',e['request'])
                ack=self.records[rid]
                trial=e['trial']
                row=ack['trials'][trial-1]
                require(row['trial']==trial, 'request numbering')
                if kind=='request':
                    require((rid,trial) not in self.start, 'request duplicate')
                    self.start[(rid,trial)]=i
                    if locked:
                        require(e['kind_id']=='player', 'editorial work after test lock')
                        self.after_lock.add(rid)
                else:
                    require((rid,trial) in self.start,'unrequested reply')
                if kind=='failure':
                    require(all(e[k]==v for k,v in row['failure'].items()), 'technical failure')
                if kind=='accepted':
                    require(ack['result']==e['result'] and trial==len(ack['trials']) and 'failure' not in row,'accepted receipt')
                    require(('model' in row and row['model']==MODEL) if e['kind_id']=='player'
                            else row['model_version']==CREATOR,'provider model')
                    declared.append(rid)
            if kind=='coverage':
                record=read(PUBLIC/name/'days'/e['cmd']/'coverage.json')
                require(not locked and key(record)==e['digest'],'pre-test recovery')
            if kind=='test_locked':
                require(name=='official' and e['digest']==key(read(PUBLIC/name/'test-lock.json')['selections']), 'test seal')
                locked=True
            if kind=='submission':
                require(e.get('instance',e['request']) in declared, 'guess with no provider receipt')
                k=(e['board'],e['persona'],e['turn'])
                require(k not in self.submissions, 'repeated turn')
                self.submissions[k]={a:b for a,b in e.items() if a not in ('at','event')}
        require(counts['test_locked']==int(name=='official'), 'test seal count')
        require(counts['start']==1 and counts['complete']>=1, 'run lifecycle')
        require(len(declared)==len(self.records) and set(declared)==self.records.keys(), 'unmatched provider calls')
        require(counts['request']==counts['accepted']+counts['failure']==sum(len(r['trials']) for r in self.records.values()), 'technical retries')
        self.counts=counts

    def editor(self,build):
        for call in build['calls']:
            rid=call['request']
            require(self.records[rid]['result']==call['result'] and rid not in self.used,'writer receipt')
            self.used.add(rid)
        r=self.reviews[build['day']]
        require(sum(r['reasons'].values())==build['rejected'] and
                r['drafts']+r['completions']==build['approved']+build['rejected'], 'candidate accounting')

    def game(self,file,option,articles,test):
        game=read(file)
        Puzzle.model_validate(game)
        require({k:v for k,v in game.items() if k!='plays'}==option['board'],'played board')
        require([x['persona'] for x in game['plays']]==list(LIMIT), 'fixed persona sequence')
        bid=game['puzzle_id']
        for play in game['plays']:
            who=play['persona']
            ref=Referee(game['words'],who)
            path=PRIVATE/self.name/'player'/bid/who
            for t in replay(game['words'],play):
                n=t['turn']
                row=self.submissions.pop((bid,who,n))
                obs=dict(board=bid,persona=who,turn=n,entry=t['word'],pattern=t['pattern'],
                         guess=t['guess'],hit=t['hit'],streak=t['streak_after'],solved=t['score'])
                rid=row['request']
                instance=row.pop('instance',rid)
                require(instance in (rid,key([bid,who,rid])),'observation identity')
                require(t['fits_pattern'] and row==dict(obs,request=rid), 'guess/checkpoint')
                require(instance not in self.used and ((instance in self.after_lock)==test), 'turn uniqueness and temporal split')
                self.used.add(instance)
                require(self.records[instance]['result']==key(t['guess']), 'guess digest')
                if self.private:
                    expected=request(who,articles,ref.turn())
                    require(key(expected)==rid and read(path/rid/'request.json')==expected,'player payload')
                    packet=json.loads(expected['prompt'].split('<|im_start|>user\n')[1].split('<|im_end|>')[0])
                    require(set(packet)=={'persona','reading','turn','word_length'} and set(packet['turn'])=={'clue','pattern'}, 'allowed fields')
                    permitted=[dict(headline=a['title'],**({'body':a['body']} if a['topic']==who.removesuffix('_fan') else {})) for a in articles]
                    require(packet['reading']==permitted, 'news isolation')
                    trial=len(self.records[instance]['trials'])
                    raw=read(path/rid/f'{trial}.json')['response']
                    require(validate(raw,t['pattern'])==t['guess'], 'provider guess')
                    require(row==read(path/f'turn-{n}.json'), 'turn persistence')
                    ref.accept(t['word'],t['guess'])
            if self.private:
                require(read(path/'game.json')==play==ref.result(),'private game')
        return game


def check_files(paths):
    program=ROOT/'check_puzzle.py'
    require(sha256(program.read_bytes()).hexdigest()==CHECKER, 'original checker modified')
    result=subprocess.run([sys.executable,'-B',str(program),*map(str,paths)],text=True,
                          capture_output=True,cwd=ROOT)
    require(result.returncode==0 and len([x for x in result.stdout.splitlines() if x.startswith('PASS ')])==len(paths),
            'employer checker '+result.stdout[:500])
    return len(paths)

def verify_run(name, private=False):
    base=PUBLIC/name
    pilot=name=='pilot'
    spec=read(base/'spec.json')
    if pilot:
        require(compatible_smoke(spec,specification()), 'pilot configuration')
    else:
        require(specification()==spec,'official implementation or configuration changed')
        if private:
            require(verify_all()==189 and spec==read(PRIVATE/name/'validated-precommit.json'), 'snapshot preflight')
    journal=Journal(name,private,spec)
    dates=[dict(day=DEV,role='calibration')] if pilot else days()
    state=initial()
    require(state==read(base/'R0.json'),'fresh prior')
    rows,choices,results,checks=[],[],[],[]
    seen=set()
    total=0
    for record in dates:
        day=record['day']
        test=record['role']=='test'
        d=base/'days'/day
        pool,build,index=[read(d/(x+'.json')) for x in ('pool','build','sources')]
        verify_sources(index,day)
        require(seen.isdisjoint(index), 'duplicate across dates')
        seen.update(index)
        if not pilot:
            require(record['digest']==build['snapshot'] and record['counts']==Counter(a['topic'] for a in index.values()), 'reserved day digest')
        require(build['day']==day and build['public_pool']==key(pool) and build['boards']==len(pool)>=2,'shared pool')
        verify_pool(pool,day,index)
        total+=len(pool)
        if (d/'coverage.json').exists():
            from .coverage import signature
            cov=read(d/'coverage.json')
            rule=read(base/'coverage-rule.json')
            require(test and rule==signature(spec,lock) and cov['rule']==key(rule),'coverage freeze')
            require(build['calls'][:len(cov['first_calls'])]==cov['first_calls'],'original response linkage')
            require(set(cov['omitted'])<=set(index) and len(cov['omitted'])>0,'omitted identifiers')
        journal.editor(build)
        articles=editorial_check(name,day,pool,build,index) if private else None
        rankings,ids={},{}
        for m in (POLICIES if test else ['base']):
            rankings[m]=rank(pool,state,m)
            require(rankings[m]==read(d/(m+'-ranking.json')), 'ranking '+day+' '+m)
            ids[m]=rankings[m][0]['id']
        games={}
        for bid in dict.fromkeys(ids.values()):
            f=d/(bid+'.json')
            games[bid]=journal.game(f,pool[bid],articles,test)
            checks.append(f)
        if not test:
            bid=ids['base']
            require(read(d/'choice.json')==dict(input_state=key(state),pool=key(pool),winner=bid),'calibration selection')
            row=progress(day,pool,games[bid],state,rankings['base'])
            rows.append(row)
            require(row==read(d/'round.json'),'learning log')
            state=row['after']
            require(state==read(base/f'R{len(rows)}.json'),'posterior')
            for g,v in state['groups'].items():
                samples=[r for x in rows for r in x['attempts'] if r['group']==g]
                hits=sum(r['hit'] for r in samples)
                require(v['attempts']==len(samples) and v['hits']==hits and
                        v['p']==(hits+2)/(len(samples)+4),'independent group count')
            if len(rows)==5:
                lock=calibrated(rows)
                require(lock==read(base/'calibration-lock.json'),'predictor freeze')
        else:
            item=dict(day=day,pool=key(pool),ids=ids,chosen=ids[lock['choice']])
            choices.append(item)
            result=day_result(item,pool,games,rankings,state)
            require(result==read(d/'evaluation.json'),'observed outcomes')
            results.append(result)
            f=base/'final'/(day+'.json')
            require(read(f)==games[item['chosen']],'final export')
            checks.append(f)
    require(lines(base/'improvement.jsonl')==rows,'round chronology')
    if not pilot:
        require(dict(calibration=key(lock), selections=choices)==read(base/'test-lock.json'),'common choices')
        require(evaluate(rows,results)==read(base/'evaluation.json'), 'report metrics')
        require(sorted(f.stem for f in (base/'final').glob('*.json'))==[r['day'] for r in choices], 'test exports')
    require(not journal.submissions and journal.used==journal.records.keys(), 'orphaned observations')
    checked=check_files(checks)
    return dict(sources=len(seen),candidates=total,attempts=journal.counts['submission'],
                failures=journal.counts['failure'],checked=checked)

def verify(private=False):
    for name in ['pilot','official']:
        print(name,verify_run(name,private))
    if not (PUBLIC/'development.json').exists():
        print('PASS — fresh experiment. No original cohort reporting assets expected.')
        return
    checks=read(PUBLIC/'publisher-recheck.json')
    require([r['day'] for r in checks]==[d['day'] for d in days()],'recheck dates')
    for r in checks:
        sources=read(PUBLIC/'official/days'/r['day']/'sources.json')
        require(r['full_snapshot_equal'] and r['metadata']==dict.fromkeys(sources,'match') and not r['errors'], 'publisher recheck')
    from .report import verify_reports
    verify_reports()
    print("PASS — scores, priors, player traces, editorial metadata, reranking, test lock, report and offline replay")
    print("Checked raw prompts, evidence and model replies." if private else
          "Public audit only. Original source bodies and provider calls are private.")

