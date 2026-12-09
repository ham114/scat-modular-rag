"""Human-facing descriptions and bounded references to actual Docling elements."""
from __future__ import annotations

GUIDANCE = {
    'overlapping_text_regions': ('两段文本区域重叠', '两个文本块在原页上占用了相近位置，可能是重复识别，也可能是合理的包含关系。', '对照标为 A、B 的原文和两段导出文本，判断是否重复、错位或混入其他栏。', '检查文本分块或坐标'),
    'text_region_mismatch': ('区域原文与导出文本不一致', 'PDF 文本层与该区域的 Docling 输出相似度偏低，可能存在错配或漏字。', '逐段比较两侧文本；PDF 文本层也可能不准确，最终以原页为准。', '检查文本分块或坐标'),
    'overlapping_table_cells': ('表格单元格位置冲突', '多个导出单元格占用了相同的行列位置，可能导致串列、重复或覆盖。', '核对标红单元格的内容和行列跨度，确认原页是否有合并单元格。', '修正表格结构'),
    'invalid_table_spans': ('表格行列跨度异常', '部分单元格的起止行列超出表格范围，或跨度无效。', '对照原表格，检查相关单元格应位于哪一行、哪一列。', '修正表格结构'),
    'empty_table': ('识别到空表格', '导出对象被标为表格，但没有有效行列或单元格。', '确认原页是否真是表格；如是，检查是否漏掉正文。', '修正表格结构'),
    'sparse_table': ('表格空白单元格偏多', '导出表格中空单元格比例较高，可能是正常留白，也可能存在漏识别。', '对照原表格判断空白位置是否应有文字。', '修正表格结构'),
    'table_cells_dropped': ('表格处理时丢弃了文本', '转换日志明确记录：部分 PDF 文本单元没有匹配到表格行列，随后被丢弃。', '旧日志未记录对应页码或表格编号，不能准确展示该表；请开发人员定位日志并补充诊断。', '补充定位诊断'),
    'picture_without_description': ('图片缺少标题或说明', '当前结构化结果中没有图片标题或描述；图片中的业务信息可能无法用于检索。', '确认它是装饰图还是业务图表。业务图应补充可核验的说明，装饰图可标为正常。', '补充图像说明'),
    'picture_extreme_area': ('图片识别范围异常', '识别出的图片区域过大或过小，可能包含整页内容或遗漏图形。', '对照原图边界，确认识别框是否覆盖正确对象。', '检查文本分块或坐标'),
    'low_or_borderline_confidence': ('页面识别分数偏低或接近阈值', '页面分数进入了人工复核区间，这只是检查线索，不是错误概率。', '重点核对页面分栏、标题、表格与阅读顺序。', '重新解析该页'),
    'layout_cluster_borderline': ('布局候选分数接近阈值', '一个保留下来的布局候选分数偏低，分类或区域边界需要确认。', '核对候选对应的是正文、标题、表格还是图片。', '重新解析该页'),
    'layout_diagnostics_unavailable': ('旧输出缺少布局诊断', '这份旧结果没有保存布局候选和分数，无法回溯当时的临界判断。', '这是诊断信息缺失；如需追溯内部判断，应重新转换并保存诊断。', '补充定位诊断'),
    'native_text_unavailable': ('原页区域没有可比对的文本层', '该区域提取不到原生文字，常见于扫描页或图片内文字。', '直接看原页判断文字是否完整；不能仅因缺少文本层认定识别错误。', '重新解析该页'),
    'native_text_probe_failed': ('原文区域比对未完成', '读取该区域的 PDF 文本层时失败。', '查看原页和区域边界，必要时重新生成诊断。', '补充定位诊断'),
    'invalid_text_charspan': ('文本字符范围无法对应', '定位信息中的字符起止范围不能对应原始导出文本。', '核对该段是否跨页、被合并或经清洗后改变了长度。', '检查文本分块或坐标'),
    'invalid_region': ('元素位置无效', '元素的区域坐标无法解释，不能可靠标到原页上。', '检查坐标原点、页码、宽高和原始定位信息。', '检查文本分块或坐标'),
    'region_outside_page': ('元素区域超出页面', '导出元素的区域边界超出了原页面范围。', '核对页码、坐标单位与区域边界。', '检查文本分块或坐标'),
    'missing_provenance': ('元素缺少原文定位', '导出元素没有页码或区域引用，无法直接追溯原页。', '为该元素补充可信的来源定位，再进行内容核对。', '补充定位诊断'),
    'page_without_text': ('页面没有识别到文本块', '页面中存在其他元素，但没有正文文本块。', '确认是纯图页、空白页，还是漏识别了文字。', '重新解析该页'),
    'page_without_items': ('页面没有识别到内容', '结构化结果中没有该页的文本、表格或图片元素。', '对照原页确认是否确为空白。', '重新解析该页'),
    'conversion_incomplete': ('文档转换未完整完成', '转换状态不是成功，当前结果可能只有一部分。', '先查看转换错误，补齐失败页后再核对内容。', '重新解析该页'),
    'converter_warning': ('转换器产生告警', '日志中存在转换告警，需要结合原文判断影响范围。', '查看诊断日志；没有可靠定位时不要猜测页码。', '补充定位诊断'),
}


def enrich_report(report, document=None):
    """Keep IDs untouched. Store actual relevant elements, not inferred repairs."""
    wanted = {ref for issue in report['issues'] for ref in issue.get('item_refs', [])}
    if document is not None:
        all_items = {x.get('self_ref'): x for group in ('texts','tables','pictures') for x in document.get(group, [])}
        elements = {}
        for ref in wanted:
            if ref not in all_items:
                continue
            item = all_items[ref]
            snapshot = {k: item[k] for k in ('self_ref','label','text','orig','prov','data','annotations') if k in item}
            snapshot['caption_texts'] = [all_items.get(c.get('$ref'), {}).get('text', '') for c in item.get('captions', [])]
            elements[ref] = snapshot
        report['elements'] = elements
    report.setdefault('elements', {})
    report['guidance'] = {code: dict(zip(('title','summary','check','action'), GUIDANCE.get(code,
                          ('结构化内容需核对','检测到需要人工核对的内容。','结合原页与导出结果判断。','其他开发处理'))))
                          for code in {x.get('code','unknown') for x in report['issues']}}
    return report
