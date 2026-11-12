"""``facets:``: the ways a study's results are split, like sex, model or measure.

A facet has a few values. ``{name}`` in a file path stands for the value chosen for
the facet ``name``: on a picker above the views, or, for the one facet with
``compare: true``, each value in turn with its own copy of the views that use it.

This module is a leaf: it reads dataclasses by shape and imports no other page
module, so the sources, the context and the views can all import it.
"""

from __future__ import annotations

import dataclasses
import difflib
import itertools
import re
from typing import TYPE_CHECKING, Any, ClassVar

import streamlit as st

if TYPE_CHECKING:
    from collections.abc import Iterator

PATH_FIELDS = ("path", "names")  # the source and block fields that hold file paths
LABEL_ID = "id"  # `{id}` is the label id in a contents picture path, not a facet
_PLACEHOLDER = re.compile(r"\{([A-Za-z0-9_]+)\}")
_NAME = re.compile(r"[a-z][a-z0-9_]*")
SHOWN_MISSING = 10  # how many missing combinations one message lists


@dataclasses.dataclass(frozen=True)
class Facet:
    """One way the results are split, like sex or model; `model: [m1, m2]` is shorthand for `{values: [m1, m2]}`."""

    values: tuple[
        str, ...
    ]  # the choices, in order; whole numbers like 100 are read as text; `{name}` in a path becomes the one chosen
    compare: bool = False  # draw the views that use it once per value, side by side; one facet at most

    shorthand: ClassVar[str] = "values"
    # `res: [100, 1000]` reads the numbers as text, so they fill `{res}` in a path.
    whole_numbers_as_text: ClassVar[tuple[str, ...]] = ("values",)

    def __post_init__(self) -> None:
        if not self.values:
            raise ValueError("a facet needs at least one value")
        for value in self.values:
            if self.values.count(value) > 1:
                raise ValueError(f"{value!r} is listed twice")


def facet_key(name: str) -> str:
    """The ``st.session_state`` key of the picker of the facet ``name``."""
    return f"vz_facet_{name}"


def label(name: str) -> str:
    """What a facet is called on the page: ``dose_group`` reads ``Dose group``."""
    return name.replace("_", " ").capitalize()


def placeholders(text: str) -> list[str]:
    """The names inside ``{...}`` in ``text``, in order, each once."""
    return list(dict.fromkeys(_PLACEHOLDER.findall(text)))


def fill(text: str, choice: dict[str, str]) -> str:
    """``text`` with each ``{name}`` of ``choice`` replaced by its value; other braces stay."""
    return _PLACEHOLDER.sub(lambda m: choice.get(m.group(1), m.group(0)), text)


def expand(text: str, facets: dict[str, Facet]) -> list[tuple[dict[str, str], str]]:
    """``text`` filled for every combination of the facets it uses, with that choice.

    Combinations go in facet order, then value order. Text that uses no facet is
    returned once with an empty choice.
    """
    used = [name for name in facets if name in placeholders(text)]
    combos = itertools.product(*(facets[name].values for name in used))
    choices = [dict(zip(used, combo, strict=True)) for combo in combos]
    return [(choice, fill(text, choice)) for choice in choices]


def compared(facets: dict[str, Facet]) -> tuple[str, Facet] | None:
    """The facet drawn side by side, if one has ``compare: true``."""
    return next(((name, f) for name, f in facets.items() if f.compare), None)


def defaults(facets: dict[str, Facet]) -> dict[str, str]:
    """Each facet's first value."""
    return {name: facet.values[0] for name, facet in facets.items()}


def _strings(obj: Any, path: str) -> Iterator[tuple[str, str, str]]:
    """Every text in a tree of dataclasses and tuples: ``(YAML path, field name, text)``."""
    if isinstance(obj, str):
        yield path, path.rsplit(".", maxsplit=1)[-1].split("[", maxsplit=1)[0], obj
    elif dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        for field in dataclasses.fields(obj):
            if field.name not in {"type", "kind"}:
                yield from _strings(getattr(obj, field.name), f"{path}.{field.name}")
    elif isinstance(obj, (tuple, list)):
        for i, item in enumerate(obj):
            yield from _strings(item, f"{path}[{i}]")


def source_facets(source: Any) -> set[str]:
    """The names used as ``{name}`` in the file paths of a source, without ``{id}``."""
    used: set[str] = set()
    for field in PATH_FIELDS:
        text = getattr(source, field, None)
        if isinstance(text, str):
            used.update(placeholders(text))
    return used - {LABEL_ID}


def used_by(
    name: str,
    views: dict[str, Any],
    sources: dict[str, Any],
    _seen: frozenset[str] = frozenset(),
) -> frozenset[str]:
    """The facets the view ``name`` shows: those in its paths and in its sources' paths.

    Any text of the view equal to a source or view name counts as using it, whatever
    the field, so a new view type needs no code here. A view that names another
    view, like a panel's ``of``, shows its facets too.
    """
    used: set[str] = set()
    for _, field, text in _strings(views[name], name):
        if field in PATH_FIELDS:
            used.update(placeholders(text))
        if text in sources:
            used |= source_facets(sources[text])
        if text in views and text not in _seen and text != name:
            used |= used_by(text, views, sources, _seen | {name})
    return frozenset(used - {LABEL_ID})


def check(facets: dict[str, Facet], errors: list[str]) -> None:
    """Facet names are plain, none is ``id``, and at most one is side by side."""
    for name in facets:
        if name == LABEL_ID:
            errors.append(
                f"facets.{name}: `{LABEL_ID}` is the label id in picture paths; "
                "give the facet another name"
            )
        elif not _NAME.fullmatch(name):
            fixed = re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_")
            hint = f"; did you mean {fixed!r}?" if _NAME.fullmatch(fixed) else ""
            errors.append(
                f"facets.{name}: a facet name starts with a lowercase letter and "
                f"then has only lowercase letters, digits and _{hint}"
            )
    side = [name for name, facet in facets.items() if facet.compare]
    if len(side) > 1:
        listed = ", ".join(side[:-1]) + f" and {side[-1]}"
        errors.append(
            f"facets: compare is on {listed}; only one facet can be side by side, "
            "so leave compare out of the others to make them pickers"
        )


def _unknown(name: str, facets: dict[str, Facet]) -> str:
    """Why ``{name}`` is not a facet, with the likely fix."""
    if not facets:
        return (
            f"'{{{name}}}' is not a facet; add it under `facets:`, "
            "like `sex: [male, female]`"
        )
    near = difflib.get_close_matches(name, list(facets), n=1)
    if near:
        return f"'{{{name}}}' is not a facet; did you mean '{{{near[0]}}}'?"
    return f"'{{{name}}}' is not a facet; the facets are {', '.join(facets)}"


def check_paths(
    facets: dict[str, Facet],
    sources: dict[str, Any],
    views: dict[str, Any],
    errors: list[str],
) -> None:
    """Every ``{name}`` in a source path is a facet; in a contents picture path, a facet or ``{id}``."""
    for name, source in sources.items():
        for field in PATH_FIELDS:
            text = getattr(source, field, None)
            if not isinstance(text, str):
                continue
            where = f"sources.{name}.{field}"
            for used in placeholders(text):
                if used == LABEL_ID:
                    errors.append(
                        f"{where}: '{{{LABEL_ID}}}' is the label id and is filled "
                        "only in a contents image path"
                    )
                elif used not in facets:
                    errors.append(f"{where}: {_unknown(used, facets)}")
    for name, view in views.items():
        for where, field, text in _strings(view, f"views.{name}"):
            if field not in PATH_FIELDS:
                continue
            errors.extend(
                f"{where}: {_unknown(used, facets)}"
                for used in placeholders(text)
                if used != LABEL_ID and used not in facets
            )


def pickers(facets: dict[str, Facet]) -> dict[str, str]:
    """Draw a picker for each facet that is not side by side and has a choice.

    Returns the value chosen for every facet: the picker's, or the first value for
    a facet without a picker.
    """
    shown = {
        name: facet
        for name, facet in facets.items()
        if not facet.compare and len(facet.values) > 1
    }
    choice = defaults(facets)
    if not shown:
        return choice
    slots = st.columns(len(shown)) if len(shown) > 1 else [st.container()]
    for slot, (name, facet) in zip(slots, shown.items(), strict=True):
        with slot:
            choice[name] = st.radio(
                label(name), list(facet.values), horizontal=True, key=facet_key(name)
            )
    return choice
