"""Bounded crossword placement. Geometry only. The caller provides candidate words."""

from dataclasses import dataclass
from collections import Counter
from random import Random
import re

SIZE = 9
STEPS = ((0, 1), (1, 0))
DOMAINS = ("sports", "entertainment", "current_affairs")


@dataclass(frozen=True)
class Entry:
    token: str
    topic: str
    row: int
    col: int
    axis: int

    def cells(self):
        dr, dc = STEPS[self.axis]
        for i, ch in enumerate(self.token):
            yield (self.row + i * dr, self.col + i * dc), ch


def insert(board, entry):
    """Return a fresh board or None. Values hold the letter and a two-bit axis mask."""
    r, c = entry.row, entry.col
    dr, dc = STEPS[entry.axis]
    n = len(entry.token)
    if r < 0 or c < 0 or r + (n - 1) * dr >= SIZE or c + (n - 1) * dc >= SIZE:
        return None
    if (r - dr, c - dc) in board or (r + n * dr, c + n * dc) in board:
        return None
    crosses = 0
    flag = 1 << entry.axis
    patch = {}
    for (y, x), ch in entry.cells():
        if (y, x) in board:
            old, mask = board[y, x]
            if ch != old or mask & flag:
                return None
            crosses += 1
            patch[y, x] = (ch, flag | mask)
        else:
            if (y - dc, x - dr) in board or (y + dc, x + dr) in board:
                return None
            patch[y, x] = (ch, flag)
    if board and not crosses:
        return None
    return board | patch, crosses


def search(pool, seed=0, node_limit=500, keep=10, minimum_per_topic=2, diversify=True):
    """Find several legal fills. The two-per-topic minimum is a design choice."""
    if not (0 <= minimum_per_topic <= 2 and keep >= 1 and node_limit >= 1):
        raise ValueError("bad search limits")
    words = {i["token"]: i["topic"] for i in pool}
    if len(words) != len(pool) or not all(re.fullmatch("[A-Z]{3,9}", w) for w in words):
        raise ValueError("Expected unique A-Z tokens, length 3-9")
    index = {}
    for w in words:
        for pos, letter in enumerate(w):
            index.setdefault(letter, []).append((w, pos))
    sources = {i["token"]: i.get("id", i["token"]) for i in pool}
    rng = Random(seed)
    layouts, seen, visited = [], set(), 0

    def expand(board, placed, end):
        nonlocal visited
        if visited >= end or len(layouts) >= keep:
            return
        signature = frozenset(placed)
        if signature in seen:
            return
        seen.add(signature)
        visited += 1
        if len(placed) == 8:
            layouts.append((board, placed))
            return
        counts = Counter(e.topic for e in placed)
        used = {sources[e.token] for e in placed}
        anchors = set()
        for (y, x), (ch, mask) in board.items():
            if mask == 3:
                continue
            axis = 1 if mask == 1 else 0
            dr, dc = STEPS[axis]
            for w, offset in index.get(ch, ()):
                if sources[w] not in used:
                    anchors.add((w, y - dr * offset, x - dc * offset, axis))
        if not placed:
            for w in words:
                for y in (2, 3, 4, 5, 6):
                    anchors.add((w, y, (9 - len(w)) // 2, 0))
        options = []
        for w, y, x, axis in sorted(anchors):
            topic = words[w]
            if sum(
                max(0, minimum_per_topic - counts[g] - (topic == g)) for g in DOMAINS
            ) > 7 - len(placed):
                continue
            e = Entry(w, topic, y, x, axis)
            result = insert(board, e)
            if result is None:
                continue
            nxt, crosses = result
            # Mix lengths and topics. Seeded noise diversifies candidates.
            priority = (
                1.7 * crosses + (counts[topic] < minimum_per_topic) + rng.random() * 1.4
            )
            if diversify:
                # With only 81 cells a few long early words can crowd out the rest.
                # Allow a backbone but favour shorter crossing branches.
                priority -= max(0, len(w) - (7 if not placed else 5)) * 0.48
                if placed:
                    priority -= len(w) * 0.10
            elif len(placed) < 2:
                priority += len(w) * 0.12
            else:
                priority -= len(w) * 0.08
            options.append((priority, nxt, e))
        for _, nxt, e in sorted(options, key=lambda v: -v[0]):
            # Avoid spending the whole node budget on one weak early placement.
            # Limit each subtree near the root, then try another branch.
            caps = (80, 32, 16, 10, 7)
            sub = (
                min(end, visited + caps[len(placed)])
                if diversify and len(placed) < 5
                else end
            )
            expand(nxt, placed + (e,), sub)
            if visited >= end or len(layouts) >= keep:
                return

    expand({}, (), node_limit)
    return layouts, visited


def serialize(board, placed):
    numbers = {
        cell: i for i, cell in enumerate(sorted({(x.row, x.col) for x in placed}), 1)
    }
    words = []
    for e in sorted(placed, key=lambda x: (x.row, x.col, x.axis)):
        d = ("across", "down")[e.axis]
        words.append(
            dict(
                id=str(numbers[e.row, e.col]) + d[0].upper(),
                direction=d,
                row=e.row + 1,
                col=e.col + 1,
                answer=e.token,
                topic=e.topic,
            )
        )
    grid = [
        "".join(board.get((r, c), ("#", 0))[0] for c in range(SIZE))
        for r in range(SIZE)
    ]
    return grid, words
