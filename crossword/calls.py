"""Content-addressed request journal. A response is always persisted before grading."""
from __future__ import annotations
from pathlib import Path
import json,time,os,re
from .storage import read,save,frozen,key,lines,append,now,compact,ROOT
from .settings import CREATOR,WRITER_OPTIONS

class StopRun(RuntimeError):pass
class Resources(StopRun):pass

def event(log,kind,**fields):
    append(log,dict(at=now(),event=kind,**fields))

def invoke(directory,request,service,parse,log,kind,ready=None,sleep=time.sleep):
    ident=key(request)
    dst=directory/ident
    frozen(dst/'request.json',request)
    receipt=dst/'accepted.json'
    def replay(n):
        raw=read(dst/f'{n}.json')
        if raw['request']!=ident:raise StopRun("Response/request mismatch")
        return parse(raw['response'])
    if receipt.exists():
        value=read(receipt)
        if value["request"]!=ident:raise StopRun("Invalid receipt")
        result=replay(value['trial'])
        if key(result)!=value['result']:raise StopRun("Recorded response changed")
        return result,ident
    # One logical call, at most three service requests. Preserve failures across resumes.
    for n in range(1,4):
        path=dst/f'{n}.json'
        if (dst/f'{n}-failure.json').exists():continue
        if not path.exists():
            if (dst/f'{n}-start.json').exists():
                failed=dict(request=ident,trial=n,cause="interrupted",status=None)
                frozen(dst/f'{n}-failure.json',failed)
                event(log,"failure",kind_id=kind,**failed)
                continue
            if ready:ready()
            frozen(dst/f'{n}-start.json',dict(at=now(),request=ident))
            event(log,"request",kind_id=kind,request=ident,trial=n)
        start=time.monotonic()
        try:
            if not path.exists():
                response=service(request)
                frozen(path,dict(request=ident,at=now(),response=response,elapsed=round(time.monotonic()-start,3)))
            result=replay(n)
        except (KeyboardInterrupt,SystemExit,Resources):raise
        except Exception as exc:
            status=getattr(exc,"code",None) or getattr(getattr(exc,"response",None),"status_code",None)
            status=status if type(status) is int else None
            cause=type(exc).__name__
            if isinstance(exc,StopRun):cause=str(exc)[:120]
            if status==429:
                msg=str(exc).lower()
                cause="daily quota" if 'perday' in msg or 'per day' in msg else 'rate limit'
            failure=dict(request=ident,trial=n,cause=cause,status=status)
            frozen(dst/f'{n}-failure.json',failure)
            event(log,"failure",kind_id=kind,**failure)
            print('Technical failure',kind,n,status,cause,flush=True)
            if n==3 or status in (400,401,403,404) or cause=="daily quota":
                raise StopRun(f"{kind} {cause} {status}, incomplete at {ident[:10]}") from None
            sleep(65 if status==429 else 3*n)
            continue
        frozen(receipt,dict(trial=n,request=ident,result=key(result)))
        event(log,"accepted",kind_id=kind,request=ident,trial=n,result=key(result))
        return result,ident
    raise StopRun(f"Retry budget exhausted for {ident[:10]}")

class Writer:
    def __init__(self,priv,log):
        self.priv,self.log=priv,log
        self.client=None
        self.calls=[]
    def send(self,req):
        if self.client is None:
            from google import genai
            from dotenv import dotenv_values
            token=os.getenv("GEMINI_API_KEY") or dotenv_values(ROOT/".env").get("GEMINI_API_KEY")
            if not token:raise Resources("Missing GEMINI_API_KEY")
            self.client=genai.Client(api_key=token,http_options={'timeout':180000,'retry_options':{'attempts':1}})
        response=self.client.models.generate_content(model=req['model'],contents=req['user'],config=req['config'])
        # Store the returned candidates and usage. HTTP headers are never logged.
        return response.model_dump(mode='json',exclude_none=True,exclude={'sdk_http_response'})
    def ask(self,stage,system,data,schema):
        req=dict(model=CREATOR,user=compact(data),config=dict(system_instruction=system,
            response_json_schema=schema.model_json_schema(),**WRITER_OPTIONS))
        def parse(raw):
            if raw.get("model_version")!=CREATOR:raise StopRun("Creator version mismatch")
            c=raw['candidates'][0]
            if c.get("finish_reason")!="STOP":raise StopRun("Incomplete creator generation")
            text="".join(p.get('text','') for p in c["content"]["parts"] if not p.get("thought"))
            return schema.model_validate_json(text).model_dump()
        result,ident=invoke(self.priv/'writer',req,self.send,parse,self.log,"creator."+stage)
        self.calls.append(dict(stage=stage,request=ident,result=key(result)))
        return result["items"]

