"""Live read-only publisher comparison. No model invocation or state updates."""
from urllib.parse import urlsplit
from .protocol import *
from .author import dates
from crossword.news import FEEDS,get_publisher
from crossword.inputs import verify_source
from crossword.storage import now

def compare(target):
    observations={}
    for d in dates():
        meta=read(OUT/'topics.json')[d]
        index=read(OUT/d/'sources.json')
        found={}
        for host in FEEDS:
            if not any(urlsplit(a['url']).hostname in (host,host.removeprefix('www.')) for a in index.values()):
                continue
            records,errors=get_publisher(host,d)
            if errors:print(d,host,'publisher listing warnings',errors)
            for a in records:
                if a['id'] in index:
                    verify_source(a,d)
                    require({k:v for k,v in a.items() if k!='body'}==index[a['id']], 'publisher identity or timestamp drift')
                    found[a['id']]=a
        require(set(found)==set(index), 'publisher entries missing from '+d)
        ordered=[found[i] for i in meta['ids']]
        require(key(ordered)==meta['digest'], 'publisher content change '+d)
        observations[d]=dict(at=now(),verified=len(found),digest=key(ordered),
            evidence={i:key(v) for i,v in found.items()})
        print(d,len(found),'matched',flush=True)
    frozen(target,observations)
    return observations

if __name__=='__main__':
    compare(PRIVATE/'publisher-checks'/(now().replace(':','-')+'.json'))

