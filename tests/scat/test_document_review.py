import copy
import json
import math

import pytest

from scat_rag.document_review import ReviewPolicy, inspect_document, normalized_box


def document():
    item={'self_ref':'#/texts/0','label':'text','text':'An original paragraph with enough text to compare.',
          'prov':[{'page_no':7,'bbox':{'l':10,'t':80,'r':60,'b':60,'coord_origin':'BOTTOMLEFT'}}]}
    return {'pages':{'7':{'size':{'width':100,'height':100}}},'texts':[item],'tables':[],'pictures':[]}


def codes(d=None, **kwargs):
    return inspect_document(d or document(), {'status':'success'}, **kwargs)


def test_bottomleft_is_not_vertical_mirror():
    box=document()['texts'][0]['prov'][0]['bbox']
    assert normalized_box(box,100,100)==[.1,.2,.6,.4]
    assert normalized_box({**box,'t':20,'b':40,'coord_origin':'TOPLEFT'},100,100)==[.1,.2,.6,.4]


@pytest.mark.parametrize('value', [math.nan,math.inf,-.1,1.1])
def test_policy_rejects_invalid_values(value):
    with pytest.raises(ValueError):ReviewPolicy(overlap=value)


def test_log_warning_stays_unlocalized_not_guessed():
    report=codes(process_log='WARNING 4 of 131 pdf cells matched neither a row nor a column band and were dropped from the table')
    issue=next(x for x in report['issues'] if x['code']=='table_cells_dropped')
    assert issue['page'] is None and issue['metrics']['log_line']==1


def test_borderline_score_includes_value_threshold_distance():
    report=inspect_document(document(),{'status':'success','confidence':{'pages':{'7':{'layout_score':.68,'table_score':math.nan}}}})
    issue=next(x for x in report['issues'] if x['code']=='low_or_borderline_confidence')
    assert issue['metrics']['review_threshold']==.65
    assert issue['metrics']['distance']==pytest.approx(.03)
    json.dumps(report,allow_nan=False)


def test_distinct_overlapping_texts_are_flagged():
    d=document();other=copy.deepcopy(d['texts'][0]);other['self_ref']='#/texts/1';d['texts'].append(other)
    issue=next(x for x in codes(d)['issues'] if x['code']=='overlapping_text_regions')
    assert len(issue['item_refs'])==2 and len(issue['boxes_top_left_normalized'])==2


def test_table_span_collision_and_invalid_span():
    d=document();table=copy.deepcopy(d['texts'][0]);table['self_ref']='#/tables/0'
    cell={'text':'x','start_row_offset_idx':0,'end_row_offset_idx':1,'start_col_offset_idx':0,'end_col_offset_idx':1}
    table['data']={'num_rows':1,'num_cols':1,'table_cells':[cell,cell,{**cell,'end_col_offset_idx':2}]};d['tables']=[table]
    found=codes(d)['counts'];assert found['overlapping_table_cells']==1 and found['invalid_table_spans']==1


def test_native_text_unavailable_is_not_a_false_mismatch():
    report=codes(native_text=lambda *_:'')
    assert report['counts']['native_text_unavailable']==1
    assert 'text_region_mismatch' not in report['counts']


def test_native_region_disagreement_keeps_both_excerpts():
    issue=next(x for x in codes(native_text=lambda *_:'totally unrelated 1234567890')['issues'] if x['code']=='text_region_mismatch')
    assert issue['metrics']['native_excerpt'] and issue['metrics']['extracted_excerpt']


def test_missing_page_and_invalid_bbox_are_visible():
    d=document();d['texts'][0]['prov'][0]['page_no']=8
    assert codes(d)['counts']['invalid_region']==1
    assert codes(d)['counts']['page_without_items']==1


def test_cluster_confidence_and_unknown_origin_are_not_guessed():
    report=codes(layout={'pages':[{'page_no':7,'clusters':[{'id':8,'confidence':.64,'bbox':{},'children':[]}]}]})
    issue=next(x for x in report['issues'] if x['code']=='layout_cluster_borderline')
    assert issue['boxes_top_left_normalized']==[]


def test_source_input_remains_unchanged_and_ids_stable():
    d=document();original=copy.deepcopy(d)
    a=codes(d);b=codes(d)
    assert d==original and a==b


def test_multi_page_text_uses_only_current_provenance_charspan():
    d=document();text=d['texts'][0]['text'];d['texts'][0]['prov'][0]['charspan']=[0,22]
    assert 'text_region_mismatch' not in codes(d,native_text=lambda *_:text[:22])['counts']


def test_invalid_charspan_is_marked():
    d=document();d['texts'][0]['prov'][0]['charspan']=[2,1]
    assert codes(d,native_text=lambda *_:'unused')['counts']['invalid_text_charspan']==1


def test_charspan_uses_original_text_before_docling_cleanup():
    d=document();original=d['texts'][0]['text']+'  ';d['texts'][0]['orig']=original
    d['texts'][0]['prov'][0]['charspan']=[0,len(original)]
    counts=codes(d,native_text=lambda *_:original)['counts']
    assert 'invalid_text_charspan' not in counts and 'text_region_mismatch' not in counts
