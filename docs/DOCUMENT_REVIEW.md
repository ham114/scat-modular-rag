# Docling 输出后的人工复核

`success` 表示转换流程完成，并不保证没有遗漏。已有转换日志中出现过
`pdf cells ... were dropped from the table`，但任务状态仍为成功。本功能在导出后生成
独立复核材料，保留原始正文、定位与标识，不直接修正文档或自动确认入库质量。

## 新转换

使用已有 Linux Anaconda Docling 环境（验证版本 Docling 2.151.1），并准备其本地模型缓存：

```bash
conda activate docling
python scripts/extract_docling.py /path/to/source.pdf /path/to/extraction --start 1 --end 100
```

除 `document.json`、`document.md`、`conversion.json` 外，生成
`layout-diagnostics.json` 和 `review/`。布局诊断仅保存后处理仍存活的候选及其分数，
不能恢复在 Docling 内部已丢弃的候选。转换部分失败时保留可导出的结果和错误记录，
任务仍以失败状态退出。可用 `--skip-review` 跳过报告；跳过不代表通过人工复核。

## 对旧输出补扫

无需重新运行 Docling 或调用模型。复核仅使用 Python 标准库与 `pypdfium2`：

```bash
python scripts/review_docling_output.py \
  --document /path/to/extraction/document.json \
  --source /path/to/source.pdf \
  --output /path/to/new-review-folder \
  --max-preview-pages 12
```

输出目录须为新目录，防止覆盖既有复核材料。原 PDF 的 SHA-256 必须与转换记录一致。
HTML 与原 PDF、预览图位于同一目录，可用本机浏览器打开 `index.html`，无需上传云端。
旧日志没有页码时，警告保留为“文档级 / 未定位”，不会随意关联某个表格或页面。

## 检查内容

| 类型 | 标记内容 |
| --- | --- |
| 转换与定位 | 部分失败、日志警告、缺失页码/定位、未知坐标系、零面积/越界区域 |
| 置信度 | 页面或布局候选分数偏低、接近复核阈值；无分数保持未知，不按零分处理 |
| 文本 | 区域重叠、与原 PDF 对应区域原生文本相似度偏低、无原生文字层或探测失败 |
| 表格 | 空表、异常/越界单元格跨度、行列位置重复占用、空白单元格比例偏高 |
| 图片 | 区域面积极端、无标题或描述，提示人工判断业务图表与装饰图 |

原生 PDF 文本层本身可能有问题；扫描页没有文本层也不能直接判为识别错误。
文本比对遵循每个 provenance 的字符范围，避免跨页段落被整段错配。
表格内部的正常包含关系与跨列阅读顺序需要结合原页判断。

## 阈值与审核记录

`review.json` 保存复核策略，`issues.jsonl` 保存每条问题的页码、引用、归一化区域、
实测值、阈值、容差与差值。默认置信度阈值 .65、临界带 .05；文本区域重叠阈值 .75、
临界带 .05；区域文本相似度阈值 .45、临界带 .05。它们属于**新增复核策略**，
不是 Docling 模型内部的决策阈值，也不代表正确概率。用 `--policy policy.json` 可覆盖
`ReviewPolicy` 字段，应保存使用版本并抽样检查误报。

页面支持选择原 PDF 物理页码、叠加识别框、查看具体问题、填写审核人与理由，
记录“确认异常 / 确认正常 / 待复核”，并导出 `review-decisions.json`。
浏览器存储仅作临时进度，导出文件才是可留存的审核回执；不自动写回结构化文档。
审核记录绑定源文件哈希、结构化输出哈希与分析版本；更换原件或输出后需重新核对。

页码列表仅显示有已定位问题的页面，并默认生成这些问题页的全部预览。没有页码的文档级告警仍保留在左侧清单。可用 `--max-preview-pages` 显式限制预览数量；缺失或加载失败时会清空旧图片与标注并提示打开原 PDF。

已有报告可执行 `python scripts/review_docling_output.py --repair-report --output /path/to/review`，补齐问题页预览并更新页面；报告 ID、问题 ID 与审核记录绑定保持不变。修复后重新加载 `index.html`。
“没有启发式标记”不等于“人工审核通过”。当前报告面向 PDF，不应据此声称 HTML 等其他来源也已审核。


## 意见去向与开发处理

本页是离线复核工具，没有后台接收人、工单系统或自动提交接口。意见只临时保存到当前浏览器；
“导出全部复核记录”下载本机 JSON。可用“导入复核记录”恢复进度，报告 ID、原 PDF 哈希和
结构化输出哈希必须全部匹配，旧版本或其他文档的记录不会被导入。

“导出开发处理清单”下载 `document-review-actions.json`，需要人工交给负责 Docling / 文档处理
的开发人员。确认异常形成 `repair_tasks`，确认正常形成 `rule_feedback`；已确认项目必须填写
理由。每项附有问题解释、物理页码、元素引用、实际结构化片段、检测指标与建议动作，供定位
解析规则或文档结构。开发人员修复后重新转换或重新检查；这份文件不会自动修改原文或改变入库状态。

页面按问题类型显示内容：文本重叠展示 A/B 两段导出文本；表格展示实际行列、合并跨度与冲突
位置；图片展示已导出的标题和描述情况；区域错配显示原 PDF 文本层与导出文本。原始 JSON
默认折叠。没有可靠定位的日志不会随意关联一个表格。

升级旧报告时附加正确的原始结构化导出，才能展示完整表格与元素：

```bash
python scripts/review_docling_output.py --repair-report \
  --document /path/to/extraction/document.json --output /path/to/review
```

结构化导出的 SHA-256 必须匹配报告，已有报告 ID 与问题 ID 保持不变。模板源码为
`scripts/docling_review.html`，需与生成脚本一起部署。
