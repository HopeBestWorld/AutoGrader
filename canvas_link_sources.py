"""Discover and syntax-check Canvas-linked Python sources in either runtime."""

import ast
from html.parser import HTMLParser
from io import BytesIO
from pathlib import PurePosixPath
import re
import tokenize
from urllib.parse import parse_qs, urlencode, urlsplit
from zipfile import ZipFile

from grader_core import (
    CANVAS_TEXT_ENTRY, MAX_MEMBERS, MAX_TEXT, linked_source_evidence, marimo_import_line, profile_digest,
)


FILE_LINK = re.compile(r'/users/(\d+)/files/(\d+)')
MAX_PYTHON_BYTES = 20 * 1024**2


def canvas_origin(address):
    try:
        url = urlsplit(address.strip())
        host = url.hostname or ''
        if (
            url.scheme == 'https' and not url.username and not url.password
            and url.port in (None, 443)
            and (host == 'canvas.cornell.edu' or host.endswith('.instructure.com'))
        ):
            return f'https://{host}'
    except ValueError:
        pass
    raise ValueError('Enter an HTTPS Canvas course or assignment URL on canvas.cornell.edu or instructure.com.')


def allowed_canvas_download(origin, address):
    try:
        target = urlsplit(address)
        host = target.hostname or ''
        return (
            target.scheme == 'https' and not target.username and not target.password
            and target.port in (None, 443)
            and (
                host == urlsplit(origin).hostname
                or host.endswith(('.inscloudgate.net', '.canvas-user-content.com'))
                or re.fullmatch(r'canvas-user-content\.s3(?:[.-][a-z0-9-]+)?\.amazonaws\.com', host) is not None
            )
        )
    except ValueError:
        return False


class CanvasPythonLinks(HTMLParser):
    def __init__(self, origin, student_id):
        super().__init__()
        self.origin = origin
        self.student_id = student_id
        self.files = {}

    def handle_starttag(self, tag, attrs):
        if tag != 'a':
            return
        fields = dict(attrs)
        name = fields.get('title') or ''
        if not name.lower().endswith('.py') or len(name) > 1024 or re.search(r'[/\\:\x00-\x1f]', name):
            return
        try:
            url = urlsplit(fields.get('href') or '')
        except ValueError:
            return
        if url.scheme or url.netloc:
            try:
                link_origin = canvas_origin(url.geturl())
            except ValueError:
                return
            if self.origin and link_origin != self.origin:
                return
        file_link = FILE_LINK.fullmatch(url.path)
        verifiers = parse_qs(url.query).get('verifier', [])
        if not file_link or file_link[1] != self.student_id or len(verifiers) > 1:
            return
        file_id = file_link[2]
        target = {'file': name}
        if self.origin:
            target['url'] = f'{self.origin}/files/{file_id}/download'
            if verifiers:
                target['url'] += '?' + urlencode({'verifier': verifiers[0]})
        self.files.setdefault(file_id, target)


def list_python_links(archive_bytes, origin=None):
    """Discover linked files, adding private download URLs only with a configured origin."""
    origin = canvas_origin(origin) if origin else None
    targets = {}
    with ZipFile(BytesIO(archive_bytes)) as archive:
        members = archive.infolist()
        if len(members) > MAX_MEMBERS:
            raise ValueError('ZIP exceeds the 10,000 entry limit.')
        for member in members:
            if member.is_dir() or member.file_size > MAX_TEXT:
                continue
            path = PurePosixPath(member.filename.replace('\\', '/'))
            if '__MACOSX' in path.parts or any(part.startswith('._') for part in path.parts):
                continue
            match = CANVAS_TEXT_ENTRY.fullmatch(path.name)
            if match:
                student, student_id, _ = match.groups()
                parser = CanvasPythonLinks(origin, student_id)
                parser.feed(archive.read(member).decode('utf-8', errors='replace'))
                parser.close()
                for file_id, target in parser.files.items():
                    key = f'{student}_{student_id}'
                    targets.setdefault((key, file_id), {'student': key, **target})
    return list(targets.values())

def _compile_allowing_marimo_future(tree, filename):
    try:
        compile(tree, filename, 'exec', dont_inherit=True)
    except SyntaxError as exc:
        if 'from __future__' not in (exc.msg or '') or not marimo_import_line(tree):
            raise
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                node.body = [s for s in node.body
                             if not (isinstance(s, ast.ImportFrom) and s.module == '__future__')]
                node.body = node.body or [ast.Pass()]
        ast.fix_missing_locations(tree)
        compile(tree, filename, 'exec', dont_inherit=True)
        
def parse_linked_source(source_bytes, filename, content_type, profile=None):
    content_type = content_type.partition(';')[0].strip().lower()
    if len(source_bytes) > MAX_PYTHON_BYTES:
        return {'file': filename, 'status': 'Unavailable', 'detail': 'The linked Python file exceeds 20 MiB.'}
    head = source_bytes[:4096].lstrip(b'\xef\xbb\xbf \r\n\t').lower()
    if content_type in ('text/html', 'application/xhtml+xml', 'application/json') or head.startswith((b'<!doctype html', b'<html')):
        return {'file': filename, 'status': 'Unavailable', 'detail': 'Canvas returned a web page or an API response. The file may require sign-in.'}
    try:
        tree = ast.parse(source_bytes, filename)
        _compile_allowing_marimo_future(tree, filename)   # was: compile(tree, filename, 'exec', dont_inherit=True)
    except SyntaxError as exc:
        return {'file': filename, 'status': 'Syntax error', 'detail': f'Line {exc.lineno or "unknown"}: {exc.msg}'}
    except (OverflowError, RecursionError, ValueError):
        return {'file': filename, 'status': 'Unavailable', 'detail': 'Python could not compile this file for a syntax check.'}
    result = {'file': filename, 'status': 'Parsed successfully', 'detail': '', 'marimo_line': marimo_import_line(tree)}
    if profile is not None:
        encoding, _ = tokenize.detect_encoding(BytesIO(source_bytes).readline)
        source_text = source_bytes.decode(encoding)
        result['evidence_profile_digest'] = profile_digest(profile)
        result['checklist_evidence'] = linked_source_evidence(source_text, filename, profile, tree)
    return result
