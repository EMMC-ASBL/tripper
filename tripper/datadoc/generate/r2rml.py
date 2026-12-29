"""Generate R2RML mappings from a profile.

[R2RML] maps the rows of a table in a relational database to RDF.  The
generated mapping assumes a SQL table with one column per header, named
as the header.  Such a table produces the same RDF as a documentation
table with the same content, which allows virtualisation of the
database, e.g. with [Ontop].

The subject of each row is given by the `@id` column.  If the `@id`
header has an `iri` template, it is used as the subject template.
Values in the database are not expanded, so IRIs must be stored as full
IRIs (or as values for an `iri` template), not as CURIEs.

The following headers are not supported and are reported with a
`ProfileWarning`:

- multivalued headers (with `sep`)
- nested headers (like `creator.name`)
- headers with `inverse`
- headers with `range=owl:Class` (they give OWL restrictions)

[R2RML]: https://www.w3.org/TR/r2rml/
[Ontop]: https://ontop-vkg.org/
"""

import re
import uuid
import warnings
from typing import TYPE_CHECKING
from urllib.parse import quote

from tripper.datadoc.errors import ProfileWarning
from tripper.datadoc.generate._utils import TripleBuilder
from tripper.datadoc.profile import Keyword, QuantityValue
from tripper.literal import Literal
from tripper.namespace import RDF, RDFS, XSD, Namespace
from tripper.utils import is_uri

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Sequence
    from typing import Any, Optional

    from tripper.datadoc.profile import Profile
    from tripper.triplestore import Triplestore


RR = Namespace("http://www.w3.org/ns/r2rml#")


class _Number:
    """Placeholder for the numerical value of a quantity."""

    value: "Any" = None


_NUMBER = _Number()
_NUMBER.value = _NUMBER


def generate_r2rml(
    profile: "Profile",
    table: str,
    headers: "Optional[Sequence[str]]" = None,
    columns: "Optional[dict]" = None,
    ts: "Optional[Triplestore]" = None,
    base: str = "urn:tripper:r2rml:",
) -> "Triplestore":
    """Generate an R2RML mapping for a SQL table.

    Arguments:
        profile: The profile.
        table: Name of the SQL table.
        headers: The headers that are columns in the table.  The default
            is all headers in the profile that are not nested.
        columns: Dict mapping headers to column names, for columns that
            are not named as the header.
        ts: Triplestore to add the mapping to.  The default is a new
            in-memory rdflib triplestore.
        base: Namespace for the IRIs of the triples maps.

    Returns:
        The triplestore with the mapping.
    """
    from tripper.triplestore import Triplestore

    if ts is None:
        ts = Triplestore("rdflib")
    gen = _R2RMLGenerator(profile, table, columns or {}, base)
    gen.generate(list(headers) if headers else list(profile.keywords))

    if gen.unsupported:
        msg = "; ".join(f"{h} ({reason})" for h, reason in gen.unsupported)
        gen.b.add(
            gen.tmap, RDFS.comment, Literal(f"Unsupported headers: {msg}")
        )
        warnings.warn(f"unsupported headers in R2RML: {msg}", ProfileWarning)

    for prefix, ns in profile.prefixes.items():
        ts.bind(prefix, str(ns))
    ts.bind("rr", str(RR))
    ts.add_triples(gen.b.triples)
    return ts


class _R2RMLGenerator:
    """Help class for `generate_r2rml()`."""

    def __init__(
        self, profile: "Profile", table: str, columns: dict, base: str
    ) -> None:
        self.profile = profile
        self.table = table
        self.columns = columns
        self.base = f"{base}{quote(table)}"
        self.b = TripleBuilder(f"r2rml{uuid.uuid4().hex[:8]}_")
        self.tmap = self.base
        self.unsupported: list[tuple[str, str]] = []
        self._emmo_version: Optional[str] = None

    def column(self, header: str) -> str:
        """Return the SQL identifier of the column for `header`."""
        return _sql_identifier(self.columns.get(header, header))

    def generate(self, headers: "list[str]") -> None:
        """Generate the triples map for the table."""
        profile = self.profile
        b = self.b
        b.add(self.tmap, RDF.type, RR.TriplesMap)
        b.add(self.tmap, RR.logicalTable, self.logical_table())

        idhdr = profile.keywords.get("@id", Keyword("@id"))
        subject = b.node([self.term_map("@id", idhdr)])
        b.add(self.tmap, RR.subjectMap, subject)

        for header in headers:
            name = header.split("[", 1)[0]
            if name == "@id":
                continue
            if name == "@type":
                hdr = profile.keywords.get("@type", Keyword("@type"))
                if hdr.default:
                    cls = profile.resolve_iri(profile.expand(hdr.default))
                    b.add(subject, RR["class"], cls)
                else:
                    objmap = b.node(
                        [
                            (RR.column, Literal(self.column(header))),
                            (RR.termType, RR.IRI),
                        ]
                    )
                    self.add_pom(self.tmap, str(RDF.type), objmap)
                continue
            self.add_header(header)

    def add_header(self, header: str) -> None:
        """Add a predicate-object map for `header`."""
        profile = self.profile
        b = self.b
        hdr = profile.get_keyword(header)
        name = hdr.keyword
        reason = None
        if "." in name and not is_uri(name):
            reason = "nested header"
        elif not hdr.mapsTo:
            reason = "no mapsTo"
        elif hdr.sep:
            reason = "multivalued, `sep`"
        elif hdr.inverse:
            reason = "inverse"
        elif profile._is_class_header(hdr):
            reason = "range owl:Class"
        if reason:
            self.unsupported.append((header, reason))
            return

        predicate = profile.resolve_iri(hdr.mapsTo)  # type: ignore[arg-type]
        kind = hdr.value_kind(profile)
        if kind == "quantity":
            objmap = self.quantity(header, hdr)
            if objmap:
                self.add_pom(self.tmap, predicate, objmap)
            return

        objmap = b.node([self.term_map(header, hdr)])
        if kind == "iri":
            b.add(objmap, RR.termType, RR.IRI)
        elif kind == "lang":
            b.add(objmap, RR.language, Literal(hdr.range[1:]))  # type: ignore
        else:
            datatype = profile.expand(hdr.range) if hdr.range else None
            if datatype and datatype != str(RDFS.Literal):
                b.add(objmap, RR.datatype, datatype)
        self.add_pom(self.tmap, predicate, objmap)

    def quantity(self, header: str, hdr: "Keyword") -> "Optional[str]":
        """Add triples maps for the quantity node of `header` and return
        the object map referring to it.

        The quantity node is a blank node.  Its label includes the value
        column, such that no node is created for NULL values.
        """
        profile = self.profile
        unit = profile.resolve_unit(str(hdr.unit))
        if unit != "1" and not is_uri(unit):
            self.unsupported.append((header, f"unknown unit '{unit}'"))
            return None
        if self._emmo_version is None:
            self._emmo_version = profile.resolve_emmo_version()
        quantity = profile.resolve_quantity(hdr.range) if hdr.range else None
        value = QuantityValue(_NUMBER, unit, quantity)  # type: ignore
        node = profile.quantity_node(value, self._emmo_version)

        idtemplate = self.template_ref("@id")
        template = (
            f"{idtemplate}/{_escape(header)}/{self.template_ref(header)}"
        )
        self.node_map(node, template, header, f"{self.base}/{quote(header)}")
        return self.b.node(
            [(RR.template, Literal(template)), (RR.termType, RR.BlankNode)]
        )

    def node_map(
        self, node: dict, template: str, header: str, tmap: str
    ) -> None:
        """Add a triples map for the blank node `node`, whose label is
        given by `template`."""
        b = self.b
        b.add(tmap, RDF.type, RR.TriplesMap)
        b.add(tmap, RR.logicalTable, self.logical_table())
        subject = b.node(
            [(RR.template, Literal(template)), (RR.termType, RR.BlankNode)]
        )
        b.add(tmap, RR.subjectMap, subject)
        for n, (key, value) in enumerate(node.items()):
            if key == "@type":
                b.add(subject, RR["class"], value)
            elif value is _NUMBER:
                objmap = b.node(
                    [
                        (RR.column, Literal(self.column(header))),
                        (RR.datatype, XSD.double),
                    ]
                )
                self.add_pom(tmap, key, objmap)
            elif set(value) == {"@id"}:
                self.add_pom(tmap, key, b.node([(RR.constant, value["@id"])]))
            else:  # nested node
                nested = f"{template}/{n}"
                self.node_map(value, nested, header, f"{tmap}/{n}")
                objmap = b.node(
                    [
                        (RR.template, Literal(nested)),
                        (RR.termType, RR.BlankNode),
                    ]
                )
                self.add_pom(tmap, key, objmap)

    def add_pom(self, tmap: str, predicate: str, objmap: str) -> None:
        """Add a predicate-object map to triples map `tmap`."""
        pom = self.b.node([(RR.predicate, predicate), (RR.objectMap, objmap)])
        self.b.add(tmap, RR.predicateObjectMap, pom)

    def term_map(self, header: str, hdr: "Keyword") -> tuple:
        """Return the `(rr:column, ...)` or `(rr:template, ...)` pair for
        a column."""
        if hdr.iri:
            parts = hdr.iri.split("{}")
            if len(parts) == 1:
                parts.append("")
            template = self.template_ref(header).join(
                _escape(p) for p in parts
            )
            return (RR.template, Literal(template))
        return (RR.column, Literal(self.column(header)))

    def template_ref(self, header: str) -> str:
        """Return a column reference for use in a template."""
        return "{" + _escape(self.column(header)) + "}"

    def logical_table(self) -> str:
        """Return a new logical table node."""
        return self.b.node(
            [(RR.tableName, Literal(_sql_identifier(self.table)))]
        )


def _escape(text: str) -> str:
    """Escape backslashes and curly braces in a template."""
    return re.sub(r"([\\{}])", r"\\\1", text)


def _sql_identifier(name: str) -> str:
    """Return `name` as a SQL identifier.

    Names that are not regular identifiers (like `@id`) are quoted.
    """
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        return name
    return '"' + name.replace('"', '""') + '"'
