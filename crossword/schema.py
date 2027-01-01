"""Types at provider, article and employer boundaries."""

from datetime import date
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, model_validator
import re
import check_puzzle

Topic = Literal["sports", "entertainment", "current_affairs", "other"]
Persona = Literal["sports_fan", "entertainment_fan", "current_affairs_fan"]
Letters = Annotated[str, Field(pattern="^[A-Z]{3,9}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Source(Strict):
    title: str = Field(min_length=4)
    url: str = Field(pattern=r"^https?://[^\s]+$")
    published_date: str


class Article(Source):
    id: str
    topic: Topic
    body: str = Field(min_length=100)
    published_utc: str
    modified_utc: str
    publication_field: str
    event: str


class Guess(Strict):
    guess: str


class Draft(Strict):
    id: str
    answer: str
    clue: str
    evidence: str


class Drafts(Strict):
    items: list[Draft]


class Review(Strict):
    index: int
    decision: Literal["HEADLINE", "DETAIL", "REJECT"]
    clue: str
    proof: str
    event_id: str


class Reviews(Strict):
    items: list[Review]


class Word(Strict):
    id: str = Field(pattern=r"^[1-8][AD]$")
    answer: Letters
    clue: str = Field(min_length=4)
    topic: Topic
    direction: Literal["across", "down"]
    row: int = Field(ge=1, le=9)
    col: int = Field(ge=1, le=9)
    source: Source


class Attempt(Strict):
    word: str
    guess: str


class Play(Strict):
    persona: Persona
    attempts: list[Attempt] = Field(min_length=1, max_length=8)
    gave_up: bool
    words_solved: int = Field(ge=0, le=8)


class Board(Strict):
    puzzle_id: str = Field(min_length=1)
    news_date: str
    grid: list[str] = Field(min_length=9, max_length=9)
    words: list[Word] = Field(min_length=8, max_length=8)

    @model_validator(mode="after")
    def geometry(self):
        date.fromisoformat(self.news_date)
        if any(not re.fullmatch("[A-Z#]{9}", r) for r in self.grid):
            raise ValueError("Invalid board dimensions or alphabet")
        # Build a second map from entries and compare with every cell, including holes.
        cells = {}
        graph = {w.id: set() for w in self.words}
        for w in self.words:
            dr = int(w.direction == "down")
            dc = 1 - dr
            y, x = w.row - 1, w.col - 1
            for i, c in enumerate(w.answer):
                pos = y + dr * i, x + dc * i
                occupants = cells.setdefault(pos, [])
                if (
                    max(pos) > 8
                    or self.grid[pos[0]][pos[1]] != c
                    or any(d == w.direction for _, d in occupants)
                ):
                    raise ValueError("Letter conflict, bounds or parallel overlap")
                for k, _ in occupants:
                    graph[k].add(w.id)
                    graph[w.id].add(k)
                occupants.append((w.id, w.direction))
            if w.source.published_date != self.news_date or not w.clue.strip():
                raise ValueError("Wrong source date or blank clue")
        if set(cells) != {
            (y, x) for y, r in enumerate(self.grid) for x, c in enumerate(r) if c != "#"
        }:
            raise ValueError("Unclaimed letters")
        seen = set()
        q = [self.words[0].id]
        while q:
            k = q.pop()
            if k not in seen:
                seen.add(k)
                q.extend(graph[k])
        if len(seen) != 8:
            raise ValueError("Disconnected entries")
        # Every touching pair must belong to the same entry on that axis.
        for (y, x), occ in cells.items():
            for dy, dx in [(0, 1), (1, 0)]:
                other = cells.get((y + dy, x + dx))
                if other and not set(occ).intersection(other):
                    raise ValueError("Unintended adjacency")
        starts = sorted(set((w.row, w.col) for w in self.words))
        for w in self.words:
            if w.id != str(1 + starts.index((w.row, w.col))) + w.direction[0].upper():
                raise ValueError("Illegal numbering")
        if len({w.answer for w in self.words}) != 8:
            raise ValueError("Repeated answer")
        for w in self.words:
            if w.answer in re.sub("[^A-Z]", "", w.clue.upper()):
                raise ValueError("Answer inside clue")
        return self


class Puzzle(Board):
    plays: list[Play] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def check(self):
        data = self.model_dump()
        issues = check_puzzle.check(data)
        if issues:
            raise ValueError(str(issues))
        from .referee import replay

        for play in data["plays"]:
            replay(data["words"], play)
        return self
