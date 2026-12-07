import json
import unittest

from linked_syntax_report import make_linked_syntax_report, read_linked_syntax_report


class LinkedSyntaxReportTests(unittest.TestCase):
    def setUp(self):
        self.file = {'file': 'assignment-9.py', 'status': 'Parsed successfully', 'detail': ''}
        self.payload = make_linked_syntax_report('archive-hash', [{
            'student': 'demo_12',
            'linked_python_syntax': [{**self.file, 'source': 'private source'}],
            'execution': [{'status': 'Not run'}],
            'requirements': [{'review': 'Complete'}],
        }])

    def test_round_trip_transfers_only_linked_file_status(self):
        self.assertNotIn(b'private source', self.payload)
        self.assertNotIn(b'execution', self.payload)
        self.assertNotIn(b'requirements', self.payload)
        self.assertEqual(read_linked_syntax_report(self.payload, 'archive-hash', ['demo_12']),
                         {'demo_12': [self.file]})

    def test_requires_matching_zip_and_known_unique_students(self):
        with self.assertRaisesRegex(ValueError, 'different submissions ZIP'):
            read_linked_syntax_report(self.payload, 'other-archive', ['demo_12'])
        with self.assertRaisesRegex(ValueError, 'unknown or duplicate student'):
            read_linked_syntax_report(self.payload, 'archive-hash', ['other_13'])
        duplicate = json.loads(self.payload)
        duplicate['students'] *= 2
        with self.assertRaisesRegex(ValueError, 'unknown or duplicate student'):
            read_linked_syntax_report(json.dumps(duplicate).encode(), 'archive-hash', ['demo_12'])

    def test_rejects_invalid_status_or_filename(self):
        for result in ({**self.file, 'status': 'RAN SUCCESSFULLY'}, {**self.file, 'file': '../assignment-9.py'}):
            payload = json.loads(self.payload)
            payload['students'][0]['files'][0] = result
            with self.assertRaisesRegex(ValueError, 'invalid file record'):
                read_linked_syntax_report(json.dumps(payload).encode(), 'archive-hash', ['demo_12'])
