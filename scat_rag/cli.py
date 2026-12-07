"""Standalone local-model setup, immutable ingestion and loopback serving."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from pathlib import Path


def offline_environment():
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        ANONYMIZED_TELEMETRY="False",
        TOKENIZERS_PARALLELISM="false",
        OMP_NUM_THREADS="4",
    )


def load_config(path):
    path = Path(path).resolve(strict=True)
    config = json.loads(path.read_text(encoding="utf-8"))
    root = Path(config["rag_project_root"]).resolve(strict=True)
    if not (root / "UPSTREAM.json").is_file():
        raise ValueError("not_a_scat_rag_checkout")
    for key in ("embedding_model", "embedding_cache", "model_manifest"):
        if key in config:
            config[key] = str((root / config[key]).resolve(strict=True))
    config["rag_project_root"] = str(root)
    return config


def prepare(args):
    import numpy as np
    import yaml
    from sentence_transformers import SentenceTransformer

    from scat_rag.engine import BGE_REVISION, PROFILE, QWEN_REVISION, import_cached_corpus
    from scat_rag.integrity import digest
    from scat_rag.profile import load_chunk_records
    from src.ingestion.prepared_chunks import atomic_json, load_prepared_corpus

    root = Path(__file__).resolve().parents[1]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{1,61}[A-Za-z0-9]", args.collection):
        raise ValueError("invalid_collection_name")
    profile = root / "var/profiles" / args.collection
    if profile.exists():
        raise ValueError("profile_exists_use_a_new_collection")
    bge = Path(args.bge_dir).resolve(strict=True)
    qwen = Path(args.reranker_dir).resolve(strict=True)
    if bge.name != "bge-m3-" + BGE_REVISION or qwen.name != "qwen3-reranker-0.6b-" + QWEN_REVISION:
        raise ValueError("model_directories_must_include_pinned_revision")
    source = Path(args.corpus).resolve(strict=True)
    corpus_sha = digest(source)
    load_prepared_corpus(source, corpus_sha)
    frozen = root / "data/prepared_inputs" / args.collection / "corpus.jsonl"
    if frozen.exists():
        raise ValueError("frozen_corpus_exists_use_a_new_collection")
    profile.mkdir(parents=True)
    frozen.parent.mkdir(parents=True)
    shutil.copyfile(source, frozen)
    manifest = {
        "repo_id": "Qwen/Qwen3-Reranker-0.6B",
        "huggingface_revision": QWEN_REVISION,
        "destination": str(qwen),
        "files": [
            {"path": str(p.relative_to(qwen)), "size": p.stat().st_size, "sha256": digest(p)}
            for p in sorted(qwen.rglob("*"))
            if p.is_file() and ".cache" not in p.parts
        ],
    }
    atomic_json(profile / "reranker-manifest.json", manifest)
    if args.embedding_cache:
        cache = Path(args.embedding_cache).resolve(strict=True)
        if not args.embedding_cache_sha256 or digest(cache) != args.embedding_cache_sha256:
            raise ValueError("existing_vector_cache_hash_required")
    else:
        chunks, _ = load_chunk_records(frozen)
        model = SentenceTransformer(str(bge), device="cuda", local_files_only=True)
        texts = [c.retrieval_text() for c in chunks]
        for start in range(0, len(texts), 16):
            lengths = model.tokenizer(
                texts[start : start + 16], truncation=False, return_length=True
            )["length"]
            if max(lengths) > model.max_seq_length:
                raise ValueError("embedding_token_budget_exceeded")
        vectors = model.encode(
            texts, batch_size=4, normalize_embeddings=True, show_progress_bar=False
        )
        cache = profile / "bge-m3.npy"
        np.save(cache, np.asarray(vectors, dtype=np.float32))
        del model
    settings = yaml.safe_load((root / "config/local.yaml").read_text(encoding="utf-8"))
    settings["embedding"]["model"] = str(bge)
    settings_path = profile / "settings.yaml"
    settings_path.write_text(yaml.safe_dump(settings, allow_unicode=True), encoding="utf-8")
    config = {
        "host": "127.0.0.1",
        "port": args.port,
        "model_profile": PROFILE,
        "rag_project_root": str(root),
        "settings": str(settings_path.relative_to(root)),
        "corpus": str(frozen.relative_to(root)),
        "collection": args.collection,
        "corpus_sha256": corpus_sha,
        "embedding_model": str(bge),
        "embedding_cache": str(cache),
        "embedding_cache_sha256": digest(cache),
        "model_manifest": str(profile / "reranker-manifest.json"),
        "model_manifest_sha256": digest(profile / "reranker-manifest.json"),
    }
    receipt = import_cached_corpus(config)
    atomic_json(profile / "config.json", config)
    print(
        json.dumps(
            {
                "status": receipt["status"],
                "config": str(profile / "config.json"),
                "chunk_count": receipt["manifest"]["chunk_count"],
            }
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare", help="Create a new local-GPU retrieval snapshot")
    p.add_argument("--corpus", required=True)
    p.add_argument("--bge-dir", required=True)
    p.add_argument("--reranker-dir", required=True)
    p.add_argument("--collection", required=True)
    p.add_argument("--port", type=int, default=18503)
    p.add_argument("--embedding-cache")
    p.add_argument("--embedding-cache-sha256")
    p = sub.add_parser("serve", help="Serve an existing verified snapshot")
    p.add_argument("--config", required=True)
    args = parser.parse_args()
    offline_environment()
    if not (Path(os.sys.prefix) / "conda-meta").is_dir():
        raise ValueError("Use_an_Anaconda_environment")
    if args.command == "prepare":
        prepare(args)
        return
    from scat_rag.gateway import create_server, load_engine

    config = load_config(args.config)
    engine, count = load_engine(config)
    server = create_server(
        engine,
        collection=config["collection"],
        corpus_sha256=config["corpus_sha256"],
        chunk_count=count,
        host=config.get("host", "127.0.0.1"),
        port=config.get("port", 18503),
    )
    print(json.dumps({"status": "ready", "port": server.server_port}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
