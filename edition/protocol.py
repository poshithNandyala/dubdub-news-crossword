"""Release rules are sealed independently of the earlier research cohort."""
from datetime import date,timedelta
import hashlib
from zipfile import ZipFile
from crossword.storage import ROOT, PRIVATE, key, read, frozen, lines
from crossword.settings import specification
from crossword.learning import calibrated
from crossword.inputs import days,DEV
from crossword.evidence import require

STUDY=ROOT/'study'
OUT=ROOT/'evidence'
FINAL=ROOT/'submission'
PRIV=PRIVATE/'release'
LOG=PRIV/'events.jsonl'
SEAL=OUT/'release-lock.json'
SPEC='29cda281a494c2638b7d57890a44b3130f323ba526733d2422617b582a78fa73'
ARCHIVE='33485aedbcfe9306edbb9f4863f83a34d1a741c872d15c1398c681bb861a27b6'
CHECKER='f58904bcb1d9f8ab0527a071b03c24d5f310ffdf72af5cc2318b51d5abd18d1b'
RULES=dict(
    version='release-2027-01-01.1',submission_ist='2027-01-01',prior_day='2026-12-31',
    first_two='First two days with valid packs, Dec 17 through 23 inclusive, ascending. Skip only insufficient news before drafting.',
    split='No pilot, calibration or test day from this V2 creator. Dec 31 separately used by historical V1.',
    topic_control='Check topic boundaries and publication metadata before generation. No scores or forecasts used for source eligibility.',
    editorial='Apply V2 filters and independent review. Add documented pre-play editorial vetoes for scope, fact, sensitivity, ambiguity or unclear/incomplete names. No hand-written replacements.',
    recovery='Only on insufficient coverage or a failed search. One pass on omitted IDs in original order, batches of at most six with the same prompts and checks.',
    lock='Seal all three winners, their common source evidence and hashes before any release guess. No changes after play starts.',
    export='Keep internal board IDs and map to final-1 through final-3 in chronological order. No changes to plays or clues.',
    selector='visible', spec=SPEC, archive=ARCHIVE, checker=CHECKER)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def reference():
    require(sha(STUDY/'v2-record.zip')==ARCHIVE and sha(ROOT/'check_puzzle.py')==CHECKER,'baseline or checker')
    with ZipFile(STUDY/'v2-record.zip') as z:
        for fname in ['R5.json','spec.json','calibration-lock.json','improvement.jsonl','evaluation.json']:
            require(z.read('Dubdub-Crossword-V2/artifacts/official/'+fname)==(STUDY/fname).read_bytes(),'study '+fname)
        for file in (ROOT/'crossword').glob('*.py'):
            require(z.read('Dubdub-Crossword-V2/crossword/'+file.name).decode('utf8').replace('\r\n','\n')==file.read_text('utf8'),file.name)
    spec=specification()
    require(spec==read(STUDY/'spec.json') and key(spec)==SPEC,'model and engine freeze')
    state=read(STUDY/'R5.json')
    lock=calibrated(lines(STUDY/'improvement.jsonl'))
    require(lock==read(STUDY/'calibration-lock.json') and lock['state']==state and lock['choice']==RULES['selector'],'learner freeze')
    return state

def validate_dates(dates):
    seen={x['day'] for x in days()} | {DEV}
    require(len(dates)==3 and dates==sorted(set(dates)) and seen.isdisjoint(dates),'three unseen V2 days')
    require(all('2026-12-17'<=x<='2026-12-23' for x in dates[:2]),'chronological release dates')
    require(date.fromisoformat(dates[2])==date.fromisoformat(RULES['submission_ist'])-timedelta(days=1),'previous day IST')
    return dates

