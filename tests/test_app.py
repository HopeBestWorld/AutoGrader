from pathlib import Path
import csv
import io
import json
import sys
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest

UI = '''
import io, zipfile
import streamlit as st
buf=io.BytesIO()
with zipfile.ZipFile(buf,'w') as z:
    z.writestr(zipfile.ZipInfo('demo_123_456_main.py', date_time=(2020, 1, 1, 0, 0, 0)), 'print("UI_EXECUTION_OK")')
class Upload(io.BytesIO):
    name='submissions.zip'
def upload(label, **kwargs):
    return Upload(buf.getvalue()) if label == 'Canvas submissions ZIP' else None
st.file_uploader=upload
import app
app.main()
'''

LINKED_UI = UI.replace('class Upload(io.BytesIO):', """    linked = '<a href="/users/123/files/456?verifier=fixture" title="linked.py">Python submission</a>'
    z.writestr(zipfile.ZipInfo('demo_123_text.html'), linked)
class Upload(io.BytesIO):""")


class AppTests(unittest.TestCase):
    def test_native_import_keeps_decisions_history_and_survives_browser_rerenders(self):
        script=UI.replace("    return Upload(buf.getvalue()) if label == 'Canvas submissions ZIP' else None",'''    import hashlib,json
    from grader_core import load_profile,profile_digest
    from pathlib import Path
    profile=load_profile((Path(app.__file__).parent/'assignments/assignment-7.json').read_bytes(),'a.json')
    browser={'file':'main.py','status':'BROWSER RUNTIME BLOCKED','log':'Error'}
    if label=='Browser execution results (automatic)' and st.session_state.get('browser'):
        if st.session_state.get('new_browser'):browser={'file':'main.py','status':'BROWSER EXECUTION ERROR','log':'ValueError: NEW_BROWSER_ERROR'}
        payload={'archive_sha256':hashlib.sha256(buf.getvalue()).hexdigest(),'assignment_digest':profile_digest(profile),'students':[{'student':'demo_123','execution':[browser]}]}
        return Upload(json.dumps(payload).encode())
    if label=='Import native follow-up results (optional)' and st.session_state.get('native'):
        payload={'archive_sha256':hashlib.sha256(buf.getvalue()).hexdigest(),'assignment_digest':profile_digest(profile),
                 'native_followup':{'students':['demo_123']},'students':[{'student':'demo_123','execution':[{'file':'main.py','status':'RAN SUCCESSFULLY','runtime':'native Python','log':'NATIVE_OK'}],'execution_history':[browser]}]}
        return Upload(json.dumps(payload).encode())
    return Upload(buf.getvalue()) if label == 'Canvas submissions ZIP' else None''')
        script=script.replace('app.main()',"from unittest.mock import patch\nwith patch('app.native_execution_available',return_value=False):\n    app.main()")
        at=AppTest.from_string(script).run(timeout=30)
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        at.session_state['browser']=True;at.run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['report']['rows'][0]['execution'][0]['status'],'BROWSER RUNTIME BLOCKED')
        next(s for s in at.selectbox if s.label=='Completion decision').select('Complete').run()
        at.session_state['native']=True;at.run(timeout=30)
        next(b for b in at.button if b.label=='Apply native follow-up results').click().run(timeout=30)
        at.run(timeout=30)
        self.assertFalse(at.exception)
        row=at.session_state['report']['rows'][0]
        self.assertEqual(row['requirements'][0]['review'],'Complete')
        self.assertEqual(row['execution'][0]['log'],'NATIVE_OK')
        self.assertEqual(row['execution_history'][0]['status'],'BROWSER RUNTIME BLOCKED')
        at.session_state['new_browser']=True;at.run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['report']['rows'][0]['execution'][0]['log'],'ValueError: NEW_BROWSER_ERROR')
        self.assertNotIn('native_followup',at.session_state['report'])

    def test_render_review_decisions_and_execution(self):
        at = AppTest.from_string(UI).run(timeout=30)
        self.assertFalse(at.exception)
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(len(at.session_state['report']['rows']), 1)
        decisions = [s for s in at.selectbox if s.label == 'Completion decision']
        self.assertEqual(len(decisions), 6)
        decisions[0].select('Complete').run()
        self.assertEqual(at.session_state['report']['rows'][0]['requirements'][0]['review'], 'Complete')
        next(c for c in at.checkbox if c.label.startswith('Execute student code')).check().run()
        next(b for b in at.button if b.label == 'Run selected entrypoints').click().run(timeout=30)
        self.assertFalse(at.exception)
        result = at.session_state['report']['rows'][0]['execution'][0]
        self.assertEqual(result['returncode'], 0, result['log'])
        self.assertIn('UI_EXECUTION_OK', result['log'])

    def test_native_results_heading_tracks_review_and_run(self):
        script = UI.replace('print("UI_EXECUTION_OK")', 'raise ValueError("SYNTHETIC_TEST_FAILURE")')
        script = script.replace('app.main()', """from streamlit.delta_generator import DeltaGenerator
from unittest.mock import patch

st.session_state['result_headings'] = []
original_subheader = DeltaGenerator.subheader

def record_subheader(generator, body, *args, **kwargs):
    if body.startswith('Submission results'):
        st.session_state['result_headings'].append(body)
    return original_subheader(generator, body, *args, **kwargs)

with patch.object(DeltaGenerator, 'subheader', record_subheader):
    app.main()""")
        at = AppTest.from_string(script).run(timeout=30)
        self.assertEqual(at.session_state['result_headings'], [])
        expected = ['Submission results in progress', 'Submission results']
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['result_headings'], expected)

        next(c for c in at.checkbox if c.label.startswith('Execute student code')).check().run()
        next(b for b in at.button if b.label == 'Review and run submissions').click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['result_headings'], expected)
        self.assertEqual([h.value for h in at.subheader if h.value.startswith('Submission results')],
                         ['Submission results'])
        result = at.session_state['report']['rows'][0]['execution'][0]
        self.assertNotEqual(result['returncode'], 0)
        self.assertIn('SYNTHETIC_TEST_FAILURE', result['log'])

    def test_linked_python_syntax_checks_keep_review_and_execution_separate(self):
        script = UI.replace('class Upload(io.BytesIO):', """    z.writestr(zipfile.ZipInfo('demo_123_text.html'), '<p>Canvas link wrapper</p>')
class Upload(io.BytesIO):""")
        script = script.replace('app.main()', """from unittest.mock import patch
def linked_syntax(archive_bytes, canvas_url, profile):
    assert canvas_url == 'https://school.instructure.com'
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        assert 'demo_123_text.html' in archive.namelist()
    st.session_state['linked_checks'] = st.session_state.get('linked_checks', 0) + 1
    return {'demo_123': [{'file': 'linked.py', 'status': 'Syntax error', 'detail': 'line 2: invalid syntax'}]}
with patch('canvas_link_syntax.check_canvas_link_syntax', side_effect=linked_syntax):
    app.main()""")
        at = AppTest.from_string(script).run(timeout=30)
        self.assertFalse(at.exception)

        def check_button():
            return next(b for b in at.button if b.label == 'Check linked Python syntax')

        self.assertTrue(check_button().disabled)
        next(t for t in at.text_input if t.label == 'Canvas assignment URL').set_value(
            'https://school.instructure.com/courses/111/assignments/222').run()
        self.assertNotIn('linked_checks', at.session_state)
        check_button().click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['linked_checks'], 1)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['linked_python_syntax'][0]['status'], 'Syntax error')
        self.assertEqual(row['entrypoints'], ['main.py'])
        self.assertEqual(row['execution'], [])
        self.assertTrue(any('1 with syntax errors' in message.value for message in at.info))
        self.assertTrue(any('Syntax status' in table.value.columns for table in at.dataframe))
        self.assertTrue(any(b.proto.label == 'Download linked syntax results' for b in at.get('download_button')))

        next(s for s in at.selectbox if s.label == 'Completion decision').select('Complete').run()
        next(m for m in at.multiselect if m.label == 'Entrypoints for this student').set_value([]).run()
        prior_attempt = {'file': 'main.py', 'status': 'BROWSER EXECUTION ERROR', 'log': 'Prior attempt'}
        at.session_state['report']['rows'][0]['execution'] = [prior_attempt]
        check_button().click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['linked_checks'], 2)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['requirements'][0]['review'], 'Complete')
        self.assertEqual(row['selected_entrypoints'], [])
        self.assertEqual(row['execution'], [prior_attempt])

    def test_native_review_and_run_automatically_check_canvas_links(self):
        script = UI.replace('class Upload(io.BytesIO):', """    if st.session_state.get('new_archive'):
        z.writestr(zipfile.ZipInfo('demo_123_789_note.txt'), 'New submission note')
class Upload(io.BytesIO):""")
        script = script.replace("if label == 'Canvas submissions ZIP' else None",
                                "if label == 'Canvas submissions ZIP' and st.session_state.get('has_archive') else None")
        script = script.replace('app.main()', """from unittest.mock import patch
def linked_syntax(archive_bytes, canvas_url, profile):
    assert canvas_url == 'https://school.instructure.com'
    st.session_state['linked_checks'] = st.session_state.get('linked_checks', 0) + 1
    return {'demo_123': [{'file': 'linked.py', 'status': 'Parsed successfully', 'detail': ''}]}
with patch('canvas_link_syntax.check_canvas_link_syntax', side_effect=linked_syntax):
    app.main()""")
        at = AppTest.from_string(script).run(timeout=30)
        address = next(t for t in at.text_input if t.label == 'Canvas assignment URL')
        address.set_value('https://school.instructure.com/courses/111').run()
        self.assertNotIn('linked_checks', at.session_state)
        at.session_state['has_archive'] = True
        at.run()
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['linked_checks'], 1)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['linked_python_syntax'][0]['status'], 'Parsed successfully')
        self.assertEqual(row['execution'], [])

        next(c for c in at.checkbox if c.label.startswith('Execute student code')).check().run()
        next(b for b in at.button if b.label == 'Review and run submissions').click().run(timeout=30)
        self.assertEqual(at.session_state['linked_checks'], 1)
        self.assertEqual(at.session_state['report']['rows'][0]['execution'][0]['returncode'], 0)

        at.session_state['new_archive'] = True
        at.run()
        next(b for b in at.button if b.label == 'Review and run submissions').click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['linked_checks'], 2)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['linked_python_syntax'][0]['status'], 'Parsed successfully')
        self.assertEqual(row['execution'][0]['returncode'], 0)

    def test_native_pending_links_resume_on_set_canvas_address(self):
        script = LINKED_UI.replace('app.main()', """from unittest.mock import patch
def check_links(archive_bytes, canvas_url, profile):
    assert canvas_url == 'https://school.instructure.com'
    st.session_state['linked_checks'] = st.session_state.get('linked_checks', 0) + 1
    return {'demo_123': [{'file': 'linked.py', 'status': 'Parsed successfully', 'detail': ''}]}
with patch('canvas_link_syntax.check_canvas_link_syntax', side_effect=check_links):
    app.main()""")
        at = AppTest.from_string(script).run(timeout=30)
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertNotIn('linked_checks', at.session_state)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['canvas_python_files'], ['linked.py'])
        self.assertEqual(row['execution'], [])
        self.assertTrue(any('Pending Canvas-linked Python syntax checks (1)' in m.value for m in at.warning))
        self.assertTrue(any('id="canvas-links-pending" data-count="1"' in m.value for m in at.markdown))
        self.assertTrue(any(
            'Syntax status' in table.value and 'Pending' in table.value['Syntax status'].values
            for table in at.dataframe
        ))
        next(s for s in at.selectbox if s.label == 'Completion decision').select('Complete').run()
        prior_attempt = {'file': 'main.py', 'status': 'BROWSER EXECUTION ERROR', 'log': 'Existing result'}
        at.session_state['report']['rows'][0]['execution'] = [prior_attempt]
        next(t for t in at.text_input if t.label == 'Canvas assignment URL').set_value(
            'https://school.instructure.com/courses/111').run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['linked_checks'], 1)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['linked_python_syntax'][0]['status'], 'Parsed successfully')
        self.assertEqual(row['execution'], [prior_attempt])
        self.assertEqual(row['requirements'][0]['review'], 'Complete')
        self.assertFalse(any('id="canvas-links-pending"' in m.value for m in at.markdown))
        at.run(timeout=30)
        self.assertEqual(at.session_state['linked_checks'], 1)

    def test_native_linked_source_adds_part_two_evidence_without_execution(self):
        script = LINKED_UI.replace('app.main()', r"""from email.message import Message
from types import SimpleNamespace
from unittest.mock import patch

source = (
    b'raise RuntimeError("This source must never run")\n'
    b'mo.md("Our concept of narrative specificity asks annotators to judge '
    b'how clearly a passage names concrete people, places, or events.")\n'
)

def open_link(*args, **kwargs):
    response = io.BytesIO(source)
    response.headers = Message()
    response.headers['Content-Type'] = 'text/x-python'
    return response

with (
    patch('canvas_link_syntax.build_opener', return_value=SimpleNamespace(open=open_link)) as download,
    patch('app.run_entrypoint', side_effect=AssertionError('Static review must not run code.')),
):
    app.main()
st.session_state['download_checks'] = st.session_state.get('download_checks', 0) + download.call_count""")
        at = AppTest.from_string(script).run(timeout=30)
        profile = {
            'title': 'Assignment 9: Annotation',
            'requirements': [
                {'id': 'part-1', 'title': 'Part 1: Setup', 'keywords': ['marimo']},
                {'id': 'part-2', 'title': 'Part 2: Define a concept', 'keywords': ['specificity'], 'evidence_types': ['prose']},
            ],
        }
        next(t for t in at.text_area if t.label == 'Checklist JSON').set_value(json.dumps(profile)).run()
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['download_checks'], 0)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['requirements'][1]['evidence'], [])
        decisions = [s for s in at.selectbox if s.label == 'Completion decision']
        decisions[1].select('Complete').run()

        next(t for t in at.text_input if t.label == 'Canvas assignment URL').set_value(
            'https://school.instructure.com/courses/111').run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['download_checks'], 1)
        row = at.session_state['report']['rows'][0]
        part_two = row['requirements'][1]
        self.assertEqual(part_two['evidence_status'], 'EVIDENCE FOUND — REVIEW')
        self.assertEqual(part_two['evidence'][0]['file'], 'linked.py')
        self.assertIn('narrative specificity', part_two['evidence'][0]['text'])
        self.assertEqual(part_two['review'], 'Complete')
        self.assertEqual(row['execution'], [])

        at.run(timeout=30)
        self.assertEqual(at.session_state['download_checks'], 1)
        profile['requirements'][1]['keywords'] = ['different concept']
        next(t for t in at.text_area if t.label == 'Checklist JSON').set_value(json.dumps(profile)).run()
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['download_checks'], 2)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['requirements'][1]['evidence'], [])
        self.assertEqual(row['execution'], [])

    def test_pages_canvas_address_is_available_before_zip_upload(self):
        at = AppTest.from_string("""import app
from unittest.mock import patch

with patch('app.native_execution_available', return_value=False), patch('streamlit.file_uploader', return_value=None):
    app.main()""").run(timeout=30)
        self.assertFalse(at.exception)
        address = next(t for t in at.text_input if t.label == 'Canvas address')
        self.assertEqual(address.proto.placeholder, 'https://canvas.cornell.edu')
        self.assertTrue(any(b.label == 'Save Canvas address' and not b.disabled for b in at.button))
        self.assertTrue(any('id="run-canvas-setting" role="status"' in m.value for m in at.markdown))
        self.assertFalse(any(b.label == 'Run submissions' for b in at.button))

    def test_pages_automatic_linked_syntax_preserves_execution_and_review(self):
        script = LINKED_UI.replace("    return Upload(buf.getvalue()) if label == 'Canvas submissions ZIP' else None", """    import hashlib, json
    from grader_core import load_profile, profile_digest
    report_mode = st.session_state.get('browser_report')
    if label == 'Browser execution results (automatic)' and report_mode:
        profile = load_profile((app.ROOT / 'assignments/assignment-7.json').read_bytes(), 'a.json')
        digest = profile_digest(profile)
        attempt = {'file': 'main.py', 'status': 'BROWSER EXECUTION ERROR', 'log': report_mode}
        linked = {'file': 'linked.py', 'status': 'Parsed successfully', 'detail': 'untrusted field stripped',
                  'source': 'must not persist'}
        if report_mode == 'combined':
            linked['evidence_profile_digest'] = digest
            linked['checklist_evidence'] = {'part-2': [{
                'file': 'linked.py', 'line': 10, 'kind': 'prose', 'matched_terms': ['fiction'],
                'text': 'The fiction collection comprises segments from one classic novel selected for the sentiment analysis.',
            }]}
        else:
            linked['status'] = 'Syntax error'
        if report_mode == 'invalid':
            linked['file'] = 'https://school.instructure.com/linked.py'
        report = {'archive_sha256': hashlib.sha256(buf.getvalue()).hexdigest(),
                  'assignment_digest': digest,
                  'syntax_only': report_mode != 'combined', 'linked_python_syntax_checked': True,
                  'students': [{'student': 'demo_123', 'execution': [attempt], 'linked_python_syntax': [linked]}]}
        if report_mode == 'different-checklist':
            report['assignment_digest'] = '0' * 64
        return Upload(json.dumps(report).encode())
    return Upload(buf.getvalue()) if label == 'Canvas submissions ZIP' else None""")
        script = script.replace('app.main()', """from unittest.mock import patch
with patch('app.native_execution_available', return_value=False):
    app.main()""")
        at = AppTest.from_string(script).run(timeout=30)
        self.assertTrue(any('submission-results-before-review' in m.value for m in at.markdown))
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        self.assertFalse(at.exception)
        headings = [m.value for m in at.markdown if 'id="submission-results-heading"' in m.value]
        self.assertEqual(len(headings), 1)
        self.assertNotIn('submission-results-before-review', headings[0])
        self.assertIn('Submission results in progress', headings[0])
        self.assertEqual(at.session_state['report']['rows'][0]['canvas_python_files'], ['linked.py'])
        self.assertTrue(any('below the ZIP upload' in m.value for m in at.warning))
        self.assertTrue(any('id="canvas-links-pending" data-count="1"' in m.value for m in at.markdown))

        at.session_state['browser_report'] = 'combined'
        next(b for b in at.button if b.label == 'Run submissions').click().run(timeout=30)
        self.assertFalse(at.exception)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['linked_python_syntax'][0]['status'], 'Parsed successfully')
        self.assertNotIn('source', row['linked_python_syntax'][0])
        self.assertEqual(row['requirements'][1]['evidence'][0]['file'], 'linked.py')
        self.assertEqual(row['execution'][0]['log'], 'combined')
        self.assertFalse(any('id="canvas-links-pending"' in m.value for m in at.markdown))
        next(s for s in at.selectbox if s.label == 'Completion decision').select('Complete').run()

        at.session_state['browser_report'] = 'syntax-only'
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        self.assertFalse(at.exception)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['linked_python_syntax'][0]['status'], 'Syntax error')
        self.assertEqual(row['requirements'][1]['evidence'], [])
        self.assertEqual(row['execution'][0]['log'], 'combined')
        self.assertEqual(row['requirements'][0]['review'], 'Complete')

        for mode, message in [('invalid', 'invalid file record'), ('different-checklist', 'different submissions or checklist')]:
            with self.subTest(mode=mode):
                at.session_state['browser_report'] = mode
                at.run(timeout=30)
                self.assertFalse(at.exception)
                self.assertTrue(any(message in warning.value for warning in at.warning))
                row = at.session_state['report']['rows'][0]
                self.assertEqual(row['linked_python_syntax'][0]['status'], 'Syntax error')
                self.assertEqual(row['execution'][0]['log'], 'combined')

    def test_pages_imports_linked_syntax_for_the_matching_zip(self):
        script = UI.replace("    return Upload(buf.getvalue()) if label == 'Canvas submissions ZIP' else None", """    import hashlib
    from linked_syntax_report import make_linked_syntax_report
    archive_hash = hashlib.sha256(buf.getvalue()).hexdigest()
    if label == 'Import linked Python syntax results (optional)':
        status = st.session_state.get('linked_status')
        if status:
            linked = {'file': 'linked.py', 'status': status if status != 'mismatch' else 'Parsed successfully', 'detail': ''}
            digest = '0' * 64 if status == 'mismatch' else archive_hash
            return Upload(make_linked_syntax_report(digest, [{'student': 'demo_123', 'linked_python_syntax': [linked]}]))
    if label == 'Browser execution results (automatic)' and st.session_state.get('browser_result'):
        from grader_core import load_profile, profile_digest
        profile = load_profile((app.ROOT / 'assignments/assignment-7.json').read_bytes(), 'a.json')
        attempt = {'file': 'main.py', 'status': 'BROWSER EXECUTION ERROR', 'log': 'Existing browser result'}
        report = {'archive_sha256': archive_hash, 'assignment_digest': profile_digest(profile),
                  'students': [{'student': 'demo_123', 'execution': [attempt]}]}
        return Upload(json.dumps(report).encode())
    return Upload(buf.getvalue()) if label == 'Canvas submissions ZIP' else None""")
        script = script.replace('app.main()', """import json
from unittest.mock import patch
original_download = st.download_button
def capture_download(label, data, *args, **kwargs):
    if label == 'Download TA handoff ZIP':
        st.session_state['handoff'] = data
    return original_download(label, data, *args, **kwargs)
with patch('app.native_execution_available', return_value=False), patch('streamlit.download_button', side_effect=capture_download):
    app.main()""")
        at = AppTest.from_string(script).run(timeout=30)
        at.session_state['linked_status'] = 'Parsed successfully'
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        self.assertFalse(at.exception)
        with zipfile.ZipFile(io.BytesIO(at.session_state['handoff'])) as archive:
            self.assertIn(b'linked.py,Parsed successfully', archive.read('linked-python-syntax.csv'))
            self.assertIn(b'Parsed successfully (linked Python)', archive.read('class-results.csv'))
            self.assertIn(b'Parsed successfully (linked Python)', archive.read('TA-report.html'))
        self.assertTrue(any('Python syntax' in table.value.columns for table in at.dataframe))
        self.assertEqual(at.session_state['report']['rows'][0]['execution'], [])

        next(b for b in at.button if b.label == 'Run submissions').click().run(timeout=30)
        self.assertEqual(at.session_state['report']['rows'][0]['linked_python_syntax'][0]['status'],
                         'Parsed successfully')
        next(s for s in at.selectbox if s.label == 'Completion decision').select('Complete').run()
        at.session_state['browser_result'] = True
        at.session_state['linked_status'] = 'Syntax error'
        at.run()
        self.assertFalse(at.exception)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['linked_python_syntax'][0]['status'], 'Syntax error')
        self.assertEqual(row['execution'][0]['log'], 'Existing browser result')
        self.assertEqual(row['requirements'][0]['review'], 'Complete')

        at.session_state['linked_status'] = 'mismatch'
        at.run()
        self.assertFalse(at.exception)
        self.assertTrue(any('different submissions ZIP' in message.value for message in at.warning))
        row = at.session_state['report']['rows'][0]
        self.assertNotIn('linked_python_syntax', row)
        self.assertEqual(row['execution'][0]['log'], 'Existing browser result')
        self.assertEqual(row['requirements'][0]['review'], 'Complete')

    def test_review_and_run_from_fresh_upload(self):
        at = AppTest.from_string(UI).run(timeout=30)
        self.assertTrue(next(b for b in at.button if b.label == 'Review and run submissions').disabled)
        next(c for c in at.checkbox if c.label.startswith('Execute student code')).check().run()
        next(b for b in at.button if b.label == 'Review and run submissions').click().run(timeout=30)
        self.assertFalse(at.exception)
        row = at.session_state['report']['rows'][0]
        self.assertTrue(row['requirements'])
        self.assertEqual(row['execution'][0]['returncode'], 0)
        self.assertIn('UI_EXECUTION_OK', row['execution'][0]['log'])

    def test_review_and_run_retries_only_for_supported_missing_inputs(self):
        for code, should_retry in [
            ('assert open("missing.txt").read()', True),
            ('raise ValueError("STUDENT_FAILURE")', False),
            ('open("missing.bin").read()', False),
        ]:
            with self.subTest(code=code):
                at = AppTest.from_string(UI.replace('print("UI_EXECUTION_OK")', code)).run(timeout=30)
                next(c for c in at.checkbox if c.label.startswith('Execute student code')).check().run()
                next(b for b in at.button if b.label == 'Review and run submissions').click().run(timeout=30)
                self.assertFalse(at.exception)
                row = at.session_state['report']['rows'][0]
                self.assertEqual(len(row['execution']), 1)
                result = row['execution'][0]
                self.assertEqual(bool(result['mock_requested']), should_retry)
                self.assertEqual(bool(row.get('execution_history')), should_retry)
                if should_retry:
                    self.assertIn('BLOCKED — MISSING FILE', row['execution_history'][0]['status'])
                    self.assertTrue(result['mock_used'])
                    self.assertEqual(result['returncode'], 0)

    def test_preflight_then_supply_personal_data_and_retry(self):
        script = UI.replace('print("UI_EXECUTION_OK")', 'assert open("book.txt").read() == "real data"')
        script = script.replace("    return Upload(buf.getvalue()) if label == 'Canvas submissions ZIP' else None", "    if label == 'Student-specific files ZIP (optional)' and st.session_state.get('provide_resources'):\n        data=io.BytesIO()\n        with zipfile.ZipFile(data,'w') as z:\n            z.writestr('demo_123/book.txt','real data')\n        return Upload(data.getvalue())\n    return Upload(buf.getvalue()) if label == 'Canvas submissions ZIP' else None")
        at = AppTest.from_string(script).run(timeout=30)
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        next(b for b in at.button if b.label.startswith('Check missing prerequisites')).click().run(timeout=30)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(row['execution'], [])
        self.assertIn('MISSING', row['prerequisites']['inputs'][0]['status'])
        at.session_state['provide_resources'] = True
        at.run()
        next(b for b in at.button if b.label.startswith('Check missing prerequisites')).click().run(timeout=30)
        self.assertEqual(at.session_state['report']['rows'][0]['prerequisites']['inputs'][0]['status'], 'AVAILABLE')
        next(c for c in at.checkbox if c.label.startswith('Execute student code')).check().run()
        next(b for b in at.button if b.label == 'Run selected entrypoints').click().run(timeout=30)
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['report']['rows'][0]['execution'][0]['returncode'], 0)

    def test_mock_mode_keeps_original_failure_separate(self):
        script = UI.replace('print("UI_EXECUTION_OK")', 'print(open("missing.txt").read()[:30])')
        at = AppTest.from_string(script).run(timeout=30)
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        next(c for c in at.checkbox if c.label.startswith('Execute student code')).check().run()
        next(b for b in at.button if b.label == 'Run selected entrypoints').click().run(timeout=30)
        before = at.session_state['report']['rows'][0]['execution'][0]
        self.assertIn('BLOCKED', before['status'])
        next(s for s in at.selectbox if s.label == 'Execution mode').select('Mock inputs — smoke test only').run()
        next(b for b in at.button if b.label == 'Run selected entrypoints').click().run(timeout=30)
        self.assertFalse(at.exception)
        row = at.session_state['report']['rows'][0]
        self.assertEqual(len(row['execution']), 2)
        original = next(e for e in row['execution'] if not e['mock_requested'])
        mocked = next(e for e in row['execution'] if e['mock_requested'])
        self.assertNotEqual(original['returncode'], 0)
        self.assertEqual(mocked['returncode'], 0, mocked['log'])
        self.assertTrue(mocked['status'].startswith('MOCK SMOKE TEST PASSED'))
        self.assertTrue(all(r['review'] == 'Needs review' for r in row['requirements']))

    def test_changed_assignment_requires_new_review(self):
        at = AppTest.from_string(UI).run(timeout=30)
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        at.selectbox[0].select('Assignment 8: Reading Difficulty').run()
        self.assertFalse(at.exception)
        self.assertFalse(any(s.label == 'Completion decision' for s in at.selectbox))
        self.assertTrue(any('new review' in i.value for i in at.info))

    def test_ta_exports_reflect_latest_decisions_and_include_filtered_out_students(self):
        script = UI.replace("class Upload(io.BytesIO):", "    z.writestr(zipfile.ZipInfo('other_124_457_main.py'), 'print(2)')\nclass Upload(io.BytesIO):")
        script = script.replace('import app\napp.main()', '''
original_download = st.download_button
st.session_state['downloads'] = {}
def capture_download(label, data, *args, **kwargs):
    st.session_state['downloads'][label] = data
    return original_download(label, data, *args, **kwargs)
import app
from unittest.mock import patch
with patch('streamlit.download_button', side_effect=capture_download):
    app.main()
''')
        at = AppTest.from_string(script).run(timeout=30)
        next(b for b in at.button if b.label.startswith('Review submissions')).click().run(timeout=30)
        self.assertFalse(at.exception)
        decisions = [s for s in at.selectbox if s.label == 'Completion decision']
        decisions[0].select('Complete').run()
        [s for s in at.selectbox if s.label == 'Completion decision'][1].select('Incomplete').run()
        [s for s in at.text_area if s.label == 'Reviewer note'][1].set_value('Please add the book title.').run()
        next(s for s in at.selectbox if s.label == 'Show run outcomes').select('Ran successfully').run()
        self.assertFalse(at.exception)
        with zipfile.ZipFile(io.BytesIO(at.session_state['downloads']['Download TA handoff ZIP'])) as archive:
            report = json.loads(archive.read('submission-report.json'))
            self.assertEqual(len(report['students']), 2)
            summary = report['students'][0]['completion_summary']
            self.assertEqual(summary['parts'][0]['status'], 'Complete (reviewed)')
            self.assertEqual(summary['parts'][1]['status'], 'Incomplete (reviewed)')
            self.assertEqual(summary['parts'][1]['reviewer_note'], 'Please add the book title.')
            checklist = list(csv.DictReader(io.StringIO(archive.read('part-checklist.csv').decode('utf-8-sig'))))
            self.assertEqual(len(checklist), 12)
            self.assertIn('Please add the book title.', archive.read('TA-report.html').decode())
        html=at.session_state['downloads']['Download shareable TA report (HTML)']
        self.assertIn(b'overview-body',html)
        self.assertIn(b'Please add the book title.',html)
        combined=list(csv.DictReader(io.StringIO(at.session_state['downloads']['Download combined results CSV'].decode('utf-8-sig'))))
        self.assertEqual(len(combined),2)
        self.assertEqual(combined[0]['1. '+report['assignment']['requirements'][0]['title']],'✅')
        table = next(frame.value for frame in at.dataframe if 'Assignment part' in frame.value.columns)
        self.assertEqual(table.iloc[0]['Status'], 'Complete (reviewed)')
        self.assertEqual(table.iloc[1]['Reviewer note'], 'Please add the book title.')


if __name__ == '__main__': unittest.main()
