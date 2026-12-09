import copy

from scat_rag.review_presentation import enrich_report


def test_relevant_structure_is_exact_and_does_not_change_issue_identity():
    doc={'texts':[{'self_ref':'#/texts/0','label':'text','text':'full text not truncated'},
                  {'self_ref':'#/texts/1','label':'caption','text':'table title'}],
         'tables':[{'self_ref':'#/tables/0','label':'table','data':{'num_rows':1,'num_cols':1,
                       'table_cells':[{'text':'real cell','start_row_offset_idx':0,'end_row_offset_idx':1,'start_col_offset_idx':0,'end_col_offset_idx':1}]},
                    'captions':[{'$ref':'#/texts/1'}]}]}
    report={'report_id':'stable','issues':[{'issue_id':'same','code':'overlapping_table_cells','item_refs':['#/tables/0']}]}
    before=copy.deepcopy(report);source=copy.deepcopy(doc);enrich_report(report,doc)
    assert report['issues']==before['issues'] and report['report_id']=='stable' and doc==source
    assert report['elements']['#/tables/0']['data']==doc['tables'][0]['data']
    assert report['elements']['#/tables/0']['caption_texts']==['table title']
    assert set(report['elements'])=={'#/tables/0'}
    assert report['guidance']['overlapping_table_cells']['title']=='表格单元格位置冲突'


def test_unlocalized_warning_does_not_invent_a_table_or_page():
    r={'issues':[{'code':'table_cells_dropped','page':None,'item_refs':[]}]}
    enrich_report(r,{'tables':[{'self_ref':'#/tables/0','data':{}}]})
    assert r['elements']=={} and r['issues'][0]['page'] is None
    assert '未记录对应页码' in r['guidance']['table_cells_dropped']['check']
