"""Contents blocks. Each module has a ``Model``, a ``check``, a ``to_detail`` (for the
hover popup) and a ``to_streamlit`` (for a panel on the page).

A block with a ``source`` field must read nothing but that table source: the viewer
reuses its popup details until that file (or the names file) changes.

Adding a block means adding a module here and one line below.
"""

from __future__ import annotations

from typing import Any, Union

from vizlish._page.blocks import image, link, rows, values

REGISTRY: dict[str, Any] = {
    "image": image,
    "link": link,
    "rows": rows,
    "values": values,
}

# ponytail: the union is built at import time, so mypy sees it as `Any`.
Block: Any = Union[tuple(m.Model for m in REGISTRY.values())]  # noqa: UP007
