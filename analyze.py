#!/usr/bin/env python3
"""Recompute the numbers in the README from data/submissions.csv. Python 3 standard library only.

    python3 analyze.py
"""
import csv
from dataclasses import dataclass
from math import comb
from pathlib import Path

DATA: Path = Path(__file__).resolve().parent / "data" / "submissions.csv"
EARLY_MINUTES: int = 20
DAY_MINUTES: int = 24 * 60


@dataclass(frozen=True)
class Submission:
    minutes: int
    question: str
    verdict: str
    reward_micros: int


@dataclass(frozen=True)
class Group:
    label: str
    items: tuple[Submission, ...]

    @property
    def duplicates(self) -> int:
        return sum(s.verdict == "duplicate" for s in self.items)

    @property
    def paid(self) -> int:
        return sum(s.reward_micros > 0 for s in self.items)

    @property
    def dollars(self) -> float:
        return sum(s.reward_micros for s in self.items) / 1e6


def load(path: Path) -> list[Submission]:
    with path.open(encoding="utf-8", newline="") as f:
        return [
            Submission(
                minutes=int(row["minutes_after_listing"]),
                question=row["question"],
                verdict=row["verdict"],
                reward_micros=round(float(row["reward_usd"]) * 1e6),
            )
            for row in csv.DictReader(f)
        ]


def by_timing(items: list[Submission]) -> list[Group]:
    return [
        Group("first 20 min", tuple(s for s in items if s.minutes < EARLY_MINUTES)),
        Group("same day", tuple(s for s in items if EARLY_MINUTES <= s.minutes < DAY_MINUTES)),
        Group("later", tuple(s for s in items if s.minutes >= DAY_MINUTES)),
    ]


def fisher_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Exact p-value for the 2x2 table [[a, b], [c, d]]."""
    row, col, total = a + b, a + c, a + b + c + d

    def probability(x: int) -> float:
        return comb(col, x) * comb(total - col, row - x) / comb(total, row)

    observed = probability(a)
    values = (probability(x) for x in range(max(0, row + col - total), min(row, col) + 1))
    return sum(p for p in values if p <= observed * (1 + 1e-9))


def render(group: Group) -> str:
    return (
        f"{group.label:<13}{len(group.items):>5}{group.duplicates:>6}{group.paid:>5}"
        f"{'$' + format(group.dollars, '.2f'):>8}"
    )


def main() -> None:
    items = load(DATA)
    groups = by_timing(items)
    print(f"{'after listing':<13}{'sent':>5}{'dupes':>6}{'paid':>5}{'reward':>8}")
    for group in [*groups, Group("total", tuple(items))]:
        print(render(group))
    early = groups[0]
    rest_count = len(items) - len(early.items)
    rest_paid = sum(g.paid for g in groups[1:])
    p = fisher_two_sided(early.paid, len(early.items) - early.paid, rest_paid, rest_count - rest_paid)
    print(f"\npaid: {early.paid} of {len(early.items)} early, {rest_paid} of {rest_count} after (Fisher exact p = {p:.3f})")
    print("\npaid submissions")
    for s in sorted((s for s in items if s.reward_micros > 0), key=lambda s: -s.reward_micros):
        print(f"  ${s.reward_micros / 1e6:.2f}  {s.minutes:>5} min  {s.question}")


if __name__ == "__main__":
    main()
