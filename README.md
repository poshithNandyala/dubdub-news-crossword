# Crossword Lab

**Can a creator learn to choose one news crossword that feels fair to three different readers?** Each reader should solve five or six of eight words. I built a fixed player and a creator that learns from its guesses. The hardest part was predicting which facts a fan could recover from the headlines alone.

[One-page engineering note](submission/Engineering.pdf) · [Five learning updates](submission/Improvement-log.md) · [Outcomes](RESULTS.md) · [Requirements and editorial audit](docs/COMPLIANCE.md)

## Review in two minutes

1. Download the repository as a ZIP, extract it, and open [replay/index.html](replay/index.html) in a browser. GitHub's file view shows the source. The HTML file works on its own, with no API key, server or model. Only opening a publisher link needs internet access.
2. In **Replay**, change the date or fan and step through guesses. Compare the pattern before the guess with the letters confirmed afterward. Expand the publisher sources to inspect the clues.
3. In **Learning**, inspect how a submitted guess changes the counts. **V2 study** compares policies on the earlier five dates. **Finals** contains only the three new submission puzzles.

[![Recorded replay of the first sports guess, with the grid and the eight attempt controls](docs/replay.png)](replay/index.html)

## Submission for January 1, 2027 IST

| Puzzle | News date | Sports | Entertainment | Current affairs |
|---|---|---:|---:|---:|
| [final-1](submission/final-1.json) | Dec 17, 2026 | 5 | 4 | 5 |
| [final-2](submission/final-2.json) | Dec 18, 2026 | 4 | 6 | 6 |
| [final-3](submission/final-3.json) | Dec 31, 2026 | 5 | 6 | 5 |

**7 of 9 fan games** landed in the target range. Only December 31 met the goal for all three fans. The two misses were both scores of four. There were 72 submitted guesses, no early exits and no service failures. The creator played no baseline on these dates. These results describe the frozen policy's performance.

**Did learning help?** In the separate five-day comparison, the initial policy hit the target in 3/15 games, the four-group learner in 8/15, and the visibility-aware learner in 10/15. Visibility also reduced squared prediction error on shared guesses. Its estimates of the chance of a whole game finishing in range were worse. Five dates and one simulated player limit the conclusion. See [the comparison and regression](RESULTS.md) and [machine-readable study results](study/evaluation.json).

## Run it locally

### Verify the three JSONs with Python alone

Run from the repository root. The supplied checker is unchanged. It checks the puzzle format and play records. The separate evidence checks below cover source metadata, role boundaries, learning and selection.

```powershell
py -3.13 check_puzzle.py submission/final-1.json submission/final-2.json submission/final-3.json
```

### Rebuild the recorded experiment

Tested on Windows with Python 3.13.1. The installation needs a package source or a populated pip cache. The remaining commands work offline.

```powershell
py -3.13 -m venv .venv
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $py -m pip install --no-compile -r requirements.txt
& $py -m pip check
& $py -m pytest -q
& $py -m edition verify
& $py -m tools.reproduce ..\rebuilt-crosswords
& $py -m tools.check_package
```

`tools.reproduce` is the one-command recorded run. It starts from the prior, ranks each training pool, replays the chosen game's actual guesses and re-derives the five updates. It rebuilds the three release pools from eligible entries, checks every rank, reconstructs each game from submission receipts, and requires three byte-identical exports. Choose a new output directory on each invocation.

`python -m edition report` regenerates the log, results and offline viewer from the saved records. The optional UI checks use Node.js, Playwright and Chromium. With Playwright installed, set `$env:PYTHON = $py` and optionally `CHROMIUM_PATH` to a compatible browser, then run `node tools/check_replay.cjs`. The PDF generator is `node tools/brief.cjs`. No live model runs in CI.

### Run five fresh automatic rounds

For a new live execution use the archived engine's **separate working directory**. The model calls can consume quota. This path needs Windows, Python 3.13, Ollama 0.30.11 with the pinned `qwen3.5:4b` digest in [spec.json](study/spec.json), and `GEMINI_API_KEY` supplied privately in the environment. See the [operating notes](docs/COMPLIANCE.md#fresh-execution) before starting. From the release root with `$py` set as above, use fresh directory names.

```powershell
Expand-Archive -LiteralPath .\study\v2-record.zip -DestinationPath ..\v2-reference
Set-Location -LiteralPath ..\v2-reference\Dubdub-Crossword-V2
& $py -m crossword verify
& $py -m tools.new_run ..\crossword-fresh --from-publishers
Set-Location -LiteralPath ..\crossword-fresh
& $py -m crossword smoke
& $py -m crossword freeze
& $py -m crossword train
```

The last command runs all five rounds with no intervention. The smoke test uses a separate development day. A changed publisher snapshot stops live acquisition. Even with identical settings, model calls can vary. Use the recorded run for exact reproduction.

## How it works

```mermaid
flowchart LR
  A[Verified dated stories] --> B[Writer and independent review]
  B --> C[Bounded 9 by 9 search]
  C --> D[Rank legal boards]
  D --> E[Three isolated fans]
  E --> F[Referee and receipts]
  F -->|Five training rounds only| G[Update solve rates]
  G -->|Next training date| D
  F --> H[Read-only replay]
```

- **Creator.** Gemini `gemini-3.1-flash-lite` proposes answers and clues. Separate calls assess evidence and headline support. Python checks source dates, spans, leakage and geometry. The release adds documented pre-play editorial exclusions. Each board uses eight distinct stories.
- **Player.** Ollama `qwen3.5:4b` generates a word matching the visible pattern or an empty guess. It sees all permitted headlines, full stories only for its topic, the current clue, word length and confirmed letters. Python picks the next entry and scores it. It grants no retry for a valid guess. Technical failures cannot count as misses.
- **Learning.** Four groups combine own versus other topic with headline support versus article detail. Each begins at Beta(2,2). After `n` submitted guesses and `h` hits, the rate is `(h + 2) / (n + 4)`. A blank counts as a miss. An unplayed entry supplies no observation. The creator updates these counts, leaving model weights and prompts fixed.
- **Visibility.** A headline can contain the answer without identifying the fact. If a group has observed both visibility levels, its split rate is `(split_hits + 8 × group_rate) / (split_attempts + 8)`. The challenger won on forward prediction loss over rounds 2–5 before any evaluation game.
- **Selection.** A probability tree follows the same entry order, reveals and miss limits as the referee. It uses approximate solve probabilities. Boards rank by highest minimum chance of 5–6 across fans, then mean chance, editorial score and stable ID. A crossing can change order even though the rate model has no separate crossing coefficient.

## Evidence and scope

[Engine](crossword/) · [Release procedure](edition/) · [Pre-play lock](evidence/release-lock.json) · [Service receipts](evidence/receipts.json) · [R5](study/R5.json) · [Study archive](study/v2-record.zip)

Recorded public evidence includes source links, original publication times, decisions, hashes, guesses and scores. Full articles and raw provider requests stay private. The public checks can establish consistency with the recorded evidence. Factual accuracy still needs source review. December 31 was new to this V2 creator and had also been used in an earlier V1 project. The previous-day requirement is date-specific.

Poshith Nandyala · AI Engineer Intern, Content Engine
