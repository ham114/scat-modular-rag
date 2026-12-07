"""Stable evidence text representation and weighted reciprocal rank fusion."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Chunk:
    """The subset of a normalized knowledge chunk used by retrieval."""

    chunk_id: str
    source_id: str
    source_version: str
    section_path: tuple[str, ...]
    text: str
    exact_terms: tuple[str, ...] = ()

    def retrieval_text(self) -> str:
        """Return stable text used by lexical and dense indexes."""

        parts = [self.source_id, *self.section_path, *self.exact_terms, self.text]
        return "\n".join(part for part in parts if part)


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]],
    *,
    rank_constant: int = 60,
    weights: Sequence[float] | None = None,
    limit: int | None = None,
) -> list[tuple[str, float]]:
    """Fuse ranked chunk IDs using deterministic reciprocal-rank fusion."""

    if rank_constant <= 0:
        raise ValueError("rank_constant must be positive")
    if weights is None:
        weights = [1.0] * len(rankings)
    if len(weights) != len(rankings):
        raise ValueError("RRF weights must match the number of rankings")
    if any(weight <= 0 for weight in weights):
        raise ValueError("RRF weights must be positive")
    scores: defaultdict[str, float] = defaultdict(float)
    best_rank: dict[str, int] = {}
    for ranking, weight in zip(rankings, weights, strict=True):
        seen: set[str] = set()
        for chunk_id in ranking:
            if chunk_id in seen:
                continue
            seen.add(chunk_id)
            rank = len(seen)
            scores[chunk_id] += weight / (rank_constant + rank)
            best_rank[chunk_id] = min(rank, best_rank.get(chunk_id, rank))
    fused = sorted(scores.items(), key=lambda item: (-item[1], best_rank[item[0]], item[0]))
    return fused if limit is None else fused[:limit]
