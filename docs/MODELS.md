# Model configuration

The retrieval profile uses BAAI/bge-m3 at revision
`5617a9f61b028005a4858fdac845db406aefb181` and Qwen/Qwen3-Reranker-0.6B at
revision `e61197ed45024b0ed8a2d74b80b4d909f1255473`.

BGE encodes `source_id`, section path, exact terms and original text using the
stable `Chunk.retrieval_text()` representation. Vectors are normalized and have
1,024 dimensions. Query encoding uses the same local weights and normalization.

Qwen uses the official yes/no relevance prompt, FP16 with SDPA, batch size 4 and
a 2,048-token total prompt budget. Scoring reports truncation counts; the serving
adapter rejects truncated or non-finite output. The final result order combines
Qwen rank and candidate rank (`4/(20+rerank_rank) + 1/(20+candidate_rank)`). The
returned score is raw model relevance, so scores need not decrease along the
final fused ranking.

The local profile does not use the generic upstream `rerank` factory. It calls
the verified Qwen scorer in `scat_rag.engine` directly. `rerank.enabled=false` in
the generic YAML avoids applying a second upstream reranker.

The HTTP/MCP service retrieves evidence. An external Agent chooses its answer
model. The existing SCAT deployment retained its DeepSeek configuration; this
repository does not silently enable hosted model calls or ship API credentials.

Weights and their original licenses remain in the downloaded model directories.
Software snapshot receipts record every model file hash, the frozen corpus hash,
vector-cache identity, code hashes and the persisted sparse-index hash. If a
model or participating code changes, build a new collection.
