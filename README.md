# SCAT Modular RAG

> 一个可插拔、可观测的模块化 RAG（检索增强生成）服务框架，通过 MCP（Model Context Protocol）与本地 HTTP 提供知识检索能力，支持 AI 助手和业务 Agent 调用。SCAT 适配使用 Docling 预处理分块、本地 BGE-M3 与 Qwen3-Reranker-0.6B，保留原始证据和来源定位。

## 目录

- [项目概述](#项目概述)
- [使用的模型](#使用的模型)
- [检索链路与证据契约](#检索链路与证据契约)
- [分支与开发方式](#分支与开发方式)
- [快速开始](#快速开始)
- [通用摄取、多模态与可视化管理](#通用摄取多模态与可视化管理)
- [MCP 接入](#mcp-接入)
- [谁适合使用这个项目与怎么用](#谁适合使用这个项目与怎么用)
- [项目实践与描述参考](#项目实践与描述参考)
- [评估与测试](#评估与测试)
- [工程结构](#工程结构)
- [常见问题](#常见问题)
- [后续扩展方向](#后续扩展方向)
- [来源与许可证](#来源与许可证)

## 项目概述

### 这个项目是什么

项目把 RAG 的核心环节——**文档摄取、分块与变换、混合检索、重排、图片描述、评估和模型响应**——以及 **MCP 协议**串联为可扩展的工程底座。上层 Agent 可以把检索作为工具调用，再根据返回证据生成回答。

项目采用全链路可插拔架构，便于替换模型与存储，也便于接入已有业务。SCAT 版本在通用底座上新增冻结分块导入、证据身份校验、本地模型重排、航空领域候选融合与独立服务入口，可从 SCAT 主平台中独立运行。

### 工程化思路

除了 RAG 链路本身，项目也适合用来理解以下工程实践：

- **规格驱动开发**：先定义输入输出、模块边界、配置约束和验收条件，再拆分实现任务。
- **AI 辅助与 Skill 工作流**：将编码、测试、打包和环境配置整理为可复用的操作步骤。
- **可插拔设计**：为 LLM、Embedding、Reranker、Splitter、VectorStore、Evaluator 定义抽象接口和工厂。
- **数据驱动迭代**：固定语料与测试题集，保留版本和证据回执，再比较检索策略。

上游的规格与 Skill 开发流程可作为方法参考；本仓库提供的是下文的 Anaconda、CLI、HTTP 与 MCP 启动入口，开发辅助 Skill 未随独立运行版本打包。

### 核心能力一览

| 模块 | 能力 | 说明 |
| --- | --- | --- |
| **Ingestion Pipeline** | PDF → Markdown → Chunk → Transform → Embedding → Upsert | 保留通用文档摄取管线，可按配置启用图片描述、分块精炼与元数据增强 |
| **Prepared Chunks** | Docling / 业务管线 JSONL → 双索引 | 保留正文、`chunk_id`、来源版本、章节、定位与正文哈希 |
| **Hybrid Search** | Dense + BM25 + RRF + Rerank | 粗排召回与精排重排；SCAT 配置增加标识符匹配、来源加权及 Qwen3 重排 |
| **MCP Server** | 标准 MCP Tools | 通用入口提供 `query_knowledge_hub`、`list_collections`、`get_document_summary`；SCAT 固定快照入口提供检索与状态工具 |
| **Dashboard** | Streamlit 六页面管理平台 | 系统总览 / 数据浏览 / 摄取管理 / 摄取追踪 / 查询追踪 / 评估面板 |
| **Evaluation** | Ragas + Custom + 证据组评估 | 支持 golden test set 回归；SCAT 测评进一步检查多证据组的完整覆盖 |
| **Observability** | 摄取与查询链路追踪 | 记录管线阶段、检索中间结果与评估信息，便于定位问题 |
| **Snapshot Integrity** | 不可变知识快照 | 校验语料、模型、向量缓存与代码身份，完整回读证据后发布 `ready` 回执 |

### 技术亮点

**全链路可插拔架构**：LLM / Embedding / Reranker / Splitter / VectorStore / Evaluator 通过抽象接口与工厂组织，已支持的 Provider 可以通过配置切换；新增后端时实现对应接口并注册即可。SCAT 的本地 GPU 配置在 `scat_rag/` 中组合这些能力。

**混合检索与两阶段排序**：BM25 处理关键词与专有名词，Dense Embedding 处理语义匹配，通过 RRF 融合召回结果，再用重排模型细排。SCAT 版本使用 BGE-M3、字段标识符匹配和 Qwen3-Reranker-0.6B，并保留确定性的名次融合。

**多模态图像处理**：通用摄取管线采用 Image-to-Text 策略，通过 Vision LLM 生成图片描述并合并到分块中，复用文本检索链路获取相关文档与图片信息。当前默认的本地检索配置关闭视觉模型；启用时需单独配置对应 Provider。

**MCP 生态集成**：通过标准 MCP 协议向 Copilot、Claude Desktop 等兼容客户端暴露工具，也可通过 HTTP 接入已有 Agent。回答模型由调用方配置，检索返回可引用的证据。

**可视化管理与评估反馈**：Dashboard 提供数据浏览和链路追踪；Ragas、Custom 与证据组评估形成迭代反馈，区分“找到了相关内容”和“完整覆盖问题所需依据”。

**分层测试与可追溯快照**：沿用 Unit / Integration / E2E 测试结构，SCAT 适配新增证据身份、索引回读、HTTP/MCP 契约与独立运行检查。更换模型、语料或影响索引的代码后，使用新集合重新建库。

## 使用的模型

| 环节 | 模型 / 组件 | 本项目中的用途 |
| --- | --- | --- |
| 文档解析 | Docling 预处理结果 | 导入保留定位信息的分块 JSONL；解析与切分可以沿用已有文档管线 |
| 向量模型 | [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3) | 生成 1,024 维归一化稠密向量，索引文档并编码查询 |
| 词法召回 | Jieba + BM25Indexer | 召回领域术语、字段名和关键词；本地执行 |
| 重排模型 | [Qwen/Qwen3-Reranker-0.6B](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) | 对最多 100 个候选打分，CUDA、FP16、SDPA，batch size 4 |
| 回答生成 | 调用方 Agent 的 LLM | SCAT 接入中沿用原有 DeepSeek 配置；当前配置名为 `deepseek-flash`。检索服务本身不发起生成调用 |

模型固定版本见 [models.lock.json](config/models.lock.json)。当前重排输入预算为 **2,048 tokens**，发生截断时拒绝返回该次检索结果。模型权重单独下载，不随源码仓库分发。

## 检索链路与证据契约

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

### 文档与证据契约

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

## 分支与开发方式

本仓库当前维护 **`main`**，包含可运行代码、文档、合成样例和测试，并保留正常的 Git 提交历史。功能修改可在独立开发分支完成验证后合并。

上游文档介绍过三种组织方式：完整代码主分支、保留过程的开发分支、仅保留规格和骨架的起步分支。这些方式分别适合直接运行、回溯设计和从零练习。本仓库没有同步创建上游的 `dev` 与 `clean-start` 分支，使用时以当前仓库实际分支为准。

如果希望体验完整开发过程，可以按 **需求与规格 → 任务拆分 → 实现 → 单元与集成测试 → 真实数据验证 → 部署** 的顺序，为自己的业务建立一份实践记录。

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

## 通用摄取、多模态与可视化管理

### 文档摄取与已有分块接入

项目保留两种文档接入方式：

1. **通用摄取管线**：由 Loader 解析 PDF，再进行分块、可选的精炼与元数据增强、向量化和存储。入口见 `scripts/ingest.py`，参数以 `--help` 为准。
2. **冻结分块接入**：由 Docling 或已有业务管线完成解析和切分，再使用 `python -m scat_rag prepare` 导入 JSONL。SCAT 当前使用这条路径，保持已有分块及定位信息。

通用摄取中的 **Chunk Refiner** 和 **Metadata Enricher** 可以采用模型辅助或规则处理。若已有业务分块经过审核，应使用冻结分块入口，保留审定的文本和证据标识。

### 图片描述与多模态扩展

通用底座保留 Vision LLM、图片存储、图片描述与响应组装模块，可通过图片描述把架构图、截图或文档插图接入检索链路。该能力需要可用的视觉 Provider 配置；本地 BGE-M3 + Qwen3 检索配置不会自动启用它。

接入表格、图片或复杂 PDF 时，可在 Docling 管线中保留页码、章节与元素引用，再将可检索正文和定位信息交给冻结分块接口。需要生成图片描述时，应同时记录使用的模型和文本版本。

### Dashboard 六个页面

| 页面 | 用途 |
| --- | --- |
| Overview | 查看系统与知识库概况 |
| Data Browser | 浏览文档、分块和元数据 |
| Ingestion Manager | 管理通用文档摄取 |
| Ingestion Traces | 检查摄取阶段与中间结果 |
| Query Traces | 检查查询、召回与排序过程 |
| Evaluation Panel | 查看评估与回归结果 |

```bash
python scripts/start_dashboard.py --host 127.0.0.1 --port 8501
```

Dashboard 和通用脚本读取通用配置；SCAT 固定快照服务读取 `prepare` 生成的配置及回执。面板的摄取与追踪记录需要由对应管线产生，固定快照 HTTP 请求不会自动生成通用查询管线的全部追踪记录。

### 配置与可观测性

- `config/settings.yaml`：通用底座的配置模板，包含 LLM、Embedding、Vision、存储、检索、重排、评估和追踪配置。使用在线 Provider 前需要填写自己的配置。
- `config/local.yaml`：本地检索配置模板；`prepare` 根据本地模型路径生成私有运行配置。
- `var/profiles/<collection>/config.json`：SCAT 固定快照的运行入口，包含语料、模型、向量与索引身份。
- TraceContext / TraceCollector：通用摄取与查询的阶段追踪组件，可用于排查解析、分块、召回或重排问题。

API 密钥、模型权重、业务语料和运行状态保存在本地，不提交到公开仓库。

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

## 谁适合使用这个项目与怎么用

### 1. 学习 RAG：按完整链路理解各个环节

可以把项目作为 RAG 实践材料，按 **文档解析 → 分块 → 向量化 → 向量库 → 混合召回 → 重排 → 生成与引用 → 评估** 的顺序阅读和运行。重点理解每一步解决什么问题、输入输出如何衔接，以及错误会如何传递到最终回答。

先用合成样例跑通，再换成少量真实文档，观察纯关键词、纯向量和混合检索的差异。模型、分块和语料应分别固定，方便判断一次修改的实际作用。

### 2. 准备项目展示：先跑通可解释的最小闭环

可以从 `main` 的合成样例入手，完成建库、HTTP/MCP 调用、原始证据引用和结果核对。展示时说明自己做过的改造、排查过的问题和取得的实测结果，并区分通用底座与新增业务适配。

项目描述可按 **背景 → 目标 → 过程 → 结果 → 技术栈** 组织。先确认每个技术点有可运行代码或测试依据，再根据目标岗位选择重点。

### 3. 有时间扩展：围绕目标方向逐步深入

- **Agent 方向**：在调用方增加意图识别、Tool Calling、查询拆分、上下文管理与证据校验，把 RAG 作为工具能力。
- **后端工程方向**：增加部署、CI/CD、鉴权、并发控制、超时、监控与日志聚合。
- **检索方向**：比较分块策略、Embedding、词法召回、融合权重与重排预算，记录准确性和延迟的取舍。
- **高级 RAG 方向**：在明确业务需要后实验 Agentic RAG 或 Graph RAG，并与当前混合检索建立可比较的基线。

### 4. 从零实践：体验规格驱动的完整工作流

可以借鉴上游的 Spec 与 Skill 思路，先设计模块接口和验收标准，再让 AI 辅助完成实现、测试、修复和配置。保留任务拆分、设计取舍与验证记录，理解每个阶段的职责。

完整流程为：**需求分析 → 规格设计 → 实现 → 测试 → 改进 → 部署 → 反馈**。开发辅助 Skill 是组织过程的方法，实际交付仍需要代码、数据和测试验证。

### 5. 融入现有项目：给已有 Agent 增加检索深度

已有 Agent 可以通过 MCP 或 HTTP 调用检索服务，沿用自己的回答模型和会话机制。RAG 端负责稳定返回依据，Agent 端负责组织答案和引用。

SCAT 接入沿用原有回答模型，新增本地 BGE-M3、混合召回、Qwen3 重排和证据身份校验，同时保留原检索接口。这样可以先验证新后端，再逐步切换业务调用。

### 6. 产品与 POC：用真实文档验证需求

产品或非算法背景的使用者也可以通过样例建立原型：选择业务问题、整理文档、明确什么算“有依据的正确回答”，再观察检索遗漏、错误引用和用户反馈。

重点关注文档质量、权限边界、版本更新、来源展示和验收指标。原型跑通后，将问题样例与证据回执交给研发继续优化。

### 持续加深项目的方法

项目深度可以围绕实际失败样例逐步建立：复杂文档、表格、多来源问题、术语歧义、查询分解、证据不足和并发延迟，都可以转化成具体实验。每次先保留失败样例和基线，再修改实现，最后复测并记录效果。

## 项目实践与描述参考

保留“背景、目标、过程、结果、技术栈”的组织方式，便于从不同方向说明项目。以下是描述结构参考，角色、日期、业务规模和量化结果应按实际经历填写；本项目已有数据见后文的测评表。

### 示例一：RAG 工程方向——航空知识检索服务

**背景**：航空业务文档、字段解释和研究资料分散，单一关键词或向量检索容易遗漏术语、适用条件与跨文档依据。

**目标**：建立可替换模型、可追溯证据、可接入 Agent 的知识检索服务。

**过程**：

- 基于模块化底座接入 Docling 预处理分块，保留来源版本、章节、定位、正文哈希与稳定证据标识。
- 使用 BGE-M3 向量召回与 BM25 词法召回，通过字段匹配、来源加权和 RRF 构建候选，再用 Qwen3-Reranker-0.6B 重排。
- 实现模型、语料、向量与代码身份校验，完成完整索引回读后发布不可变快照。
- 通过 MCP 和 HTTP 暴露检索接口，用冻结题集检查多证据组覆盖与查询耗时。

**结果**：已有 SCAT 接入测试覆盖 8,919 个分块、120 道既有诊断候选题，前 10 条完整覆盖全部证据组为 97/120；指标适用范围见后文。

**技术栈**：Python / Docling 预处理 / BGE-M3 / BM25 / RRF / Qwen3 Reranker / ChromaDB / MCP / Anaconda。

### 示例二：已有 Agent 项目——融入 RAG 能力

**背景**：Agent 已能处理业务任务，但检索仅依赖简单向量匹配，回答缺少可核对的来源与版本。

**目标**：保持原有 Agent、生成模型和会话流程，通过工具调用补充专业知识检索能力。

**过程**：

- 采用 Agent 与 RAG 分层设计，Agent 负责意图与工具调用，RAG 负责文档摄取、召回、排序与证据返回。
- 为字段、专有名词和语义问题组合词法、向量及精确匹配分支，并通过本地重排提高候选相关性。
- 让回答引用真实来源与分块标识，检索失败或证据不足时明确说明。
- 通过独立接口、固定语料身份与回归测试验证新后端，保留旧接口以支持渐进接入。

**结果**：填写实际接入范围、验证题集、证据覆盖和耗时；若未完成线上效果评估，不填写效率提升或回答准确率。

**技术栈**：Python / Agent Tool Calling / MCP 或 HTTP / Hybrid Retrieval / Reranker / Evidence Provenance。

### 示例三：后端工程方向——模块化知识服务

**背景**：知识检索需要适应不同模型、文档来源和部署环境，服务化后还需处理配置、并发、故障与可观测性。

**目标**：把检索组织为边界清晰、易替换、可验证的后端服务。

**过程**：

- 为 LLM、Embedding、Reranker、Splitter、VectorStore 与 Evaluator 定义接口和配置入口，降低后端替换成本。
- 将文档摄取、检索服务、管理面板和评估工具分层组织，保留阶段追踪与回执。
- 实现输入边界、超时、并发限制和不可用状态处理；在应用层接入身份认证与权限控制。
- 使用分层测试和持续集成验证关键契约，再结合真实业务文档建立回归题集。

**结果**：填写自己完成的工程能力及实际测量值，区分框架已有能力、个人新增改造和尚未验证的扩展。

**技术栈**：Python / 抽象接口与工厂模式 / ChromaDB / Streamlit / MCP / 自动化测试 / CI。

## 评估与测试

### Ragas、Custom 与冻结证据组

通用底座保留 Ragas 和 Custom Evaluator 接口，可围绕 golden test set 评估召回、相关性与回答忠实度。具体指标取决于所选 Evaluator、标注和模型配置，涉及模型判断的评估需要单独准备调用配置。

SCAT 的冻结题集评估按证据组计分：**组间 AND、同组备选 OR、同一备选内的多个分块 AND**。命中一个相关片段不会自动被算作完整覆盖多文档问题。语料与标签哈希必须一致，引用文本、偏移和来源身份也会校验。

### 已有测评结果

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

### Unit / Integration / E2E 分层测试

| 层级 | 关注点 | 目录 |
| --- | --- | --- |
| Unit | 类型、配置、分块、工厂、索引、融合与证据校验 | `tests/unit/` |
| Integration | Chroma 回读、摄取与查询链路、MCP 和不同 Provider 交互 | `tests/integration/` |
| E2E | MCP 客户端、完整摄取查询与 Dashboard 流程 | `tests/e2e/` |
| SCAT 适配 | 冻结证据、索引兼容、HTTP/MCP 契约与输入边界 | `tests/scat/` |

已验证的独立仓库检查为 `tests/scat` 与 `tests/unit/test_prepared_chunks.py` 共 31 项，并通过 GitHub Actions；另使用服务器现有权重完成 5 条合成分块的 GPU 建库与 HTTP 检索验证。仓库同时保留其他底座测试，在线 Provider 和完整端到端测试需具备相应依赖与配置后运行。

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

## 常见问题

### 1. 如何切换 Qwen、DeepSeek、OpenAI 或 Ollama？

先区分 **回答生成、Embedding 和 Reranker** 三个环节。通用底座的 `src/libs/` 通过抽象接口和工厂组织 Provider；切换已实现的 Provider 时更新配置，新增 Provider 时实现对应基类并注册。

SCAT 本地配置固定使用 BGE-M3 和 Qwen3-Reranker-0.6B，版本见 `config/models.lock.json`。更换这些模型需要适配编码维度、输入与打分契约，并使用新的集合。DeepSeek 作为调用方回答模型配置，不会因启动本地检索服务而自动产生生成调用。

### 2. Custom Evaluator 与 Cross-Encoder Reranker 能直接使用吗？

通用底座保留这两个模块的接口和实现，使用前需要准备对应模型、指标和测试数据。当前完成真实本地权重验证的是 SCAT 的 Qwen3 重排路径；31 项独立仓库回归不能替代所有可选 Provider 的真实模型测试。

如果需要自定义评估，应先定义题集、证据与计分方式，再编写 Evaluator；如果切换通用 Cross-Encoder，应核对模型输入长度、分数含义与部署资源。

### 3. 项目报错或检索效果不佳，如何排查？

先检查环境与配置，再按链路定位：文档是否正确解析、分块是否保留必要条件、查询是否命中对应索引、候选是否被融合淘汰、重排是否超出 token 预算、返回证据是否完整。

通用管线可查看摄取与查询 Trace，SCAT 快照可查看导入回执、语料/模型/向量哈希及服务状态。保留失败问题和检索结果，修复后加入回归测试；模型分数不能替代证据核对。

### 4. 如何支持 Word、Markdown、HTML 或复杂 PDF？

可以在通用 Loader 层新增符合 `BaseLoader` 契约的实现，或在现有 Docling / 业务文档管线中完成解析，再导出符合冻结分块契约的 JSONL。两种路径都应保留来源、版本与定位。

已有分块可以直接接入，无需为接入这个底座重新设计所有文档处理逻辑。复杂表格、图片和章节关联的效果应使用对应样例单独验证。

### 5. 如何接入 Copilot、Cursor、Claude 或已有 Agent？

兼容 MCP 的客户端可按上文配置启动 `scat_rag.mcp_server`，通过工具调用获取证据。已有业务 Agent 也可调用本地 HTTP `/search`，沿用自己的生成模型与会话机制。

通用底座的 MCP 入口为 `mcp-server`，提供知识查询、集合列表与文档摘要工具；SCAT 固定快照入口使用 `python -m scat_rag.mcp_server --config ...`，提供 `search_aviation_knowledge` 和 `knowledge_status`。应按所用索引与配置选择入口。

### 6. 如何用 AI 辅助扩展项目？

可以让 AI 协助解释模块、设计 Provider、编写 Loader、实现评估方法或补充测试。给出明确的输入输出、资源约束和验收样例，并检查实际代码与测试结果。

将稳定的开发步骤整理成 Spec 或 Skill，可以复用到编码、测试、修复与打包流程。框架能力、业务适配和验证结果应分别记录，便于后续维护和项目展示。

## 后续扩展方向

以下可作为后续实验方向，按业务需求选择：

- **文档与多模态**：复杂表格、图片描述、跨页关联和章节上下文。
- **检索与排序**：更细粒度的分块对照、查询拆解、来源感知召回、不同融合与重排预算。
- **Agent 集成**：多跳问题研究、证据充分性判断与回答引用校验。
- **工程化**：业务鉴权、资源隔离、并发压测、监控与部署自动化。
- **评估**：补充独立人工审核题集，分别评估证据覆盖、生成事实性、适用条件与延迟。

## 来源与许可证

通用模块化底座基于 [jerry-ai-dev/MODULAR-RAG-MCP-SERVER](https://github.com/jerry-ai-dev/MODULAR-RAG-MCP-SERVER)，固定版本 `f658c5a`。SCAT 版本新增冻结分块导入、证据身份校验、本地模型配置、领域候选融合、Qwen3 重排、独立服务入口及业务接入验证。

软件使用 MIT 许可证。来源、修改范围与原有声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 和 [LICENSE](LICENSE)。
