import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grader_core import (completion_status, group_submissions, inspect_folder, linked_source_evidence, load_profile,
                         profile_digest, profile_from_text, refresh_linked_evidence, refresh_marimo_evidence,
                         review_folder, run_entrypoint, safe_extract,
                         serializable_report, validate_profile)

ROOT = Path(__file__).resolve().parents[1]


def archive(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
    buf.seek(0)
    return buf


class GraderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.profile = load_profile((ROOT/'assignments/assignment-7.json').read_bytes(), 'a.json')

    def write(self, name, text):
        path = self.root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def test_canvas_groups_late_and_nested_helpers(self):
        z = archive({'smith_LATE_12_34_notebook.zip': archive({'submission/app.py': 'print(42)', 'submission/data/book.txt': 'hello'}).getvalue(), 'smith_12_35_note.md': 'discussion', 'jones_13_36_main.py': 'print(1)'})
        groups = group_submissions(z, self.root)
        self.assertEqual(set(groups), {'smith_12', 'jones_13'})
        audit = inspect_folder(groups['smith_12'])
        self.assertEqual(len(audit['scripts']), 1)
        self.assertIn('note.md', audit['attachments'])

    def test_zip_traversal_and_symlink_rejected(self):
        for name in ['../escape', '/absolute', 'a/../../escape', 'C:\\escape']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                safe_extract(archive({name: 'bad'}), self.root/'out')
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z:
            info = zipfile.ZipInfo('link'); info.external_attr = 0o120777 << 16
            z.writestr(info, '/etc/passwd')
        b.seek(0)
        with self.assertRaises(ValueError): safe_extract(b, self.root/'links')

    def test_unknown_files_not_assigned_to_student(self):
        groups = group_submissions(archive({'random.py': 'print(1)'}), self.root)
        row = review_folder(groups['UNMATCHED_REVIEW'], self.profile, 'UNMATCHED_REVIEW')
        self.assertTrue(row['unmatched'])

    def test_canvas_text_entries_group_by_student_without_executing_html(self):
        groups = group_submissions(archive({
            'smith_12_34_main.py': 'print(1)',
            'smith_LATE_12_text.html': '<p>Written answer</p>',
            'jones_13_text.html': '<a href="https://example.invalid/notebook">Notebook</a>',
            'other_14_report.html': '<p>Unknown attachment</p>',
            'notes.html': '<p>Unmatched notes</p>',
        }), self.root)
        self.assertEqual(set(groups), {'smith_12', 'jones_13', 'UNMATCHED_REVIEW'})
        self.assertEqual(sorted(path.name for path in groups['smith_12'].iterdir()), ['main.py', 'text.html'])
        row = review_folder(groups['jones_13'], self.profile, 'jones_13')
        self.assertFalse(row['unmatched'])
        self.assertEqual(row['attachments'], ['text.html'])
        self.assertEqual(row['entrypoints'], [])
        self.assertEqual(row['execution'], [])
        self.assertEqual(sorted(path.name for path in groups['UNMATCHED_REVIEW'].iterdir()), ['notes.html', 'other_14_report.html'])

    def test_pdf_style_sections_and_arbitrary_checklist(self):
        profile = profile_from_text('Assignment 99\nPart 1: Setup\nCreate a script.\nPart 2: Explain\nDiscuss your choices.')
        self.assertEqual(len(profile['requirements']), 2)
        self.assertIn('Discuss', profile['requirements'][1]['description'])
        setup, explanation = profile['requirements']
        self.assertIn('script', setup['keywords'])
        self.assertEqual(setup['criteria'], ['Create a script.'])
        self.assertEqual(setup['evidence_types'], ['code'])
        self.assertEqual(explanation['evidence_types'], ['prose'])
        checklist = profile_from_text('- Load data\n- Reflect\n- Calculate totals and explain the result')
        self.assertEqual([r['evidence_types'] for r in checklist['requirements']],
                         [['code'], ['prose'], ['code', 'prose']])
        self.assertTrue(all(r['keywords'] and r['criteria'] for r in checklist['requirements']))

    def test_profile_validation(self):
        with self.assertRaises(ValueError): validate_profile({'title': 'a', 'requirements': []})
        with self.assertRaises(ValueError): validate_profile({'title': 'a', 'requirements': [{'id':'x','title':'one'},{'id':'x','title':'two'}]})

    def test_generated_checklist_uses_requirements_instead_of_guidance_as_evidence_hints(self):
        profile = profile_from_text(
            'Part 1: Setup\nCreate a marimo notebook called assignment-9.py. Helper code will be provided on canvas.\n'
            'Part 2: Select passages\nFind 8-12 passages. For example, you may use the play.\n'
            'Part 3: Collect ratings\nYou may use any system, but save the ratings as CSV.'
        )
        setup, passages, ratings = profile['requirements']
        self.assertEqual(setup['criteria'], ['Use marimo.'])
        self.assertEqual(setup['keywords'], ['marimo'])
        self.assertEqual(setup['evidence_check'], 'marimo_notebook')
        self.assertIn('assignment-9.py', setup['description'])
        self.assertEqual(passages['criteria'], ['Find 8-12 passages.'])
        self.assertEqual(passages['evidence_types'], [])
        self.assertEqual(ratings['criteria'], ['Save the ratings as CSV.'])

    def test_marimo_setup_uses_structure_and_defers_when_source_is_unavailable(self):
        profile = profile_from_text('Part 1: Setup\nUse marimo.')
        self.write('saved-output.html', '<p>This page is described as a marimo notebook.</p>')
        row = review_folder(self.root, profile)
        part = row['requirements'][0]
        self.assertTrue(part['source_unavailable'])
        self.assertFalse(part['evidence'])
        row['linked_python_syntax'] = [{'file': 'linked.py', 'marimo_line': 4}]
        refresh_marimo_evidence(row)
        self.assertFalse(part['source_unavailable'])
        self.assertEqual(part['evidence'][0]['line'], 4)

        self.write('different-filename.py', 'from marimo import ui\n')
        row = review_folder(self.root, profile)
        part = row['requirements'][0]
        self.assertFalse(part['source_unavailable'])
        self.assertEqual(part['evidence'][0]['file'], 'different-filename.py')
        self.assertEqual(part['evidence'][0]['line'], 1)
        self.assertFalse(row['scripts'][0]['marimo'])
        self.assertEqual(part['review'], 'Needs review')
        self.write('different-filename.py', 'print("marimo")\n')
        part = review_folder(self.root, profile)['requirements'][0]
        self.assertFalse(part['source_unavailable'])
        self.assertFalse(part['evidence'])

    def test_linked_evidence_complements_bundled_evidence_for_the_same_checklist(self):
        profile = validate_profile({'title': 'Annotation', 'requirements': [{
            'id': 'part-2', 'title': 'Define a concept', 'keywords': ['scale'],
            'evidence_types': ['code', 'prose'],
        }]})
        self.write('notes.txt', 'The scale is a guide for raters who have read each original text passage.')
        row = review_folder(self.root, profile)
        part = row['requirements'][0]
        self.assertEqual(part['missing_evidence_types'], ['code'])
        linked = linked_source_evidence('scale = range(1, 6)\n', 'linked.py', profile)
        row['linked_python_syntax'] = [{
            'file': 'linked.py', 'evidence_profile_digest': profile_digest(profile), 'checklist_evidence': linked,
        }]
        part['review'] = 'Complete'
        refresh_linked_evidence(row, profile)
        refresh_linked_evidence(row, profile)
        self.assertEqual(part['evidence_status'], 'EVIDENCE FOUND — REVIEW')
        self.assertEqual(part['review'], 'Complete')
        self.assertEqual([block['file'] for block in part['evidence']], ['notes.txt', 'linked.py'])
        refresh_linked_evidence(row, {**profile, 'title': 'A different checklist'})
        self.assertEqual(part['missing_evidence_types'], ['code'])
        self.assertEqual([block['file'] for block in part['evidence']], ['notes.txt'])

    def test_static_review_does_not_execute_and_headings_not_answers(self):
        self.write('main.py', 'raise RuntimeError("MUST NOT RUN")\nimport marimo\napp = marimo.App()\n@app.cell\ndef _(mo):\n    mo.md("## Part 3: Predictions")\n    return\n')
        row = review_folder(self.root, self.profile)
        self.assertEqual(row['execution'], [])
        self.assertFalse(next(r for r in row['requirements'] if r['id']=='part-3')['evidence'])
        self.assertEqual(completion_status(row), 'NEEDS REVIEW')

    def test_prose_evidence_and_review_decisions(self):
        self.write('main.py', 'import marimo as m\napp=m.App()\n@app.cell\ndef _(mo):\n    mo.md("I predict that positive and negative sentiment will reveal different emotional passages in this novel, but I expect irony to be difficult.")\n    return\n')
        row = review_folder(self.root, self.profile)
        part = next(r for r in row['requirements'] if r['id']=='part-3')
        self.assertEqual(part['evidence'][0]['kind'], 'prose')
        self.assertEqual(completion_status(row), 'NEEDS REVIEW')
        for r in row['requirements']: r['review'] = 'Complete'
        self.assertEqual(completion_status(row), 'COMPLETE (reviewed)')
        row['requirements'][0]['review'] = 'Incomplete'
        self.assertEqual(completion_status(row), 'INCOMPLETE (reviewed)')

    def test_plain_script_and_stderr_failure(self):
        self.write('main.py', 'print("REAL_EXECUTION_OK")')
        ok = run_entrypoint(self.root, 'main.py', 10)
        self.assertEqual(ok['returncode'], 0)
        self.assertIn('REAL_EXECUTION_OK', ok['log'])
        self.write('main.py', 'raise ValueError("real_failure")')
        bad = run_entrypoint(self.root, 'main.py', 10)
        self.assertNotEqual(bad['returncode'], 0)
        self.assertTrue(bad['status'].startswith('EXECUTION FAILED'))

    def test_missing_data_and_module_are_blockers(self):
        self.write('main.py', 'open("absent.txt").read()')
        self.assertIn('MISSING FILE', run_entrypoint(self.root, 'main.py', 10)['status'])
        self.write('main.py', 'import nonexistent_course_helper_123')
        self.assertIn('DEPENDENCY', run_entrypoint(self.root, 'main.py', 10)['status'])

    def test_shared_files_and_exact_mapping_preserve_original(self):
        shared = self.root/'instructor'; shared.mkdir()
        (shared/'helper.py').write_text('VALUE=42')
        folder = self.root/'student'; folder.mkdir()
        original = 'from helper import VALUE\nassert VALUE == 42\nassert open("/student/path/book.txt").read() == "actual data"\n'
        (folder/'main.py').write_text(original)
        (folder/'book.txt').write_text('actual data')
        result = run_entrypoint(folder, 'main.py', 10, shared, {'/student/path/book.txt':'book.txt'})
        self.assertEqual(result['returncode'], 0, result['log'])
        self.assertEqual((folder/'main.py').read_text(), original)
        self.assertEqual(len(result['path_changes']), 1)
        (folder/'helper.py').write_text('VALUE=99')
        result = run_entrypoint(folder, 'main.py', 10, shared, {'/student/path/book.txt':'book.txt'})
        self.assertNotEqual(result['returncode'], 0)
        self.assertIn('kept student', result['staged_files'][0]['action'])

    def test_mapping_and_entrypoint_cannot_escape(self):
        self.write('main.py', 'print(1)')
        with self.assertRaises(ValueError): run_entrypoint(self.root, '../outside.py')
        with self.assertRaises(ValueError): run_entrypoint(self.root, 'main.py', mapping={'x':'/etc/passwd'})

    def test_timeout_and_no_credential_inheritance(self):
        self.write('main.py', 'import time\ntime.sleep(30)')
        self.assertIn('TIMEOUT', run_entrypoint(self.root, 'main.py', 1)['status'])
        import os
        os.environ['GRADER_TEST_SECRET'] = 'not-for-students'
        self.addCleanup(os.environ.pop, 'GRADER_TEST_SECRET', None)
        self.write('main.py', 'import os\nassert "GRADER_TEST_SECRET" not in os.environ')
        self.assertEqual(run_entrypoint(self.root, 'main.py', 10)['returncode'], 0)

    def test_marimo_native_execution_and_failure(self):
        self.write('notebook.py', 'import marimo\napp=marimo.App()\n@app.cell\ndef _():\n    import marimo as mo\n    mo.md("MARIMO_OUTPUT_OK")\n    return\nif __name__ == "__main__":\n    app.run()\n')
        result = run_entrypoint(self.root, 'notebook.py', 30)
        self.assertEqual(result['returncode'], 0, result['log'])
        self.assertIn(b'MARIMO_OUTPUT_OK', result['artifact'])
        self.write('notebook.py', 'import marimo\napp=marimo.App()\n@app.cell\ndef _():\n    raise RuntimeError("CELL_ERROR_MUST_FAIL")\n    return\nif __name__ == "__main__":\n    app.run()\n')
        result = run_entrypoint(self.root, 'notebook.py', 30)
        self.assertNotEqual(result['returncode'], 0, result['log'])

    def test_jupyter_uses_prepared_interpreter_and_fails_on_cell_error(self):
        import nbformat
        nb = nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell('import pypdf\nprint("JUPYTER_OUTPUT_OK")')])
        self.write('work.ipynb', nbformat.writes(nb))
        result = run_entrypoint(self.root, 'work.ipynb', 30)
        self.assertEqual(result['returncode'], 0, result['log'])
        self.assertIn(b'JUPYTER_OUTPUT_OK', result['artifact'])
        nb.cells.append(nbformat.v4.new_code_cell('raise ValueError("NOTEBOOK_ERROR")'))
        self.write('work.ipynb', nbformat.writes(nb))
        result = run_entrypoint(self.root, 'work.ipynb', 30)
        self.assertNotEqual(result['returncode'], 0)

    def test_json_report_has_decisions_no_binary(self):
        self.write('main.py', 'print(1)')
        row = review_folder(self.root, self.profile)
        row['execution'] = [{'file':'main.py','status':'RAN', 'artifact':b'html'}]
        report = serializable_report(self.profile, [row])
        encoded = json.dumps(report)
        self.assertNotIn('artifact', encoded)
        self.assertEqual(report['students'][0]['completion'], 'NEEDS REVIEW')


class ResultNormalizationTests(unittest.TestCase):
    def test_old_and_fileless_worker_results_remain_displayable(self):
        from grader_core import normalize_execution_results
        result=normalize_execution_results([{'status':'NOT RUN'},{'status':'TIMEOUT','file':None}])
        self.assertTrue(all(e['file']=='' for e in result))
        self.assertEqual(result[0]['status'],'NOT RUN')
        self.assertEqual(result[1]['log'],'')

if __name__ == '__main__': unittest.main()
