"""
Pick the grading model for an idiom from the VIVID benchmark results.

Each (model, prompt style) pair has a mean score per topic (paper Table 3) and
per linguistic trait (Table 4). For one idiom, a pair's score is the mean of its
topic score and the scores of the traits the idiom has. Pairs are ranked by that
score, keeping only models the deployment can call.

Caveat: the tables measure how well a model *explains* idioms, not how well it
*grades* them. Using them to pick a grader assumes the two go together.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_SCORES_PATH = Path(__file__).resolve().parent / "vivid_scores.json"


@dataclass(frozen=True)
class Route:
    """One grading attempt: a benchmark model name, its API id, and the prompt style."""

    model: str  # name used in the paper tables, e.g. "gpt-4o"
    model_id: str  # id sent to the API, e.g. "openai/gpt-4o"
    few_shot: bool
    score: float


@lru_cache
def load_scores() -> list[dict]:
    data = json.loads(_SCORES_PATH.read_text(encoding="utf-8"))
    return data["entries"]


def pair_score(entry: Mapping, topic: str | None, traits: Sequence[str]) -> float:
    values: list[float] = []
    topics = entry["topics"]
    values.append(topics.get(topic or "other", topics["other"]))
    values.extend(entry["traits"][t] for t in traits if t in entry["traits"])
    return sum(values) / len(values)


def rank_routes(
    topic: str | None,
    traits: Sequence[str] | None,
    available: Mapping[str, str],
) -> list[Route]:
    """
    Rank (model, prompt style) pairs for one idiom, best first.

    `available` maps a benchmark model name to the id the API expects; pairs
    whose model is not in it are skipped. Each model appears at most once, with
    its better-scoring prompt style.
    """
    traits = list(traits or [])
    scored = sorted(
        (
            Route(
                model=e["model"],
                model_id=available[e["model"]],
                few_shot=e["prompt"] == "few",
                score=round(pair_score(e, topic, traits), 4),
            )
            for e in load_scores()
            if available.get(e["model"])
        ),
        key=lambda r: r.score,
        reverse=True,
    )
    seen: set[str] = set()
    ranked: list[Route] = []
    for route in scored:
        if route.model not in seen:
            seen.add(route.model)
            ranked.append(route)
    return ranked
