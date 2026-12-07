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


def anchor(owner, file_id, name, origin=''):
    return f'<a title="{name}" href="{origin}/users/{owner}/files/{file_id}?verifier=fixture-secret&amp;wrap=1">File</a>'


class CanvasLinkSyntaxTests(unittest.TestCase):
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
        self.assertIn('outside function', by_file['invalid.py']['detail'])
        self.assertEqual(by_file['invalid.py']['status'], 'Syntax error')
        self.assertEqual(by_file['login.py']['status'], 'Unavailable')
        self.assertEqual(by_file['denied.py']['status'], 'Unavailable')
        self.assertEqual(Counter(calls), Counter(
            ('canvas.cornell.edu', f'/files/{index}/download', 'verifier=fixture-secret')
            for index in range(1, 5)
        ))
        self.assertNotIn('fixture-secret', json.dumps(results))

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
