# Recorded results · release 2027-01-01.1

After five automatic learning rounds, the same frozen state was used for two separate evaluations. The three submission puzzles below have nine recorded fan games. The earlier five dates compare selection policies.

## Three submission puzzles

| Puzzle | IST news date | Sports | Entertainment | Affairs | In band | Early exits |
|---|---|---:|---:|---:|---:|---:|
| [final-1](submission/final-1.json) | 2026-12-17 | 5 | 4 | 5 | 2/3 | 0 |
| [final-2](submission/final-2.json) | 2026-12-18 | 4 | 6 | 6 | 2/3 | 0 |
| [final-3](submission/final-3.json) | 2026-12-31 | 5 | 6 | 5 | 3/3 | 0 |

**7/9 fan games** reached 5–6 and **1/3 puzzles** did so for all three fans. The player submitted 72 guesses, including 0 blanks. There were 0 early exits and 0 unplayed words. Mean distance from the band was 0.222. No baseline was played on these dates. The release scores alone cannot measure improvement.

### What was fixed before play

- R5 digest `4c34b4b526bc79f260cbc9e495cbad897f52408ef36f86f1ad49af5cc57f92b2`. The development, calibration and study dates are disjoint from these three days. December 31 had previously been used by a separate V1 creator. V2 used a new retrieval, its own learned state and new games.
- [Release lock](evidence/release-lock.json) `fe689a38a0c36e183a872324de06445a63799edecea3cc723a0f00ddfee790fb`. This binds all three winning board IDs, source records, reviewed candidate sets, rankings, exact clues and the chronological export mapping.
- The only change at export is the puzzle identifier required by Dubdub. Each original internal ID remains in the lock. All persona responses are the recorded first games.

| Date | Stories | Passed V2 gates | Eligible for release | Ranked boards | Board ID |
|---|---:|---:|---:|---:|---|
| [2026-12-17](evidence/2026-12-17/checks.json) | 16 | 44 | 20 | 23 | `75f5162321693608cc3a` |
| [2026-12-18](evidence/2026-12-18/checks.json) | 14 | 33 | 15 | 5 | `09edb2a47250a753b18e` |
| [2026-12-31](evidence/2026-12-31/checks.json) | 14 | 39 | 14 | 4 | `16580e0bc2dc1d2e69f2` |

December 17 required the existing bounded pass over stories omitted by the writer. On December 31 a proposed clue did not distinguish two Caribbean delegations. We retained the [unplayed proposal](evidence/2026-12-31/proposal/revision.json), excluded that clue and regenerated the pool before lock. All replacements came from the existing generation and verification pipeline.

## Earlier V2 study · five held-out dates

| Policy | 5–6 per fan | All three | Mean distance ↓ | Guess Brier ↓ | Band Brier ↓ |
|---|---:|---:|---:|---:|---:|
| R0 | 3/15 | 0/5 | 1.867 | 0.25000 | 0.17227 |
| base | 8/15 | 1/5 | 1.067 | 0.22366 | 0.26562 |
| visible | 10/15 | 2/5 | 0.333 | 0.21214 | 0.28043 |

All policies scored the same 114 submitted baseline guesses for the per-guess Brier comparison. The selected policy lowered loss on four of five dates. December 14 regressed. The board choices on December 15 and 16 were identical for the two learned selectors, so their games were reused. The visibility policy chose better boards overall, but forecast only 6.35 in-range games versus 10 observed. Band loss was worse on its own selected boards.

The earlier study recovered incomplete coverage on December 13 before its own lock. Leaving that day out, the visibility policy reached 7/12 in range versus 3/12 initially. Those historical boards also had editorial limitations, including KOREA and RAJA. They remain unaltered in the study archive. No additional study outcome entered the final creator.

## Service accounting

- Creator had 0/13 failed technical requests (0.00%).
- Player had 0/72 failed technical requests (0.00%).

A technical failure cannot increment the miss counter. Blank submissions can. There was one fixed simulated player, no human rating panel and no favorable-score reruns. All dates are calendar dates in India.
