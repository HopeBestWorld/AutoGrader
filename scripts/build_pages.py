"""Build a static Stlite site from an explicit allowlist; never bundle submissions."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_FILES = ('app.py', 'browser_execution.py', 'browser_setup.py', 'browser_resources.py', 'canvas_link_sources.py', 'execution_summary.py', 'execution_diagnostics.py', 'native_followup.py', 'notebook_worker.py', 'report_exports.py', 'linked_syntax_report.py', 'grader_core.py', 'prerequisites.py', 'mock_inputs.py',
             'mock_helpers/sentiment_toolkit.py', 'mock_helpers/transformers.py', 'mock_helpers/readability_tools.py',
             'mock_helpers/_readability_nlp.py', 'mock_helpers/spacy.py', 'mock_helpers/en_core_web_sm.py',
             'mock_helpers/wordfreq.py', 'mock_helpers/textstat.py', 'assignments/assignment-7.json', 'assignments/assignment-8.json')


def build(output):
    output = Path(output)
    if output.resolve() == ROOT or ROOT.is_relative_to(output.resolve()):
        raise ValueError('Choose a generated output directory, not the checkout or its parent')
    output.mkdir(parents=True, exist_ok=True)
    files = {name: (ROOT / name).read_text(encoding='utf-8') for name in APP_FILES}
    bundle = {'entrypoint': 'app.py', 'files': files, 'requirements': ['pypdf==6.21.2', 'beautifulsoup4==4.15.0'],
              'streamlitConfig': {'browser.gatherUsageStats': False}}
    content = json.dumps(bundle, ensure_ascii=False).encode('utf-8')
    digest = hashlib.sha256(content + (ROOT/'web/runner.js').read_bytes() + (ROOT/'web/runner-worker.js').read_bytes() + (ROOT/'web/worker-client.mjs').read_bytes()).hexdigest()[:16]
    bundle_name = f'app-bundle-{digest}.json'
    (output / bundle_name).write_bytes(content)
    html = (ROOT / 'web/index.html').read_text().replace('__APP_BUNDLE__', bundle_name).replace('__BUILD_ID__', digest)
    (output / 'index.html').write_text(html)
    for asset in ('runner.js','runner-worker.js','worker-client.mjs'):
        (output/asset).write_text((ROOT/'web'/asset).read_text())
    (output / '.nojekyll').touch()
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default=str(ROOT/'dist'))
    print(build(parser.parse_args().output))
