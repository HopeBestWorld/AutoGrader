"""Check Python files referenced by Canvas text exports without executing them."""

from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from http.client import HTTPException
from io import BytesIO
from pathlib import PurePosixPath
import re
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from zipfile import ZipFile

from grader_core import CANVAS_TEXT_ENTRY, MAX_MEMBERS, MAX_TEXT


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
        if not name.lower().endswith('.py') or re.search(r'[/\\:\x00-\x1f]', name):
            return
        try:
            url = urlsplit(fields.get('href') or '')
        except ValueError:
            return
        if (url.scheme or url.netloc) and f'{url.scheme}://{url.netloc}' != self.origin:
            return
        file_link = FILE_LINK.fullmatch(url.path)
        verifiers = parse_qs(url.query).get('verifier', [])
        if not file_link or file_link[1] != self.student_id or len(verifiers) != 1:
            return
        file_id = file_link[2]
        query = urlencode({'verifier': verifiers[0]})
        self.files.setdefault(file_id, (name, f'{self.origin}/files/{file_id}/download?{query}'))


class CanvasFileRedirects(HTTPRedirectHandler):
    def __init__(self, origin):
        self.canvas_host = urlsplit(origin).hostname

    def redirect_request(self, request, response, code, message, headers, new_url):
        target = urlsplit(new_url)
        host = target.hostname or ''
        if (
            target.scheme != 'https' or target.username or target.password
            or target.port not in (None, 443)
            or not (
                host == self.canvas_host
                or host.endswith(('.inscloudgate.net', '.canvas-user-content.com'))
                or re.fullmatch(r'canvas-user-content\.s3(?:[.-][a-z0-9-]+)?\.amazonaws\.com', host)
            )
        ):
            raise ValueError('Canvas redirected to an unsupported download host.')
        return super().redirect_request(request, response, code, message, headers, new_url)


def check_linked_file(origin, file):
    name, url = file
    try:
        opener = build_opener(CanvasFileRedirects(origin))
        with opener.open(url, timeout=12) as response:
            if response.headers.get_content_type() in ('text/html', 'application/xhtml+xml'):
                return {'file': name, 'status': 'Unavailable', 'detail': 'Canvas returned a web page. The file may require sign-in.'}
            source = response.read(MAX_PYTHON_BYTES + 1)
    except HTTPError as exc:
        exc.close()
        return {'file': name, 'status': 'Unavailable', 'detail': f'Canvas download returned HTTP {exc.code}.'}
    except ValueError:
        return {'file': name, 'status': 'Unavailable', 'detail': 'Canvas redirected to an unsupported download address.'}
    except (OSError, HTTPException):
        return {'file': name, 'status': 'Unavailable', 'detail': 'The network could not reach Canvas or its file host.'}
    if len(source) > MAX_PYTHON_BYTES:
        return {'file': name, 'status': 'Unavailable', 'detail': 'The linked Python file exceeds 20 MiB.'}
    if source[:4096].lstrip(b'\xef\xbb\xbf \r\n\t').lower().startswith((b'<!doctype html', b'<html')):
        return {'file': name, 'status': 'Unavailable', 'detail': 'Canvas returned a web page. The file may require sign-in.'}
    try:
        compile(source, name, 'exec', dont_inherit=True)
    except SyntaxError as exc:
        return {'file': name, 'status': 'Syntax error', 'detail': f'Line {exc.lineno or "unknown"}: {exc.msg}'}
    except (OverflowError, RecursionError, ValueError):
        return {'file': name, 'status': 'Unavailable', 'detail': 'Python could not compile this file for a syntax check.'}
    return {'file': name, 'status': 'Parsed successfully', 'detail': ''}


def check_canvas_link_syntax(archive_bytes, canvas_url):
    """Return sanitized syntax results by student. Source and verifier URLs are transient."""
    origin = canvas_origin(canvas_url)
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
                for file_id, file in parser.files.items():
                    targets.setdefault((f'{student}_{student_id}', file_id), file)
    results = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for (student, _), result in zip(targets, pool.map(lambda file: check_linked_file(origin, file), targets.values())):
            results.setdefault(student, []).append(result)
    return results
