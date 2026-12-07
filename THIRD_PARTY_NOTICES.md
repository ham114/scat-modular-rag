# Sources and attribution

This repository contains adapted software from the following projects:

| Source | Revision | Reused material | License |
| --- | --- | --- | --- |
| [jerry-ai-dev/MODULAR-RAG-MCP-SERVER](https://github.com/jerry-ai-dev/MODULAR-RAG-MCP-SERVER) | `f658c5a4011c8b826707a65a3b11ce9301b0626f` | Modular ingestion, retrieval stores, factories, upstream MCP/dashboard and tests | MIT, as declared in upstream `pyproject.toml`; no separate LICENSE file was present at this revision |
| [ham114/scat-hermes-platform](https://github.com/ham114/scat-hermes-platform) | `a1269ac9cd172913afa628ecadc231aa42c85c35` | Frozen-chunk import/evaluation, BGE provider, Qwen scorer, aviation candidate/rank fusion, loopback bridge | MIT; original notice retained in `licenses/SCAT_PLATFORM_LICENSE` |

SCAT integration and standalone packaging are maintained by ham114. The generic
modular framework originates from jerry-ai-dev and its contributors. The README
describes capabilities and measured results of this integration rather than the
upstream author's course, resume examples, or personal plans.

Model weights are distributed separately. Retain model repository license files
when downloading weights; this repository's software license does not replace
the terms for BAAI/bge-m3, Qwen/Qwen3-Reranker-0.6B, or any hosted model service.
