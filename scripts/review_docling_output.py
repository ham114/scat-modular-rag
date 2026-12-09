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

HTML = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>Docling 人工复核</title><style>
body{font:15px system-ui;margin:20px;color:#17252d;background:#f4f7fa}header,aside,main{background:white;padding:16px;border-radius:8px}
.grid{display:grid;grid-template-columns:390px 1fr;gap:18px;margin-top:18px}aside{max-height:85vh;overflow:auto}
button,select,input,textarea{padding:7px;margin:4px}button{cursor:pointer}article{padding:12px;border-bottom:1px solid #ddd}
article.active{background:#e5f1ff}.error{color:#b42318}.warning{color:#975a00}small{color:#54616c}pre{white-space:pre-wrap;overflow-wrap:anywhere}
.sheet{position:relative;width:100%}.sheet img{width:100%;display:block}.sheet svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.sheet img[hidden],.sheet svg[hidden]{display:none!important}
textarea{width:90%;min-height:50px}@media(max-width:850px){.grid{grid-template-columns:1fr}}
</style><header><h1>Docling 结构化文档人工复核</h1>
<p>风险标记是复核线索，不能替代人工确认。页码为原 PDF 物理页码；红框为选中问题，蓝框为本页识别区域。</p>
<p id="summary"></p><label>审核人 <input id="reviewer"></label><button id="export">导出复核记录 JSON</button>
<label>筛选 <select id="filter"><option value="all">全部问题</option><option value="pending">待复核</option><option value="error">错误级</option></select></label>
<label>问题页 <select id="page"></select></label><a id="original" href="source.pdf" target="_blank" rel="noopener">打开原 PDF 当前页</a>
<p id="notice"></p></header><div class="grid"><aside id="issues"></aside><main><h2 id="heading"></h2>
<p id="page-status" role="status"></p><div class="sheet"><img id="image" hidden alt="当前原 PDF 页面"><svg id="overlay" hidden viewBox="0 0 1000 1000" preserveAspectRatio="none"></svg></div>
<pre id="details"></pre><h3>本页识别区域与文本</h3><div id="regions"></div></main></div>
<script id="payload" type="application/json">__DATA__</script><script>
const data=JSON.parse(document.getElementById('payload').textContent),$=id=>document.getElementById(id);
const key='docling-review:'+data.report_id;let state={};try{state=JSON.parse(localStorage.getItem(key)||'{}')}catch(e){}
let selected=null;const save=()=>{try{localStorage.setItem(key,JSON.stringify(state))}catch(e){$('notice').textContent='浏览器不能保存本地进度，请及时导出复核记录。'}};
$('summary').textContent=`${data.issues.length} 项线索；原文 SHA-256：${data.source_sha256}；结构化输出 SHA-256：${data.document_sha256}`;
const navigationPages=data.navigation_pages||data.page_numbers;
$('notice').textContent='列表仅显示有已定位问题的 '+navigationPages.length+' 页；预览 '+navigationPages.filter(p=>data.previews[p]).length+'/'+navigationPages.length+' 页。文档级告警不猜测页码。';
for(const page of navigationPages){let o=document.createElement('option');o.value=page;o.textContent='第 '+page+' 页（'+data.issues.filter(x=>x.page===page).length+' 条）';$('page').append(o)}
let loadVersion=0;
function show(page){page=String(page||'');const version=++loadVersion;if(selected&&selected.page!=null&&String(selected.page)!==page)selected=null;
 $('page').value=page;$('heading').textContent='原 PDF 第 '+page+' 页';$('original').href='source.pdf#page='+page;
 const image=data.previews[page],view=$('image'),overlay=$('overlay');view.hidden=true;overlay.toggleAttribute('hidden',true);view.removeAttribute('src');view.onload=null;view.onerror=null;overlay.replaceChildren();
 if(!navigationPages.some(p=>String(p)===page)){$('heading').textContent='当前没有可定位的问题页';$('original').href='source.pdf';$('page-status').textContent='请核对文档级告警或打开完整原 PDF。';$('details').textContent=selected?JSON.stringify(selected,null,2):'当前没有带页码的复核项。';$('regions').replaceChildren();return;}
 $('page-status').textContent=image?'正在加载第 '+page+' 页原文…':'该页没有预览，请打开原 PDF 当前页核对；不会叠加显示旧页面。';
 if(image){const pending=new Image();pending.onload=()=>{if(version!==loadVersion)return;view.onload=()=>{if(version!==loadVersion)return;view.hidden=false;overlay.toggleAttribute('hidden',false);view.dataset.page=page;$('page-status').textContent='当前原文与标注：第 '+page+' 页';};view.src=image;};
 pending.onerror=()=>{if(version!==loadVersion)return;view.removeAttribute('src');view.hidden=true;overlay.toggleAttribute('hidden',true);$('page-status').textContent='第 '+page+' 页预览加载失败，请打开原 PDF 当前页。';};pending.src=image;}
 for(const region of data.regions[page]||[]){const b=region.box;const rect=document.createElementNS('http://www.w3.org/2000/svg','rect');
 rect.setAttribute('x',b[0]*1000);rect.setAttribute('y',b[1]*1000);rect.setAttribute('width',(b[2]-b[0])*1000);rect.setAttribute('height',(b[3]-b[1])*1000);
 rect.setAttribute('fill','none');rect.setAttribute('stroke','#2979c7');rect.setAttribute('stroke-width','1');$('overlay').append(rect)}
 if(selected&&selected.page==page)for(const b of selected.boxes_top_left_normalized){const r=document.createElementNS('http://www.w3.org/2000/svg','rect');
 for(const [k,v] of Object.entries({x:b[0]*1000,y:b[1]*1000,width:(b[2]-b[0])*1000,height:(b[3]-b[1])*1000,fill:'none',stroke:'#ed3527','stroke-width':4}))r.setAttribute(k,v);$('overlay').append(r)}
 $('details').textContent=selected?JSON.stringify(selected,null,2):'选择左侧问题查看判定指标、阈值、原文片段和定位信息。';$('regions').replaceChildren();
 for(const r of data.regions[page]||[]){const p=document.createElement('pre');p.textContent=r.ref+' ['+r.kind+'/'+r.label+'] '+r.text;$('regions').append(p)}}
function list(){$('issues').replaceChildren();for(const issue of data.issues){const status=state[issue.issue_id]?.status||'pending',f=$('filter').value;
 if(f==='pending'&&status!=='pending'||f==='error'&&issue.severity!=='error')continue;const a=document.createElement('article');
 const b=document.createElement('button');b.textContent=issue.code+' · '+(issue.page?'第 '+issue.page+' 页':'文档级 / 未定位');b.className=issue.severity;
 b.onclick=()=>{selected=issue;show(issue.page||$('page').value)};a.append(b);const refs=document.createElement('small');refs.textContent=issue.item_refs.join(', ');a.append(refs);
 const s=document.createElement('select');for(const [v,t] of [['pending','待复核'],['confirmed','确认异常'],['dismissed','确认正常 / 误报']]){const o=document.createElement('option');o.value=v;o.textContent=t;s.append(o)}s.value=status;
 const note=document.createElement('textarea');note.placeholder='复核理由、原文观察与后续处理';note.value=state[issue.issue_id]?.note||'';
 const update=()=>{state[issue.issue_id]={status:s.value,note:note.value,reviewer:$('reviewer').value,updated_at:new Date().toISOString()};save()};s.onchange=update;note.oninput=update;a.append(s,note);$('issues').append(a)}}
$('page').onchange=()=>show($('page').value);$('filter').onchange=list;$('export').onclick=()=>{const out={schema_version:'docling-review-decisions/1',report_id:data.report_id,source_sha256:data.source_sha256,document_sha256:data.document_sha256,reviewer:$('reviewer').value,decisions:state};
 const url=URL.createObjectURL(new Blob([JSON.stringify(out,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='review-decisions.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
list();show(navigationPages[0]);
</script></html>'''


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


def repair_report(output):
    """Complete existing previews and update the viewer without changing review IDs."""
    import pypdfium2
    output = Path(output)
    report = json.loads((output/'review.json').read_text(encoding='utf-8'))
    source = output/'source.pdf'
    if hashlib.sha256(source.read_bytes()).hexdigest() != report['source_sha256']:
        raise ValueError('source_hash_mismatch')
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
        print(json.dumps(repair_report(args.output),ensure_ascii=False));return
    if not args.document or not args.source:
        p.error('--document and --source are required for a new report')
    if args.max_preview_pages is not None and args.max_preview_pages < 0:
        p.error('max-preview-pages must be nonnegative')
    policy = ReviewPolicy(**json.loads(args.policy.read_text())) if args.policy else None
    print(json.dumps(build_review(args.document,args.source,args.output, max_preview_pages=args.max_preview_pages,
                                 native=not args.no_native_text, policy=policy), ensure_ascii=False))


if __name__ == '__main__':
    main()
