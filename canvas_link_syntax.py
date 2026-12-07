"""Download Canvas-linked Python files for the native syntax checker."""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener

from canvas_link_sources import (
    MAX_PYTHON_BYTES, allowed_canvas_download, canvas_origin, list_python_links, parse_linked_source,
)


class CanvasFileRedirects(HTTPRedirectHandler):
    def __init__(self, origin):
        self.origin = origin

    def redirect_request(self, request, response, code, message, headers, new_url):
        if not allowed_canvas_download(self.origin, new_url):
            raise ValueError('Canvas redirected to an unsupported download host.')
        return super().redirect_request(request, response, code, message, headers, new_url)


def check_linked_file(origin, file, profile=None):
    name, url = file['file'], file['url']
    try:
        opener = build_opener(CanvasFileRedirects(origin))
        with opener.open(url, timeout=12) as response:
            content_type = response.headers.get_content_type()
            source = response.read(MAX_PYTHON_BYTES + 1)
    except HTTPError as exc:
        exc.close()
        return {'file': name, 'status': 'Unavailable', 'detail': f'Canvas download returned HTTP {exc.code}.'}
    except ValueError:
        return {'file': name, 'status': 'Unavailable', 'detail': 'Canvas redirected to an unsupported download address.'}
    except (OSError, HTTPException):
        return {'file': name, 'status': 'Unavailable', 'detail': 'The network could not reach Canvas or its file host.'}
    return parse_linked_source(source, name, content_type, profile)


def check_canvas_link_syntax(archive_bytes, canvas_url, profile=None):
    """Return syntax results and optional checklist excerpts without retaining the downloads."""
    origin = canvas_origin(canvas_url)
    targets = list_python_links(archive_bytes, origin)
    results = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for file, result in zip(targets, pool.map(lambda file: check_linked_file(origin, file, profile), targets)):
            results.setdefault(file['student'], []).append(result)
    return results
