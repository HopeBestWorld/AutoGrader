"""Transfer linked Python syntax results and validate optional checklist excerpts."""

from itertools import islice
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


def _checklist_evidence(evidence, filename):
    clean = {}
    for part, blocks in islice(evidence.items(), 200):
        if not isinstance(blocks, list):
            continue
        matches = []
        for block in blocks[:4]:
            if not isinstance(block, dict) or block.get('file') != filename:
                continue
            line, kind, text, terms = (block.get(key) for key in ('line', 'kind', 'text', 'matched_terms'))
            if (type(line) is not int or line < 1 or kind not in ('code', 'prose')
                    or not isinstance(text, str) or not isinstance(terms, list)):
                continue
            matches.append({
                'file': filename, 'line': line, 'kind': kind, 'text': text[:1200],
                'matched_terms': [term[:200] for term in terms[:60] if isinstance(term, str)],
            })
        if matches:
            clean[part] = matches
    return clean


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


def read_linked_syntax_report(data, archive_sha256, student_ids, evidence_profile_digest=None):
    report = json.loads(data)
    if not isinstance(report, dict) or report.get('type') != REPORT_TYPE:
        raise ValueError('Choose linked-python-syntax.json from the native AutoGrader app.')
    if report.get('archive_sha256') != archive_sha256:
        raise ValueError('These syntax results belong to a different submissions ZIP.')
    allow_evidence = bool(evidence_profile_digest) and report.get('assignment_digest', evidence_profile_digest) == evidence_profile_digest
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
            record = _syntax_record(result)
            evidence = result.get('checklist_evidence')
            if (allow_evidence and status == 'Parsed successfully' and isinstance(evidence, dict)
                    and result.get('evidence_profile_digest') == evidence_profile_digest):
                record['evidence_profile_digest'] = evidence_profile_digest
                record['checklist_evidence'] = _checklist_evidence(evidence, filename)
            sanitized.append(record)
        linked_results[student] = sanitized
    return linked_results
