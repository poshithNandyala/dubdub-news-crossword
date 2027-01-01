import json,re
import pytest
from copy import deepcopy
from crossword.editor import rules,visibility,title_proof,alias_mentions
from crossword.storage import key,read,lines
from crossword.player import request,validate,safe
from crossword.calls import invoke,StopRun
from crossword.settings import MODEL
from crossword.learning import initial,rate,update
from crossword.stats import distance,brier,calibration
from crossword.forecast import LIMIT,Slot,choose,enumerate_game
from crossword.referee import Referee

def candidate(clue,answer,evidence):
    return rules(dict(clue=clue,answer=answer,evidence=evidence),dict(title=evidence,body=evidence))

def test_incomplete_institution():
    e="Replying to supplementary questions during Question Hour in the Lok Sabha"
    assert candidate('House where the Railways Minister answered supplementary questions','LOK',e)
    assert not candidate("Replying to supplementary questions during Question Hour in the ___ Sabha","LOK",e)

def test_scope():
    e="Anu Chhetri has become the first woman from Sikkim to qualify as a National-Level Shooter"
    assert candidate("Home state of the first woman to qualify as a National-Level Shooter","SIKKIM",e)
    assert not candidate("Anu Chhetri has become the first woman from ___ to qualify as a National-Level Shooter","SIKKIM",e)

def test_clue_leak():
    assert candidate("Country in which Indian players trained","INDIA","India hosted the players")
    assert candidate("Object featured in the Pune tournament","CUP","Cupful of water at Pune")

def test_visibility_and_fact_are_different():
    rows=[dict(id='h',title="Ram’s goal in the final",body='Indian Olympic Association (IOA) met.'),
          dict(id='m',title="Program for Indian Olympic Association",body='')]
    assert visibility('RAM',rows)==['h']
    assert not visibility('IOA',rows)
    assert alias_mentions('IOA',rows)=={'Indian Olympic Association':['m']}
    assert not title_proof(dict(answer='RAM',clue='Who scored against Kerala in the final?',evidence="Ram scored against Kerala"),
        dict(id='h',span="Ram’s goal"),rows)

def test_persona_payload():
    news=[dict(title=t,body="restricted"+t,topic=t,id="SECRET") for t in ('sports','entertainment','current_affairs')]
    for p in LIMIT:
        view=dict(clue='Film cast member at Cannes',pattern='_A__',answer='FAKE',grid='ABC',target=5,prior='hide')
        payload=request(p,news,view)
        msg=payload['prompt'].split('<|im_start|>user\n')[1].split('<|im_end|>')[0]
        pub=json.loads(msg)
        assert set(pub)=={'persona','reading','turn','word_length'}
        assert pub["turn"]=={"clue":view["clue"],"pattern":"_A__"}
        for a in news:
            assert (a['body'] in msg)==(a['topic']+'_fan'==p)
        assert all(x not in payload['prompt'] for x in ('FAKE','target','5–6','grid','SECRET','prior','words_in_your_reading','strategy'))
        assert "enum" not in json.dumps(payload['format'])

def test_technical_failures(tmp_path):
    calls=[]
    def bad(x):
        calls.append(x)
        return {"output":"bad"}
    with pytest.raises(StopRun):invoke(tmp_path,{},bad,lambda r:r["guess"],tmp_path/"events","mock",sleep=lambda _:None)
    assert len(calls)==3
    assert not any(x['event']=='submission' for x in lines(tmp_path/'events'))

def test_resume_after_invalid(tmp_path):
    it=iter([{},dict(guess="ROME")])
    def ask():
        return invoke(tmp_path,{"x":1},lambda x:next(it),lambda r:r["guess"],tmp_path/'events','mock',sleep=lambda _:None)
    assert ask()==ask()
    assert len(list(tmp_path.glob('*/[12].json')))==2

@pytest.mark.parametrize('guess,ok',[('ROME',True),('',True),('PORT',False),('ROMEY',False),('Rome',False)])
def test_grammar(guess,ok):
    response=dict(response=json.dumps(dict(guess=guess)),done_reason='stop',prompt_eval_count=23,model=MODEL)
    if ok:assert validate(response,"_O_E")==guess
    else:
        with pytest.raises(StopRun):validate(response,'_O_E')

def test_resources():
    assert not safe(dict(ram=1700,commit=12000,disk=4000),False)
    assert not safe(dict(ram=6500,commit=12000,disk=2048),False)
    assert safe(dict(ram=4200,commit=15000,disk=4096),False)

def test_bayesian_split():
    p=initial()
    def obs(v,correct):return dict(visible=v,hit=correct,guess="DOG" if correct else "",group='other_detail')
    n=update(p,[obs(True,True)]*2)
    assert rate(n,'other_detail',True,'visible')==rate(n,'other_detail',True,'base')==4/6
    u=update(n,[obs(False,False)]*2)
    assert rate(u,'other_detail',True,'visible')==.6
    assert rate(u,'other_detail',False,'visible')==.4
    assert p==initial() and u['groups']['other_detail']['attempts']==4
    with pytest.raises(ValueError):update(u,[dict(visible=True,hit=True,group='other_detail')])

def test_probability_mass_and_stops():
    slots=tuple(Slot(str(i+1)+'A','sports',()) for i in range(8))
    for who,limit in LIMIT.items():
        r=enumerate_game(slots,who,lambda s,t:0)
        assert r['early_exit']==1 and r['expected']==0
        r=enumerate_game(slots,who,lambda s,t:1)
        assert r['above']==1 and r['expected']==8
        r=enumerate_game(slots,who,lambda s,t:.5)
        assert r['below']+r['target']+r['above']==pytest.approx(1)
    assert choose([Slot('1A','sports',()),Slot('2A','entertainment',('a','b'))],{'a','b'},'sports_fan').id=='2A'

def test_calibration():
    rows=[dict(hit=True,probabilities={'base':.8}),dict(hit=False,probabilities={'base':.4})]
    assert brier(rows,'base')==pytest.approx(.10)
    assert sum(d['n'] for d in calibration(rows,'base'))==2
    assert [distance(i) for i in (0,5,6,8)]==[5,0,0,2]

