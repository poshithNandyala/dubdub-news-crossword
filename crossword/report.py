"""Generate the review surface from the frozen experiment and its receipt digests."""
from collections import Counter
from statistics import mean,median
from .storage import ROOT,PUBLIC,PRIVATE,read,lines,write,load,key
from .settings import LIMIT,POLICIES,MODEL,CREATOR
from .evidence import export,require
from .view import render
from .release import review_text
from .stats import brier, distance
from .learning import rank, initial
from .referee import replay

OFF=PUBLIC/'official'
PILOT=PUBLIC/'pilot'
LABEL={'R0':'Initial','base':'Four groups','visible':'Visibility'}
GNAME={'own_headline':'Own · headline','own_detail':'Own · detail',
       'other_headline':'Other · headline','other_detail':'Other · detail'}

def scores(g):
    return ' / '.join(str(g['scores'][p]) for p in LIMIT)

def runtime(name):
    rec=read(PUBLIC/name/'receipts.json')
    final=[x['trials'][-1] for x in rec['receipts'].values()]
    player=[x for x in final if x.get('model')==MODEL]
    calls=Counter(e['kind_id'].split('.')[0] for e in rec['events'] if e['event']=='request')
    failures=Counter(e['kind_id'].split('.')[0] for e in rec['events'] if e['event']=='failure')
    attempts=[x for x in rec['events'] if x['event']=='submission']
    return dict(player=len(player),creator=len(final)-len(player),requests=calls,fail=failures,
                median=median(x['elapsed'] for x in player),max_time=max(x['elapsed'] for x in player),
                prompt=max(x['prompt_eval_count'] for x in player),
                floor={k:min(x['memory_floor_mib'][k] for x in player) for k in ('ram','commit','disk')},
                abstain=sum(x['guess']=='' for x in attempts),
                resumes=sum(e['event']=='resume' for e in rec['events']))

def learning_text():
    rows=lines(OFF/'improvement.jsonl')
    out=['# Automatic improvement log','',
        'Each row of [the machine log](../artifacts/official/improvement.jsonl) is derived from recorded submissions. Scores are sports, entertainment and current affairs. R0 starts from Beta(2,2) in all four groups. Every round plays the four-group winner once per fan.','']
    for i,row in enumerate(rows,1):
        day=row['day']
        d=OFF/'days'/day
        pool=read(d/'pool.json')
        prior=rank(pool,initial(),'R0')[0]['id']
        m=row['measured']
        pre=read(d/'base-ranking.json')[0]
        out+=[f"## R{i-1} → R{i} · {day}",'',
              f"Played [`{row['board'][:8]}`](../artifacts/official/days/{day}/{row['board']}.json) from {len(pool)} options. "
              f"The initial policy on these same options picks `{prior[:8]}`. "
              f"Actual scores **{scores(m)}**. The referee accepted {len(row['attempts'])} attempts and excluded {24-len(row['attempts'])} unplayed entries.",'',
              '| Fan | Expected score | Actual | Forecast P(5–6) | Observed in band |',
              '|---|---:|---:|---:|---|']
        for p in LIMIT:
            s=m['scores'][p]
            out.append(f"| {p.replace('_fan','').replace('_',' ').title()} | {m['expected'][p]:.2f} | {s} | {m['forecast_target'][p]:.1%} | {'Yes' if distance(s)==0 else 'No'} |")
        out+=['','| Group | New hits / tries | Before | After | Cumulative Beta(α, β) |',
              '|---|---:|---:|---:|---:|']
        for u in row['updates']:
            a=row['after']['groups'][u['group']]
            out.append(f"| {GNAME[u['group']]} | {u['hits']} / {u['attempts']} | {u['before']:.3f} | {u['after']:.3f} | ({a['alpha']}, {a['beta']}) |")
        out+=['',f"Rescoring this pool after play moved **{row['moved']}** positions in the ranking. "
             f"The new top board {'would be' if row['winner_changed'] else 'remains'} `{row['diagnostic_winner'][:8]}`. "
             "This diagnostic does not score a second game. "
             f"Pre-update loss on submitted guesses was {row['brier']['base']:.5f} for the baseline and {row['brier']['visible']:.5f} for visibility. "
             f"[Incoming ranking](../artifacts/official/days/{day}/base-ranking.json) · [All turn diagnostics](../artifacts/official/days/{day}/round.json)",'']
    lock=read(OFF/'calibration-lock.json')
    out += ['## Decision before test','',f"On {lock['n']} submissions from rounds 2–5, the pooled forward loss was "
            f"{lock['calibration_brier']['base']:.6f} for four groups and {lock['calibration_brier']['visible']:.6f} for visibility. "
            f"**{LABEL[lock['choice']]}** was retained. All five later pools were ranked with these same frozen counts. See [the paired evaluation](../REPORT.md).",'']
    return '\n'.join(out)

def examples():
    ev=read(OFF/'evaluation.json')
    out=['# Which board changed?','',
         'The forecasts below all use the same options on a given day. The rows show the selected board first and then the initial board rescored with the learned probabilities. Only the winner in each policy column was played under that selection. Identical boards share their games.','']
    m=ev['choice']
    for item in ev['days']:
        day=item['day']
        d=OFF/'days'/day
        rankings=read(d/(m+'-ranking.json'))
        ids=item['ids']
        out+=[f"## {day}",'',f"Initial `{ids['R0'][:8]}` · Four groups `{ids['base'][:8]}` · Visibility `{ids['visible'][:8]}`",
              '',f"| Board rescored by {LABEL[m]} | Rank | Worst P(5–6) | Mean P(5–6) | Editorial / 100 | Actual scores |",
              '|---|---:|---:|---:|---:|---|']
        for b in dict.fromkeys([ids[m],ids['R0']]):
            i,x=next((i,x) for i,x in enumerate(rankings,1) if x['id']==b)
            a=m if b==ids[m] else 'R0'
            out.append(f"| [`{b[:8]}`](../artifacts/official/days/{day}/{b}.json) | {i} | {x['worst']:.5f} | {x['mean']:.5f} | {x['editorial']:.2f} | {scores(item['arms'][a])} |")
        delta=item['arms'][m]['distance']-item['arms']['R0']['distance']
        out+=['',f"Difference in mean distance from 5–6 was **{delta:+.3f}**. Negative means closer. "
              +("Each policy selected the same playable board." if len(set(ids.values()))==1 else
              "Different boards can have the same score."),'']
    return '\n'.join(out)

def outcome():
    e=read(OFF/'evaluation.json')
    c=e['choice']
    p=e['prediction']
    a=e['arms']
    diff=p['visible']['brier']-p['base']['brier']
    band=a[c]['band']-a['R0']['band']
    dist=a[c]['distance']-a['R0']['distance']
    return (f"Calibration selected **{LABEL[c]}**. The locked policy put **{a[c]['band']}/15** fan games in the 5–6 range, "
            f"compared with **{a['R0']['band']}/15** for the initial selector ({band:+d}). "
            f"Mean distance changed from {a['R0']['distance']:.3f} to {a[c]['distance']:.3f} ({dist:+.3f}). "
            f"Visibility {'lowered' if diff<0 else 'raised' if diff>0 else 'matched'} turn-level Brier loss "
            f"on the same {e['n']} guesses ({p['base']['brier']:.5f} → {p['visible']['brier']:.5f}).")

def results_text():
    e=read(OFF/'evaluation.json')
    choice=e['choice']
    rows=lines(OFF/'improvement.jsonl')
    pilot=lines(PILOT/'improvement.jsonl')[0]
    turns=[r for d in e['days'] for r in read(OFF/'days'/d['day']/'evaluation.json')['base_turns']]
    rec=read(OFF/'receipts.json')
    lock=read(OFF/'calibration-lock.json')
    out=['# Dubdub Crossword V2 · measured results','',outcome(),'',
         'Lower loss means more accurate probabilities. Lower distance means scores closer to the requested range. The two measures can move in different directions. All score triples list sports, entertainment and current affairs in order.','',
         '### The important counterexample','',
         'The locked selector was closer to the target than the initial selector on all five dates. Its advantage over four groups was concentrated on three different boards. However, the chosen policy expected 6.35 band hits and observed 10. Its band Brier loss was 0.2804, worse than 0.2656 for four groups and 0.1723 initially. Those losses use each policy’s own boards. Good selection did not guarantee a well-calibrated probability of success. On December 14 the visibility model also had a worse per-guess loss than four groups, even as its board landed more fans in range.','',
         '## Development, outside the experiment','',
         f"On 5 December 2026 the new pilot recorded **{scores(pilot['measured'])}** on {len(pilot['attempts'])} actual player submissions. This state was discarded before calibration. "
         'The earlier paired development probe found 16/24 exact hits with Qwen3.5 4B versus 10/24 with Qwen3 4B under the open grammar. With the old vocabulary that comparison reversed to 14/24 versus 15/24. See [the development evidence](docs/DEVELOPMENT.md). This is a different probe on the same development date.','',
         '## Calibration · five automatic updates','',
         '| Date | Scores | Submitted | Unplayed | Baseline Brier | Visibility Brier |',
         '|---|---|---:|---:|---:|---:|']
    for x in rows:
        out.append(f"| {x['day']} | {scores(x['measured'])} | {len(x['attempts'])} | {24-len(x['attempts'])} | {x['brier']['base']:.5f} | {x['brier']['visible']:.5f} |")
    n=sum(len(x['attempts']) for x in rows)
    out+=['',f"Only the {n} submitted guesses entered the learner. {120-n} slots were unplayed. The first round starts from the same prior. "
          f"Using the {lock['n']} later turns and their forecasts **before** each update, four groups scored {e['calibration']['base']:.6f} and visibility scored {e['calibration']['visible']:.6f}. "
          f"The lower loss selected {LABEL[choice]} for the primary test. Ties retain four groups. [Round-by-round evidence](docs/IMPROVEMENT.md).",'',
          '## Held-out board selection','',
          '| Frozen policy | Fan games in band / 15 | All three / 5 | Mean distance | Early exits | Expected games in band | Band Brier |',
          '|---|---:|---:|---:|---:|---:|---:|']
    for m in POLICIES:
        z=e['arms'][m]
        out.append(f"| {LABEL[m]}{' (locked)' if m==choice else ''} | {z['band']} | {z['all_three']} | {z['distance']:.4f} | {z['early']} | {z['expected_band']:.2f} | {z['target_brier']:.5f} |")
    out+=['','Each policy’s band loss grades its forecast of whether each fan reaches 5–6 on its own selected boards. Early exit means fewer than eight submitted turns.','','| Date | Initial | Four groups | Visibility | Unique boards | Locked − initial distance |','|---|---|---|---|---:|---:|']
    for d in e['days']:
        a=d['arms']
        out.append(f"| [{d['day']}](artifacts/official/final/{d['day']}.json) | {scores(a['R0'])} | {scores(a['base'])} | {scores(a['visible'])} | {d['unique']} | {a[choice]['distance']-a['R0']['distance']:+.3f} |")
    out+=['',f"{sum(d['unique'] for d in e['days'])} distinct held-out boards were played. All policies used the same frozen Qwen player, topic boundaries and referee. [Board IDs, exact ranks and forecast trade-offs](docs/DECISIONS.md).",'']
    for name,z in e['comparisons'].items():
        a,b=name.split('_minus_')
        values=z['distance']['by_date']
        out.append(f"- **{LABEL[a]} vs {LABEL[b]}** changed the board on {len(z['changed'])}/5 dates. Distance improved on {sum(x<0 for x in values)}, tied on {sum(x==0 for x in values)} and regressed on {sum(x>0 for x in values)}. Mean difference {mean(values):+.4f}.")
    out+=['','## Difficulty prediction on identical held-out guesses','',
          f"All predictors were graded on the same {len(turns)} submitted turns from the four-group winners. Neither stopping nor the alternative board choices impute outcomes for unplayed words.",'',
          '| Date | Initial | Four groups | Visibility | Visibility − four | Mean difference if date omitted |',
          '|---|---:|---:|---:|---:|---:|']
    delta=e['brier_delta']
    for i,x in enumerate(e['days']):
        m=x['brier']
        out.append(f"| {x['day']} | {m['R0']:.5f} | {m['base']:.5f} | {m['visible']:.5f} | {delta['by_date'][i]:+.5f} | {delta['leave_one_out'][i]:+.5f} |")
    out+=['',f"The equal-date mean difference is {delta['mean']:+.6f}. Its leave-one-date-out range is [{delta['range'][0]:+.6f}, {delta['range'][1]:+.6f}]. "
          "This sensitivity range is descriptive. Turns share news, crossings and a model. Counting them as independent people would overstate confidence.",'',
          '| Predictor | Brier, all turns | Probability bin | Turns | Mean forecast | Observed |',
          '|---|---:|---|---:|---:|---:|']
    for m in POLICIES:
        p=e['prediction'][m]
        for b in p['bins']:
            out.append(f"| {LABEL[m]} | {p['brier']:.6f} | {b['lower']:.0%}–{b['upper']:.0%} | {b['n']} | {b['forecast']:.1%} | {b['observed']:.1%} |")
    out+=['','### Visibility and crossings','',
          '| Recorded subgroup | Guesses | Solves | Four-group loss | Visibility loss |',
          '|---|---:|---:|---:|---:|']
    for label,test in [('Headline fact supported',lambda t:t['support']),('Detail, answer visible',lambda t:not t['support'] and t['visible']),
                       ('Detail, answer absent',lambda t:not t['support'] and not t['visible']),('No crossings',lambda t:not t['crossings']),
                       ('Some crossings',lambda t:bool(t['crossings']))]:
        group=[t for t in turns if test(t)]
        if group:
            out.append(f"| {label} | {len(group)} | {sum(t['hit'] for t in group)} | {brier(group,'base'):.5f} | {brier(group,'visible'):.5f} |")
    out+=['','The first three rows partition the turns. The last two use a separate partition. Easier words and earlier successes can generate more crossing letters. These rows do not identify a causal effect.','']

    recovered=[i for i,x in enumerate(e['days']) if (OFF/'days'/x['day']/'coverage.json').exists()]
    out+=['## Deviations and recovery','']
    for i in recovered:
        day=e['days'][i]['day']
        r=read(OFF/'days'/day/'coverage.json')
        z=read(OFF/'days'/day/'build.json')
        remaining=[d for j,d in enumerate(e['days']) if j!=i]
        out+=[f"On **{day}** the first draft covered just five stories. The frozen search found no legal pool from {r['initial_accepted']} approved entries. We paused before any test play. The other dates retained their original build procedure. With authorization, a [bounded amendment](artifacts/official/coverage-rule.json) sent the {len(r['omitted'])} omitted stories once in batches of six or fewer, retaining the original judgments. Same creator, prompts, editorial checks and full headline feed. The expanded set had {z['approved']} approved entries and {z['boards']} ranked boards. [Initial receipt](artifacts/official/days/{day}/coverage.json).",
          '',f"That amendment is a real deviation from the initial generation freeze. All three policies received the same recovered options. Including that day is the primary result. As a sensitivity check only, omitting it leaves an equal-date visibility loss difference of {delta['leave_one_out'][i]:+.5f} and {sum(d['arms'][choice]['hits'] for d in remaining)}/12 locked-policy band hits versus {sum(d['arms']['R0']['hits'] for d in remaining)}/12 initial hits.",'']
    out+=['The creator also received an HTTP 503 on a separate date. A bounded technical retry succeeded. Neither a missing board nor a transport error became a player miss. The response log distinguishes the original pause, the coverage pass and checkpoint reuse.', '',
          '## Reliability and editorial coverage','',
          '| Stage | Creator failures / calls | Player failures / calls | Empty submissions | Median player seconds | Slowest seconds | Resumes |',
          '|---|---:|---:|---:|---:|---:|---:|']
    for name in ('pilot','official'):
        x=runtime(name)
        def fraction(k):
            return f"{x['fail'][k]}/{x['requests'][k]} ({x['fail'][k]/x['requests'][k]:.2%})"
        out.append(f"| {name.title()} | {fraction('creator')} | {fraction('player')} | {x['abstain']} | {x['median']:.2f} | {x['max_time']:.2f} | {x['resumes']} |")
    out+=['',f"Official inference used {x['player']} accepted Qwen and {x['creator']} accepted creator responses. "
          f"The largest reported player input count was {x['prompt']} tokens with a 5,120-token window. During accepted calls, minimum sampled free RAM was {x['floor']['ram']} MiB and free disk was {x['floor']['disk']} MiB. "
          "Latency includes model loads. Request errors are counted separately from legal blank guesses.",'',
          '| News day | Drafts | Rejected | Exact title completions added | Approved pool entries | Boards ranked |',
          '|---|---:|---:|---:|---:|---:|']
    for day,z in rec['reviews'].items():
        b=read(OFF/'days'/day/'build.json')
        out.append(f"| {day} | {z['drafts']} | {b['rejected']} | {z['completions']} | {b['approved']} | {b['boards']} |")
    out+=['','Each generated pair faces deterministic checks and a separate evidence review with the same creator model. Exact headline completions are a separate rule-based path from approved stories. A separate [publisher recheck](artifacts/publisher-recheck.json) reproduced all ten complete article digests, including bodies, for 189 records. See [the timestamp correction](docs/PREFLIGHT.md).','',
          '## What still fails','',
          '- **Editorial hold.** Re-fetching publisher evidence does not guarantee a precise clue. The 14 December grid contains KOREA for the complete country South Korea, and a credited artist name was treated as a given name on 13 December. See [all post-lock review notes](docs/EDITORIAL.md). No input or historic score was repaired.',
          '- On 10 December the sports fan answered LICENSE for LICENCE. The spelling differed from the grid. It also submitted RAJASTH and CRAIGARAJ, then stopped. The last four entries produced no observations. A valid letter pattern can still be an invented word. No score was repaired.',
          '- The model controls both authoring and independent review in separate calls. Shared blind spots can survive. The rule-based completions, source categories and event clustering are heuristics. A verified quotation establishes provenance but cannot prove a clue has only one plausible interpretation.',
          '- Baseline and visibility forecasts ignore direct crossing effects on solve probabilities, word familiarity and correlations between turns. The simulation uses confirmed letters to choose the next clue, so early guesses still affect play.',
          '- These are five archived days with one simulated player under three reading policies. A single play per board retains sampling noise. A larger fresh cohort and blinded human playtests are needed for general claims about fun, realism or user retention.',
          '- R0 is the untrained version of this V2 selector. Four groups is the original statistical approach on V2 inputs. The old V1 submission used a different player, different dates and different generation constraints. Its scores are not a paired comparison.',
          '','[Inspect the recorded games](replay/index.html) · [Full numeric evidence](artifacts/official/evaluation.json) · [Verification instructions](README.md)','']
    return '\n'.join(out)

def documents():
    require((PUBLIC/'development.json').exists(), 'This reporting template is for the recorded cohort only. Fresh runs have their own measurement JSON.')
    return {ROOT/'docs/EDITORIAL.md':review_text(),ROOT/'REPORT.md':results_text(),ROOT/'docs/IMPROVEMENT.md':learning_text(),
            ROOT/'docs/DECISIONS.md':examples(),ROOT/'replay/index.html':render()}

def publish_local():
    if (PRIVATE/'official/events.jsonl').exists():
        for name in ('pilot','official'):
            export(name)
    for p,text in documents().items():
        write(p,text)
    print('Built local report, learning log, policy comparisons and replay.')

def verify_reports():
    for p,text in documents().items():
        require(load(p)==text, 'generated output '+p.name)

