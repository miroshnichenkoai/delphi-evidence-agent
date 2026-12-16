"""Split a wave of new markets (watch.py markets output) into groups for parallel triage agents.

Usage: python3 -I wave_split.py <markets-new.json> <out_dir> <groups>
Writes <out_dir>/group-<n>.md, one per group, with each market's full question, criteria, cutoff, sources and odds.
Markets are sorted by category so related ones land in the same group, then cut into contiguous groups of near-equal size.
"""

import json
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Market:
    address: str
    question: str
    category: str
    odds_yes: float
    evidence_cutoff_at: str
    closes_at: str
    listed_at: str
    resolution_criteria: str
    data_sources: tuple[str, ...]


def parse_markets(raw: str) -> list[Market]:
    return [
        Market(
            address=m["address"],
            question=m["question"],
            category=m["category"],
            odds_yes=float(m["odds"]["yes"]),
            evidence_cutoff_at=m["evidenceCutoffAt"],
            closes_at=m["closesAt"],
            listed_at=m["listedAt"],
            resolution_criteria=m["resolutionCriteria"],
            data_sources=tuple(m["dataSources"]),
        )
        for m in json.loads(raw)
    ]


def split_groups(markets: list[Market], groups: int) -> list[list[Market]]:
    ordered = sorted(markets, key=lambda m: (m.category, m.evidence_cutoff_at))
    size, extra = divmod(len(ordered), groups)
    bounds = [i * size + min(i, extra) for i in range(groups + 1)]
    return [ordered[bounds[i]:bounds[i + 1]] for i in range(groups) if bounds[i] < bounds[i + 1]]


def render_market(m: Market) -> str:
    sources = "\n".join(f"  - {s}" for s in m.data_sources)
    return (
        f"## {m.address}\n"
        f"Question: {m.question}\n"
        f"Category: {m.category}; market odds Yes {m.odds_yes:.0%}\n"
        f"Listed {m.listed_at}; evidence cutoff {m.evidence_cutoff_at}; closes {m.closes_at}\n"
        f"Data sources:\n{sources}\n\n"
        f"{m.resolution_criteria}\n"
    )


def render_group(group: list[Market]) -> str:
    return "\n\n".join(render_market(m) for m in group)


def main(argv: list[str]) -> None:
    if len(argv) != 4:
        raise SystemExit("usage: wave_split.py <markets-new.json> <out_dir> <groups>")
    markets = parse_markets(Path(argv[1]).read_text())
    out_dir = Path(argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    for i, group in enumerate(split_groups(markets, int(argv[3])), start=1):
        path = out_dir / f"group-{i}.md"
        path.write_text(render_group(group))
        print(path, len(group), ", ".join(m.category for m in group))


if __name__ == "__main__":
    main(sys.argv)
