"""Creator-side forecast. This code never makes or changes player guesses.

Each word gets one attempt. A fixed order rule is shared between the player
and the forecaster. The forecast integrates over all hit/miss branches.
The four cells of the rate table share data across topics and dates.
"""

from collections import Counter
from dataclasses import dataclass

LIMIT = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}


@dataclass(frozen=True)
class Slot:
    id: str
    topic: str
    neighbours: tuple[str, ...]  # IDs only, never an answer or clue source


def choose(remaining, solved, persona):
    """One candidate player policy. Inputs are observable before the next guess."""
    if persona not in LIMIT:
        raise ValueError("Unknown persona")

    def priority(s):
        same = s.topic == persona.removesuffix("_fan")
        hints = len(solved.intersection(s.neighbours))
        return (-(2 * int(same) + hints), -hints, int(s.id[:-1] or s.id), s.id[-1])

    return min(remaining, key=priority)


def features(s, solved, persona, headline_support):
    # The last mapping is creator-only metadata, never used by choose().
    return (s.topic == persona.removesuffix("_fan"), headline_support[s.id])


class Rates:
    """Beta(2,2) per bucket. Shared prior, no fine tuning or answer memory."""

    def __init__(self):
        self.hits, self.counts = Counter(), Counter()

    def probability(self, bucket):
        return (2 + self.hits[bucket]) / (4 + self.counts[bucket])

    def update(self, attempted):
        # Only events that the referee actually witnessed. A blank guess is False.
        changes = []
        for bucket, hit in attempted:
            if type(hit) is not bool:
                raise ValueError("Use true/false for attempted guesses only")
            old = self.probability(bucket)
            self.counts[bucket] += 1
            self.hits[bucket] += int(hit)
            changes.append((bucket, old, self.probability(bucket)))
        return changes


def enumerate_game(slots, persona, estimate, pick=choose):
    """Exact distribution for the specified predictive model, not real outcomes."""
    if len(slots) != 8 or len({s.id for s in slots}) != 8:
        raise ValueError("Eight distinct slots required")
    limit = LIMIT[persona]
    dist = [0.0] * 9
    early = 0.0

    def visit(remaining, solved, streak, mass):
        nonlocal early
        if not remaining or streak >= limit:
            dist[len(solved)] += mass
            if remaining:
                early += mass
            return
        s = pick(remaining, solved, persona)
        p = estimate(s, solved)
        if not 0 <= p <= 1:
            raise ValueError("Probability outside [0,1]")
        nxt = tuple(x for x in remaining if x.id != s.id)
        if p:
            visit(nxt, solved | {s.id}, 0, mass * p)
        if p < 1:
            visit(nxt, solved, streak + 1, mass * (1 - p))

    visit(tuple(slots), frozenset(), 0, 1.0)
    return dict(
        below=sum(dist[:5]),
        target=dist[5] + dist[6],
        above=sum(dist[7:]),
        expected=sum(i * p for i, p in enumerate(dist)),
        early_exit=early,
    )


def forecast(slots, persona, rates, headline_support):
    def estimate(s, solved):
        return rates.probability(features(s, solved, persona, headline_support))

    return enumerate_game(slots, persona, estimate)


GROUPS = {
    (o, h): ("own" if o else "other") + "_" + ("headline" if h else "detail")
    for o in (True, False)
    for h in (True, False)
}


def snapshot(rates):
    result = {}
    for bucket, k in GROUPS.items():
        n = rates.counts[bucket]
        s = rates.hits[bucket]
        result[k] = dict(
            hits=s,
            misses=n - s,
            attempts=n,
            alpha=2 + s,
            beta=2 + n - s,
            p=rates.probability(bucket),
        )
    return result


def restore(state):
    r = Rates()
    for b, k in GROUPS.items():
        r.hits[b] = state[k]["hits"]
        r.counts[b] = state[k]["attempts"]
        if not 0 <= r.hits[b] <= r.counts[b]:
            raise ValueError("Invalid counts")
    if snapshot(r) != state:
        raise ValueError("Inconsistent posterior")
    return r


def learn(state, traces):
    """One batch after all three validated plays. No model-generated labels."""
    r = restore(state)
    reverse = {v: k for k, v in GROUPS.items()}
    r.update([(reverse[t["group"]], t["hit"]) for t in traces])
    return snapshot(r)
