"""Pinned aviation retrieval parameters and frozen chunk loading."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scat_rag.retrieval.baseline import Chunk

M8_RRF_PROFILE: dict[str, Any] = {
    "profile_id": "m8_rrf",
    "tokenizer": "jieba-search-v1",
    "candidate_k": 200,
    "bm25_k1": 0.8,
    "bm25_b": 0.3,
    "rrf_k": 40,
    "exact_weight": 1.0,
    "source_multiplier": 2.2,
    "dense_model": "BAAI/bge-m3@5617a9f61b028005a4858fdac845db406aefb181",
    "fine_tuned": False,
}


def load_chunk_records(path: Path) -> tuple[list[Chunk], dict[str, dict[str, Any]]]:
    chunks: list[Chunk] = []
    records: dict[str, dict[str, Any]] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        raw = json.loads(line)
        chunk_id = str(raw["chunk_id"])
        if chunk_id in records:
            raise ValueError(f"Duplicate chunk ID at line {line_number}: {chunk_id}")
        chunks.append(
            Chunk(
                chunk_id=chunk_id,
                source_id=str(raw["source_id"]),
                source_version=str(raw["source_version"]),
                section_path=tuple(raw.get("section_path", [])),
                text=str(raw["text"]),
                exact_terms=tuple(raw.get("exact_terms", [])),
            )
        )
        records[chunk_id] = raw
    if not chunks:
        raise ValueError("Knowledge corpus is empty")
    return chunks, records
