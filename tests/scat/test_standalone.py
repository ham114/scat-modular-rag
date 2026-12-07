import hashlib
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from scat_rag.engine import OriginalModelRetriever, build_sparse_index
from scat_rag.gateway import create_server
from scat_rag.reranker import pack_ids
from src.ingestion.prepared_chunks import load_prepared_corpus
from src.ingestion.storage.bm25_indexer import BM25Indexer
from src.observability.evaluation.scat_adapter import score_groups

ROOT = Path(__file__).resolve().parents[2]


def corpus():
    path = ROOT / "examples/demo/corpus.jsonl"
    return load_prepared_corpus(path, hashlib.sha256(path.read_bytes()).hexdigest())


def test_public_demo_keeps_valid_original_evidence():
    manifest, records = corpus()
    assert manifest["chunk_count"] == 5
    assert len({r["chunk_id"] for r in records}) == 5


def test_all_evidence_in_an_alternative_is_required():
    groups = [{"alternatives": [["a", "b"], ["c"]]}, {"alternatives": [["d"]]}]
    partial = score_groups(groups, ["a", "d"])
    assert partial["group_recall_at_5"] == 0.5
    assert partial["complete_at_5"] is False
    assert score_groups(groups, ["c", "d"])["complete_at_5"] is True


def test_linear_sparse_builder_is_compatible_with_upstream(tmp_path):
    stats = [
        {"chunk_id": "a", "term_frequencies": {"scat": 2, "altitude": 1}, "doc_length": 3},
        {"chunk_id": "b", "term_frequencies": {"scat": 1}, "doc_length": 1},
        {"chunk_id": "c", "term_frequencies": {"other": 1}, "doc_length": 1},
    ]
    a = BM25Indexer(str(tmp_path / "native"), k1=0.8, b=0.3)
    b = BM25Indexer(str(tmp_path / "linear"), k1=0.8, b=0.3)
    a.build(stats, "parity")
    build_sparse_index(b, stats, "parity")
    assert json.loads(a._get_index_path("parity").read_text()) == json.loads(
        b._get_index_path("parity").read_text()
    )
    assert a.query(["scat", "altitude"]) == b.query(["scat", "altitude"])


@pytest.mark.parametrize(
    "query,limit", [("", 5), ("x" * 1001, 5), (None, 5), ("x", True), ("x", 11)]
)
def test_bad_request_does_not_reach_models(query, limit):
    engine = object.__new__(OriginalModelRetriever)
    with pytest.raises(ValueError):
        engine.search(query, limit)


def test_qwen_prompt_reserves_prefix_and_suffix_budget():
    assert pack_ids([1, 2, 3, 4], [5, 6], [7], 5) == [5, 6, 1, 2, 7]
    with pytest.raises(ValueError, match="prompt_exceeds_token_budget"):
        pack_ids([1], [5, 6], [7], 3)


@pytest.fixture
def bridge():
    manifest, records = corpus()
    engine = SimpleNamespace(search=lambda query, limit: [{**records[0], "score": 0.7}][:limit])
    server = create_server(
        engine,
        collection="demo-contract",
        corpus_sha256=manifest["corpus_sha256"],
        chunk_count=len(records),
        port=0,
    )
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    yield "http://127.0.0.1:" + str(server.server_port)
    server.shutdown()
    worker.join(timeout=2)
    server.server_close()


def test_http_returns_original_text_and_provenance(bridge):
    request = urllib.request.Request(
        bridge + "/search",
        data=json.dumps({"query": "API_HOST"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=3) as response:
        body = json.load(response)
    result = body["results"][0]
    assert {k: v for k, v in result.items() if k != "score"} == corpus()[1][0]
    assert body["schema_version"] == "modular-rag-search/1"


def test_http_does_not_accept_a_target_collection(bridge):
    request = urllib.request.Request(
        bridge + "/search",
        data=json.dumps({"query": "API_HOST", "collection": "other"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request, timeout=3)
    assert error.value.code == 400


@pytest.mark.asyncio
async def test_mcp_uses_the_same_snapshot_and_evidence_contract():
    pytest.importorskip("mcp")
    from scat_rag.mcp_server import build_server

    manifest, records = corpus()
    engine = SimpleNamespace(search=lambda query, limit: [{**records[0], "score": 0.7}][:limit])
    config = {"collection": "demo-mcp", "corpus_sha256": manifest["corpus_sha256"]}
    server = build_server(engine, config, len(records))
    tools = await server.list_tools()
    assert {t.name for t in tools} == {"search_aviation_knowledge", "knowledge_status"}
    result = await server.call_tool("search_aviation_knowledge", {"query": "API_HOST", "limit": 1})
    blocks = result[0] if isinstance(result, tuple) else result
    text = next(item.text for item in blocks if hasattr(item, "text"))
    payload = json.loads(text)
    assert payload["collection"] == config["collection"]
    assert payload["results"][0]["text_sha256"] == records[0]["text_sha256"]
