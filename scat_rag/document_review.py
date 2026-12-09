"""Post-conversion review hints; findings never rewrite or approve evidence."""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher


@dataclass(frozen=True)
class ReviewPolicy:
    confidence: float = .65
    confidence_margin: float = .05
    overlap: float = .75
    overlap_margin: float = .05
    text_match: float = .45
    text_match_margin: float = .05
    empty_cell_fraction: float = .6
    picture_area_min: float = .0005
    picture_area_max: float = .85

    def __post_init__(self):
        if any(not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1 for v in asdict(self).values()):
            raise ValueError('review_thresholds_must_be_finite_between_zero_and_one')


def clean(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def normalized_box(box, width, height):
    """Return page-relative TOPLEFT coordinates; never guess an unknown origin."""
    if not width or not height or box.get('coord_origin') not in {'TOPLEFT', 'BOTTOMLEFT'}:
        raise ValueError('unknown_coordinate_system')
    l, t, r, b = [float(box[k]) for k in ('l', 't', 'r', 'b')]
    if not all(math.isfinite(x) for x in (l, t, r, b)):
        raise ValueError('nonfinite_box')
    if box['coord_origin'] == 'BOTTOMLEFT':
        t, b = height - t, height - b
    if r <= l or b <= t:
        raise ValueError('nonpositive_box')
    return [l / width, t / height, r / width, b / height]


def overlap(a, b):
    area = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    return area / min((a[2]-a[0])*(a[3]-a[1]), (b[2]-b[0])*(b[3]-b[1]))


def inspect_document(document, conversion, *, process_log='', layout=None, native_text=None, policy=None):
    policy = policy or ReviewPolicy()
    issues, regions, pages = [], defaultdict(list), document.get('pages', {})

    def emit(code, page=None, refs=(), boxes=(), *, severity='warning', metrics=None, detail=''):
        identity = json.dumps(clean([code, page, list(refs), list(boxes), metrics, detail]), sort_keys=True, ensure_ascii=False)
        issues.append({'issue_id': hashlib.sha256(identity.encode()).hexdigest()[:24],
                       'code': code, 'severity': severity, 'page': page, 'item_refs': list(refs),
                       'boxes_top_left_normalized': list(boxes), 'metrics': clean(metrics or {}),
                       'detail': detail, 'review_status': 'pending'})

    if conversion.get('status') != 'success':
        emit('conversion_incomplete', severity='error', detail=str(conversion.get('status')))
    for number, line in enumerate(process_log.splitlines(), 1):
        if re.search(r'\bWARNING\b|\bERROR\b|were dropped from the table', line):
            emit('table_cells_dropped' if 'dropped from the table' in line else 'converter_warning',
                 detail=line[:1500], metrics={'log_line': number, 'page_localization': 'unavailable_in_log'})
    for key, scores in (conversion.get('confidence') or {}).get('pages', {}).items():
        for name in ('layout_score', 'parse_score', 'table_score', 'ocr_score'):
            value = scores.get(name)
            if isinstance(value, (float, int)) and math.isfinite(value) and value <= policy.confidence + policy.confidence_margin:
                emit('low_or_borderline_confidence', int(key), metrics={
                    'score_name': name, 'value': value, 'review_threshold': policy.confidence,
                    'margin': policy.confidence_margin, 'distance': value-policy.confidence,
                    'threshold_owner': 'review_policy_not_docling_internal'})

    for kind in ('texts', 'tables', 'pictures'):
        for item in document.get(kind, []):
            ref = item.get('self_ref', f'unknown-{kind}')
            if not item.get('prov'):
                emit('missing_provenance', refs=[ref], detail=kind)
            for prov in item.get('prov', []):
                page = prov.get('page_no')
                size = pages.get(str(page), {}).get('size', {})
                try:
                    box = normalized_box(prov['bbox'], size.get('width'), size.get('height'))
                except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
                    emit('invalid_region', page, [ref], severity='error', detail=str(exc))
                    continue
                regions[page].append({'ref': ref, 'kind': kind, 'box': box, 'label': item.get('label'),
                                      'text': item.get('text', '')[:300]})
                if min(box) < -.002 or max(box) > 1.002:
                    emit('region_outside_page', page, [ref], [box], severity='error')
                if kind == 'pictures':
                    area = (box[2]-box[0])*(box[3]-box[1])
                    if area < policy.picture_area_min or area > policy.picture_area_max:
                        emit('picture_extreme_area', page, [ref], [box], metrics={'area_fraction': area})
                    if not item.get('captions') and not item.get('annotations'):
                        emit('picture_without_description', page, [ref], [box], severity='info',
                             detail='图像语义未核对；可能是正常装饰图或未解释的业务图表。')
                if kind == 'texts' and native_text and len(item.get('text', '').strip()) >= 20:
                    extracted_text = item.get('orig') or item['text']
                    span = prov.get('charspan')
                    if span and len(span) == 2 and all(type(x) is int for x in span):
                        if not 0 <= span[0] < span[1] <= len(extracted_text):
                            emit('invalid_text_charspan', page, [ref], [box], metrics={'charspan': span})
                            continue
                        extracted_text = extracted_text[span[0]:span[1]]
                    try:
                        native = native_text(page, prov['bbox'], size)
                    except Exception as exc:
                        emit('native_text_probe_failed', page, [ref], [box], detail=type(exc).__name__)
                        continue
                    norm = lambda s: re.sub(r'\W+', '', s).casefold()
                    original, extracted = norm(native), norm(extracted_text)
                    if not original:
                        emit('native_text_unavailable', page, [ref], [box], severity='info',
                             detail='原 PDF 此区域无可提取文本，不能据此断言识别错误；请看页面图。')
                    else:
                        score = SequenceMatcher(None, original, extracted, autojunk=False).ratio()
                        if score <= policy.text_match + policy.text_match_margin:
                            emit('text_region_mismatch', page, [ref], [box], metrics={
                                'similarity': score, 'review_threshold': policy.text_match,
                                'margin': policy.text_match_margin, 'native_excerpt': native[:350],
                                'extracted_excerpt': extracted_text[:350]})
                if kind == 'tables':
                    data = item.get('data', {})
                    cells = data.get('table_cells', [])
                    nrows, ncols = data.get('num_rows', 0), data.get('num_cols', 0)
                    occupied, bad = set(), []
                    if not cells or nrows <= 0 or ncols <= 0:
                        emit('empty_table', page, [ref], [box])
                    for index, cell in enumerate(cells):
                        a, b, c, d = [cell.get(k) for k in ('start_row_offset_idx', 'end_row_offset_idx',
                                                          'start_col_offset_idx', 'end_col_offset_idx')]
                        if not all(type(x) is int for x in (a, b, c, d)) or not (0 <= a < b <= nrows and 0 <= c < d <= ncols):
                            bad.append(index)
                            continue
                        if (b-a)*(d-c) > 100000:
                            bad.append(index)
                            continue
                        slots = {(row, col) for row in range(a, b) for col in range(c, d)}
                        if occupied & slots:
                            emit('overlapping_table_cells', page, [ref], [box], severity='error', metrics={'cell_index': index})
                        occupied.update(slots)
                    if bad:
                        emit('invalid_table_spans', page, [ref], [box], severity='error', metrics={'cell_indices': bad})
                    empty = sum(not str(c.get('text', '')).strip() for c in cells) / max(1, len(cells))
                    if cells and empty >= policy.empty_cell_fraction:
                        emit('sparse_table', page, [ref], [box], metrics={'empty_fraction': empty, 'review_threshold': policy.empty_cell_fraction})

    for page, items in regions.items():
        texts = sorted([x for x in items if x['kind'] == 'texts'], key=lambda x: x['box'][1])
        if not texts:
            emit('page_without_text', page, detail='可能是空白页、纯图页或未识别文本，请核对原页。')
        for i, a in enumerate(texts):
            for b in texts[i+1:]:
                if b['box'][1] >= a['box'][3]:
                    break
                value = overlap(a['box'], b['box'])
                if value >= policy.overlap-policy.overlap_margin:
                    emit('overlapping_text_regions', page, [a['ref'], b['ref']], [a['box'], b['box']],
                         metrics={'intersection_over_smaller_area': value, 'review_threshold': policy.overlap,
                                  'margin': policy.overlap_margin, 'distance': value-policy.overlap})
    for page in pages:
        if int(page) not in regions:
            emit('page_without_items', int(page))
    if layout is None:
        emit('layout_diagnostics_unavailable', severity='info',
             detail='旧输出没有布局候选及分数，无法恢复 Docling 内部阈值的临界决策。')
    else:
        for page in layout.get('pages', []):
            def walk(clusters):
                for cluster in clusters:
                    score = cluster.get('confidence')
                    if isinstance(score, (float, int)) and math.isfinite(score) and score <= policy.confidence+policy.confidence_margin:
                        size = pages.get(str(page['page_no']), {}).get('size', {})
                        try: box = normalized_box(cluster.get('bbox', {}), size.get('width'), size.get('height'))
                        except (ValueError, KeyError, TypeError): box = None
                        emit('layout_cluster_borderline', page['page_no'], boxes=[box] if box else [],
                             metrics={'cluster_id': cluster.get('id'), 'score': score, 'review_threshold': policy.confidence,
                                      'margin': policy.confidence_margin, 'threshold_owner': 'review_policy_not_docling_internal'})
                    yield from walk(cluster.get('children', []))
                    yield cluster
            list(walk(page.get('clusters', [])))
    return {'schema_version': 'docling-human-review/1', 'source_sha256': conversion.get('source_sha256'),
            'policy': asdict(policy), 'issues': issues, 'regions': dict(regions),
            'counts': dict(Counter(x['code'] for x in issues)),
            'limitations': ['Heuristic review queue; no automatic correctness approval',
                            'Review thresholds are not Docling internal decision thresholds',
                            'Post-layout snapshots cannot recover candidates already discarded upstream']}
