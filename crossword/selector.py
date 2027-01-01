"""One ranking rule, four learned probabilities. Candidate construction never sees player data."""

from collections import Counter, defaultdict
from random import Random
import re
from .layout import serialize, DOMAINS, search
from .search_fallback import search_with_fallback
from .referee import public_slots
from .forecast import LIMIT
from .storage import key
from .editor import contains
from .schema import Board


def editorial(words, info):
    counts = Counter(w["topic"] for w in words)
    slots = public_slots(words)
    topics = {s.id: s.topic for s in slots}

    def short(w):
        s = re.sub(r"\s*\(\d+\)\s*$", "", w["clue"])
        return sum(any(ch.isalnum() for ch in x) for x in s.split()) <= 12

    C = sum(short(w) for w in words) / 8
    D = len({v["event"] for v in info.values()}) / 8
    B = sum(min(3, counts[t]) for t in DOMAINS) / 8
    X = (
        sum(
            s.topic in DOMAINS
            and any(topics[k] != s.topic and topics[k] in DOMAINS for k in s.neighbours)
            for s in slots
        )
        / 8
    )
    return dict(
        concision=C,
        events=D,
        balance=B,
        crossings=X,
        score=30 * C + 30 * D + 20 * B + 20 * X,
    )


def option(day, grid, entries, choices, max_blanks=2):
    words = []
    info = {}
    for row in entries:
        c = choices[row["answer"]]
        if any(contains(c["clue"], w["answer"]) for w in entries if w != row):
            return None
        words.append(dict(row, source=c["source"], clue=c["clue"]))
        info[row["id"]] = {
            k: c[k] for k in ("id", "event", "headline", "headline_id", "evidence", "visible_ids", "aliases", "views", "review")
        }
    if sum("first name" in w["clue"].lower() or "given name" in w["clue"].lower() for w in words)>max_blanks:
        return None
    if sum("___" in w["clue"] for w in words) > max_blanks:
        return None
    if len(set(c["event"] for c in info.values()))<8:return None
    ident = key([day, grid, words])[:20]
    b = dict(puzzle_id=ident, news_date=day, grid=grid, words=words)
    Board.model_validate(b)
    return dict(board=b, info=info, editorial=editorial(words, info))


def make_pool(day, accepted, seeds=12, max_blanks=2):
    """Diversify which word represents a story. Keep the candidate pool independent of rates."""
    groups = defaultdict(list)
    for c in accepted:
        groups[c["id"]].append(c)
    options = {}
    logs = []

    def take(board, placed, choices):
        grid, entries = serialize(board, placed)
        if len({choices[x["answer"]]["id"] for x in entries}) < len(entries):
            return

        def add(mapping):
            item = option(day, grid, entries, mapping, max_blanks)
            if item:
                options[item["board"]["puzzle_id"]] = item

        add(choices)
        for w in entries:
            for alt in groups[choices[w["answer"]]["id"]]:
                if alt["answer"] == w["answer"] and alt != choices[w["answer"]]:
                    add({**choices, w["answer"]: alt})

    for seed in range(seeds + 1):
        rng = Random(seed)
        choices = {}
        keys = list(groups)
        rng.shuffle(keys)
        for aid in keys:
            variants = groups[aid].copy()
            rng.shuffle(variants)
            for c in variants:
                if c["answer"] not in choices:
                    if "___" in c["clue"] and sum(
                        "___" in a["clue"] for a in choices.values()
                    ) >= (3 if seed < seeds // 2 else 6):
                        continue
                    choices[c["answer"]] = c
                    if seed < seeds // 2:
                        break
        pool = [
            dict(token=k, topic=v["topic"], id=v["id"])
            for k, v in sorted(choices.items())
        ]
        if seed < seeds:
            fills, n = search(
                pool, seed=seed, node_limit=500, keep=8, minimum_per_topic=2
            )
            logs.append(dict(seed=seed, nodes=n, found=len(fills), minimum_per_topic=2))
        else:
            # Use the same fixed fallback budget on thin days in both comparisons.
            if len(options) >= 8:
                break
            fills, diag = search_with_fallback(
                pool, seed=seed, minimum_per_topic=1, keep=50
            )
            logs.append(dict(seed=seed, retry=diag, minimum_per_topic=1))
        for fill in fills:
            take(*fill, choices)
    # On sparse news days widen the search without changing evidence or editorial rules.
    # A failed bounded search is not a proof that the word set cannot be placed.
    if len(options) < 8:
        for attempt in range(12):
            rng = Random(seeds + 100 + attempt)
            candidates = accepted.copy()
            rng.shuffle(candidates)
            choices = {}
            for c in candidates:
                if c["answer"] not in choices:
                    choices[c["answer"]] = c
            pool = [
                dict(token=k, topic=v["topic"], id=v["id"])
                for k, v in sorted(choices.items())
            ]
            fills, n = search(
                pool,
                seed=seeds + 100 + attempt,
                node_limit=1000,
                keep=32,
                minimum_per_topic=1,
                diversify=attempt % 3 != 2,
            )
            logs.append(
                dict(
                    seed=seeds + 100 + attempt,
                    found=len(fills),
                    nodes=n,
                    minimum_per_topic=1,
                )
            )
            for fill in fills:
                take(*fill, choices)
            if len(options) >= 8:
                break
    if len(options)<2 and max_blanks==2:
        retry=make_pool(day,accepted,seeds,4)
        retry["search"]=[*logs,{"fallback":"up to four exact headline completions"},*retry["search"]]
        return retry
    if len(options) < 2:
        raise ValueError(
            f"Insufficient legal boards on {day}: {len(options)} from {len(accepted)} entries"
        )
    # Fixed hash subsample avoids scoring a potentially very large residual pool.
    ids=sorted(options)[:40]
    return dict(options={k:options[k] for k in ids}, search=logs, discovered=len(options))


