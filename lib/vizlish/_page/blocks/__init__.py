"""Popup blocks. Each module has a ``Model``, a ``check`` and a ``to_detail``.

Adding a block means adding a module here and one line below.
"""

from __future__ import annotations

from typing import Any, Union

from vizlish._page.blocks import image, link, rows

REGISTRY: dict[str, Any] = {"image": image, "link": link, "rows": rows}

# ponytail: the union is built at import time, so mypy sees it as `Any`.
Block: Any = Union[tuple(m.Model for m in REGISTRY.values())]  # noqa: UP007
