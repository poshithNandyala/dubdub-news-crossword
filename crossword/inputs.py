"""Validate locked publisher receipts without exposing any stories to a policy."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib,re
from urllib.parse import urlsplit
from .storage import ROOT,PRIVATE,read,key
from .news import FEEDS,GROUPS,verify_article,stamp,IST,snapshot

MANIFEST=ROOT/'inputs/reserved.json'
DEV='2026-12-05'
EXCLUDED={DEV,*(f"2026-12-{i}" for i in range(24,32))}

def days():
    meta=read(MANIFEST)
    if hashlib.sha256((ROOT/'docs/PROTOCOL.md').read_bytes()).hexdigest()!=meta['plan']:
        raise ValueError("Reservation protocol has changed")
    items=meta['days']
    dates=[x['day'] for x in items]
    if (dates!=sorted(set(dates)) or set(dates)&EXCLUDED or
            [x["role"] for x in items]!=["calibration"]*5+["test"]*5 or
            len(set(x['digest'] for x in items))!=10):
        raise ValueError("Invalid chronological partition")
    return items

def verify_source(a,day):
    verify_article(a,day)
    u=urlsplit(a["url"])
    if (u.scheme!='https' or u.hostname not in {v for h in FEEDS for v in (h,h.removeprefix('www.'))}
            or u.username or u.password or a['id']!=key(a['url'])[:12]):
        raise ValueError("Invalid source identity")
    evidence=a["publication_field"]
    m=re.fullmatch(r'WP posts/(\d+) date_gmt and date=(.+)',evidence)
    if m:
        if datetime.fromisoformat(m[2]) != stamp(a['published_utc']).astimezone(IST).replace(tzinfo=None):
            raise ValueError("Publisher calendar date mismatch")
    elif evidence!="JSON-LD datePublished":raise ValueError("Unknown publication receipt")
    # A scheduled WP story can be edited before its public timestamp. Both
    # instants must still fall on this IST day and both publication clocks must agree.
    if not m and stamp(a['modified_utc'])<stamp(a['published_utc']):
        raise ValueError("Edit before original publication")
    return True

def validate(pack,expected):
    day=expected['day']
    articles=pack['articles']
    counts=Counter(x['topic'] for x in articles)
    if (day!=pack['day'] or key(articles)!=expected['digest'] or pack['digest']!=expected['digest']
        or pack['counts']!=counts or counts!=expected['counts'] or set(counts)!=set(GROUPS)
        or len(articles)<14 or min(counts.values())<3 or max(counts.values())>7
        or len(set(x['id'] for x in articles))!=len(articles)):
        raise ValueError("Inconsistent article bundle for "+day)
    for a in articles:verify_source(a,day)
    return pack

def load_day(day,folder=PRIVATE/'news'):
    x=read(folder/(day+'.json'))
    return validate(x,x if day==DEV else next(t for t in days() if t['day']==day))

def verify_all():
    seen=set()
    for t in days():
        raw=load_day(t['day'])
        for a in raw['articles']:
            if a['url'] in seen:raise ValueError("Duplicate story across dates")
            seen.add(a['url'])
    if len(seen)!=189:raise ValueError("Unexpected number of articles")
    return len(seen)

if __name__=='__main__':
    print(len(days()),'disjoint dates and',verify_all(),'verified publisher records')

