from collections import Counter
from email.message import Message
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request
from zipfile import ZipFile

from canvas_link_syntax import CanvasFileRedirects, check_canvas_link_syntax
from canvas_link_sources import list_python_links, parse_linked_source
from grader_core import profile_digest, validate_profile
from linked_syntax_report import REPORT_TYPE, make_linked_syntax_report, read_linked_syntax_report


def anchor(owner, file_id, name, origin=''):
    return f'<a title="{name}" href="{origin}/users/{owner}/files/{file_id}?verifier=fixture-secret&amp;wrap=1">File</a>'


class CanvasLinkSyntaxTests(unittest.TestCase):
    def test_discovers_names_without_a_canvas_address_or_private_urls(self):
        archive = BytesIO()
        original_link = anchor(12, 1, 'relative.py')
        absolute_link = anchor(12, 2, 'absolute.py', 'https://canvas.cornell.edu')
        unsigned_link = '<a title="unsigned.py" href="/users/12/files/3">File</a>'
        with ZipFile(archive, 'w') as bundle:
            bundle.writestr('student_12_text.html', original_link * 2 + absolute_link + unsigned_link)
        targets = list_python_links(archive.getvalue())
        self.assertEqual(targets, [{'student': 'student_12', 'file': name}
                                  for name in ('relative.py', 'absolute.py', 'unsigned.py')])
        self.assertNotIn('fixture-secret', json.dumps(targets))
        configured = list_python_links(archive.getvalue(), 'https://course.instructure.com')
        self.assertEqual([target['file'] for target in configured], ['relative.py', 'unsigned.py'])
        self.assertEqual(configured[1]['url'], 'https://course.instructure.com/files/3/download')

    def test_checks_canvas_links_by_student_without_running_or_exposing_source(self):
        archive = BytesIO()
        with ZipFile(archive, 'w') as bundle:
            bundle.writestr('student_LATE_12_text.html', ''.join([
                anchor(12, 1, 'valid.py') * 2,
                anchor(12, 2, 'invalid.py'),
                anchor(12, 3, 'login.py'),
                anchor(12, 4, 'denied.py'),
                anchor(12, 5, 'ratings.csv'),
                anchor(13, 6, 'other_student.py'),
                anchor(12, 7, '../sentinel.py'),
                anchor(12, 8, 'external.py', 'https://other.example'),
            ]))
            bundle.writestr('unknown_12_page.html', anchor(12, 9, 'unknown.py'))
        calls = []

        def open_file(url, timeout):
            target = urlsplit(url)
            calls.append((target.hostname, target.path, target.query))
            file_id = target.path.split('/')[2]
            if file_id == '4':
                raise HTTPError(url, 403, 'Forbidden', {}, None)
            payload = {
                '1': b'raise AssertionError("synthetic code must never run")',
                '2': b'return 1',
                '3': b'<!DOCTYPE html><html>sign in</html>',
            }[file_id]
            response = BytesIO(payload)
            response.headers = Message()
            response.headers['Content-Type'] = 'application/octet-stream'
            return response

        with patch('canvas_link_syntax.build_opener') as opener:
            opener.return_value.open.side_effect = open_file
            results = check_canvas_link_syntax(archive.getvalue(), 'https://canvas.cornell.edu/courses/1?unused=private')
        self.assertEqual(set(results), {'student_12'})
        by_file = {item['file']: item for item in results['student_12']}
        self.assertEqual(by_file['valid.py']['status'], 'Parsed successfully')
        self.assertEqual(by_file['valid.py']['marimo_line'], 0)
        self.assertIn('outside function', by_file['invalid.py']['detail'])
        self.assertEqual(by_file['invalid.py']['status'], 'Syntax error')
        self.assertNotIn('marimo_line', by_file['invalid.py'])
        self.assertEqual(by_file['login.py']['status'], 'Unavailable')
        self.assertEqual(by_file['denied.py']['status'], 'Unavailable')
        self.assertEqual(Counter(calls), Counter(
            ('canvas.cornell.edu', f'/files/{index}/download', 'verifier=fixture-secret')
            for index in range(1, 5)
        ))
        self.assertNotIn('fixture-secret', json.dumps(results))

    def test_transfers_marimo_location_without_linked_source_or_legacy_changes(self):
        source = b'# Setup\nimport marimo as mo\nraise AssertionError("must never run")\n'
        notebook = parse_linked_source(source, 'linked.py', 'text/x-python')
        self.assertEqual(notebook, {'file': 'linked.py', 'status': 'Parsed successfully', 'detail': '', 'marimo_line': 2})
        plain = parse_linked_source(b'print(42)', 'plain.py', 'text/x-python')
        self.assertEqual(plain['marimo_line'], 0)
        legacy = {'file': 'legacy.py', 'status': 'Parsed successfully', 'detail': ''}
        rows = [{'student': 'student_12', 'linked_python_syntax': [
            {**notebook, 'source': 'must not persist'}, plain, legacy,
        ]}]
        payload = make_linked_syntax_report('archive', rows)
        self.assertNotIn(b'must not persist', payload)
        self.assertEqual(read_linked_syntax_report(payload, 'archive', ['student_12']),
                         {'student_12': [notebook, plain, legacy]})
        for invalid in (-1, True, '2'):
            report = json.loads(payload)
            report['students'][0]['files'][0]['marimo_line'] = invalid
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'invalid marimo line'):
                read_linked_syntax_report(json.dumps(report), 'archive', ['student_12'])

    def test_linked_check_extracts_and_transfers_profile_bound_excerpts(self):
        profile = validate_profile({'title': 'Fixture', 'requirements': [
            {'id': 'score', 'title': 'Score', 'evidence_types': ['code'], 'keywords': ['café_score']},
        ]})
        digest = profile_digest(profile)
        archive = BytesIO()
        with ZipFile(archive, 'w') as bundle:
            bundle.writestr('student_12_text.html', anchor(12, 1, 'linked.py'))
        response = BytesIO('# coding: latin-1\ncafé_score = 3\nraise AssertionError("must never run")\n'.encode('latin-1'))
        response.headers = Message()
        response.headers['Content-Type'] = 'text/x-python'
        with patch('canvas_link_syntax.build_opener') as opener:
            opener.return_value.open.return_value = response
            checked, = check_canvas_link_syntax(archive.getvalue(), 'https://canvas.cornell.edu', profile)['student_12']
        self.assertEqual(checked['evidence_profile_digest'], digest)
        excerpt, = checked['checklist_evidence']['score']
        self.assertEqual(excerpt['text'], 'café_score = 3')
        self.assertEqual((excerpt['file'], excerpt['line']), ('linked.py', 2))

        manual = make_linked_syntax_report('archive', [{'student': 'student_12', 'linked_python_syntax': [checked]}])
        self.assertNotIn(b'checklist_evidence', manual)
        self.assertNotIn(b'evidence_profile_digest', manual)
        wire = {'type': REPORT_TYPE, 'archive_sha256': 'archive', 'assignment_digest': digest, 'students': [
            {'student': 'student_12', 'files': [{**checked, 'checklist_evidence': {'score': [
                {**excerpt, 'url': 'private-url', 'source': 'must not persist'},
                {**excerpt, 'file': 'different.py'},
            ]}}]},
        ]}
        payload = json.dumps(wire)
        result = read_linked_syntax_report(payload, 'archive', ['student_12'], evidence_profile_digest=digest)
        self.assertEqual(result, {'student_12': [checked]})
        for different_digest in (None, 'another-profile'):
            result = read_linked_syntax_report(payload, 'archive', ['student_12'], evidence_profile_digest=different_digest)
            self.assertNotIn('checklist_evidence', result['student_12'][0])
        wire['assignment_digest'] = 'another-profile'
        result = read_linked_syntax_report(json.dumps(wire), 'archive', ['student_12'], evidence_profile_digest=digest)
        self.assertNotIn('checklist_evidence', result['student_12'][0])
        wire['assignment_digest'] = digest
        wire['students'][0]['files'][0]['evidence_profile_digest'] = 'another-profile'
        result = read_linked_syntax_report(json.dumps(wire), 'archive', ['student_12'], evidence_profile_digest=digest)
        self.assertNotIn('checklist_evidence', result['student_12'][0])

    def test_rejects_untrusted_origins_and_redirects(self):
        for address in ('http://canvas.cornell.edu', 'https://canvas.cornell.edu.other.example',
                        'https://canvas.cornell.edu:444', 'https://secret@canvas.cornell.edu',
                        'https://127.0.0.1'):
            with self.subTest(address=address), self.assertRaises(ValueError):
                check_canvas_link_syntax(b'', address)
        handler = CanvasFileRedirects('https://canvas.cornell.edu')
        request = Request('https://canvas.cornell.edu/files/1/download')
        with self.assertRaises(ValueError):
            handler.redirect_request(request, None, 302, 'Found', {}, 'https://unsupported.example/file')
        redirect = handler.redirect_request(request, None, 302, 'Found', {}, 'https://files.inscloudgate.net/file')
        self.assertEqual(redirect.host, 'files.inscloudgate.net')
