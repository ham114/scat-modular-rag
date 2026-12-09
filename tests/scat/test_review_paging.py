import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def viewer():
    source=Path(__file__).resolve().parents[2]/'scripts/review_docling_output.py'
    spec=importlib.util.spec_from_file_location('review_viewer_under_test',source)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def test_navigation_contains_all_and_only_localized_problem_pages(viewer):
    assert viewer.problem_pages({'page_numbers':[1,2,3], 'issues':[
        {'page':2},{'page':None},{'page':2},{'page':999}]})==[2]


def test_existing_report_repair_preserves_decisions_identity(viewer,tmp_path,monkeypatch):
    source=b'local PDF fixture';(tmp_path/'source.pdf').write_bytes(source)
    (tmp_path/'pages').mkdir();(tmp_path/'pages/page-2.png').write_bytes(b'existing image')
    report={'report_id':'stable-review-binding','source_sha256':hashlib.sha256(source).hexdigest(),
            'document_sha256':'original-document','page_numbers':[1,2,3],
            'issues':[{'issue_id':'stable-issue','page':2}],
            'previews':{'1':'pages/page-1.png','2':'pages/page-2.png'}}
    (tmp_path/'review.json').write_text(json.dumps(report))
    class PDF:
        def __init__(self,*_):pass
        def __len__(self):return 3
        def close(self):pass
        def __getitem__(self,page):raise AssertionError('No unrelated page should be rendered')
    monkeypatch.setitem(sys.modules,'pypdfium2',SimpleNamespace(PdfDocument=PDF))
    viewer.repair_report(tmp_path)
    actual=json.loads((tmp_path/'review.json').read_text())
    assert actual['report_id']==report['report_id'] and actual['issues']==report['issues']
    assert actual['page_numbers']==[1,2,3] and actual['navigation_pages']==[2]
    assert actual['previews']=={'2':'pages/page-2.png'}


def test_repair_rejects_a_different_original_pdf(viewer,tmp_path,monkeypatch):
    (tmp_path/'source.pdf').write_bytes(b'wrong original')
    (tmp_path/'review.json').write_text(json.dumps({'source_sha256':'different'}))
    monkeypatch.setitem(sys.modules,'pypdfium2',SimpleNamespace())
    with pytest.raises(ValueError,match='source_hash_mismatch'):viewer.repair_report(tmp_path)


def test_structure_attachment_must_match_exported_document(viewer,tmp_path,monkeypatch):
    original=b'correct original';(tmp_path/'source.pdf').write_bytes(original)
    (tmp_path/'review.json').write_text(json.dumps({'source_sha256':hashlib.sha256(original).hexdigest(),'document_sha256':'different'}))
    structured=tmp_path/'document.json';structured.write_text('{}')
    monkeypatch.setitem(sys.modules,'pypdfium2',SimpleNamespace())
    with pytest.raises(ValueError,match='structured_document_hash_mismatch'):
        viewer.repair_report(tmp_path,structured)
