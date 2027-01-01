"""Acquire a release cohort independently from historical V1 or V2 data."""
from collections import Counter
from .protocol import *
from crossword.news import snapshot,FEEDS,GROUPS,get_publisher,choose_pack
from crossword.inputs import validate
from crossword.calls import event
from crossword.player import preflight

def collect():
    reference()
    require(not SEAL.exists(),'release already locked')
    frozen(OUT/'protocol.json',RULES)
    free=preflight()
    event(LOG,'capture',free=free,config=key(RULES))
    selected=[]
    ineligible=[]
    for day in [f'2026-12-{i}' for i in range(17,24)]+[RULES['prior_day']]:
        if len(selected)==2 and day!=RULES['prior_day']:
            continue
        dest=PRIV/'collection'
        try:
            raw=snapshot(day,directory=dest)
        except ValueError as exc:
            if not str(exc).startswith('Insufficient verified stories') or day==RULES['prior_day']:
                raise
            details=read(dest/(day+'-incomplete.json'))
            if details['errors']:
                raise ValueError('Acquisition failure. Retry before excluding a date.') from None
            ineligible.append(dict(day=day,counts=details['counts']))
            continue
        validate(raw,raw)
        selected.append(day)
        print('Eligible',day,raw['counts'],flush=True)
    validate_dates(selected)
    frozen(OUT/'dates.json',dict(days=selected,skipped=ineligible))
    event(LOG,'dates',digest=key(selected))

if __name__=='__main__':
    collect()

