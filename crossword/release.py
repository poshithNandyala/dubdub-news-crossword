"""Post-lock editorial review. Kept out of the selector and the scoring path."""
from .storage import PUBLIC,read,lines,key
from .evidence import require

def issues():
    return read(PUBLIC/'editorial-review.json')

def audit():
    base=PUBLIC/'official'
    tests=read(base/'test-lock.json')['selections']
    played={r['day']:{'calibration':r['board']} for r in lines(base/'improvement.jsonl')}
    played.update({r['day']:r['ids'] for r in tests})
    chosen={r['chosen'] for r in tests}
    found=[]
    seen=set()
    for item in issues():
        day,bid,entry=item['day'],item['board'],item['entry']
        require((bid,entry) not in seen and item['level'] in ('Review','Hold'), 'post-lock review identity')
        seen.add((bid,entry))
        option=read(base/'days'/day/'pool.json')[bid]
        word=next(w for w in option['board']['words'] if w['id']==entry)
        require(key(word)==item['word'] and item['answer']==word['answer'],'review target changed')
        arms=[p for p,b in played[day].items() if b==bid]
        require(arms, 'review not tied to a locked board')
        found.append(dict(**item,policies=arms,primary=bid in chosen,url=word['source']['url']))
    return found

def review_text():
    flags=audit()
    out=['# Editorial review after the selections were locked','',
         '**Publication hold.** This is a technical evaluation of recorded games. The underlying scores, selected boards and model responses have been preserved. No row below was supplied to a player or used to adjust any ranking.','',
         'A separate reading of the evidence found wording and sensitivity issues despite valid publisher links, matching excerpts and structural passes. These notes are an engineering review, not independent human validation. A hold identifies an unsupported claim or an incomplete entity. A review indicates a risk that needs an editor’s judgment. The absence of a flag is not a guarantee of correctness.','',
         '| Day | Policy | Entry | Assessment | Reason |','|---|---|---|---|---|']
    for f in flags:
        label=', '.join(f['policies'])+(' ★' if f['primary'] else '')
        out.append(f"| {f['day']} | {label} | [{f['entry']} {f['answer']}]({f['url']}) | {f['level']} | {f['note']} |")
    out+=['','★ indicates the policy chosen before test. Rows can repeat across different boards that used the same clue.','',
          '## Before using these as public games','',
          'Require editor sign-off on each unresolved item. For a named entity, compare the requested type against the complete expression in the evidence. A clue asking for a country must identify the whole country or explicitly cue a missing component. For credited names, distinguish a first token from a given name. When a list has several correct referents, test the clue without relying on length alone.','',
          'A corrected clue changes the player input. A revised public edition needs a separate identifier, fresh play and fresh performance evidence. Keep the scored V2 records unchanged. Test prospective rules on new dates before crediting any improvement.','']
    return '\n'.join(out)

