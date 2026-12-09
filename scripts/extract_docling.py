"""Offline Docling extraction of approved public aviation documents."""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import time

os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',OMP_NUM_THREADS='8')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--start',type=int,default=1)
    parser.add_argument('--end',type=int,default=2147483647)
    parser.add_argument('--ocr',action='store_true')
    parser.add_argument('--skip-review',action='store_true',help='Skip post-conversion human review report')
    parser.add_argument('--review-max-pages',type=int,default=None)
    args=parser.parse_args()
    if args.review_max_pages is not None and args.review_max_pages < 0:
        parser.error('review-max-pages must be nonnegative')
    from docling.document_converter import DocumentConverter,PdfFormatOption
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions,HeadingHierarchyOptions
    from docling.datamodel.accelerator_options import AcceleratorOptions,AcceleratorDevice
    options=PdfPipelineOptions(do_ocr=args.ocr,do_table_structure=True,enable_remote_services=False,
        do_code_enrichment=False,do_formula_enrichment=False,generate_page_images=False,
        heading_hierarchy_options=HeadingHierarchyOptions(enabled=True),
        accelerator_options=AcceleratorOptions(num_threads=8,device=AcceleratorDevice.CPU))
    converter=DocumentConverter(format_options={InputFormat.PDF:PdfFormatOption(pipeline_options=options)})
    args.output.mkdir(parents=True,exist_ok=True)
    started=time.time()
    result=converter.convert(args.source,page_range=(args.start,args.end),raises_on_error=False)
    document=result.document
    if document is not None:
        document.save_as_json(args.output/'document.json')
        document.save_as_markdown(args.output/'document.md')
    stats={'source':str(args.source),'source_sha256':hashlib.sha256(args.source.read_bytes()).hexdigest(),
        'status':result.status.value,'pages':len(document.pages) if document else 0,'text_items':len(document.texts) if document else 0,'tables':len(document.tables) if document else 0,
        'seconds':time.time()-started,'docling_version':importlib.metadata.version('docling'),
        'pipeline':'standard; CPU; local cached models; remote services disabled','ocr':args.ocr,
        'requested_page_range':[args.start,args.end],
        'confidence':result.confidence.model_dump(mode='json')}
    def finite(value):
        if isinstance(value,float) and not math.isfinite(value):return None
        if isinstance(value,dict):return {k:finite(v) for k,v in value.items()}
        if isinstance(value,list):return [finite(v) for v in value]
        return value
    stats=finite(stats)
    stats['errors']=[str(error) for error in result.errors]
    def cluster_record(cluster):
        value=cluster.model_dump(mode='json')
        return {**{key:value.get(key) for key in ('id','label','confidence','bbox')},
                'children':[cluster_record(child) for child in getattr(cluster,'children',[])]}
    layout={'schema_version':'docling-layout-diagnostics/1','scope':'post-layout surviving clusters; discarded candidates and internal thresholds are unavailable',
            'pages':[{'page_no':page.page_no,'clusters':[cluster_record(c) for c in page.predictions.layout.clusters]}
                     for page in result.pages if page.predictions and page.predictions.layout]}
    (args.output/'layout-diagnostics.json').write_text(json.dumps(finite(layout),ensure_ascii=False,allow_nan=False),encoding='utf8')
    (args.output/'conversion.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    print(json.dumps(stats,ensure_ascii=False),flush=True)
    if document is not None and not args.skip_review:
        from review_docling_output import build_review
        try:
            review=build_review(args.output/'document.json',args.source,args.output/'review',max_preview_pages=args.review_max_pages)
            print(json.dumps({'document_review':review},ensure_ascii=False),flush=True)
        except Exception as exc:
            (args.output/'review-failed.json').write_text(json.dumps({'status':'review_failed','error_type':type(exc).__name__,'error':str(exc)},ensure_ascii=False),encoding='utf8')
            raise
    if result.status.value!='success':
        raise RuntimeError(f'Docling conversion failed: {result.status}; see conversion.json and review output')

if __name__=='__main__':main()
