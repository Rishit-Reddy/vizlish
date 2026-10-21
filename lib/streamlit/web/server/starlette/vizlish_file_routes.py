# Vizlish addition (not upstream code): serve files a script registered, so the
# browser can fetch large volumes straight from disk with range requests instead
# of routing them through Python. Used by ``vz.viewer``.

"""Token-guarded file serving for ``vz.viewer``.

A script registers a local file and gets back a URL path containing an
unguessable token. Only registered files are served, so the route cannot be used
to read arbitrary files, and it follows the app's own host, port and CORS rules.
"""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import TYPE_CHECKING, Final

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

_path_by_token: dict[str, Path] = {}
_token_by_path: dict[Path, str] = {}


def register_file(path: str | Path) -> str:
    """Make a local file fetchable by the browser; return ``<token>/<filename>``.

    The same file gets the same token for the life of the process, so reruns see
    an unchanged URL.

    Raises
    ------
    FileNotFoundError
        If ``path`` is not an existing file.
    """
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"No such file: {path}")
    token = _token_by_path.setdefault(resolved, secrets.token_urlsafe(16))
    _path_by_token[token] = resolved
    return f"{token}/{resolved.name}"


def create_vizlish_file_routes(base_url: str | None) -> list[BaseRoute]:
    """Create the route that serves registered files."""
    from starlette.responses import FileResponse, PlainTextResponse
    from starlette.routing import Route

    async def _serve(request: Request) -> Response:
        path = _path_by_token.get(request.path_params["token"])
        if (
            path is None
            or path.name != request.path_params["name"]
            or not path.is_file()
        ):
            response: Response = PlainTextResponse("not found", status_code=404)
        else:
            # FileResponse streams from disk and answers Range requests.
            response = FileResponse(path, media_type="application/octet-stream")
            # Revalidate each time: the file may change on disk between runs.
            response.headers["Cache-Control"] = "no-cache"
        await _set_cors_headers(request, response)
        return response

    return [Route(_with_base(_ROUTE, base_url), _serve, methods=["GET"])]
