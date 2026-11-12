"""Page views. Each module has a ``Model`` (with ``type``), a ``check`` and a ``render``.

Adding a view means adding a module here and one line below.
"""

from __future__ import annotations

from typing import Any, Union

from vizlish._page.views import forest, line, panel, viewer

REGISTRY: dict[str, Any] = {
    "viewer": viewer,
    "panel": panel,
    "forest": forest,
    "line": line,
}

# ponytail: the union is built at import time, so mypy sees it as `Any`.
View: Any = Union[tuple(m.Model for m in REGISTRY.values())]  # noqa: UP007
