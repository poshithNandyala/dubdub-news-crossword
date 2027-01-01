"""Isolated data projections and turn accounting for a fixed player.

A player reads only the returned public dictionaries. A process boundary and
a stateless model client are still needed for a deployed implementation.
"""

import re
from .forecast import LIMIT, Slot, choose, features, GROUPS


def positions(w):
    dr, dc = {"across": (0, 1), "down": (1, 0)}[w["direction"]]
    return [(w["row"] + dr * i, w["col"] + dc * i) for i in range(len(w["answer"]))]


def public_slots(words):
    cells = {w["id"]: set(positions(w)) for w in words}
    return tuple(
        Slot(
            w["id"],
            w["topic"],
            tuple(
                sorted(
                    k
                    for k, other in cells.items()
                    if k != w["id"] and cells[w["id"]] & other
                )
            ),
        )
        for w in words
    )


def reading_material(day_articles, persona):
    """Whole day's feed including distractors, with no source-to-clue mapping."""
    if persona not in LIMIT:
        raise ValueError("Unknown persona")
    result = []
    for article in day_articles:
        d = {"headline": article["title"]}
        if article["topic"] == persona.removesuffix("_fan"):
            d["body"] = article["body"]
        result.append(d)
    return result


class Referee:
    """Holds the key. A new instance per persona per puzzle. One attempt per slot."""

    def __init__(self, words, persona):
        if persona not in LIMIT:
            raise ValueError("Unknown persona")
        self.persona = persona
        self.remaining = public_slots(words)
        self.key = {w["id"]: w for w in words}
        if len(self.key) != 8 or len(words) != 8:
            raise ValueError("Eight distinct words expected")
        self.letters = {}
        self.solved = set()
        self.streak = 0
        self.attempts = []

    @property
    def ended(self):
        return not self.remaining or self.streak >= LIMIT[self.persona]

    def turn(self):
        """Only the attempted clue, blank pattern and already confirmed crossings."""
        if self.ended:
            return None
        slot = choose(self.remaining, self.solved, self.persona)
        w = self.key[slot.id]
        pattern = "".join(self.letters.get(p, "_") for p in positions(w))
        return dict(id=slot.id, clue=w["clue"], topic=slot.topic, pattern=pattern)

    def accept(self, slot_id, guess):
        view = self.turn()
        if not view or slot_id != view["id"]:
            raise ValueError("Closed game or out-of-turn attempt")
        if not isinstance(guess, str):
            raise ValueError("Guess must be a string")
        guess = guess.strip().upper()
        w = self.key[slot_id]
        hit = guess == w["answer"]
        self.attempts.append({"word": slot_id, "guess": guess})
        self.remaining = tuple(s for s in self.remaining if s.id != slot_id)
        if hit:
            self.solved.add(slot_id)
            self.letters.update(zip(positions(w), guess))
            self.streak = 0
        else:
            self.streak += 1
        return hit

    def result(self):
        if not self.ended:
            raise ValueError("Game not finished")
        return dict(
            persona=self.persona,
            attempts=[dict(a) for a in self.attempts],
            gave_up=self.streak >= LIMIT[self.persona],
            words_solved=len(self.solved),
        )


def play_game(words, persona, ask):
    """Only ask(view) crosses the model boundary. No retries within the referee."""
    game = Referee(words, persona)
    while not game.ended:
        view = game.turn()
        game.accept(view["id"], ask(dict(view)))
    return game.result()


def replay(words, play, support=None):
    """Enforce an exact legal trace and reconstruct pre-guess diagnostics."""
    who = play["persona"]
    game = Referee(words, who)
    rows = []
    for i, a in enumerate(play["attempts"], 1):
        view = game.turn()
        if view is None or view["id"] != a["word"]:
            raise ValueError("Out-of-order or late attempt")
        slot = next(s for s in game.remaining if s.id == view["id"])
        pattern = view["pattern"]
        row = dict(
            persona=who,
            turn=i,
            word=slot.id,
            topic=slot.topic,
            pattern=pattern,
            length=len(pattern),
            streak_before=game.streak,
            crossings=[j for j, c in enumerate(pattern, 1) if c != "_"],
            guess=a["guess"],
            fits_pattern=not a["guess"]
            or (bool(re.fullmatch(pattern.replace("_", "[A-Z]"), a["guess"]))),
        )
        if support is not None:
            row["group"] = GROUPS[features(slot, game.solved, who, support)]
        row["hit"] = game.accept(slot.id, a["guess"])
        row["streak_after"] = game.streak
        row["score"] = len(game.solved)
        rows.append(row)
    if not game.ended or game.result() != play:
        raise ValueError("Incomplete or inconsistent score")
    return rows


def observations(words, plays, support):
    if sorted(p["persona"] for p in plays) != sorted(LIMIT):
        raise ValueError("All three fans must play")
    return [row for p in plays for row in replay(words, p, support)]
