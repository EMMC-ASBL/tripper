"""Generate SHACL shapes from a profile.

The shapes validate the RDF generated from documentation tables.  The
fields of the headers are mapped as follows:

| Field                 | SHACL                                          |
|-----------------------|------------------------------------------------|
| mapsTo                | `sh:path` (`sh:inversePath` if `inverse`)      |
| conformance=mandatory | `sh:minCount 1`                                |
| conformance=recommended | `sh:minCount 1` with `sh:severity sh:Warning` |
| maxCount              | `sh:maxCount`                                  |
| pattern, regex        | `sh:pattern`                                   |
| choices               | `sh:in`                                        |
| range                 | `sh:datatype`, `sh:languageIn` or `sh:class`   |
| nested headers        | `sh:node` with a shape for the nested resource |

Headers with `range=owl:Class` are not included, since their values are
written as OWL restrictions and not as plain triples.

If the profile has a structure, each node label gives a node shape, and
each relation a property shape with `sh:class` (and `sh:node` for blank
nodes).  The conformance is taken from the structure.  A node shape
targets the class of the node (`sh:targetClass`), unless several node
labels have the same class.  It then targets the objects of the
relations to the node (`sh:targetObjectsOf`).  Relations to shared
resources are only required to be IRIs, unless `shared_classes` is
true.  Note that if the same
keyword relates a node to several node labels, the node shapes of all
of them apply to all the related resources.  Class nodes get node
shapes for their annotation properties.
"""

import uuid
import warnings
from dataclasses import replace
from typing import TYPE_CHECKING

from tripper.datadoc.errors import ProfileWarning
from tripper.datadoc.generate._utils import TripleBuilder
from tripper.datadoc.pattern import pattern_to_regex
from tripper.literal import Literal
from tripper.namespace import RDF, RDFS, Namespace

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Sequence
    from typing import Optional

    from tripper.datadoc.profile import Keyword, Profile
    from tripper.datadoc.structure import Statement
    from tripper.triplestore import Triplestore


SH = Namespace("http://www.w3.org/ns/shacl#")

# Characters escaped by re.escape() that may not be escaped in XPath
_NOT_SPECIAL = set("#&~ \"',/:;<=>@_`!%")


def generate_shacl(
    profile: "Profile",
    ts: "Optional[Triplestore]" = None,
    target_classes: "Optional[Sequence[str]]" = None,
    shape: "Optional[str]" = None,
    shared_classes: bool = False,
) -> "Triplestore":
    """Generate SHACL shapes for the RDF generated with `profile`.

    One node shape is created for the documented resources (the rows of
    the documentation tables), with one or more property shapes for each
    header that is not nested.  Path-qualified headers (like
    `creator.name`) give property shapes in a node shape for the nested
    resource.

    If the profile has a structure and neither `target_classes` nor
    `shape` is given, one node shape is created per node label instead
    (see `structure_shapes()`).

    Arguments:
        profile: The profile.
        ts: Triplestore to add the shapes to.  The default is a new
            in-memory rdflib triplestore.
        target_classes: IRIs or CURIEs of the classes of the documented
            resources (`sh:targetClass`).  The default is the `default`
            and `choices` of the `@type` header.  A `ProfileWarning` is
            emitted if no target class can be found, since the shape
            then doesn't apply to anything.
        shape: IRI of the node shape.  The default is the IRI of the
            profile (`iri` in *profile_metadata*) followed by `#shape`,
            or a blank node if the profile has no IRI.
        shared_classes: Whether relations to shared resources in the
            structure must have the class of the shared node
            (`sh:class`).  By default, they are only required to be
            IRIs (`sh:nodeKind sh:IRI`), since shared resources are
            documented elsewhere and their types may not be in the
            validated data.

    Returns:
        The triplestore with the shapes.
    """
    from tripper.triplestore import Triplestore

    if ts is None:
        ts = Triplestore("rdflib")
    gen = _ShaclGenerator(profile, shared_classes=shared_classes)

    if profile.structure is not None and target_classes is None and not shape:
        gen.structure_shapes()
        _bind(ts, profile)
        ts.add_triples(gen.b.triples)
        return ts

    if target_classes is None:
        typehdr = profile.keywords.get("@type")
        target_classes = []
        if typehdr is not None:
            if typehdr.default:
                target_classes.append(typehdr.default)
            target_classes.extend(typehdr.choices or [])
    targets = list(
        dict.fromkeys(
            profile.resolve_iri(profile.expand(c)) for c in target_classes
        )
    )
    if not targets:
        warnings.warn(
            "no target class for the SHACL shape. Give target classes or a "
            "`default` for the @type header.",
            ProfileWarning,
        )

    if shape is None and profile.profile_metadata.get("iri"):
        shape = f"{profile.expand(str(profile.profile_metadata['iri']))}#shape"
    root = gen.node_shape(None, shape)
    gen.b.add(root, RDF.type, SH.NodeShape)
    for target in targets:
        gen.b.add(root, SH.targetClass, target)
    if profile.profile_metadata.get("title"):
        gen.b.add(
            root, RDFS.label, Literal(str(profile.profile_metadata["title"]))
        )

    _bind(ts, profile)
    ts.add_triples(gen.b.triples)
    return ts


def _bind(ts: "Triplestore", profile: "Profile") -> None:
    """Bind the prefixes of `profile` and `sh` in `ts`."""
    for prefix, ns in profile.prefixes.items():
        ts.bind(prefix, str(ns))
    ts.bind("sh", str(SH))


class _ShaclGenerator:
    """Help class for `generate_shacl()`."""

    def __init__(
        self, profile: "Profile", shared_classes: bool = False
    ) -> None:
        self.profile = profile
        self.shared_classes = shared_classes
        self.b = TripleBuilder(f"shacl{uuid.uuid4().hex[:8]}_")

    def structure_shapes(self) -> "dict[str, str]":
        """Add node shapes for the nodes in the structure of the profile.

        Individual nodes get node shapes with targets.  Blank nodes get
        node shapes that are referred to with `sh:node`.  Class nodes
        get node shapes for their annotation properties (see
        `class_shapes()`).  Shared resources get no node shapes, since
        they are documented elsewhere.

        The node shapes are named `{iri}#{label}Shape`, where `iri` is
        the IRI of the profile.  Blank nodes are used if the profile has
        no IRI.

        Returns:
            Dict mapping node labels to their node shapes.
        """
        profile = self.profile
        structure = profile.structure
        assert structure is not None  # noqa: S101
        iri = profile.profile_metadata.get("iri")
        base = f"{profile.expand(str(iri))}#" if iri else None

        # Number of documented node labels per class
        classes: dict[str, list[str]] = {}
        for label, node in structure.nodes.items():
            cls = structure.class_iri(label)
            if node.kind == "individual" and cls:
                classes.setdefault(cls, []).append(label)

        shapes: dict[str, str] = {}
        for label, node in structure.nodes.items():
            if node.kind == "class":
                self.class_shapes(label, base)
                continue
            if node.kind != "individual" or node.shared:
                continue
            s = f"{base}{label}Shape" if base else self.b.bnode()
            shapes[label] = s
            self.b.add(s, RDF.type, SH.NodeShape)
            self.b.add(s, RDFS.label, Literal(label))
            cls = structure.class_iri(label)
            if cls and len(classes[cls]) == 1:
                self.b.add(s, SH.targetClass, self._iri(cls))
            else:
                self._add_relation_targets(s, label)
            self._add_node_properties(s, label, shapes)
        return shapes

    def class_shapes(self, label: str, base: "Optional[str]") -> None:
        """Add node shapes for class node `label`.

        The documented resources of a class node are classes.  Relations
        from classes with object and data properties are written as OWL
        restrictions, so only annotation properties are checked.

        The shapes target all subjects of `rdfs:subClassOf`, and apply
        to those that are subclasses (directly or indirectly) of the
        parent class of the node.  Since `sh:or` hides the severity of
        nested shapes, missing recommended properties are checked by a
        separate node shape with `sh:severity sh:Warning`.

        Arguments:
            label: Label of the class node.
            base: Base IRI of the node shapes, or None for blank nodes.
        """
        structure = self.profile.structure
        assert structure is not None  # noqa: S101
        parent = structure.class_iri(label)
        assert parent, "cycles of class nodes are checked"  # noqa: S101
        b = self.b
        subclass = b.node(
            [
                (
                    SH.property,
                    b.node(
                        [
                            (
                                SH.path,
                                b.node([(SH.oneOrMorePath, RDFS.subClassOf)]),
                            ),
                            (SH.hasValue, self._iri(parent)),
                        ]
                    ),
                )
            ]
        )

        props: list = []  # property shapes
        recommended: list = []  # minCount shapes for recommended
        for st in structure.nodes[label].properties:
            hdr = self.profile.lookup(st.predicate)
            if hdr.get_property_type(self.profile) != "annotation":
                continue
            shapes = self.property_shapes(
                st.predicate, replace(hdr, conformance="optional")
            )
            if not shapes:
                continue
            props.extend(shapes)
            if st.conformance == "optional":
                continue
            path = self.profile.resolve_iri(hdr.mapsTo)  # type: ignore
            min_count = b.node(
                [
                    (SH.path, path),
                    (SH.name, Literal(st.predicate)),
                    (SH.minCount, Literal(1)),
                ]
            )
            if st.conformance == "mandatory":
                props.append(min_count)
            else:
                recommended.append(min_count)

        for name, pshapes, severity in (
            (f"{label}Shape", props, None),
            (f"{label}RecommendedShape", recommended, SH.Warning),
        ):
            if not pshapes:
                continue
            s = f"{base}{name}" if base else b.bnode()
            b.add(s, RDF.type, SH.NodeShape)
            b.add(s, RDFS.label, Literal(label))
            b.add(s, SH.targetSubjectsOf, RDFS.subClassOf)
            if severity:
                b.add(s, SH.severity, severity)
                b.add(
                    s,
                    SH.message,
                    Literal(
                        f"missing value for recommended property of node "
                        f"'{label}'"
                    ),
                )
            # Either not a subclass of the parent, or conforms
            conforms = b.node([(SH.property, ps) for ps in pshapes])
            negation = b.node([(SH["not"], subclass)])
            b.add(s, SH["or"], b.rdflist([negation, conforms]))

    def _add_relation_targets(self, s: str, label: str) -> None:
        """Add `sh:targetObjectsOf` (or `sh:targetSubjectsOf` for inverse
        keywords) to node shape `s` for the relations to node `label`."""
        structure = self.profile.structure
        assert structure is not None  # noqa: S101
        targets = []
        for st in structure.statements:
            if st.object != label:
                continue
            hdr = self.profile.lookup(st.predicate)
            if not hdr.mapsTo:
                continue
            pred = SH.targetSubjectsOf if hdr.inverse else SH.targetObjectsOf
            targets.append((pred, self.profile.resolve_iri(hdr.mapsTo)))
        for pred, path in dict.fromkeys(targets):
            self.b.add(s, pred, path)
        if not targets:
            warnings.warn(
                f"the node shape for node '{label}' has no target, since "
                "other node labels have the same class and there are no "
                "relations to it",
                ProfileWarning,
            )

    def _add_node_properties(
        self, s: str, label: str, shapes: "dict[str, str]"
    ) -> None:
        """Add property shapes for the properties of structure node
        `label` to node shape `s`."""
        structure = self.profile.structure
        assert structure is not None  # noqa: S101
        node = structure.nodes[label]
        counts: dict[str, int] = {}
        for st in node.properties:
            counts[st.predicate] = counts.get(st.predicate, 0) + 1

        added = set()
        for st in node.properties:
            hdr = self.profile.lookup(st.predicate)
            value_shape = self._value_shape(st, shapes)
            if counts[st.predicate] == 1:
                hdr = replace(hdr, conformance=st.conformance)
                pshapes = self.property_shapes(st.predicate, hdr)
                if pshapes:
                    self._add_value_shape(pshapes[0], value_shape)
            else:
                # Several statements with the same predicate.  Each of
                # them gives a qualified value shape
                pshapes = []
                if st.predicate not in added:
                    added.add(st.predicate)
                    pshapes = self.property_shapes(
                        st.predicate, replace(hdr, conformance="optional")
                    )
                if pshapes or st.predicate in added:
                    pshapes.extend(
                        self._qualified_shapes(st, hdr, value_shape)
                    )
            for ps in pshapes:
                self.b.add(s, SH.property, ps)

    def _value_shape(
        self, st: "Statement", shapes: "dict[str, str]"
    ) -> "list[tuple]":
        """Return `(predicate, object)` pairs constraining the values of
        statement `st` to the node it refers to."""
        structure = self.profile.structure
        assert structure is not None  # noqa: S101
        if not st.object:
            return []
        target = structure.nodes[st.object]
        if target.kind == "class":
            return []
        if target.shared and not self.shared_classes:
            return [(SH.nodeKind, SH.IRI)]
        props = []
        cls = structure.class_iri(st.object)
        if cls:
            props.append((SH["class"], self._iri(cls)))
        if target.is_bnode and target.properties:
            if st.object not in shapes:
                bs = shapes[st.object] = self.b.bnode()
                self.b.add(bs, RDF.type, SH.NodeShape)
                self._add_node_properties(bs, st.object, shapes)
            props.append((SH.node, shapes[st.object]))
        return props

    def _add_value_shape(self, s: str, value_shape: "list[tuple]") -> None:
        """Add the `(predicate, object)` pairs of `value_shape` to
        property shape `s`.  A shape has at most one `sh:nodeKind`, so a
        `sh:nodeKind` in `value_shape` replaces the existing one."""
        if any(p == SH.nodeKind for p, _ in value_shape):
            self.b.triples = [
                t
                for t in self.b.triples
                if not (t[0] == s and t[1] == SH.nodeKind)
            ]
        for p, o in value_shape:
            self.b.add(s, p, o)

    def _qualified_shapes(
        self, st: "Statement", hdr: "Keyword", value_shape: "list[tuple]"
    ) -> "list[str]":
        """Return qualified property shapes for statement `st`, whose
        predicate is used in several statements of the same node."""
        if not hdr.mapsTo or st.conformance == "optional" or not value_shape:
            return []
        pathnode = self.profile.resolve_iri(hdr.mapsTo)
        if hdr.inverse:
            pathnode = self.b.node([(SH.inversePath, pathnode)])
        props = [
            (SH.path, pathnode),
            (SH.name, Literal(st.predicate)),
            (SH.qualifiedValueShape, self.b.node(value_shape)),
            (SH.qualifiedMinCount, Literal(1)),
        ]
        if st.conformance == "recommended":
            props.append((SH.severity, SH.Warning))
            props.append(
                (
                    SH.message,
                    Literal(
                        f"missing value of '{st.predicate}' referring to "
                        f"'{st.object}'"
                    ),
                )
            )
        return [self.b.node(props)]

    def _iri(self, iri: str) -> str:
        """Return `iri` expanded and resolved."""
        return self.profile.resolve_iri(self.profile.expand(iri))

    def node_shape(
        self, path: "Optional[str]", s: "Optional[str]" = None
    ) -> str:
        """Add a node shape for the resource at header `path` (None for
        the documented resources) and return it."""
        s = s or self.b.bnode()
        prefix = f"{path}." if path else ""
        for name, hdr in self.profile.keywords.items():
            if not name.startswith(prefix):
                continue
            rest = name[len(prefix) :]
            if "." in rest or rest == "@id":
                continue
            for ps in self.property_shapes(name, hdr):
                self.b.add(s, SH.property, ps)
        return s

    def property_shapes(self, name: str, hdr: "Keyword") -> "list[str]":
        """Return the property shapes for header `hdr`."""
        profile = self.profile
        b = self.b
        if name.rsplit(".", 1)[-1] == "@type":
            pathnode = str(RDF.type)
        elif not hdr.mapsTo or profile._is_class_header(hdr):
            return []
        else:
            pathnode = profile.resolve_iri(hdr.mapsTo)
        if hdr.inverse:
            pathnode = b.node([(SH.inversePath, pathnode)])

        def new_shape(props: list) -> str:
            return b.node(
                [(SH.path, pathnode), (SH.name, Literal(name))] + props
            )

        props: list = []
        if hdr.description:
            props.append((SH.description, Literal(hdr.description)))
        if hdr.conformance == "mandatory":
            props.append((SH.minCount, Literal(1)))
        if hdr.maxCount is not None:
            props.append((SH.maxCount, Literal(int(hdr.maxCount))))

        kind = hdr.value_kind(profile)
        if kind == "quantity":
            props.append((SH.nodeKind, SH.BlankNodeOrIRI))
            if hdr.range:
                props.append(
                    (SH["class"], profile.resolve_quantity(hdr.range))
                )
        elif kind == "lang":
            lang = hdr.range[1:]  # type: ignore[index]
            props.append((SH.datatype, RDF.langString))
            props.append((SH.languageIn, b.rdflist([Literal(lang)])))
        elif kind == "literal":
            datatype = profile.expand(hdr.range) if hdr.range else None
            if datatype and datatype != str(RDFS.Literal):
                props.append((SH.datatype, datatype))
            else:
                props.append((SH.nodeKind, SH.Literal))
        else:
            props.append((SH.nodeKind, SH.BlankNodeOrIRI))

        if hdr.choices and kind != "quantity":
            props.append((SH["in"], b.rdflist(self.choices(hdr, kind))))

        # Patterns.  Each shape can have only one sh:pattern
        patterns = []
        if kind != "quantity":
            if hdr.pattern is not None:
                patterns.append(_xsd_regex(pattern_to_regex(hdr.pattern)))
            if hdr.regex is not None:
                patterns.append(_xsd_regex(f"({hdr.regex})"))
        patterns = [f"^{p}$" for p in patterns]
        if patterns:
            props.append((SH.pattern, Literal(patterns.pop(0))))

        if kind == "iri" and any(
            n.startswith(f"{name}.") for n in profile.keywords
        ):
            props.append((SH.node, self.node_shape(name)))

        shapes = [new_shape(props)]
        shapes.extend(new_shape([(SH.pattern, Literal(p))]) for p in patterns)
        if hdr.conformance == "recommended":
            message = f"missing value for recommended header '{name}'"
            shapes.append(
                new_shape(
                    [
                        (SH.minCount, Literal(1)),
                        (SH.severity, SH.Warning),
                        (SH.message, Literal(message)),
                    ]
                )
            )
        return shapes

    def choices(self, hdr: "Keyword", kind: str) -> list:
        """Return the choices of `hdr` as RDF terms."""
        from tripper.datadoc.profile import _literal

        profile = self.profile
        result: list = []
        for choice in hdr.choices or ():
            if kind == "iri":
                result.append(profile.resolve_iri(profile.expand(choice)))
            elif kind == "lang":
                result.append(Literal(choice, lang=hdr.range[1:]))  # type: ignore
            else:
                datatype = profile.expand(hdr.range) if hdr.range else None
                if datatype and datatype != str(RDFS.Literal):
                    result.append(_literal(choice, datatype=datatype))
                else:
                    result.append(Literal(choice))
        return result


def _xsd_regex(regex: str) -> str:
    """Convert a Python regular expression to XPath syntax, as used by
    `sh:pattern`.

    Non-capturing groups `(?:...)` are not supported by XPath regular
    expressions, so they are replaced with plain groups.  This doesn't
    change what is matched.  Escapes of characters that are not special
    in XPath (like `\\#`, added by `re.escape()`) are removed.
    """
    out = []
    i, n = 0, len(regex)
    in_set = False
    while i < n:
        c = regex[i]
        if c == "\\":
            esc = regex[i + 1 : i + 2]
            out.append(esc if esc in _NOT_SPECIAL else regex[i : i + 2])
            i += 2
            continue
        if in_set:
            in_set = c != "]"
        elif c == "[":
            in_set = True
            # A "]" directly after "[" or "[^" is literal
            j = i + 1 + (regex[i + 1 : i + 2] == "^")
            if regex[j : j + 1] == "]":
                out.append(regex[i : j + 1])
                i = j + 1
                continue
        elif regex.startswith("(?:", i):
            out.append("(")
            i += 3
            continue
        out.append(c)
        i += 1
    return "".join(out)
