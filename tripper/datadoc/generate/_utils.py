"""Help functions shared by the generators."""

import html
import re
from dataclasses import fields
from typing import TYPE_CHECKING

from tripper.datadoc.profile import Keyword

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Sequence
    from typing import Any, Optional

    from tripper.datadoc.profile import Profile


#: The fields shown in overview tables
OVERVIEW_FIELDS = (
    "keyword",
    "description",
    "mapsTo",
    "range",
    "conformance",
    "unit",
)

#: Fields whose values are shown as code
CODE_FIELDS = {
    "keyword",
    "mapsTo",
    "range",
    "unit",
    "sep",
    "pattern",
    "regex",
    "default",
    "choices",
    "iri",
}

#: All fields, in the order of the `Keyword` dataclass
ALL_FIELDS = tuple(f.name for f in fields(Keyword))


def title(profile: "Profile") -> str:
    """Return a title for the profile."""
    metadata = profile.profile_metadata
    return str(metadata.get("title") or metadata.get("iri") or "Profile")


def used_fields(profile: "Profile") -> "list[str]":
    """Return the fields used by any keyword in the profile.

    The fields `keyword`, `description` and `conformance` are always
    included.  The fields are in the order of the `Keyword` dataclass.
    """
    used = {"keyword", "description", "conformance"}
    for hdr in profile.keywords.values():
        used.update(hdr.asdict())
    return [name for name in ALL_FIELDS if name in used]


def field_text(value: "Any") -> str:
    """Return a field value as text."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return " | ".join(str(v) for v in value)
    return str(value)


def html_cell(name: str, value: "Any") -> str:
    """Return a field value as HTML suitable for a table cell.

    Code-like fields are wrapped in `<code>`.  Pipe characters are
    written as character references, so that the result also can be
    used in Markdown tables.
    """
    if isinstance(value, (list, tuple)) and name in CODE_FIELDS:
        text = ", ".join(_code(str(v)) for v in value)
    else:
        text = field_text(value)
        if not text:
            return ""
        text = _code(text) if name in CODE_FIELDS else html.escape(text)
    return text.replace("|", "&#124;").replace("\n", "<br>")


def anchor(name: str, seen: "dict[str, int]") -> str:
    """Return a unique HTML id for the keyword `name`.

    Arguments:
        name: The keyword.
        seen: Dict with already used ids.  Updated by this function.
    """
    slug = re.sub(r"[^a-z0-9]+", "-", name.replace("@", "at-").lower())
    slug = "keyword-" + (slug.strip("-") or "x")
    n = seen.get(slug, 0)
    seen[slug] = n + 1
    return f"{slug}-{n}" if n else slug


def _code(text: str) -> str:
    """Return `text` as escaped HTML code."""
    return f"<code>{html.escape(text)}</code>"


class TripleBuilder:
    """Collects triples with generated blank nodes.

    Arguments:
        prefix: Prefix for the blank node labels.
    """

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix
        self.triples: list[tuple] = []
        self._count = 0

    def bnode(self) -> str:
        """Return a new blank node."""
        self._count += 1
        return f"_:{self.prefix}{self._count}"

    def add(self, s: str, p: str, o: "Any") -> None:
        """Add a triple."""
        self.triples.append((s, p, o))

    def node(self, props: "list[tuple]", s: "Optional[str]" = None) -> str:
        """Add `(predicate, object)` pairs to subject `s` and return it.

        A new blank node is created if `s` is not given.
        """
        s = s or self.bnode()
        for p, o in props:
            self.add(s, p, o)
        return s

    def rdflist(self, items: "Sequence[Any]") -> str:
        """Add an RDF list with `items` and return its head."""
        from tripper.namespace import RDF

        if not items:
            return str(RDF.nil)
        head = node = self.bnode()
        for i, item in enumerate(items):
            self.add(node, RDF.first, item)
            rest = self.bnode() if i < len(items) - 1 else str(RDF.nil)
            self.add(node, RDF.rest, rest)
            node = rest
        return head
