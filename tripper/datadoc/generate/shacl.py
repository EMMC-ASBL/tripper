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
"""

import uuid
import warnings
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
    from tripper.triplestore import Triplestore


SH = Namespace("http://www.w3.org/ns/shacl#")

# Characters escaped by re.escape() that may not be escaped in XPath
_NOT_SPECIAL = set("#&~ \"',/:;<=>@_`!%")


def generate_shacl(
    profile: "Profile",
    ts: "Optional[Triplestore]" = None,
    target_classes: "Optional[Sequence[str]]" = None,
    shape: "Optional[str]" = None,
) -> "Triplestore":
    """Generate SHACL shapes for the RDF generated with `profile`.

    One node shape is created for the documented resources (the rows of
    the documentation tables), with one or more property shapes for each
    header that is not nested.  Path-qualified headers (like
    `creator.name`) give property shapes in a node shape for the nested
    resource.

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

    Returns:
        The triplestore with the shapes.
    """
    from tripper.triplestore import Triplestore

    if ts is None:
        ts = Triplestore("rdflib")
    gen = _ShaclGenerator(profile)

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

    for prefix, ns in profile.prefixes.items():
        ts.bind(prefix, str(ns))
    ts.bind("sh", str(SH))
    ts.add_triples(gen.b.triples)
    return ts


class _ShaclGenerator:
    """Help class for `generate_shacl()`."""

    def __init__(self, profile: "Profile") -> None:
        self.profile = profile
        self.b = TripleBuilder(f"shacl{uuid.uuid4().hex[:8]}_")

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
