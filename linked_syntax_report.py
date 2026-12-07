"""Transfer Canvas-linked syntax checks without copying source or execution results."""

import json
import re


REPORT_TYPE = 'autograder-linked-python-syntax-v1'
STATUSES = {'Parsed successfully', 'Syntax error', 'Unavailable'}
MAX_FILES = 10000


def _syntax_record(result):
    record = {key: result[key] for key in ('file', 'status', 'detail')}
    if 'marimo_line' in result:
        line = result['marimo_line']
        if record['status'] != 'Parsed successfully' or type(line) is not int or line < 0:
            raise ValueError('Linked Python syntax results have an invalid marimo line number.')
        record['marimo_line'] = line
    return record


def make_linked_syntax_report(archive_sha256, rows):
    students = [
        {
            'student': row['student'],
            'files': [_syntax_record(result) for result in row['linked_python_syntax']],
        }
        for row in rows if row.get('linked_python_syntax')
    ]
    return json.dumps(
        {'type': REPORT_TYPE, 'archive_sha256': archive_sha256, 'students': students},
        ensure_ascii=False,
        indent=2,
    ).encode('utf-8')


def read_linked_syntax_report(data, archive_sha256, student_ids):
    report = json.loads(data)
    if not isinstance(report, dict) or report.get('type') != REPORT_TYPE:
        raise ValueError('Choose linked-python-syntax.json from the native AutoGrader app.')
    if report.get('archive_sha256') != archive_sha256:
        raise ValueError('These syntax results belong to a different submissions ZIP.')
    students = report.get('students')
    if not isinstance(students, list):
        raise ValueError('Linked Python syntax results have an invalid student list.')
    known_students = set(student_ids)
    linked_results = {}
    file_count = 0
    for entry in students:
        if not isinstance(entry, dict):
            raise ValueError('Linked Python syntax results have an invalid student record.')
        student = entry.get('student')
        if not isinstance(student, str) or student not in known_students or student in linked_results:
            raise ValueError('Linked Python syntax results include an unknown or duplicate student.')
        files = entry.get('files')
        if not isinstance(files, list) or file_count + len(files) > MAX_FILES:
            raise ValueError('Linked Python syntax results have an invalid file list.')
        file_count += len(files)
        sanitized = []
        for result in files:
            if not isinstance(result, dict):
                raise ValueError('Linked Python syntax results have an invalid file record.')
            filename, status, detail = (result.get(key) for key in ('file', 'status', 'detail'))
            if (
                not isinstance(filename, str) or not filename.lower().endswith('.py')
                or len(filename) > 1024 or re.search(r'[/\\:\x00-\x1f]', filename)
                or not isinstance(status, str) or status not in STATUSES
                or not isinstance(detail, str) or len(detail) > 4096
            ):
                raise ValueError('Linked Python syntax results have an invalid file record.')
            sanitized.append(_syntax_record(result))
        linked_results[student] = sanitized
    return linked_results
