"""The structure of a profile.

The *structure* defines the types of documented resources (the *nodes*)
and how they relate to each other.  It is given as a list of statements
with a subject, a predicate, an optional object and options.  See
https://emmc-asbl.github.io/tripper/latest/datadoc/profiles/#structure
for details.

For example, the following statements describe datasets with a
title and a distribution, where the distribution is a blank node with
a mandatory download URL:

```python
>>> from tripper.datadoc.structure import Structure
>>> structure = Structure([
...     {"subject": "datasets", "predicate": "a", "object": "dcat:Dataset"},
...     {"subject": "datasets", "predicate": "title"},
...     {"subject": "datasets", "predicate": "distribution",
...      "object": "_:distribution"},
...     {"subject": "_:distribution", "predicate": "downloadURL"},
... ])
>>> structure.headers("datasets")
{'title': 'mandatory', 'distribution.downloadURL': 'mandatory'}

```
"""

# pylint: disable=too-many-branches
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from tripper.datadoc.errors import NoSuchHeaderError, ProfileError

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Iterable, Sequence
    from typing import Any, Optional, Union

    from tripper.datadoc.profile import Profile


#: Predicate relating a node to its class.
TYPE_PREDICATE = "a"

#: Predicate relating a class node to its parent class.
SUBCLASS_PREDICATE = "subClassOf"

#: Columns of the structure table.
STRUCTURE_COLUMNS = ("subject", "predicate", "object", "options")

#: Options of a statement and their default values.
STRUCTURE_OPTIONS = {"conformance": "mandatory", "shared": False}

#: Node kinds.
NODE_KINDS = ("individual", "class", "bnode")

#: Prefix of blank node labels.
BNODE_PREFIX = "_:"

#: Configuration of the Mermaid diagrams (YAML frontmatter).
MERMAID_CONFIG = """\
---
config:
  theme: base
  themeCSS: ".indv .nodeLabel, .indv .nodeLabel p {color: #ffffff !important;}"
  themeVariables:
    edgeLabelBackground: white
  darkMode: false
---"""

#: Mermaid class definitions for the node types.
MERMAID_CLASSDEFS = {
    "cls": "fill:#E6B800,stroke:#997a00",
    "indv": "fill:#9467bd,stroke:#6f3e6b,color:#ffffff",
    "bnode": "fill:#f8f8f8,stroke:#c0c0c0",
    "sharedIndv": "fill:#E4D4F2,stroke:#9467bd",
}

_CONFORMANCE_VALUES = ("mandatory", "recommended", "optional")
_CONFORMANCE_LEVEL = {"optional": 0, "recommended": 1, "mandatory": 2}
_SPECIAL_PREDICATES = (TYPE_PREDICATE, SUBCLASS_PREDICATE)
_LABEL_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
_MERMAID_SPECIAL = set('[](){}<>|"')


@dataclass
class Statement:
    """A statement (row) in a structure.

    Attributes:
        subject: Node label of the subject.  Blank nodes are prefixed
            with `_:`.
        predicate: A keyword, `a` or `subClassOf`.
        object: Node label, blank node or class IRI.  None for data and
            annotation properties.
        conformance: "mandatory", "recommended" or "optional".
        shared: Whether the subject is a shared resource.  Only given on
            `a` statements.
    """

    subject: str
    predicate: str
    object: "Optional[str]" = None
    conformance: str = "mandatory"
    shared: bool = False

    @property
    def options(self) -> str:
        """The options as a string, as in the options column."""
        return "&".join(
            f"{k}={str(v).lower() if isinstance(v, bool) else v}"
            for k, v in self._options().items()
        )

    def _options(self) -> dict:
        """Return a dict with the options that differ from the default."""
        return {
            key: getattr(self, key)
            for key, default in STRUCTURE_OPTIONS.items()
            if getattr(self, key) != default
        }

    def asdict(self) -> dict:
        """Return the statement as a dict, as in the JSON representation."""
        d = {"subject": self.subject, "predicate": self.predicate}
        if self.object is not None:
            d["object"] = self.object
        d.update(self._options())
        return d


@dataclass
class Node:
    """A node in a structure.

    Attributes:
        label: The node label.  Blank nodes are prefixed with `_:`.
        kind: "individual", "class" or "bnode".
        type: The class of individuals and blank nodes (object of the
            `a` statement) or the parent class of classes (object of
            the `subClassOf` statement).  Either a class IRI or the
            label of a class node.
        shared: Whether the node is a shared resource.
        properties: The statements with this node as subject, except
            the `a` and `subClassOf` statements.
    """

    label: str
    kind: str
    type: "Optional[str]" = None
    shared: bool = False
    properties: "list[Statement]" = field(default_factory=list)

    @property
    def is_bnode(self) -> bool:
        """Whether the node is a blank node."""
        return self.kind == "bnode"


class Structure:
    """The structure of a profile.

    Arguments:
        statements: Sequence of `Statement` objects or dicts.  The dicts
            have the keys `subject`, `predicate`, `object` (optional)
            and the options (`conformance` and `shared`) as additional
            keys, or as a string with the key `options`, e.g.
            `"conformance=recommended"`, as in the options column of the
            structure table.

        errors: If given, errors from parsing the statements are
            appended to this list instead of being raised.  Statements
            that cannot be parsed are left out.

    Raises:
        ProfileError: If a statement cannot be parsed and `errors` is
            not given.  All errors are listed.  Call `check()` to check
            the structure against a profile.
    """

    def __init__(
        self,
        statements: "Iterable[Union[Statement, dict]]" = (),
        errors: "Optional[list[str]]" = None,
    ) -> None:
        own_errors = errors is None
        errors = [] if errors is None else errors
        self.statements: list[Statement] = []
        for i, st in enumerate(statements):
            row = i + 2  # row 1 is the column names in the table
            if not isinstance(st, Statement):
                st = _parse_statement(st, f"structure row {row}", errors)
            if st is not None:
                self.statements.append(st)
        if own_errors and errors:
            raise ProfileError(
                "Invalid structure:\n" + "\n".join(f"  - {e}" for e in errors)
            )
        self.nodes = self._get_nodes()

    def __repr__(self) -> str:
        return (
            f"<Structure with {len(self.nodes)} nodes and "
            f"{len(self.statements)} statements>"
        )

    def __len__(self) -> int:
        return len(self.statements)

    def _get_nodes(self) -> "dict[str, Node]":
        """Return a dict mapping node labels to nodes.

        Non-blank nodes come first, in order of appearance as subject,
        followed by the blank nodes in order of first appearance (as
        subject or object).  Blank nodes that only appear as objects are
        included as empty blank nodes.
        """
        nodes: dict[str, Node] = {}
        bnodes: dict[str, Node] = {}
        for st in self.statements:
            for label in (st.subject, st.object):
                if label and label.startswith(BNODE_PREFIX):
                    bnodes.setdefault(label, Node(label, "bnode"))
            if st.subject.startswith(BNODE_PREFIX):
                node = bnodes.setdefault(st.subject, Node(st.subject, "bnode"))
            else:
                node = nodes.setdefault(
                    st.subject, Node(st.subject, "individual")
                )
            if st.predicate == TYPE_PREDICATE:
                node.type = node.type or st.object
                node.shared = node.shared or st.shared
            elif st.predicate == SUBCLASS_PREDICATE:
                if not node.is_bnode:
                    node.kind = "class"
                node.type = node.type or st.object
            else:
                node.properties.append(st)
        nodes.update(bnodes)
        return nodes

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    @classmethod
    def from_rows(cls, rows: "Iterable[Sequence[Any]]") -> "Structure":
        """Create a structure from table rows, with the column names in
        the first non-empty row."""
        from tripper.datadoc.profile import _read_rows

        return cls(_read_rows(rows))

    def asdicts(self) -> "list[dict]":
        """Return the structure as a list of dicts (JSON representation)."""
        return [st.asdict() for st in self.statements]

    def table(self) -> "list[list[str]]":
        """Return the structure as table rows, with the column names in
        the first row."""
        return [
            list(STRUCTURE_COLUMNS),
            *(
                [st.subject, st.predicate, st.object or "", st.options]
                for st in self.statements
            ),
        ]

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def node(self, label: str) -> Node:
        """Return the node with the given label.

        Raises:
            KeyError: If there is no node with this label.
        """
        if label not in self.nodes:
            raise KeyError(f"no node '{label}' in the structure")
        return self.nodes[label]

    def template_nodes(self) -> "list[str]":
        """Return the labels of the nodes that are documented in their
        own tables, i.e. all nodes except blank nodes and shared
        resources."""
        return [
            label
            for label, node in self.nodes.items()
            if not node.is_bnode and not node.shared
        ]

    def class_iri(self, label: str) -> "Optional[str]":
        """Return the class (as written in the structure) of the
        resources of node `label`.

        For individuals and blank nodes, it is the object of the `a`
        statement.  For classes, it is the parent class.  If this is
        the label of a class node, its parent class is returned
        (recursively).  None is returned if the node has no class.
        """
        seen = set()
        node = self.nodes.get(label)
        cls = node.type if node else None
        while cls in self.nodes and cls not in seen:
            seen.add(cls)
            cls = self.nodes[cls].type
        return None if cls in self.nodes else cls

    def expected(self, label: str) -> "dict[tuple, str]":
        """Return the expected properties of the resources of a node.

        Properties of blank nodes with properties are included as nested
        paths, e.g. `("distribution", "downloadURL")` for the datasets in
        the measurement example.

        Returns:
            Dict mapping property paths to conformance.  A property that
            appears in several statements gets the highest conformance.
            The conformance of nested properties applies only if the
            blank node exists.
        """
        result: dict[tuple, str] = {}

        def add(path: tuple, conformance: str) -> None:
            old = result.get(path, "optional")
            if _CONFORMANCE_LEVEL[conformance] >= _CONFORMANCE_LEVEL[old]:
                result[path] = conformance

        def visit(lbl: str, prefix: tuple, seen: tuple) -> None:
            for st in self.nodes[lbl].properties:
                path = prefix + (st.predicate,)
                add(path, st.conformance)
                obj = self.nodes.get(st.object or "")
                if obj and obj.is_bnode and st.object not in seen:
                    visit(st.object, path, seen + (st.object,))  # type: ignore

        visit(self.node(label).label, (), (label,))
        return result

    def nested_classes(self, label: str) -> "dict[tuple, str]":
        """Return a dict mapping paths of blank nodes related to node
        `label` to their class IRI (as written in the structure)."""
        result: dict[tuple, str] = {}

        def visit(lbl: str, prefix: tuple, seen: tuple) -> None:
            for st in self.nodes[lbl].properties:
                obj = self.nodes.get(st.object or "")
                if obj and obj.is_bnode and st.object not in seen:
                    path = prefix + (st.predicate,)
                    cls = self.class_iri(obj.label)
                    if cls and obj.type not in self.nodes:
                        result.setdefault(path, cls)
                    visit(obj.label, path, seen + (obj.label,))

        visit(self.node(label).label, (), (label,))
        return result

    def headers(self, label: str) -> "dict[str, str]":
        """Return the headers of a documentation table for node `label`.

        Blank nodes with properties are included as nested headers,
        e.g. `distribution.downloadURL`.  Blank nodes without properties
        are included as ordinary headers.

        Returns:
            Dict mapping the headers to their conformance.  The
            conformance of a nested header is the lowest conformance
            along its path.
        """
        result: dict[str, str] = {}

        def lowest(a: str, b: str) -> str:
            return min(a, b, key=_CONFORMANCE_LEVEL.__getitem__)

        def add(header: str, conformance: str) -> None:
            old = result.get(header, "optional")
            if _CONFORMANCE_LEVEL[conformance] >= _CONFORMANCE_LEVEL[old]:
                result[header] = conformance

        def visit(lbl: str, prefix: str, level: str, seen: tuple) -> None:
            for st in self.nodes[lbl].properties:
                name = f"{prefix}{st.predicate}"
                conformance = lowest(level, st.conformance)
                obj = self.nodes.get(st.object or "")
                if (
                    obj
                    and obj.is_bnode
                    and obj.properties
                    and st.object not in seen
                ):
                    visit(obj.label, f"{name}.", conformance, seen + (lbl,))
                else:
                    add(name, conformance)

        visit(self.node(label).label, "", "mandatory", ())
        return result

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def check(self, profile: "Optional[Profile]" = None) -> "list[str]":
        """Check the structure and return a list of error messages.

        Arguments:
            profile: If given, the predicates are checked against its
                keywords and the prefixes of the class IRIs against its
                prefixes.
        """
        errors = []
        typed: dict[str, int] = {}  # number of `a`/`subClassOf` rows
        seen: set = set()
        for i, st in enumerate(self.statements):
            where = f"structure row {i + 2}"
            for msg in self._check_statement(st, profile):
                errors.append(f"{where}: {msg}")
            key = (st.subject, st.predicate, st.object)
            if key in seen:
                errors.append(f"{where}: duplicated statement")
            seen.add(key)
            if st.predicate in _SPECIAL_PREDICATES:
                typed[st.subject] = typed.get(st.subject, 0) + 1

        for label, node in self.nodes.items():
            n = typed.get(label, 0)
            if n > 1:
                errors.append(
                    f"structure: node '{label}' has more than one `a` or "
                    "`subClassOf` statement"
                )
            elif n == 0 and not node.is_bnode:
                errors.append(
                    f"structure: node '{label}' has no `a` or `subClassOf` "
                    "statement.  Individuals need an `a` statement and "
                    "classes a `subClassOf` statement"
                )
        for label, node in self.nodes.items():
            if node.kind == "class" and self.class_iri(label) is None:
                errors.append(
                    f"structure: class node '{label}' is part of a cycle of "
                    "class nodes"
                )
        errors.extend(self._check_cycles())
        return errors

    def _check_statement(
        self, st: Statement, profile: "Optional[Profile]"
    ) -> "list[str]":
        """Return a list of error messages for statement `st`."""
        errors = []
        subject = st.subject
        is_bnode = subject.startswith(BNODE_PREFIX)
        if not _is_label(subject):
            errors.append(f"invalid node label '{subject}'")

        if st.shared and st.predicate != TYPE_PREDICATE:
            errors.append("`shared` is only allowed on `a` statements")
        if st.shared and is_bnode:
            errors.append("a blank node cannot be shared")

        if st.predicate in _SPECIAL_PREDICATES:
            if st.conformance != "mandatory":
                errors.append(
                    f"`conformance` is not allowed on `{st.predicate}` "
                    "statements"
                )
            if not st.object:
                errors.append(f"missing object of `{st.predicate}`")
                return errors
            if st.predicate == SUBCLASS_PREDICATE and is_bnode:
                errors.append("a blank node cannot be a class")
            obj = self.nodes.get(st.object)
            if obj is not None:
                if obj.kind != "class":
                    errors.append(
                        f"the object of `{st.predicate}` must be a class "
                        f"IRI or the label of a class node, not "
                        f"{obj.kind} node '{st.object}'"
                    )
            elif not _is_iri(st.object):
                errors.append(
                    f"'{st.object}' is neither a class IRI nor the label of "
                    "a class node"
                )
            elif profile is not None:
                prefix = profile._unknown_prefix(st.object)
                if prefix:
                    errors.append(
                        f"unknown prefix '{prefix}' in '{st.object}'"
                    )
            return errors

        hdr = None
        if profile is not None:
            try:
                hdr = profile.lookup(st.predicate)
            except NoSuchHeaderError:
                errors.append(f"unknown keyword '{st.predicate}'")
            else:
                if st.predicate.startswith("@"):
                    errors.append(
                        f"'{st.predicate}' cannot be used as predicate.  Use "
                        f"`{TYPE_PREDICATE}` for the class"
                    )
        if st.object is None:
            return errors
        if hdr is not None:
            ptype = hdr.get_property_type(profile)
            if ptype != "object":
                errors.append(
                    f"'{st.predicate}' is an {ptype} property and cannot "
                    "have an object"
                    if ptype == "annotation"
                    else f"'{st.predicate}' is a {ptype} property and "
                    "cannot have an object"
                )
        if not _is_label(st.object):
            errors.append(
                f"the object '{st.object}' is not a node label or a blank node"
            )
        elif st.object not in self.nodes:
            errors.append(f"unknown node '{st.object}'")
        return errors

    def _check_cycles(self) -> "list[str]":
        """Return error messages for cycles of blank nodes."""
        errors = []
        reported: set = set()
        for label, node in self.nodes.items():
            if not node.is_bnode:
                continue
            stack: list[tuple[str, tuple[str, ...]]] = [(label, (label,))]
            while stack:
                lbl, path = stack.pop()
                for st in self.nodes[lbl].properties:
                    obj = self.nodes.get(st.object or "")
                    if not obj or not obj.is_bnode:
                        continue
                    if st.object == label:
                        cycle = frozenset(path)
                        if cycle not in reported:
                            reported.add(cycle)
                            errors.append(
                                "structure: cycle of blank nodes: "
                                + " -> ".join(path + (label,))
                            )
                    elif st.object not in path:
                        stack.append((obj.label, path + (obj.label,)))
        return errors

    # ------------------------------------------------------------------
    # Graphical representation
    # ------------------------------------------------------------------
    def mermaid(self, optional: bool = False, config: bool = True) -> str:
        """Return the structure as a Mermaid flowchart.

        Arguments:
            optional: Whether to also show optional properties, marked
                with a final `?`.  By default they are not shown.
            config: Whether to include the Mermaid configuration
                (frontmatter) with the theme.

        Returns:
            The Mermaid code.
        """
        lines = [MERMAID_CONFIG] if config else []
        lines.append("flowchart LR")

        edges = []
        members: dict[str, list[str]] = {k: [] for k in MERMAID_CLASSDEFS}
        for label, node in self.nodes.items():
            texts = []
            if node.type and node.type not in self.nodes:
                texts.append(node.type)
            elif node.type:
                pred = (
                    SUBCLASS_PREDICATE
                    if node.kind == "class"
                    else TYPE_PREDICATE
                )
                edges.append(f"  {label} --{pred}--> {node.type}")
            for st in node.properties:
                suffix = _suffix(st.conformance, optional)
                if suffix is None:
                    continue
                if st.object is None:
                    texts.append(f"- {st.predicate}{suffix}")
                elif st.conformance == "mandatory":
                    edges.append(f"  {label} --{st.predicate}--> {st.object}")
                else:  # recommended (dotted) or optional (dotted with ?)
                    edges.append(
                        f"  {label} -.{st.predicate}{suffix.strip('*')}.-> "
                        f"{st.object}"
                    )
            text = _mermaid_text("<br>".join(texts) or " ")
            if node.kind == "class":
                lines.append(f"  {label}([{text}])")
                members["cls"].append(label)
            else:
                lines.append(f"  {label}[{text}]")
                if node.is_bnode:
                    members["bnode"].append(label)
                elif node.shared:
                    members["sharedIndv"].append(label)
                else:
                    members["indv"].append(label)

        lines.append("")
        lines.extend(edges)
        lines.append("")
        lines.extend(f"classDef {k} {v}" for k, v in MERMAID_CLASSDEFS.items())
        lines.append("")
        lines.extend(
            f"class {','.join(labels)} {name}"
            for name, labels in members.items()
            if labels
        )
        return "\n".join(lines) + "\n"


# ----------------------------------------------------------------------
# Help functions
# ----------------------------------------------------------------------
def _parse_statement(
    d: dict, where: str, errors: "list[str]"
) -> "Optional[Statement]":
    """Parse a statement from a dict.  Errors are appended to `errors`."""
    from tripper.datadoc.profile import _parse_bool, _to_str

    if not isinstance(d, dict):
        errors.append(f"{where}: expected a dict, got {d!r}")
        return None
    d = dict(d)
    unknown = set(d) - {*STRUCTURE_COLUMNS, *STRUCTURE_OPTIONS}
    if unknown:
        errors.append(f"{where}: unknown keys: {', '.join(sorted(unknown))}")

    options = {}
    for item in _to_str(d.pop("options", None)).split("&"):
        if not item.strip():
            continue
        key, sep, value = item.partition("=")
        key = key.strip()
        if not sep:
            errors.append(
                f"{where}: invalid option '{item}'.  Expected key=value"
            )
        elif key not in STRUCTURE_OPTIONS:
            errors.append(
                f"{where}: unknown option '{key}'.  Allowed options: "
                f"{', '.join(STRUCTURE_OPTIONS)}"
            )
        elif key in d:
            errors.append(f"{where}: option '{key}' given twice")
        else:
            options[key] = value.strip()
    d.update(options)

    subject = _to_str(d.get("subject")).strip()
    predicate = _to_str(d.get("predicate")).strip()
    obj = _to_str(d.get("object")).strip() or None
    if not subject:
        errors.append(f"{where}: missing subject")
    if not predicate:
        errors.append(f"{where}: missing predicate")

    conformance = _to_str(d.get("conformance")).strip() or "mandatory"
    if conformance not in _CONFORMANCE_VALUES:
        errors.append(
            f"{where}: invalid conformance '{conformance}'.  Should be one "
            f"of: {', '.join(_CONFORMANCE_VALUES)}"
        )
        conformance = "mandatory"
    shared = False
    if d.get("shared") not in (None, ""):
        try:
            shared = _parse_bool(d["shared"], ProfileError)
        except ProfileError as exc:
            errors.append(f"{where}: `shared`: {exc}")
    if not subject or not predicate:
        return None
    return Statement(subject, predicate, obj, conformance, shared)


def _is_label(label: str) -> bool:
    """Return whether `label` is a valid node label or blank node."""
    if label.startswith(BNODE_PREFIX):
        label = label[len(BNODE_PREFIX) :]
    return bool(_LABEL_RE.fullmatch(label))


def _is_iri(value: str) -> bool:
    """Return whether `value` looks like an IRI or a CURIE."""
    return ":" in value and not value.startswith(BNODE_PREFIX)


def _suffix(conformance: str, optional: bool) -> "Optional[str]":
    """Return the suffix of a property with the given conformance, or
    None if it is not shown."""
    if conformance == "mandatory":
        return ""
    if conformance == "recommended":
        return "*"
    return "?" if optional else None


def _mermaid_text(text: str) -> str:
    """Return `text` quoted for a Mermaid node, if needed."""
    if not _MERMAID_SPECIAL & set(text.replace("<br>", "")):
        return text
    return '"' + text.replace('"', "#quot;") + '"'
