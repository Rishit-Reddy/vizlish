# Vizlish addition (not upstream code): serve files a script registered, so the
# browser can fetch large volumes straight from disk with range requests instead
# of routing them through Python. Used by ``vz.viewer``.

"""Token-guarded file serving for ``vz.viewer``.

A script registers a local file and gets back a URL path containing an
unguessable token. Only registered files are served, so the route cannot be used
to read arbitrary files, and it follows the app's own host, port and CORS rules.

The token is an HMAC of the file's path, size and modification time, keyed by
``server.cookieSecret``. A changed file gets a new URL, so the browser may keep
each URL's response for good and a page reload reads the volumes from its cache.
The secret is random per server process unless set, so a restart changes every
URL; setting ``server.cookieSecret`` keeps them across restarts.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from pathlib import Path
from typing import TYPE_CHECKING, Final, NamedTuple

from streamlit import config
from streamlit.web.server.starlette.starlette_routes import (
    _set_cors_headers,
    _with_base,
)

if TYPE_CHECKING:
    from starlette.requests import Request
    from starlette.responses import Response
    from starlette.routing import BaseRoute

ROUTE_PREFIX: Final = "_stcore/vizlish-files"
_ROUTE: Final = f"{ROUTE_PREFIX}/{{token}}/{{name}}"

# A token names one version of a file, so its response never changes. "private"
# keeps shared proxies from storing study data.
_CACHE_FOREVER: Final = "private, max-age=31536000, immutable"


class _Version(NamedTuple):
    path: Path
    size: int
    mtime_ns: int


_version_by_token: dict[str, _Version] = {}


def _version(path: Path) -> _Version:
    found = path.stat()
    return _Version(path, found.st_size, found.st_mtime_ns)


def _token(version: _Version) -> str:
    secret = str(config.get_option("server.cookieSecret")).encode()
    message = f"{version.path}\0{version.size}\0{version.mtime_ns}".encode()
    digest = hmac.new(secret, message, hashlib.sha256).digest()[:16]
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def register_file(path: str | Path) -> str:
    """Make a local file fetchable by the browser; return ``<token>/<filename>``.

    The same unchanged file gets the same token, so reruns and page reloads see an
    unchanged URL; once the file changes it gets a new one.

    Raises
    ------
    FileNotFoundError
        If ``path`` is not an existing file.
    """
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"No such file: {path}")
    version = _version(resolved)
    token = _token(version)
    _version_by_token[token] = version
    return f"{token}/{resolved.name}"


def _byte_range(text: str, size: int) -> tuple[int, int] | None:
    """``first-last`` (inclusive, as in a Range header) as a slice, or ``None``."""
    first, _, last = text.partition("-")
    if not (first.isdigit() and last.isdigit()):
        return None
    start, end = int(first), int(last) + 1
    return (start, end) if start < end <= size else None


def _read(path: Path, start: int, end: int) -> bytes:
    with path.open("rb") as file:
        file.seek(start)
        return file.read(end - start)


def create_vizlish_file_routes(base_url: str | None) -> list[BaseRoute]:
    """Create the route that serves registered files.

    ``?bytes=first-last`` answers with just those bytes as a whole response. The
    viewer fetches a streamed volume's slabs that way: unlike a Range request, each
    slab then has a URL of its own that the browser keeps in its cache.
    """
    from starlette.responses import FileResponse, PlainTextResponse
    from starlette.responses import Response as BytesResponse
    from starlette.routing import Route

    async def _serve(request: Request) -> Response:
        version = _version_by_token.get(request.path_params["token"])
        path = version.path if version else None
        wanted = request.query_params.get("bytes")
        if (
            path is None
            or path.name != request.path_params["name"]
            or not path.is_file()
        ):
            response: Response = PlainTextResponse("not found", status_code=404)
        elif wanted is not None:
            found = _byte_range(wanted, path.stat().st_size)
            response = (
                BytesResponse(
                    _read(path, *found), media_type="application/octet-stream"
                )
                if found
                else PlainTextResponse("bad byte range", status_code=416)
            )
        else:
            # FileResponse streams from disk and answers Range requests.
            response = FileResponse(path, media_type="application/octet-stream")
        if response.status_code in {200, 206} and path is not None:
            # A file changed since its URL was made is served, but not kept: the
            # next rerun gives it a new URL.
            unchanged = _version(path) == version
            response.headers["Cache-Control"] = (
                _CACHE_FOREVER if unchanged else "no-cache"
            )
        await _set_cors_headers(request, response)
        return response

    return [Route(_with_base(_ROUTE, base_url), _serve, methods=["GET"])]
