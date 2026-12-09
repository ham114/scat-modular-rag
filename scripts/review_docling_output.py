"""Build an offline, auditable review queue from existing Docling output."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scat_rag.document_review import ReviewPolicy, clean, inspect_document  # noqa: E402
from scat_rag.review_presentation import enrich_report  # noqa: E402

HTML = Path(__file__).with_name("docling_review.html").read_text(encoding="utf-8")


def build_review(document_path, source, output, *, max_preview_pages=None, native=True, policy=None):
    import pypdfium2

    document_path, source, output = map(Path, (document_path, source, output))
    raw = document_path.read_bytes()
    document = json.loads(raw)
    conversion = json.loads(document_path.with_name('conversion.json').read_text(encoding='utf-8'))
    source_sha = hashlib.sha256(source.read_bytes()).hexdigest()
    if source_sha != conversion.get('source_sha256'):
        raise ValueError('source_hash_mismatch: refuse to link a different original document')
    output.mkdir(parents=True, exist_ok=False)
    pdf = pypdfium2.PdfDocument(source)
    try:
        def read_native(number, bbox, size):
            from scat_rag.document_review import normalized_box
            if not isinstance(number, int) or not 1 <= number <= len(pdf):
                return ''
            box = normalized_box(bbox, size['width'], size['height'])
            page = pdf[number-1]
            textpage = page.get_textpage()
            try:
                w, h = page.get_size()
                return textpage.get_text_bounded(max(0,box[0])*w, max(0,1-box[3])*h,
                                                min(1,box[2])*w, min(1,1-box[1])*h)
            finally:
                textpage.close(); page.close()
        log = document_path.with_name('process.log')
        layout = document_path.with_name('layout-diagnostics.json')
        report = inspect_document(document, conversion,
                                  process_log=log.read_text(errors='replace') if log.exists() else '',
                                  layout=json.loads(layout.read_text()) if layout.exists() else None,
                                  native_text=read_native if native else None, policy=policy)
        report.update(document_sha256=hashlib.sha256(raw).hexdigest(), page_numbers=sorted(int(p) for p in document.get('pages', {})),
                      previews={}, source_name=source.name)
        enrich_report(report, document)
        report['analysis'] = {'native_text': native, 'review_code_sha256': hashlib.sha256((Path(__file__).resolve().parents[1]/'scat_rag/document_review.py').read_bytes()).hexdigest()}
        report['report_id'] = hashlib.sha256(json.dumps([report['source_sha256'], report['document_sha256'], report['policy'],report['analysis']],sort_keys=True).encode()).hexdigest()
        report['navigation_pages'] = problem_pages(report)
        selected = report['navigation_pages'] if max_preview_pages is None else report['navigation_pages'][:max_preview_pages]
        (output/'pages').mkdir()
        for number in selected:
            if not 1 <= number <= len(pdf):
                continue
            page = pdf[number-1]
            try:
                image = page.render(scale=1.4).to_pil()
                image.save(output/'pages'/f'page-{number}.png')
                report['previews'][str(number)] = f'pages/page-{number}.png'
            finally:
                page.close()
        shutil.copyfile(source, output/'source.pdf')
        report = clean(report)
        (output/'review.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
        (output/'issues.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False, allow_nan=False)+'\n' for x in report['issues']), encoding='utf-8')
        payload = json.dumps(report, ensure_ascii=False, allow_nan=False).replace('<', '\\u003c')
        (output/'index.html').write_text(HTML.replace('__DATA__', payload), encoding='utf-8')
        summary = {'status': 'review_required' if report['issues'] else 'no_heuristic_flags',
                   'issue_count': len(report['issues']), 'counts': report['counts'], 'report': str(output/'index.html'),
                   'source_sha256': source_sha, 'document_sha256': report['document_sha256']}
        (output/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
        return summary
    finally:
        pdf.close()


def problem_pages(report):
    """Only localized review findings appear in the page navigation."""
    known=set(report['page_numbers'])
    return sorted({x['page'] for x in report['issues'] if type(x.get('page')) is int and x['page'] in known})


def repair_report(output, document_path=None):
    """Complete existing previews and update the viewer without changing review IDs."""
    import pypdfium2
    output = Path(output)
    report = json.loads((output/'review.json').read_text(encoding='utf-8'))
    source = output/'source.pdf'
    if hashlib.sha256(source.read_bytes()).hexdigest() != report['source_sha256']:
        raise ValueError('source_hash_mismatch')
    document = None
    if document_path is not None:
        raw = Path(document_path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != report['document_sha256']:
            raise ValueError('structured_document_hash_mismatch')
        document = json.loads(raw)
    enrich_report(report, document)
    pdf = pypdfium2.PdfDocument(source)
    try:
        report['navigation_pages'] = problem_pages(report)
        report['previews'] = {str(p):v for p,v in report.get('previews',{}).items() if int(p) in report['navigation_pages']}
        for number in report['navigation_pages']:
            if not 1 <= number <= len(pdf):
                raise ValueError('page_outside_original_pdf')
            target = output/'pages'/f'page-{number}.png'
            if not target.exists():
                page = pdf[number-1]
                try:
                    image = page.render(scale=1.4).to_pil()
                    temporary = target.with_suffix('.tmp.png')
                    image.save(temporary); temporary.replace(target)
                finally:
                    page.close()
            report['previews'][str(number)] = f'pages/page-{number}.png'
    finally:
        pdf.close()
    # Keep source/document hashes, report_id, issues and exported review bindings.
    report = clean(report)
    payload = json.dumps(report,ensure_ascii=False,allow_nan=False)
    for name,text in [('review.json',payload),('index.html',HTML.replace('__DATA__',payload.replace('<','\\u003c')))]:
        temporary=output/(name+'.tmp');temporary.write_text(text,encoding='utf-8');temporary.replace(output/name)
    return {'status':'repaired','problem_pages':len(report['navigation_pages']),'preview_pages':len(report['previews']),'report_id':report['report_id']}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--document', type=Path)
    p.add_argument('--source', type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--repair-report', action='store_true', help='Fill problem-page previews in an existing report; retain review IDs')
    p.add_argument('--max-preview-pages', type=int, default=None, help='Optional preview cap; default renders all localized problem pages')
    p.add_argument('--no-native-text', action='store_true')
    p.add_argument('--policy', type=Path, help='JSON overrides for ReviewPolicy thresholds')
    args = p.parse_args()
    if args.repair_report:
        print(json.dumps(repair_report(args.output, args.document),ensure_ascii=False));return
    if not args.document or not args.source:
        p.error('--document and --source are required for a new report')
    if args.max_preview_pages is not None and args.max_preview_pages < 0:
        p.error('max-preview-pages must be nonnegative')
    policy = ReviewPolicy(**json.loads(args.policy.read_text())) if args.policy else None
    print(json.dumps(build_review(args.document,args.source,args.output, max_preview_pages=args.max_preview_pages,
                                 native=not args.no_native_text, policy=policy), ensure_ascii=False))


if __name__ == '__main__':
    main()
