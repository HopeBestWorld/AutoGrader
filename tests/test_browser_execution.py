import tempfile
from pathlib import Path
import unittest
from browser_execution import run_browser_entry, run_browser_with_fallback

class BrowserExecutionTests(unittest.TestCase):
    def test_unbound_generated_argument_is_not_a_placeholder_value(self):
        source='''import marimo
app=marimo.App()
@app.cell
def _(MISSING):
    local_exists=True
    choice='provided book' if local_exists else MISSING
    assert choice=='provided book'
    return
'''
        result=self.run_code(source)
        self.assertIn('RUN SUCCEEDED',result['status'],result['log'])
        self.assertEqual(result['deferred_declared_dependencies'][0]['names'],['MISSING'])
        actual_read=source.replace("local_exists=True","local_exists=False")
        self.assertIn('NameError',self.run_code(actual_read)['log'])
        identity_read=source.replace("choice='provided book' if local_exists else MISSING","choice='provided book' if MISSING is None else 'bad'")
        self.assertIn('NameError',self.run_code(identity_read)['log'])

    def run_code(self,source,mock=False):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'main.py').write_text(source)
            return run_browser_entry(Path(tmp),'main.py',mock)
    def test_plain_python_and_failure(self):
        self.assertEqual(self.run_code('assert 2+2==4')['status'],'BROWSER RUN SUCCEEDED')
        self.assertEqual(self.run_code('raise ValueError("real error")')['status'],'BROWSER EXECUTION ERROR')
    def test_supplied_inputs_first_with_optional_mock_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = root / 'main.py'
            entry.write_text('assert open("book.txt").read()')
            (root / 'book.txt').write_text('Supplied text')
            supplied = run_browser_with_fallback(root, entry.name, allow_mocks=True)
            self.assertEqual(supplied['status'], 'BROWSER RUN SUCCEEDED')
            self.assertFalse(supplied['mock_requested'])

            (root / 'book.txt').unlink()
            blocked = run_browser_with_fallback(root, entry.name)
            self.assertEqual(blocked['exception_type'], 'FileNotFoundError')
            retried = run_browser_with_fallback(root, entry.name, allow_mocks=True)
            self.assertIn('RUN SUCCEEDED', retried['status'], retried['log'])
            self.assertTrue(retried['mock_used'])
            self.assertEqual(retried['original_input_attempt']['exception_type'], 'FileNotFoundError')

            entry.write_text('raise ValueError("real error")')
            failed = run_browser_with_fallback(root, entry.name, allow_mocks=True)
            self.assertFalse(failed['mock_requested'])
            self.assertEqual(failed['exception_type'], 'ValueError')

    def test_actual_cell_dependencies_and_function_bodies(self):
        source='''import marimo
app=marimo.App()
@app.cell
def _(x):
    assert x==42
    return
@app.cell
def _():
    x=42
    return (x,)
if __name__=="__main__":
    app.run()
'''
        result=self.run_code(source)
        self.assertEqual(result['status'],'BROWSER RUN SUCCEEDED',result['log'])
        self.assertEqual(result['cells_executed'],2)
    def test_unknown_ui_not_silently_stubbed(self):
        result=self.run_code('import marimo\napp=marimo.App()\n@app.cell\ndef _():\n    import marimo as mo\n    x=mo.ui.unknown_widget(0,10)\n    return (x,)')
        self.assertEqual(result['status'],'BLOCKED / UNSUPPORTED IN BROWSER')
    def test_missing_data_and_mock_scope(self):
        self.assertEqual(self.run_code('open("absent.txt").read()')['status'],'BLOCKED / UNSUPPORTED IN BROWSER')
        result=self.run_code('assert len(open("absent.txt").read())>100',True)
        self.assertIn('MOCK BROWSER RUN SUCCEEDED',result['status'])
        self.assertIn('ORIGINAL INPUTS UNVERIFIED',result['status'])

    def test_bundled_document_precedes_synthetic_text_and_can_mix_with_missing_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = 'assert open("data/book.txt").read()=="ACTUAL UPLOADED BOOK"\nprint(open("missing.csv").read()[:10])'
            (root/'main.py').write_text(source)
            (root/'book.txt').write_text('ACTUAL UPLOADED BOOK')
            result = run_browser_entry(root, 'main.py', mock=True)
            self.assertIn('RUN SUCCEEDED', result['status'], result['log'])
            self.assertEqual(result['supplied_inputs']['files'][0]['original'], 'book.txt')
            self.assertEqual([m['file'] for m in result['mocks']['manifest']], ['missing.csv'])
            self.assertEqual((root/'main.py').read_text(), source)
            self.assertEqual((root/'book.txt').read_text(), 'ACTUAL UPLOADED BOOK')
            self.assertFalse((root/'data').exists())

    def test_browser_provided_mode_uses_exact_document_without_synthetic_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'main.py').write_text('assert open("data/book.txt").read()=="REAL BOOK"')
            (root/'book.txt').write_text('REAL BOOK')
            result = run_browser_entry(root, 'main.py', mock=False)
            self.assertEqual(result['status'], 'BROWSER RUN SUCCEEDED', result['log'])
            self.assertFalse(result['mock_used'])
            self.assertEqual(result['supplied_inputs']['files'][0]['original'], 'book.txt')
    def test_duplicate_exports_fail(self):
        source='import marimo\napp=marimo.App()\n@app.cell\ndef _():\n    x=1\n    return (x,)\n@app.cell\ndef _():\n    x=2\n    return (x,)'
        self.assertEqual(self.run_code(source)['status'],'BROWSER EXECUTION ERROR')

    def test_setup_and_nested_function_returns_are_not_cell_exports(self):
        source='''import marimo
app=marimo.App()
with app.setup:
    base=40
@app.function
def add(x):
    return x+2
@app.cell
def _(base,add):
    def nested(x):
        return x+1
    assert nested(add(base))==43
    return
'''
        result=self.run_code(source)
        self.assertEqual(result['status'],'BROWSER RUN SUCCEEDED',result['log'])

    def test_bundled_sentiment_helper_is_mocked_not_real(self):
        source='from sentiment_toolkit import load_segments,load_lexicon,score_lexicon\nsegments=load_segments("book.txt")\nlexicon=load_lexicon("data/lex.csv")\nassert len(segments)>0\nassert score_lexicon("happy",lexicon)>0'
        result=self.run_code(source,True)
        self.assertIn('MOCK BROWSER RUN SUCCEEDED',result['status'],result['log'])
        self.assertTrue(any(m['origin']=='BUNDLED MOCK HELPER' for m in result['mocks']['manifest']))

    def test_display_tabs_evaluates_actual_body_without_mocking_computation(self):
        source='import marimo\napp=marimo.App()\n@app.cell\ndef _():\n    import marimo as mo\n    assert 2+2==4\n    tabs=mo.ui.tabs({"one":mo.md("body executed")})\n    return (tabs,)'
        result=self.run_code(source)
        self.assertEqual(result['status'],'BROWSER RUN SUCCEEDED',result['log'])
        self.assertIn('body executed',result['log'])

    def test_slider_runs_declared_default_and_records_scope(self):
        result=self.run_code('import marimo\napp=marimo.App()\n@app.cell\ndef _():\n    import marimo as mo\n    window=mo.ui.slider(1,25,value=8,label="Window")\n    assert window.value==8\n    return (window,)')
        self.assertEqual(result['status'],'BROWSER RUN SUCCEEDED',result['log'])
        self.assertEqual(result['widget_defaults_tested'][0]['value'],8)

    def test_index_error_on_synthetic_data_is_inconclusive(self):
        result=self.run_code('open("book.txt").read()\nraise KeyError(109)',True)
        self.assertEqual(result['failure_kind'],'mock_input_or_code_mismatch')
        self.assertIn('INCONCLUSIVE',result['status'])
        self.assertIn('corpus size',result['action'])

    def test_explicit_passage_index_sizes_mock_corpus_without_editing_code(self):
        result=self.run_code('from sentiment_toolkit import load_segments\nsegments=load_segments("book.txt",words_per_segment=200)\ndef passage_evidence(index):\n    return segments.loc[index,"text"]\nassert passage_evidence(336)',True)
        self.assertIn('MOCK BROWSER RUN SUCCEEDED',result['status'],result['log'])
        self.assertEqual(result['mocks']['sizing']['largest_explicit_passage_index'],336)
        self.assertLessEqual(result['mocks']['sizing']['effective_words'],200000)

    def test_declared_text_choice_defaults_execute_and_are_recorded(self):
        result=self.run_code('import marimo\napp=marimo.App()\n@app.cell\ndef _():\n    import marimo as mo\n    t=mo.ui.text(value="book.txt")\n    d=mo.ui.dropdown(["a","b"],value="b")\n    assert t.value=="book.txt" and d.value=="b"\n    mo.stop(False)\n    return')
        self.assertEqual(result['status'],'BROWSER RUN SUCCEEDED',result['log'])
        self.assertEqual(len(result['widget_defaults_tested']),2)
    def test_true_stop_remains_incomplete(self):
        result=self.run_code('import marimo\napp=marimo.App()\n@app.cell\ndef _():\n    import marimo as mo\n    mo.stop(True)\n    raise RuntimeError("must not pass this cell")\n    return')
        self.assertEqual(result['status'],'BLOCKED / UNSUPPORTED IN BROWSER')
    def test_no_default_choice_is_not_invented(self):
        result=self.run_code('import marimo\napp=marimo.App()\n@app.cell\ndef _():\n    import marimo as mo\n    d=mo.ui.dropdown(["a","b"])\n    return (d,)')
        self.assertEqual(result['status'],'BLOCKED / UNSUPPORTED IN BROWSER')

    def test_explicit_model_mock_executes_original_call_contract_and_records_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            source='''import marimo
app=marimo.App()
@app.cell
def _():
    import marimo as mo
    run=mo.ui.run_button(label="Run language model")
    mo.stop(not run.value)
    from transformers import pipeline
    generate=pipeline("text-generation",model="synthetic-test-model")
    result=generate([{"role":"user","content":"test passage"}],max_new_tokens=5,do_sample=False)
    assert result[0]["generated_text"][-1]["role"]=="assistant"
    assert result[0]["generated_text"][-1]["content"] in ("positive","negative","neutral")
    return
'''
            (p/'main.py').write_text(source)
            result=run_browser_entry(p,'main.py',mock=True,model_apis=True)
            self.assertIn('MOCK BROWSER RUN SUCCEEDED',result['status'],result['log'])
            self.assertTrue(any(m['origin']=='BUNDLED MOCK MODEL API' for m in result['mocks']['manifest']))
            self.assertTrue(result['widget_defaults_tested'][0]['value'])
            self.assertEqual((p/'main.py').read_text(),source)
    def test_model_mock_does_not_hide_an_invalid_api_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'main.py').write_text('from transformers import pipeline\npipeline("text-generation")("wrong request type")')
            result=run_browser_entry(p,'main.py',mock=True,model_apis=True)
            self.assertIn('EXECUTION ERROR',result['status'])
            self.assertIn('TypeError',result['log'])

    def test_mock_model_toggle_does_not_activate_an_unmocked_model_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'main.py').write_text('import marimo\napp=marimo.App()\n@app.cell\ndef _():\n    import marimo as mo\n    run=mo.ui.run_button(label="Run language model")\n    raise RuntimeError("unmocked model call must not run")\n    return')
            r=run_browser_entry(p,'main.py',mock=True,model_apis=True)
            self.assertEqual(r['status'],'BLOCKED / UNSUPPORTED IN BROWSER')
            self.assertNotIn('RuntimeError:',r['log'])

    def test_computation_in_main_guard_is_not_silently_skipped(self):
        r=self.run_code('import marimo\napp=marimo.App()\nif __name__=="__main__":\n    assert False,"must not be silently skipped"\n    app.run()')
        self.assertEqual(r['status'],'BLOCKED / UNSUPPORTED IN BROWSER')
        self.assertIn('cannot be skipped',r['log'])
