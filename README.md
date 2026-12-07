# SCAT Modular RAG

面向航空知识问答的模块化检索服务，支持 **Docling 预处理分块接入、本地 BGE-M3 向量检索、BM25 混合召回、Qwen3 重排，以及带来源定位的证据返回**。通过 MCP 或本地 HTTP 接口向 Agent 提供知识检索能力。

项目将航空领域适配从 SCAT 主平台中抽出，保留通用 RAG 底座，并提供独立的建库、服务启动、示例数据和测试入口。检索服务在本地完成向量化与重排，回答生成由调用方 Agent 配置。

## 核心能力

- **接入已有文档处理结果**：直接导入 Docling/业务管线产出的冻结 JSONL 分块，保留正文、来源版本、章节、页码定位和 `chunk_id`。
- **多路召回与领域排序**：Chroma 向量召回、BM25 词法召回与字段标识符匹配，结合来源加权和 RRF 构造最多 100 个候选。
- **本地模型重排**：使用 Qwen3-Reranker-0.6B 的 yes/no 相关度打分，再融合重排名次与候选名次。
- **不可变知识快照**：导入时校验正文 SHA-256、向量缓存、模型文件和代码身份；完整回读向量库中的证据，再发布 `ready` 回执。
- **统一证据契约**：HTTP 与 MCP 返回原文、来源、版本、定位和相关度，供上层回答引用。
- **按证据组测评**：支持组间 AND、组内备选 OR、同一备选内多分块 AND 的证据覆盖评估。

## 使用的模型

| 环节 | 模型 / 组件 | 本项目中的用途 |
| --- | --- | --- |
| 文档解析 | Docling 预处理结果 | 导入保留定位信息的分块 JSONL；解析与切分可以沿用已有文档管线 |
| 向量模型 | [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3) | 生成 1,024 维归一化稠密向量，索引文档并编码查询 |
| 词法召回 | Jieba + BM25Indexer | 召回领域术语、字段名和关键词；本地执行 |
| 重排模型 | [Qwen/Qwen3-Reranker-0.6B](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) | 对最多 100 个候选打分，CUDA、FP16、SDPA，batch size 4 |
| 回答生成 | 调用方 Agent 的 LLM | SCAT 接入中沿用原有 DeepSeek 配置；当前配置名为 `deepseek-flash`。检索服务本身不发起生成调用 |

模型固定版本见 [models.lock.json](config/models.lock.json)。当前重排输入预算为 **2,048 tokens**，发生截断时拒绝返回该次检索结果。模型权重单独下载，不随源码仓库分发。

## 检索链路

```mermaid
flowchart LR
    D[Docling / 业务文档管线] --> C[冻结分块 JSONL]
    C --> V[BGE-M3 向量化与 Chroma]
    C --> B[BM25 倒排索引]
    Q[用户查询] --> E[BGE-M3 查询向量]
    E --> V
    Q --> B
    Q --> X[标识符精确匹配]
    V --> F[加权 RRF 与来源加权]
    B --> F
    X --> F
    F --> R[Qwen3 重排与名次融合]
    R --> S[原始证据与来源定位]
    S --> A[MCP / HTTP 调用方 Agent]
    A --> L[生成带引用的回答]
```

默认配置：向量与 BM25 各取前 200，精确匹配补充领域字段，候选 RRF 常数 40、向量权重 2，最终候选上限 100；重排名次权重 4、候选名次权重 1，融合常数 20。相关度 `score` 是模型原始打分，最终排序同时考虑名次融合，不能将它解释为回答正确率。

## 快速开始

本地 GPU 模型配置面向 **Linux + Anaconda + NVIDIA CUDA**。下面的示例使用仓库内的合成文档，不需要业务数据或付费模型接口。

```bash
git clone https://github.com/ham114/scat-modular-rag.git
cd scat-modular-rag
conda create -n scat-modular-rag python=3.11 pip -y
conda activate scat-modular-rag
python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cu118
python -m pip install -e '.[local,dev]' -c environments/tested-constraints.txt
python scripts/download_local_models.py --model-root models
```

模型首次下载需要网络；后续建库与检索使用本地权重。已有固定版本权重时，可以直接使用其实际目录。

```bash
python -m scat_rag prepare \
  --corpus examples/demo/corpus.jsonl \
  --bge-dir models/bge-m3-5617a9f61b028005a4858fdac845db406aefb181 \
  --reranker-dir models/qwen3-reranker-0.6b-e61197ed45024b0ed8a2d74b80b4d909f1255473 \
  --collection aviation_demo_v1

python -m scat_rag serve --config var/profiles/aviation_demo_v1/config.json
```

服务默认监听 `127.0.0.1:18503`：

```bash
curl http://127.0.0.1:18503/health
curl -X POST http://127.0.0.1:18503/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"API_PORT 的默认值是多少？","limit":5}'
```

`prepare` 会冻结语料、生成向量、建立双索引并写入校验回执。更换语料、模型或影响索引的代码后，使用新的集合名。已有向量缓存可通过 `--embedding-cache` 与 `--embedding-cache-sha256` 导入，系统会核对矩阵形状、归一化以及抽样重算的一致性。

## MCP 接入

MCP 入口提供 `search_aviation_knowledge` 和 `knowledge_status` 两个只读工具，使用与 HTTP 相同的模型、索引及证据契约。

```json
{
  "mcpServers": {
    "scat-rag": {
      "command": "/path/to/anaconda3/envs/scat-modular-rag/bin/python",
      "args": ["-m", "scat_rag.mcp_server", "--config", "/path/to/scat-modular-rag/var/profiles/aviation_demo_v1/config.json"],
      "cwd": "/path/to/scat-modular-rag"
    }
  }
}
```

HTTP 桥接供同机受信进程使用。接入业务系统时，在应用层沿用身份认证、权限控制和用户会话；SCAT 主平台已提供独立鉴权路由 `/api/v1/knowledge/modular/search`，并保留原检索接口。

## 文档与证据契约

每行 JSON 至少包含以下字段：

```json
{
  "chunk_id": "manual-v1-001",
  "source_id": "aviation-manual",
  "source_version": "v1",
  "section_path": ["章节", "小节"],
  "text": "原始分块正文",
  "text_sha256": "正文 UTF-8 字节的 SHA-256",
  "locator": {"page": 1, "doc_item_refs": ["#/texts/0"]},
  "exact_terms": ["API_PORT"]
}
```

可运行示例见 [examples/demo/corpus.jsonl](examples/demo/corpus.jsonl)。建库时不会重写输入正文或重新生成业务分块标识；Docling 可以继续负责 PDF、表格与章节解析，已有分块策略可在上游文档管线中维护。

## 已有测评结果

2026-12-07 的 SCAT 接入版本使用 8,919 个冻结分块，在既有 120 道多跳候选题上完成本地检索测试：

| 指标 | 结果 |
| --- | ---: |
| 前 5 条完整覆盖全部证据组 | 81 / 120（67.5%） |
| 前 10 条完整覆盖全部证据组 | 97 / 120（80.8%） |
| 证据组召回率 @10 | 89.51% |
| 检索耗时 P50 / P95 | 2.30 s / 2.74 s |
| 测试中的付费模型调用 | 0 |

汇总回执见 [benchmarks/scat-v7-20261207.summary.json](benchmarks/scat-v7-20261207.summary.json)。这组指标来自独立仓库抽取前的 SCAT 接入版本，衡量证据覆盖；题集是既有诊断候选集，不能作为未见测试集的泛化成绩或回答正确率。原始业务语料、题目正文与检索片段不公开。本仓库使用合成样例验证抽取后的独立运行路径。

```bash
python -m pytest tests/scat tests/unit/test_prepared_chunks.py -q
```

## 工程结构

```text
scat_rag/                 # 独立 CLI、HTTP、MCP、本地模型和领域排序适配
src/                      # 模块化摄取、检索存储、工厂与可观测性底座
config/                   # 本地配置模板与模型固定版本
examples/demo/            # 可公开的合成分块
tests/scat/               # SCAT 独立适配的回归检查
benchmarks/               # 已执行测试的汇总信息
docs/                     # 模型、测评与接入说明
```

## 来源与许可证

通用模块化底座基于 [jerry-ai-dev/MODULAR-RAG-MCP-SERVER](https://github.com/jerry-ai-dev/MODULAR-RAG-MCP-SERVER)，固定版本 `f658c5a`。SCAT 版本新增冻结分块导入、证据身份校验、本地模型配置、领域候选融合、Qwen3 重排、独立服务入口及业务接入验证。

软件使用 MIT 许可证。来源、修改范围与原有声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 和 [LICENSE](LICENSE)。
