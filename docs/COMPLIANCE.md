# Submission audit

Poshith Nandyala · January 1, 2027 IST · Edition 2027-01-01.1

## What the original assignment requires

I checked the four-page Dubdub brief, the example JSON and the supplied checker independently. Pages 1–2 describe the game, the learning loop and the deliverables. Pages 3–4 define the wire format. The example uses invented news and shortened fields for illustration. All three release boards use publisher records.

| Requirement | Finding in the completed V2 study | Release decision and evidence |
|---|---|---|
| One 9×9 grid with eight connected entries and three players | Engine and referee already implemented | Validate dimensions, accidental runs, numbering, crosses, submitted guesses and scores. Run the unchanged [checker](../check_puzzle.py) on every file. |
| Same-day news for every clue and answer | Publisher dates existed. An entity qualifier could still be lost. | Preserve the earlier evidence. Check publisher date and entity scope for all 24 release entries before play. |
| Five automatic updates with no changes to the player | Complete. Five calibration rounds had 115 guesses. | Rebuild from [round records](../study/improvement.jsonl). Keep [R5](../study/R5.json), the player and the earlier evaluation frozen. |
| Exactly three final puzzles on days new to the creator, including the previous calendar day | Five comparison dates, December 12–16, with internal puzzle IDs. No December 31. | Evaluate the three dates in [the release manifest](../evidence/dates.json). The attachment folder has exactly three JSONs named and identified as final-1, final-2 and final-3. |
| A generated log and a single page discussing design, rejected choices, improvement and limitations | Earlier documents covered the study. | Generate the [five-entry log](../submission/Improvement-log.md) and [one-page release note](../submission/Engineering.pdf). |
| Repository with steps | The study's code, analysis and historical puzzles remain together. | [Instructions](../README.md), offline reconstruction, checker, automated tests, [recorded replay](../replay/index.html) and the intact [study archive](../study/v2-record.zip). |

The goal is five or six solved words per fan. Sports scored four on December 18 and entertainment scored four on December 17. Both results are included. The checker tests format and consistency. It cannot determine whether a fact is true or a clue is enjoyable.

## Which evidence belongs to which question?

| Cohort (December 2026) | Purpose | What it can change |
|---|---|---|
| 5 | Development and separate pilot | Validates end-to-end execution. The 24 pilot guesses do not enter R5. |
| 6, 8, 9, 10, 11 | Five automatic rounds | The baseline ranks the next pool using its updated rates. Both predictors receive the exact same observations. Rounds 2–5 determine the predictor by forward Brier loss. |
| 12–16 | First V2 held-out comparison | Measures R0, four groups and visibility on common daily pools. An identical winner is played once. No model or learner updates. |
| 17, 18, 31 | Three submission puzzles | The frozen visibility policy chooses one winner per day. Only these three files are submission puzzles. No further learning, calibration or score-based selection. |

R0 uses 0.5 for each attempted word. For a candidate board, rank the minimum target probability across the three fans first, then the average, then the editorial score and finally the board ID in ascending order. Target probabilities are rounded to ten decimal places for ranking. In the editorial criterion, 30 points reward concision (fraction at most 12 words), 30 reward distinct events divided by eight, 20 reward balanced coverage (sum of the three topic counts capped at three each, divided by eight), and 20 reward the fraction of entries crossing another topic. The same ranking function runs at every stage.

For the historical comparison, all three forecasts are scored on the same 114 attempted words on the baseline boards. Brier loss is the mean of `(probability − actual)²`, where actual is 1 or 0. Lower is better. The separate band-loss calculation compares predicted and actual 5–6 outcomes on each policy's selected games. Different winners mean different events. Do not interpret this second comparison as a paired test of the same guesses. See [full results](../RESULTS.md).

### Unseen dates and changes to submission timing

The [release rule](../evidence/protocol.json) reserved the first two eligible days starting December 17 and the day before January 1. Both first dates qualified. No score was used to include or skip a day. The three dates are disjoint from the V2 development, calibration and earlier test dates. A separate V1 system had previously played December 31. Its performance had been examined during development. This date is new to the V2 creator, although it was known to the project team. V2 took a new snapshot, generated its own drafts and ran new games. No V1 fitted counts, candidate boards or attempts were imported.

January 1 IST is the intended date of this edition. If sending on a different date, check the previous IST date again. Preserve this edition, prepare the necessary fresh day in a separately versioned run, and verify its source, board and player records before attaching anything. Never relabel a news date.

## Editorial review before play

1. **News.** The publisher capture yielded 56 records. A pre-generation topic and suitability review retained 44 across the three days. See [feed decisions](../evidence/topics.json). An independent publisher read matched all 44 content digests and publication records. The evidence includes original UTC timestamps and publisher-local dates. A modification timestamp alone cannot qualify a story.
2. **Drafting.** The frozen author and separate critic use the same Gemini model with different requests. Source spans, exact headline completions, answer leakage, evidence and headline support are checked. December 17 needed one bounded recovery over omitted stories. No prompt or parameter changed.
3. **Scope.** The additional release review is partly judgment-based. I kept the exact V2 drafts and recorded exclusions with reasons before play. The review looked for missing geographical qualifiers, imprecise personal names, ambiguity, sensitive material and incomplete institutions. The archived study's KOREA for South Korea and the RAJA given-name issue remain in its history. The regression tests also cover LOK for Lok Sabha and the distinction between a first in Sikkim and a national first.
4. **Proposal correction.** A proposed December 31 clue used a Caribbean qualifier that also fit another delegation in the article. The original [unplayed proposal and veto](../evidence/2026-12-31/proposal/revision.json) remain visible. The pipeline removed the disputed candidate, reran search and ranked the remaining legal boards. The correction followed inspection of a proposed winner and preceded every player guess. No played clue was edited.
5. **Final check.** Each selected entry has a source and a dated [December 17](../evidence/2026-12-17/checks.json), [December 18](../evidence/2026-12-18/checks.json) or [December 31](../evidence/2026-12-31/checks.json) explanation. A name fragment can be valid when the question explicitly requests that part or supplies the rest of the name. An unqualified country or institution must be complete.
6. **Lock.** All three winners, source digests, board pools, rankings, scripts, exported IDs and the R5 state were [locked together](../evidence/release-lock.json) before play. The internal board ID remains linked to its chronological export ID. Every guess is paired with a [provider receipt](../evidence/receipts.json). No entry was replaced following an observed game.

The additional release review changes candidate eligibility, so the three puzzle scores cannot isolate the effect of learning from the effect of editing. They also cannot measure human enjoyment.

## Player isolation and failure handling

| Fan | Full readings | Other topics | Consecutive misses to stop |
|---|---|---|---:|
| Sports | Sports | Headlines | 3 |
| Entertainment | Film, music and celebrity coverage | Headlines | 4 |
| Current affairs | Politics, business and technology | Headlines | 6 |

Python chooses the next remaining entry by `2 × own_topic + confirmed crossings`, preferring more crossings, then the lowest number, then across. Each Qwen request gets a new context with the person's readings, the clue, its length and the current pattern. Only correct answers reveal letters and reset the streak. Fully exposed entries still need a submitted guess. One wrong or empty guess counts once. Each entry leaves the queue after one submitted guess.

The output schema allows any matching uppercase word or a blank. The runtime cannot supply the key, a list of candidate answers, other fans' full articles, earlier puzzles, a completed grid, the target score or the difficulty state. Some permitted headlines contain the answer and the model can also know facts from pretraining. These limits matter when comparing simulated and human play.

The service has at most three trials for a technical request. A malformed or interrupted call cannot increment the streak. Exhaustion suspends the run and preserves completed observations. The release had zero failures across 13 creator and 72 player requests. The earlier study recorded one technical failure and a separate December 13 coverage recovery. Both remain in the archive.

## Verification boundaries

- `python -m edition verify` checks the recorded manifest, archive identity, publication metadata, prior and revised eligibility, pools, ranks, receipts, guesses, scores, logs and replay. `python -m tools.reproduce ..\rebuilt` also replays learning and the deterministic grid search from the saved inputs.
- `python -m edition verify --private` was run in the original recording workspace. It checks full inputs, provider responses, article bodies, model calls and player projections against the public hashes. These private records are intentionally excluded from the repository.
- `python -m edition.publishers` is an optional online comparison of the 44 publisher records. It uses no model and writes a new check under an ignored private directory. The original verification remains intact if a site later changes.
- The [archived V2 study](../study/v2-record.zip) has its own README, tests, reporting and `python -m crossword verify` command. The frozen source study commit is `c722e6ad963f2340481b5691167606c4176115b3`. The release preserves the study ZIP by SHA-256, and does not import its five historical JSONs into the attachment folder.
- Hashes and local checks make the saved records auditable. They cannot provide external attestation of a provider response or guarantee that a publisher's reporting was correct. There was no blind human playtest.

## Fresh execution

The [live training commands](../README.md#run-five-fresh-automatic-rounds) use the original study's guarded worktree creator and exact model settings. It attempts to reacquire the original news by publisher ID and digest before inference. Models must already be available and authorized. The run checks Windows memory, disk, commit headroom and Ollama availability. It runs one inference at a time and unloads the local model. Keep at least 3,584 MiB of RAM, 9,500 MiB of commit headroom and 3,072 MiB of disk space free.

Use `python -m crossword train` from the new workspace after the pilot and freeze. Retain its checkpoint directory when resuming an interrupted run. The recorded edition has already completed training and evaluation. No fresh result belongs in its receipts, R5 file or score tables.
