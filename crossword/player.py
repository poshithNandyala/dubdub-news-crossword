"""Stateless, one model call per submitted turn. No answer-derived choices."""
import os,time,shutil,json,ctypes,re,threading
from urllib.request import Request,build_opener,ProxyHandler
from .settings import PLAYER,MODEL,DIGEST,OLLAMA,OPTIONS
from .storage import ROOT,read,key,frozen,compact,save
from .referee import Referee,reading_material,replay,LIMIT
from .calls import invoke,Resources,StopRun,event
from .learning import rate

def pattern(visible):
    if not re.fullmatch('[A-Z_]{3,9}',visible):raise ValueError("Bad public pattern")
    return '^('+visible.replace('_','[A-Z]')+')?$'

def request(who,articles,turn):
    if who not in LIMIT:raise ValueError("Unrecognised persona")
    mask=turn["pattern"]
    public=dict(persona=who,reading=reading_material(articles,who),
        turn={"clue":turn["clue"],"pattern":mask},word_length=len(mask))
    grammar=dict(type="object",properties={"guess":dict(type="string",pattern=pattern(mask))},
                 required=["guess"],additionalProperties=False)
    prompt=("<|im_start|>system\n"+PLAYER+"<|im_end|>\n<|im_start|>user\n"
            +compact(public).replace("<|","< |")+"<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")
    return dict(model=MODEL,prompt=prompt,raw=True,stream=False,keep_alive="3m",format=grammar,options=OPTIONS)

def validate(raw,mask):
    if (raw.get("model")!=MODEL or raw.get('done_reason')!='stop' or
        not 0<raw.get("prompt_eval_count",0)<OPTIONS['num_ctx']-1):
        raise StopRun("Unexpected model or truncated response")
    value=json.loads(raw['response'])
    if not isinstance(value,dict) or set(value)!={"guess"} or type(value["guess"])!=str:
        raise StopRun("Invalid guess schema")
    if not re.fullmatch(pattern(mask),value['guess']):raise StopRun("Invalid spelling or crossing")
    return value['guess']

def api(endpoint,data=None,timeout=240):
    req=Request("http://127.0.0.1:11434/api/"+endpoint,
                data=compact(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
    with build_opener(ProxyHandler({})).open(req,timeout=timeout) as r:return json.load(r)

def resources():
    if os.name!='nt':raise Resources("Live resource monitor requires Windows. Offline replay is portable.")
    class Status(ctypes.Structure):
        _fields_=[('length',ctypes.c_uint32),('load',ctypes.c_uint32)]+[(k,ctypes.c_uint64) for k in
            ('total','free','commit','available','address','unused','extended')]
    s=Status();s.length=ctypes.sizeof(s)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):raise Resources('Unavailable memory readings')
    return dict(ram=s.free>>20,commit=s.available>>20,disk=shutil.disk_usage(ROOT).free>>20)

def safe(r,loaded):
    return (r['ram']>=(1536 if loaded else 3584)
            and r['commit']>=(5500 if loaded else 9500) and r['disk']>=3072)

def preflight():
    if api('version')['version']!=OLLAMA:raise Resources("Ollama version mismatch")
    if not any(x["name"]==MODEL and x['digest']==DIGEST for x in api('tags')['models']):
        raise Resources("Pinned Qwen3.5 model absent or changed")
    if api("ps")['models']:raise Resources("Another session is using Ollama")
    r=resources()
    if not safe(r,False):raise Resources("Insufficient free MiB "+str(r))
    return r

class Engine:
    def __init__(self,log):
        self.log=log
        self.owned=False
        self.reclaim=False
    def release(self):
        if not self.owned:return
        if any(m["digest"]==DIGEST for m in api("ps")["models"]):
            api("generate",dict(model=MODEL,keep_alive=0,stream=False))
            for _ in range(30):
                if not api('ps')['models']:break
                time.sleep(.5)
        self.owned=False
        self.reclaim=False
        event(self.log,'unloaded',free=resources())
    def ready(self):
        for i in range(24):
            loaded=api("ps")["models"]
            if loaded and (not self.owned or any(x['digest']!=DIGEST for x in loaded)):
                raise Resources("Ollama occupied by another run")
            r=resources()
            if loaded and (not safe(r,True) or self.reclaim):
                self.release()
                time.sleep(2)
                continue
            if safe(r,bool(loaded)):
                if not loaded:preflight()
                return
            if i==0:event(self.log,'resource_wait',free=r)
            time.sleep(5)
        raise Resources("Paused between calls at "+str(resources()))
    def send(self,req):
        samples=[resources()]
        done=threading.Event()
        def poll():
            while not done.wait(.25):samples.append(resources())
        t=threading.Thread(target=poll,daemon=True)
        self.owned=True
        t.start()
        try:raw=api("generate",req)
        finally:
            done.set();t.join()
        samples.append(resources())
        raw['memory_floor_mib']={k:min(s[k] for s in samples) for k in samples[0]}
        if raw["memory_floor_mib"]['ram']<1250:self.reclaim=True
        return raw

def play(option,who,articles,priv,engine,log):
    board=option["board"]
    directory=priv/'player'/board["puzzle_id"]/who
    ref=Referee(board["words"],who)
    while not ref.ended:
        view=ref.turn()
        req=request(who,articles,view)
        guess,ident=invoke(directory,req,engine.send,lambda raw:validate(raw,view["pattern"]),
                           log,"player",ready=engine.ready)
        hit=ref.accept(view["id"],guess)
        n=len(ref.attempts)
        dest=directory/f'turn-{n}.json'
        record=dict(persona=who,entry=view['id'],pattern=view['pattern'],request=ident,guess=guess,
                    hit=hit,streak=ref.streak,solved=len(ref.solved),turn=n,board=board['puzzle_id'])
        if not dest.exists():event(log,'submission',**record)
        frozen(dest,record)
    frozen(directory/'game.json',ref.result())
    return ref.result()

def describe(option,plays,state):
    rows=[]
    support={k:v['headline'] for k,v in option['info'].items()}
    words=option['board']['words']
    for p in plays:
        for r in replay(words,p,support):
            view=option['info'][r['word']]['views'][r['persona']]
            if view['support']!=support[r['word']]:raise ValueError("Headline flag mismatch")
            r.update(view)
            r['probabilities']={m:rate(state,r['group'],r['visible'],m) for m in ('R0','base','visible')}
            rows.append(r)
    return rows

