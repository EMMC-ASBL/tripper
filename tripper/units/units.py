"""A module for handling units using EMMO as the main resource.

Pint is used for programatic unit conversions.
"""

import math
import pickle
import re
import sys
import warnings
from collections import defaultdict, deque, namedtuple
from typing import TYPE_CHECKING
from urllib.parse import urlparse

import pint

from tripper import (
    EMMO,
    OWL,
    RDF,
    RDFS,
    SCHEMA,
    SKOS,
    Literal,
    Namespace,
    Triplestore,
)
from tripper.errors import (
    IRIExistsError,
    NoSuchIRIError,
    PermissionWarning,
    TripperError,
)
from tripper.namespace import atomic_write, get_cachedir
from tripper.utils import AttrDict, bnode_iri

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Generator
    from pathlib import Path
    from typing import (
        Any,
        Optional,
        Union,
    )

    from pint.compat import TypeAlias


# Default EMMO version
EMMO_VERSION = "1.1.0"

# EMMO namespace IRI (the same for all versions of EMMO)
EMMO_IRI = "https://w3id.org/emmo#"

# First version of EMMO where units are individuals and quantities are
# represented with the flat structure (emmo:dataValue and
# emmo:hasMeasurementUnit)
EMMO_INDIVIDUAL_UNITS_VERSION = "1.0.4"

# EMMO terms used for representing quantities.  Some of them were
# renamed in EMMO 1.0.4, while keeping their IRI.  Refer to them by
# IRI, such that this module works with all versions of EMMO.
DATA_VALUE = EMMO_IRI + "EMMO_b6292331_94af_4f00_976b_ea55960c2f1c"
"""emmo:dataValue (named emmo:hasDataValue before EMMO 1.0.4)."""

NUMBER_VALUE = EMMO_IRI + "EMMO_faf79f53_749d_40b2_807c_d34244c192f4"
"""emmo:numberValue (named emmo:hasNumberValue before EMMO 1.0.4)."""

HAS_NUMERICAL_PART = EMMO_IRI + "EMMO_8ef3cd6d_ae58_4a8d_9fc0_ad8f49015cd0"
"""emmo:hasNumericalPart"""

HAS_MEASUREMENT_UNIT = EMMO_IRI + "EMMO_bed1d005_b04e_4a90_94cf_02bc678a8569"
"""emmo:hasMeasurementUnit"""

HAS_REFERENCE_PART = EMMO_IRI + "EMMO_eeb06032_dd4f_476e_9da6_aa24302b7588"
"""emmo:hasReferencePart"""

NUMERICAL = EMMO_IRI + "EMMO_4ce76d7f_03f8_45b6_9003_90052a79bfaa"
"""emmo:Numerical"""

PHYSICAL_QUANTITY = EMMO_IRI + "EMMO_02c0621e_a527_4790_8a0f_2bb51973c819"
"""emmo:PhysicalQuantity"""

UNIT_ONE = EMMO_IRI + "EMMO_5ebd5e01_0ed3_49a2_a30d_cd05cbe72978"
"""emmo:UnitOne.  The unit of quantities without unit.  Note that it is
a class in all versions of EMMO."""

# Only defined in EMMO 1.0.3 and earlier
SI_QUANTITY_VALUE = EMMO_IRI + "EMMO_42806efc_581b_4ff8_81b0_b4d62153458b"
"""emmo:hasSIQuantityValue (removed in EMMO 1.0.4).  Deprecated."""

_SI_DATATYPE_DEPRECATION = (
    "emmo:SIQuantityDatatype and emmo:hasSIQuantityValue are deprecated, "
    "since they were removed in EMMO 1.0.4."
)

# Cached module variables
_unit_ts: "dict[str, Triplestore]" = {}  # Unit triplestores, by name
_unit_ns: "dict[str, Namespace]" = {}  # Unit namespaces, by name
_unit_reg = None  # Default unit registry

# Named tuple used to represent a dimension string
# Note we use H instead of ϴ to represent the thermodynamic temperature
Dimension = namedtuple("Dimension", "T,L,M,I,H,N,J")
Dimension.__doc__ = "SI quantity dimension"
Dimension.T.__doc__ = "Time"
Dimension.L.__doc__ = "Length"
Dimension.M.__doc__ = "Mass"
Dimension.I.__doc__ = "ElectricCurrent"
Dimension.H.__doc__ = "ThermodynamicTemperature"
Dimension.N.__doc__ = "AmountOfSubstance"
Dimension.J.__doc__ = "LuminousIntensity"


class UnitError(TripperError):
    """Base Error for units module."""


class MissingUnitError(UnitError):
    """Unit not found in ontology."""


class MissingQuantityError(UnitError):
    """Quantity not found in ontology."""


class MissingDimensionStringError(UnitError):
    """Unit does not have a dimensional string."""


class InvalidDimensionStringError(UnitError):
    """Invalid dimension string."""


class NoDefaultUnitRegistryError(UnitError):
    """No default unit registry has been defined."""


def get_ureg(*args, nocreate=False, **kwargs) -> "UnitRegistry":
    """Return default unit registry.

    If a default unit registry has been set (using the
    `UnitRegistry.set_as_default()` method), it is returned.

    If no default unit registry has been set and `nocreate` is true,
    a `NoDefaultUnitRegistryError` exception is raised. Otherwise,
    a new default unit registry is created using the `args` and `kwargs`
    arguments.  E.g. `get_ureg(emmo_version="1.0.3")` creates a default
    unit registry for EMMO 1.0.3.

    """
    global _unit_reg
    if not _unit_reg:
        if nocreate:
            raise NoDefaultUnitRegistryError("No default unit registry")
        ureg = UnitRegistry(*args, **kwargs)
        _unit_reg = ureg
    else:
        ureg = _unit_reg
    return ureg


def _default_url_name(url, name, emmo_version=None) -> tuple:
    """Return default unit triplestore url and name.

    If `url` is not given, it defaults to the given version of EMMO, or
    to `EMMO_VERSION` if `emmo_version` is not given.
    """
    if url is None:
        version = emmo_version if emmo_version else EMMO_VERSION
        url = f"https://w3id.org/emmo/{version}"
        if not name:
            name = f"emmo-{version}"
    elif emmo_version:
        raise ValueError("`url` and `emmo_version` cannot both be given")
    elif not name:
        raise ValueError("`name` must be given with `url`")
    return url, name


def get_unit_triplestore(
    url: "Optional[Union[str, Path]]" = None,
    format: "Optional[str]" = None,
    name: "Optional[str]" = None,
    cache: "Union[bool, None]" = True,
    emmo_version: "Optional[str]" = None,
) -> Triplestore:
    """Return, potentially cached, triplestore object that defines the units.

    Arguments:
        url: URL or path to unit triplestore.
            Default: "https://w3id.org/emmo/{emmo_version}"
        format: Optional format of the source referred to by `url`.
        name: A (versioned) name for the triplestore. Used for caching.
            Ex: "emmo-1.0.0".
        cache: Whether to load from cache. If `cache` is:
            - True: Load cache if it exists, otherwise create new cache.
            - False: Don't load cache, but (over)write new cache.
            - None: Don't use cache.
        emmo_version: Version of EMMO to load units from if `url` is not
            given.  Defaults to `EMMO_VERSION`.

    """
    url, name = _default_url_name(url, name, emmo_version)
    if name not in _unit_ts:
        ts = Triplestore("rdflib")
        cachefile = get_cachedir() / f"units-{name}.ntriples"
        if cache and cachefile.exists():
            ts.parse(cachefile, format="ntriples")
        else:
            print(  # noqa: T201
                "* caching units triplestore... ",
                end="",
                flush=True,
                file=sys.stderr,
            )
            ts.parse(url, format=format)
            print("done", file=sys.stderr)  # noqa: T201
            if cache is not None:
                try:
                    with atomic_write(cachefile) as tmp:
                        ts.serialize(tmp, format="ntriples", encoding="utf-8")
                except PermissionError as exc:
                    warnings.warn(
                        f"{exc}: {cachefile}",
                        category=PermissionWarning,
                    )
        _unit_ts[name] = ts
    return _unit_ts[name]


def get_unit_namespace(
    url: "Optional[Union[str, Path]]" = None,
    format: "Optional[str]" = None,
    name: "Optional[str]" = None,
    cache: "Union[bool, None]" = True,
    emmo_version: "Optional[str]" = None,
) -> Namespace:
    """Return, potentially cached, EMMO namespace for the unit triplestore.

    Unlike `tripper.EMMO`, which looks up labels in the latest version of
    EMMO, labels of the returned namespace are looked up in the given
    version of EMMO.  This matters, since some IRIs differ between
    versions of EMMO.

    Arguments:
        url: URL or path to unit triplestore.
            Default: "https://w3id.org/emmo/{emmo_version}"
        format: Optional format of the source referred to by `url`.
        name: A (versioned) name for the triplestore. Used for caching.
            Ex: "emmo-1.0.0".
        cache: Whether to load the triplestore from cache.  See
            get_unit_triplestore().
        emmo_version: Version of EMMO to load units from if `url` is not
            given.  Defaults to `EMMO_VERSION`.

    Returns:
        EMMO namespace object with label lookup in the unit triplestore.
    """
    url, name = _default_url_name(url, name, emmo_version)
    if name not in _unit_ns:
        ts = get_unit_triplestore(
            url=url, format=format, name=name, cache=cache
        )
        _unit_ns[name] = _create_unit_namespace(ts, name)
    return _unit_ns[name]


def _create_unit_namespace(ts: Triplestore, name: str) -> Namespace:
    """Return EMMO namespace with label lookup in triplestore `ts`.

    The label cache is named after `name`, such that it is not shared
    with `tripper.EMMO` or namespaces for other versions of EMMO.
    """
    return Namespace(
        iri=EMMO_IRI,
        label_annotations=True,
        check=True,
        triplestore=ts,
        cachename=f"namespace-{name}",
    )


def base_unit_expression(dimension: Dimension) -> str:
    """Return a base unit expression corresponding to `dimension`."""
    base_units = (
        "Second",
        "Metre",
        "Kilogram",
        "Ampere",
        "Kelvin",
        "Mole",
        "Candela",
    )
    expr = []
    for b, e in zip(base_units, dimension):
        if e:
            power = "" if e == 1 else f"**{e}"
            expr.append(f"{b}{power}")
    return " * ".join(expr) if expr else "1"


def _version_tuple(version: str) -> "tuple[int, ...]":
    """Return the numerical part of EMMO version `version` as a tuple."""
    m = re.match(r"v?(\d+(?:\.\d+)*)", str(version))
    if not m:
        raise ValueError(f"invalid EMMO version: {version!r}")
    return tuple(int(x) for x in m.group(1).split("."))


def get_emmo_version(ts: Triplestore) -> str:
    """Return the version of EMMO loaded into triplestore `ts`.

    The version is read from the `owl:versionIRI` of the EMMO ontology.

    Raises:
        UnitError: If `ts` does not contain EMMO.
    """
    pattern = re.compile(
        r"^https?://w3id\.org/emmo/(\d+\.\d+\.\d+[^/]*)(/.*)?$"
    )
    versions: dict[str, bool] = {}  # maps version to whether it is root
    for _, _, iri in ts.triples(predicate=OWL.versionIRI):
        m = pattern.match(str(iri))
        if m:
            version, path = m.groups()
            versions[version] = versions.get(version, False) or not path
    if not versions:
        raise UnitError("triplestore does not contain EMMO")
    roots = [v for v, isroot in versions.items() if isroot]
    return max(roots if roots else versions, key=_version_tuple)


def resolve_emmo_version(
    emmo_version: str = "registry",
    ts: "Optional[Triplestore]" = None,
    ureg: "Optional[UnitRegistry]" = None,
) -> str:
    """Return the EMMO version that quantities should be represented with.

    Arguments:
        emmo_version: How to determine the EMMO version.  Should be one of:
            - "registry": The EMMO version used by the unit registry `ureg`.
            - "triplestore": The EMMO version loaded into triplestore `ts`.
              A `UnitError` is raised if `ts` does not contain EMMO.
            - An explicit EMMO version.  Ex: "1.0.3".
        ts: Triplestore. Only used if `emmo_version` is "triplestore".
        ureg: Unit registry.  Only used if `emmo_version` is "registry".
            Defaults to the default unit registry.

    Returns:
        The EMMO version.
    """
    if emmo_version == "registry":
        if ureg is None:
            ureg = get_ureg()
        return ureg._get_tripper_units().emmo_version
    if emmo_version == "triplestore":
        if ts is None:
            raise ValueError(
                "`ts` must be given when `emmo_version` is 'triplestore'"
            )
        return get_emmo_version(ts)
    _version_tuple(emmo_version)  # check that the version is valid
    return emmo_version


def as_tripper_quantity(
    q: "pint.Quantity", ureg: "Optional[UnitRegistry]" = None
) -> "Quantity":
    """Return `q` as a quantity in a tripper unit registry.

    Arguments:
        q: A pint quantity.  If it already belongs to a tripper unit
            registry, it is returned unchanged.
        ureg: The tripper unit registry to convert to.  Defaults to the
            default unit registry.

    Returns:
        Quantity in `ureg` expressed in SI base units.
    """
    if isinstance(q, Quantity):
        return q
    if ureg is None:
        ureg = get_ureg()

    # Convert via SI base units, since the unit names and symbols of
    # pint's default registry may differ from those in the ontology
    qb = q.to_base_units()
    dims = qb.dimensionality
    dimension = Dimension(
        *(
            dims.get(f"[{name}]", 0)
            for name in (
                "time",
                "length",
                "mass",
                "current",
                "temperature",
                "substance",
                "luminosity",
            )
        )
    )
    return ureg.Quantity(qb.m, base_unit_expression(dimension))


def emmo_quantity_type(q: "pint.Quantity") -> str:
    """Return the IRI of the EMMO quantity class that corresponds to `q`.

    See `Units.get_quantity_type()` for how the class is selected.
    """
    q2 = as_tripper_quantity(q).to_ontology_units()
    units = q2._REGISTRY._get_tripper_units()
    if _is_unitless(q2):
        # emmo:ISQDimensionlessQuantity, if it exists in this version
        try:
            return str(units.ns.ISQDimensionlessQuantity)
        except NoSuchIRIError:
            return PHYSICAL_QUANTITY
    return units.get_quantity_type(q2.u.emmoIRI)


def _is_unitless(q: "pint.Quantity") -> bool:
    """Return whether quantity `q` has no unit (not even a dimensionless
    unit like radian or percent)."""
    return not q._units


def load_emmo_quantity(ts: Triplestore, iri: str) -> "tuple[float, str]":
    """Return value and unit for EMMO quantity with given `iri`.

    The quantity may either be an individual or a class, in which case
    the value and unit are given with value restrictions.

    The value may be given with `emmo:dataValue` or `emmo:numberValue`
    (flat structure) or with `emmo:hasNumericalPart` (nested structure).
    The unit may be given with `emmo:hasMeasurementUnit`,
    `emmo:hasReferencePart` or `emmo:hasMetrologicalReference`.  The
    unit is returned as an IRI.

    The deprecated `emmo:hasSIQuantityValue` (EMMO 1.0.3 and earlier),
    with the value and unit as a literal, like "2 mm", is also supported.
    In this case the unit is returned as a symbol.

    """
    valueprops = DATA_VALUE, NUMBER_VALUE
    qval = None  # value of deprecated emmo:hasSIQuantityValue
    unitprops = (
        HAS_MEASUREMENT_UNIT,
        HAS_REFERENCE_PART,
        EMMO.hasMetrologicalReference,
    )

    if not ts.has(iri, RDF.type, OWL.Class):
        # Individual. Don't use SPARQL here, since `iri` may be a blank node

        def firstvalue(subject, props):
            """Return first value of `subject` for any of `props` or None."""
            for prop in props:
                val = ts.value(subject, prop, any=True)
                if val is not None:
                    return val
            return None

        value = firstvalue(iri, valueprops)
        if value is None:
            num = ts.value(iri, HAS_NUMERICAL_PART, any=True)
            if num is not None:
                value = ts.value(num, NUMBER_VALUE, any=True)
        unit = firstvalue(iri, unitprops)
        if value is None or unit is None:
            qval = ts.value(iri, SI_QUANTITY_VALUE, any=True)
    else:

        def pattern(prop: str, var: str) -> str:
            """Return SPARQL pattern relating the quantity class to `?var`
            via a restriction on property `prop`."""
            r = f"?r_{var}"
            return (
                f"<{iri}> rdfs:subClassOf+ {r} . "
                f"{r} owl:onProperty <{prop}> . "
                f"{r} owl:hasValue|owl:someValuesFrom ?{var} ."
            )

        def first(query: str) -> "Any":
            """Return first value returned by `query` or None."""
            result = ts.query(query)
            return result[0][0] if result else None  # type: ignore

        def union(patterns):
            """Return SPARQL union of `patterns`."""
            return " UNION ".join(f"{{ {p} }}" for p in patterns)

        numpattern = (
            f"{pattern(HAS_NUMERICAL_PART, 'num')} ?num <{NUMBER_VALUE}> ?v ."
        )
        value = first(
            "SELECT ?v WHERE { "
            + union([numpattern] + [pattern(p, "v") for p in valueprops])
            + " }"
        )
        unit = first(
            "SELECT ?v WHERE { "
            + union(pattern(p, "v") for p in unitprops)
            + " }"
        )
        if value is None or unit is None:
            qval = first(
                f"SELECT ?v WHERE {{ {pattern(SI_QUANTITY_VALUE, 'v')} }}"
            )

    if (value is None or unit is None) and qval is not None:
        warnings.warn(
            _SI_DATATYPE_DEPRECATION, DeprecationWarning, stacklevel=2
        )
        m = re.match(
            r"([+-]?[0-9]*\.?[0-9]*([eE][+-]?[0-9]+)?)[ *⋅]*(.*)?", str(qval)
        )
        if m:
            value, _, unit = m.groups()

    if value is None or unit is None:
        raise UnitError(f"cannot find value and unit of quantity: {iri}")
    return float(value), str(unit)


def emmo_quantity_triples(
    q: "pint.Quantity",
    iri: str,
    type: "Optional[str]" = None,
    tbox: bool = False,
    emmo_version: str = "registry",
    ts: "Optional[Triplestore]" = None,
    nested: "Optional[bool]" = None,
) -> "list[tuple]":
    """Return a list of triples representing quantity `q` in EMMO.

    Arguments:
        q: Quantity to represent.  May be a quantity from any pint unit
            registry.
        iri: IRI of the quantity.  Use a blank node (like "_:q1") for an
            anonymous quantity.
        type: IRI of the type or superclass (if `tbox` is true) of the
            quantity.  Defaults to `emmo_quantity_type(q)`.
        tbox: Whether to represent the quantity as a class.
        emmo_version: Which EMMO version the representation should be
            valid for.  Should be "registry", "triplestore" or an explicit
            EMMO version.  See `resolve_emmo_version()`.
        ts: Triplestore. Only used if `emmo_version` is "triplestore".
        nested: Whether to represent the value with the nested structure
            (`emmo:hasNumericalPart` relating the quantity to an
            `emmo:Numerical` with an `emmo:numberValue`).  The default is
            to use the flat structure (`emmo:dataValue`) with EMMO 1.0.4
            and later and the nested structure with earlier versions.

    Returns:
        List of triples.

    Notes:
        The unit is related to the quantity with `emmo:hasMeasurementUnit`
        for EMMO 1.0.4 and later, where units are individuals.  For
        earlier versions, `emmo:hasReferencePart` is used, since units are
        classes.

    """
    q2 = as_tripper_quantity(q).to_ontology_units()
    version = resolve_emmo_version(emmo_version, ts=ts, ureg=q2._REGISTRY)
    units_are_individuals = _version_tuple(version) >= _version_tuple(
        EMMO_INDIVIDUAL_UNITS_VERSION
    )
    if nested is None:
        nested = not units_are_individuals
    if not type:
        type = emmo_quantity_type(q2)
    m = q2.m if isinstance(q2.m, (int, float)) else float(q2.m)
    # A quantity without unit gets the unit emmo:UnitOne
    unit = UNIT_ONE if _is_unitless(q2) else q2.u.emmoIRI

    if units_are_individuals:
        unitprop, unitrestriction = HAS_MEASUREMENT_UNIT, OWL.hasValue
    else:
        unitprop, unitrestriction = HAS_REFERENCE_PART, OWL.someValuesFrom

    if tbox:
        r1 = bnode_iri("restriction")
        r2 = bnode_iri("restriction")
        triples = [
            (iri, RDF.type, OWL.Class),
            (iri, RDFS.subClassOf, type),
            (iri, RDFS.subClassOf, r1),
            (r1, RDF.type, OWL.Restriction),
            (iri, RDFS.subClassOf, r2),
            (r2, RDF.type, OWL.Restriction),
            (r2, OWL.onProperty, unitprop),
            (r2, unitrestriction, unit),
        ]
        if nested:
            v = bnode_iri("value")
            triples.extend(
                [
                    (r1, OWL.onProperty, HAS_NUMERICAL_PART),
                    (r1, OWL.hasValue, v),
                    (v, RDF.type, NUMERICAL),
                    (v, NUMBER_VALUE, Literal(m)),
                ]
            )
        else:
            triples.extend(
                [
                    (r1, OWL.onProperty, DATA_VALUE),
                    (r1, OWL.hasValue, Literal(m)),
                ]
            )
    else:
        triples = [(iri, RDF.type, type)]
        if nested:
            v = bnode_iri("value")
            triples.extend(
                [
                    (iri, HAS_NUMERICAL_PART, v),
                    (v, RDF.type, NUMERICAL),
                    (v, NUMBER_VALUE, Literal(m)),
                ]
            )
        else:
            triples.append((iri, DATA_VALUE, Literal(m)))
        triples.append((iri, unitprop, unit))

    return triples


def emmo_quantity_jsonld(
    q: "pint.Quantity",
    type: "Optional[str]" = None,
    emmo_version: str = "registry",
    ts: "Optional[Triplestore]" = None,
    nested: "Optional[bool]" = None,
) -> dict:
    """Return a JSON-LD node object representing quantity `q` as an
    anonymous EMMO quantity individual.

    The arguments are the same as for `emmo_quantity_triples()`.
    All keys in the returned dict are full IRIs, so it does not depend
    on any JSON-LD context.
    """
    triples = emmo_quantity_triples(
        q,
        iri="_:quantity",
        type=type,
        tbox=False,
        emmo_version=emmo_version,
        ts=ts,
        nested=nested,
    )
    nodes: dict[str, dict] = defaultdict(dict)
    for s, p, o in triples:
        if p == RDF.type:
            nodes[s]["@type"] = o
        elif isinstance(o, Literal):
            nodes[s][p] = o.value
        elif o.startswith("_:"):
            nodes[s][p] = nodes[o]
        else:
            nodes[s][p] = {"@id": o}
    return nodes["_:quantity"]


def _si_datatype_triples(
    q: "pint.Quantity",
    iri: str,
    type: "Optional[str]",
    tbox: bool,
    emmo_version: str,
    ts: "Optional[Triplestore]",
) -> "list[tuple]":
    """Return triples representing quantity `q` with the deprecated
    `emmo:hasSIQuantityValue` property."""
    q2 = as_tripper_quantity(q)
    version = resolve_emmo_version(emmo_version, ts=ts, ureg=q2._REGISTRY)
    if _version_tuple(version) >= _version_tuple(
        EMMO_INDIVIDUAL_UNITS_VERSION
    ):
        raise UnitError(
            "emmo:SIQuantityDatatype is not supported by EMMO version "
            f"{version}"
        )
    if not type:
        type = emmo_quantity_type(q2)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        literal = Literal(q)
    if tbox:
        r = bnode_iri("restriction")
        return [
            (iri, RDF.type, OWL.Class),
            (iri, RDFS.subClassOf, type),
            (iri, RDFS.subClassOf, r),
            (r, RDF.type, OWL.Restriction),
            (r, OWL.onProperty, SI_QUANTITY_VALUE),
            (r, OWL.hasValue, literal),
        ]
    return [(iri, RDF.type, type), (iri, SI_QUANTITY_VALUE, literal)]


def save_emmo_quantity(
    ts: Triplestore,
    q: "pint.Quantity",
    iri: str,
    type: "Optional[str]" = None,
    tbox: bool = False,
    si_datatype: "Optional[bool]" = None,
    annotations: "Optional[dict]" = None,
    emmo_version: str = "registry",
    nested: "Optional[bool]" = None,
) -> None:
    """Save quantity to triplestore.

    Arguments:
        ts: Triplestore to save to.
        q: Quantity to save.
        iri: IRI of the quantity in the triplestore.
        type: IRI of the type or superclass (if `tbox` is true) of the
            quantity.  Defaults to `emmo_quantity_type(q)`.
        tbox: Whether to document the quantity in the tbox.
        si_datatype: Deprecated.  Whether to represent the value using the
            `emmo:SIQuantityDatatype` datatype.  This datatype was removed
            in EMMO 1.0.4.
        annotations: Additional annotations describing the quantity.
            Use Literal() for literal annotations.
        emmo_version: Which EMMO version the representation should be
            valid for.  Should be "registry", "triplestore" or an explicit
            EMMO version.  See `resolve_emmo_version()`.
        nested: Whether to represent the value with the nested structure.
            See `emmo_quantity_triples()`.

    Notes:
        With EMMO 1.0.4 and later, the quantity is by default represented
        with `emmo:dataValue` and `emmo:hasMeasurementUnit`, where the
        unit is an individual.  With earlier versions,
        `emmo:hasNumericalPart` and `emmo:hasReferencePart` are used, since
        units are classes.

    """
    if EMMO not in ts.namespaces.values():
        ts.bind("emmo", EMMO)

    if ts.has(iri):
        raise IRIExistsError(iri)

    if si_datatype is not None:
        warnings.warn(
            "The `si_datatype` argument is deprecated. "
            + _SI_DATATYPE_DEPRECATION,
            DeprecationWarning,
            stacklevel=2,
        )
    if si_datatype:
        triples = _si_datatype_triples(q, iri, type, tbox, emmo_version, ts)
    else:
        triples = emmo_quantity_triples(
            q,
            iri=iri,
            type=type,
            tbox=tbox,
            emmo_version=emmo_version,
            ts=ts,
            nested=nested,
        )
    if annotations:
        for pred, obj in annotations.items():
            triples.append((iri, pred, obj))

    ts.add_triples(triples)


class Units:
    """A class representing all units in an ontology."""

    def __init__(
        self,
        ts: "Optional[Triplestore]" = None,
        url: "Optional[Union[str, Path]]" = None,
        format: "Optional[str]" = None,
        name: "Optional[str]" = None,
        formalisation: str = "emmo",
        include_prefixed: bool = False,
        cache: "Union[bool, None]" = True,
        emmo_version: "Optional[str]" = None,
    ) -> None:
        """Initialise a Units class from triplestore `ts`

        Arguments:
            ts: Triplestore object containing the ontology to load
                units from.
            url: URL (or path) to the ontology from where unit
                definitions are loaded if `ts` is not given.
                Default: "https://w3id.org/emmo/{emmo_version}"
            format: Optional format of the source referred to by `url`.
            name: A (versioned) name for the triplestore. Used for caching.
                Ex: "emmo-1.0.0".
            formalisation: The ontological formalisation with which units
                and quantities are represented. Currently only "emmo" is
                supported.
            include_prefixed: Whether to also include prefixed units.
            cache: Whether to cache the unit table. If `cache` is:
                - True: Load cache if it exists, otherwise create new cache.
                - False: Don't load cache, but (over)write new cache.
                - None: Don't use cache.
            emmo_version: Version of EMMO to load units from if neither
                `ts` nor `url` are given.  Defaults to `EMMO_VERSION`.

        Attributes:
            ns: EMMO namespace with label lookup in the unit ontology.
                Use it instead of `tripper.EMMO`, since some IRIs differ
                between versions of EMMO.
            units_are_individuals: Whether units are individuals (EMMO
                1.0.4 and later) or classes (EMMO 1.0.3 and earlier).

        """
        url, name = _default_url_name(url, name, emmo_version)

        if ts:
            self.ts = ts
            self.ns = _create_unit_namespace(ts, name)
        else:
            self.ts = get_unit_triplestore(
                url=url, format=format, name=name, cache=cache
            )
            self.ns = get_unit_namespace(
                url=url, format=format, name=name, cache=cache
            )

        # Created on demand by _get_dimension_maps()
        self._dimension_maps: Optional[tuple[dict, dict, dict]] = None

        # Created on demand by the emmo_version property and
        # get_quantity_type()
        self._emmo_version: Optional[str] = None
        self._unitclass_quantities: Optional[dict[str, list]] = None
        self._quantity_types: dict[str, str] = {}

        # EMMO 1.0.4 changed units from classes to individuals
        self.units_are_individuals = self.ts.has(
            EMMO_IRI + "Metre", RDF.type, OWL.NamedIndividual
        )

        pf = "-prefixed" if include_prefixed else ""
        fname = f"units{pf}-{name}.pickle"
        cachedir = get_cachedir(create=True)
        cachefile = cachedir / fname
        if cache and cachefile.exists():
            with open(cachefile, "rb") as f:
                d = pickle.load(f)  # noqa: S301
                self.units = d["units"]
                self.quantities = d["quantities"]
                self.constants = d["constants"]
        else:
            print("* caching units... ", end="", flush=True, file=sys.stderr)  # noqa: T201
            self.units = self._parse_units(include_prefixed=include_prefixed)
            print(  # noqa: T201
                "done\n* caching quantities... ",
                end="",
                flush=True,
                file=sys.stderr,
            )
            self.quantities = self._parse_quantities(constants=False)
            print(  # noqa: T201
                "done\n* caching constants... ",
                end="",
                flush=True,
                file=sys.stderr,
            )
            self.constants = self._parse_quantities(constants=True)
            print("done", file=sys.stderr)  # noqa: T201

            if cache is not None:
                d = {
                    "units": self.units,
                    "quantities": self.quantities,
                    "constants": self.constants,
                }
                with atomic_write(cachefile) as tmp, open(tmp, "wb") as f:
                    pickle.dump(d, f)

        self.url = url
        self.name = name
        self.formalisation = formalisation
        self.cachedir = cachedir
        self.cachefile = cachefile

    def _emmo_unit_iris(self, include_prefixed: bool = False) -> list:
        """Return a list with the IRIs of all EMMO units.

        If `include_prefixed` is true, also return prefixed units.
        """
        if self.units_are_individuals:
            # A unit is an individual with a dimension string inherited
            # from its type
            dimstrs = self._get_dimension_maps()[1]
            units = []
            for iri, _, _ in self.ts.triples(
                predicate=RDF.type, object=OWL.NamedIndividual
            ):
                classes = set(self._superclasses(iri))
                if not any(cls in dimstrs for cls in classes):
                    continue
                if include_prefixed or self.ns.PrefixedUnit not in classes:
                    units.append(iri)
            return sorted(units)

        prefixfilter = (
            ""
            if include_prefixed
            else (
                "FILTER NOT EXISTS "
                f"{{ ?unit rdfs:subClassOf <{self.ns.PrefixedUnit}> . }}"
            )
        )
        query = f"""
        PREFIX rdfs: <{RDFS}>
        SELECT ?unit
        WHERE {{
          ?unit rdfs:subClassOf+ ?dimunit .
          ?dimunit rdfs:subClassOf ?r .
          ?r owl:onProperty <{self.ns.hasDimensionString}> .
          {prefixfilter}
        }}
        """
        # Bug in mupy... seems to be fixed in master
        return [iri for (iri,) in self.ts.query(query)]  # type: ignore

    def _emmo_quantity_iris(self, constants: bool = False) -> list:
        """Return a list with the IRIs of all EMMO quantities.

        If `constants` is true, only physical constants are returned,
        otherwise all quantities, but physical constants are returned.
        """
        # Note, we liberately do not include
        #
        #    ?q rdfs:subClassOf+ <{EMMO.Quantity}> .
        #
        # in the query, since that makes it very slow.
        constonly = "" if constants else "NOT"
        query = f"""
        PREFIX rdfs: <{RDFS}>
        PREFIX owl: <{OWL}>
        SELECT ?q
        WHERE {{
          # {{
          #   SELECT ?q WHERE {{
          #     ?q rdfs:subClassOf+ <{EMMO.Quantity}> .
          #   }}
          # }}
          ?q rdfs:subClassOf* ?r .
          ?r owl:onProperty <{self.ns.hasMeasurementUnit}> .
          FILTER {constonly} EXISTS {{
            ?q rdfs:subClassOf+ <{self.ns.PhysicalConstant}> .
          }}
          FILTER (!isBlank(?q))
        }}
        """
        # Bug in mupy... seems to be fixed in master
        return [iri for (iri,) in self.ts.query(query)]  # type: ignore

    def _get_unit_symbols(self, iri: str) -> list:
        """Return a list with unit symbols for unit with the given IRI.

        Symbols from `emmo:unitSymbolValue` come first, followed by
        symbols from annotations.  Within each group, symbols are sorted,
        since the iteration order of the triplestore may differ between
        processes.
        """
        if self.units_are_individuals:
            symbols = sorted(
                str(symbol)
                for symbol in self.ts.value(
                    iri, self.ns.unitSymbolValue, any=None
                )
            )
        else:
            symbols = sorted(
                str(r["value"])
                for r in self.ts.restrictions(
                    iri, self.ns.unitSymbolValue, type="value"
                )
            )
        annotated = sorted(
            str(symbol)
            for symbol in self.ts.value(iri, self.ns.unitSymbol, any=None)
        )
        symbols.extend(f"1{s}" if s.startswith("/") else s for s in annotated)
        return symbols

    def _get_dimension_maps(self) -> "tuple[dict, dict, dict]":
        """Return dicts used for looking up dimension strings.

        Returns a tuple of three dicts:
            - parents: maps a class to a sorted list of its direct
              superclasses (rdfs:subClassOf) and an individual to its
              types (rdf:type).
            - dimstrs: maps a hasDimensionString restriction to its
              dimension string.
            - measurement_units: maps a hasMeasurementUnit restriction to
              its unit (owl:someValuesFrom).

        The dicts are created on first call by reading the triplestore
        once.  This is much faster than doing a SPARQL query with a
        `rdfs:subClassOf+` property path for every unit and quantity.
        """
        maps = self._dimension_maps
        if maps is None:
            parents: dict[str, list] = {}
            for s, _, o in self.ts.triples(predicate=RDFS.subClassOf):
                parents.setdefault(s, []).append(o)
            for s, _, o in self.ts.triples(predicate=RDF.type):
                if not o.startswith(str(OWL)):
                    parents.setdefault(s, []).append(o)
            for superclasses in parents.values():
                superclasses.sort()

            onprop = {
                s: o for s, _, o in self.ts.triples(predicate=OWL.onProperty)
            }
            dimstr_prop = self.ns.hasDimensionString
            dimstrs = {
                s: o
                for s, _, o in self.ts.triples(predicate=OWL.hasValue)
                if onprop.get(s) == dimstr_prop
            }
            unit_prop = self.ns.hasMeasurementUnit
            measurement_units = {
                s: o
                for s, _, o in self.ts.triples(predicate=OWL.someValuesFrom)
                if onprop.get(s) == unit_prop
            }
            maps = (parents, dimstrs, measurement_units)
            self._dimension_maps = maps
        return maps

    def _get_emmo_version(self) -> str:
        """Return the EMMO version of the unit ontology."""
        if self._emmo_version is None:
            try:
                self._emmo_version = get_emmo_version(self.ts)
            except UnitError:
                # No EMMO version IRI. Infer from how units are represented.
                self._emmo_version = (
                    EMMO_INDIVIDUAL_UNITS_VERSION
                    if self.units_are_individuals
                    else "1.0.3"
                )
        return self._emmo_version

    emmo_version = property(
        _get_emmo_version,
        doc="EMMO version of the unit ontology.",
    )

    def get_quantity_type(self, unit_iri: str) -> str:
        """Return the IRI of the quantity class that best corresponds to
        the unit with IRI `unit_iri`.

        EMMO relates quantity classes to unit classes (like
        `emmo:LengthUnit`) via `emmo:hasMeasurementUnit` restrictions.
        Since several quantity classes may refer to the same unit class,
        the quantity class is selected as follows:

        1. The quantity class whose preferred label is the label of the
           unit class without the "Unit" suffix.  Ex: `emmo:Length` for
           `emmo:LengthUnit`.
        2. The quantity class that is a superclass of all the other
           quantity classes referring to the unit class.
        3. Otherwise `emmo:PhysicalQuantity`.
        """
        if unit_iri in self._quantity_types:
            return self._quantity_types[unit_iri]

        parents, _, measurement_units = self._get_dimension_maps()
        if self._unitclass_quantities is None:
            d: dict[str, list] = defaultdict(list)
            for cls, superclasses in parents.items():
                for r in superclasses:
                    if r in measurement_units:
                        d[measurement_units[r]].append(cls)
            for quantities in d.values():
                quantities.sort()
            self._unitclass_quantities = dict(d)
        unitclass_quantities = self._unitclass_quantities

        def label(iri):
            return str(
                self.ts.value(iri, SKOS.prefLabel, default="", any=True)
            )

        qtype = PHYSICAL_QUANTITY
        for cls in (unit_iri, *self._superclasses(unit_iri)):
            candidates = unitclass_quantities.get(cls)
            if not candidates:
                continue
            unitlabel = label(cls)
            matches = [
                c
                for c in candidates
                if unitlabel.endswith("Unit") and label(c) == unitlabel[:-4]
            ]
            if not matches:
                cset = set(candidates)
                matches = [
                    c
                    for c in candidates
                    if not any(s in cset for s in self._superclasses(c))
                ]
            if len(matches) == 1:
                qtype = matches[0]
            break

        self._quantity_types[unit_iri] = qtype
        return qtype

    def _superclasses(self, iri: str) -> "Generator[str, None, None]":
        """Generate all superclasses of `iri` (rdfs:subClassOf+) in
        breadth-first order.

        If `iri` is an individual, its types and their superclasses are
        generated."""
        parents = self._get_dimension_maps()[0]
        visited = set()
        queue = deque(parents.get(iri, ()))
        while queue:
            cls = queue.popleft()
            if cls not in visited:
                visited.add(cls)
                yield cls
                queue.extend(parents.get(cls, ()))

    def _get_unit_dimension_string(self, iri: str) -> str:
        """Return the dimension string for unit with the given IRI."""
        dimstrs = self._get_dimension_maps()[1]
        for cls in self._superclasses(iri):
            if cls in dimstrs:
                return dimstrs[cls]
        raise MissingDimensionStringError(iri)

    def _get_quantity_dimension_string(self, iri: str) -> str:
        """Return the dimension string for quantity with the given IRI."""
        measurement_units = self._get_dimension_maps()[2]
        for cls in self._superclasses(iri):
            if cls in measurement_units:
                try:
                    return self._get_unit_dimension_string(
                        measurement_units[cls]
                    )
                except MissingDimensionStringError:
                    pass
        raise MissingDimensionStringError(iri)

    def _parse_dimension_string(self, dimstr: str) -> "Any":
        # TODO: replace return type with namedtuple when that is supported
        # by mupy
        """Parse dimension string and return it as a named tuple."""
        m = re.match(
            "^T([+-][1-9][0-9]*|0) L([+-][1-9][0-9]*|0) M([+-][1-9][0-9]*|0) "
            "I([+-][1-9][0-9]*|0) [ΘϴH]([+-][1-9][0-9]*|0) "
            "N([+-][1-9][0-9]*|0) J([+-][1-9][0-9]*|0)$",
            dimstr,
        )
        if m:
            return Dimension(*[int(d) for d in m.groups()])
        raise InvalidDimensionStringError(dimstr)

    def _parse_unitname(self, unitname: str) -> "tuple[float, dict]":
        """Parse CamelCase unit name and return a multiplication factor (from
        prefixes) and a dict mapping each unit component to its power.

        """
        exp = {
            "Square": 2,
            "Cube": 3,
            "Cubic": 3,
            "Quartic": 4,
            "Quintic": 5,
            "Sextic": 6,
            "Septic": 7,
            "Heptic": 7,
            "Octic": 8,
            "Nonic": 9,
        }
        # TODO: infer prefixes from EMMO (requires inferred ontology or
        # current dev branch)
        prefixes = {
            "Quecto": 1e-30,
            "Ronto": 1e-27,
            "Yocto": 1e-24,
            "Zepto": 1e-21,
            "Atto": 1e-18,
            "Femto": 1e-15,
            "Pico": 1e-12,
            "Nano": 1e-9,
            "Micro": 1e-6,
            "Milli": 1e-3,
            "Centi": 1e-2,
            "Deci": 1e-1,
            "Deca": 1e1,
            "Hecto": 1e2,
            "Kilo": 1e3,
            "Mega": 1e6,
            "Giga": 1e9,
            "Tera": 1e12,
            "Peta": 1e15,
            "Exa": 1e18,
            "Zetta": 1e21,
            "Yotta": 1e24,
            "Ronna": 1e27,
            "Quetta": 1e30,
        }
        d = {}
        sign = power = 1
        mult = prefix = 1.0
        for token in re.split("(?<!^)(?=[A-Z])", unitname):
            if token in ("Per", "Reciprocal"):
                sign, power, prefix = -1, 1, 1.0
            elif token in exp:
                power = exp[token]
            elif token in prefixes:
                prefix = prefixes[token]
            elif token in self.units:
                mult *= prefix ** (sign * power)
                d[token] = sign * power
                power, prefix = 1, 1.0
            else:
                raise MissingUnitError(
                    f"No such unit (or prefix or degree): {token}"
                )
        return mult, d

    def _parse_units(self, include_prefixed=False) -> "dict[str, AttrDict]":
        """Parse EMMO units and return them as an iterator over named
        tuples.

        Arguments:
            include_prefixed: Whether to return prefixed units.

        Returns:
            Dict mapping unit names to AttrDicts with describing the unit.
            See the get_unit() method for details.

        """
        d = {}
        for iri in self._emmo_unit_iris(include_prefixed=include_prefixed):
            name = str(self.ts.value(iri, SKOS.prefLabel))
            description = self._get_description(iri)
            dimstr = str(self._get_unit_dimension_string(iri))
            dimension = self._parse_dimension_string(dimstr)
            mult = self._get_unit_value(iri, self.ns.hasSIConversionMultiplier)
            offset = self._get_unit_value(iri, self.ns.hasSIConversionOffset)
            # A missing multiplier means one, except for non-SI units,
            # whose conversion to SI then is unknown.  Units with no
            # multiplier and offset are regarded as SI coherent, since
            # older versions of EMMO don't classify all SI units as such.
            classes = set(self._superclasses(iri))
            non_si = self.ns.NonSIUnit in classes
            if mult is None and not non_si:
                mult = 1.0
            coherent = self.ns.SICoherentUnit in classes or (
                not non_si and mult == 1.0 and not offset
            )
            qudtIRI = self.ts.value(iri, self.ns.qudtReference, any=True)
            omIRI = self.ts.value(iri, self.ns.omReference, any=True)

            for unitCodeIRI in (SCHEMA.unitCode, self.ns.uneceCommonCode):
                unitCode = self.ts.value(iri, unitCodeIRI)
                if unitCode:
                    break

            d[name] = AttrDict(
                name=name,
                description=description,
                # Sort, since the iteration order of the triplestore may
                # differ between processes
                aliases=sorted(
                    str(s) for s in self.ts.value(iri, SKOS.altLabel, any=None)
                ),
                symbols=self._get_unit_symbols(iri),
                dimension=dimension,
                emmoIRI=iri,
                qudtIRI=str(qudtIRI) if qudtIRI else None,
                omIRI=str(omIRI) if omIRI else None,
                ucumCodes=sorted(
                    str(s)
                    for s in self.ts.value(iri, self.ns.ucumCode, any=None)
                ),
                unitCode=str(unitCode) if unitCode else None,
                multiplier=float(mult) if mult is not None else None,
                offset=float(offset) if offset is not None else None,
                coherent=coherent,
                siAccepted=self.ns.SIAcceptedUnit in classes,
            )
        return d

    def _get_description(self, iri: str) -> "Optional[str]":
        """Return elucidation or definition of `iri`."""
        description = self.ts.value(iri, self.ns.elucidation, any=True)
        if not description:
            description = self.ts.value(iri, self.ns.definition, any=True)
        return description

    def _get_unit_value(self, iri: str, prop: str) -> "Any":
        """Return the value of data property `prop` for the unit `iri`.

        The value is given directly if units are individuals, otherwise
        with a value restriction.  None is returned if there is no value.
        """
        if self.units_are_individuals:
            return self.ts.value(iri, prop, any=True)
        restrictions = list(self.ts.restrictions(iri, property=prop))
        return restrictions[0]["value"] if restrictions else None

    def _parse_quantities(self, constants: bool) -> "dict[str, AttrDict]":
        """Parse EMMO quantities and return them as an iterator over named
        tuples.

        Arguments:
            constants: If true, only parse phycical constants. Otherwise,
                parse all quantities, but physical constants.

        Returns:
            Dict mapping quantity names to AttrDicts with describing the
                quantity.  See the get_quantity() method for details.
        """
        d = {}
        for iri in self._emmo_quantity_iris(constants=constants):
            name = str(self.ts.value(iri, SKOS.prefLabel))
            description = self._get_description(iri)
            try:
                dimstr = str(self._get_quantity_dimension_string(iri))
            except MissingDimensionStringError:
                # Skip general quantity classes with no dimension string
                continue
            dimension = self._parse_dimension_string(dimstr)
            qudtIRI = self.ts.value(iri, self.ns.qudtReference, any=True)
            omIRI = self.ts.value(iri, self.ns.omReference, any=True)
            iupacIRI = self.ts.value(iri, self.ns.iupacReference, any=True)
            iso80000Ref = self.ts.value(
                iri, self.ns.ISO80000Reference, any=True
            )

            d[name] = AttrDict(
                name=name,
                description=description,
                # Sort, since the iteration order of the triplestore may
                # differ between processes
                aliases=sorted(
                    str(s) for s in self.ts.value(iri, SKOS.altLabel, any=None)
                ),
                dimension=dimension,
                emmoIRI=iri,
                qudtIRI=str(qudtIRI) if qudtIRI else None,
                omIRI=str(omIRI) if omIRI else None,
                iupacIRI=str(iupacIRI) if iupacIRI else None,
                iso80000Ref=str(iso80000Ref) if iso80000Ref else None,
            )
        return d

    def get_unit(
        self,
        name: "Optional[str]" = None,
        symbol: "Optional[str]" = None,
        iri: "Optional[str]" = None,
        unitCode: "Optional[str]" = None,
    ) -> AttrDict:
        """Find unit by one of the arguments and return a dict describing it.

        Arguments:
            name: Search for unit by name. May also be an IRI. Ex: "Ampere"
            symbol: Search for unit by symbol or UCUM code. Ex: "A", "km"
            iri: Search for unit by IRI.
            unitCode: Search for unit by UNECE common code. Ex: "MTS"

        Returns:
            dict: A dict with attribute access describing the unit. The dict
            has the following keys:

            - name: Preferred label.
            - description: Unit description.
            - aliases: List of alternative labels.
            - symbols: List with unit symbols.
            - dimension: Named tuple with quantity dimension.
            - emmoIRI: IRI of the unit in the EMMO ontology.
            - qudtIRI: IRI of the unit in the QUDT ontology.
            - omIRI: IRI of the unit in the OM ontology.
            - ucumCodes: List of UCUM codes for the unit.
            - unitCode: UNECE common code for the unit.
            - multiplier: Unit multiplier.  None if the conversion to SI
              is not known.
            - offset: Unit offset.
            - coherent: Whether the unit is a SI coherent unit.
            - siAccepted: Whether the unit is accepted for use with SI.
        """
        if name and name in self.units:
            return self.units[name]

        if not iri and name and ":" in name:  # allow name to be an IRI
            r = urlparse(name)
            if r.scheme and r.netloc:
                iri = name

        for unit in self.units.values():
            if name and name in unit.aliases:
                return unit
            if symbol and (symbol in unit.symbols or symbol in unit.ucumCodes):
                return unit
            if iri and iri in (unit.emmoIRI, unit.qudtIRI, unit.omIRI):
                return unit
            if unitCode and unitCode == unit.unitCode:
                return unit

        # As a fallback, try case insensitive search for labels
        if name:
            lowername = name.lower()
            for unit in self.units.values():
                if lowername == unit.name.lower() or lowername in set(
                    s.lower() for s in unit.aliases
                ):
                    return unit

        msg = (
            f"name={name}"
            if name
            else (
                f"symbol={symbol}"
                if symbol
                else (
                    f"iri={iri}"
                    if iri
                    else (
                        f"unitCode={unitCode}"
                        if unitCode
                        else "missing search argument"
                    )
                )
            )
        )
        raise MissingUnitError(msg)

    def write_pint_units(self, filename: "Union[str, Path]") -> None:
        """Write Pint units definition to `filename`."""

        # For now, include prefixes and base units...
        # TODO: infer from ontology
        content: list = [
            "# Pint units definitions file",
            (
                f"# Created with tripper.units from {self.formalisation} "
                f"- {self.name}"
            ),
            "",
            "@defaults",
            "    group = international",
            "    system = SI",
            "@end",
            "",
            "# Decimal prefixes",
            "Quecto- = 1e-30 = q-",
            "Ronto- = 1e-27 = r-",
            "Yocto- = 1e-24 = y-",
            "Zepto- = 1e-21 = z-",
            "Atto- =  1e-18 = a-",
            "Femto- = 1e-15 = f-",
            "Pico- =  1e-12 = p-",
            "Nano- =  1e-9  = n-",
            "Micro- = 1e-6  = µ- = μ- = u-",
            "Milli- = 1e-3  = m-",
            "Centi- = 1e-2  = c-",
            "Deci- =  1e-1  = d-",
            "Deca- =  1e+1  = da- = deka-",
            "Hecto- = 1e2   = h-",
            "Kilo- =  1e3   = k-",
            "Mega- =  1e6   = M-",
            "Giga- =  1e9   = G-",
            "Tera- =  1e12  = T-",
            "Peta- =  1e15  = P-",
            "Exa- =   1e18  = E-",
            "Zetta- = 1e21  = Z-",
            "Yotta- = 1e24  = Y-",
            "Ronna- = 1e27  = R-",
            "Quetta- = 1e30 = Q-",
            "",
            "# Binary prefixes",
            "Kibi- = 2**10 = Ki-",
            "Mebi- = 2**20 = Mi-",
            "Gibi- = 2**30 = Gi-",
            "Tebi- = 2**40 = Ti-",
            "Pebi- = 2**50 = Pi-",
            "Exbi- = 2**60 = Ei-",
            "Zebi- = 2**70 = Zi-",
            "Yobi- = 2**80 = Yi-",
            "",
            "# Base units",
            "Second = [Time] = s = second",
            "Metre = [Length] = m = metre = meter",
            # Note: gram is used instead of kilogram to get prefixes right...
            "Gram = [Mass] = g = gram",
            "Ampere = [ElectricCurrent] = A = ampere",
            "Kelvin = [ThermodynamicTemperature]; offset: 0 = K = kelvin",
            "Mole = [AmountOfSubstance] = mole = mol",
            "Candela = [LuminousIntensity] = cd = candela",
            "",
            "# Units",
            "Kilogram = 1000*Gram = kg = kilogram",
        ]

        # Regex that converts "CamelCase" to "snake_case".
        # Keeps a sequence of uppercase together.
        # Ex: HTTPResponseCodeXYZ -> http_response_code_xyz
        snake_pattern = re.compile(
            r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])"
        )

        # Units
        skipunits = {
            "Second",
            "Metre",
            "Gram",
            "Kilogram",
            "Ampere",
            "Kelvin",
            "Mole",
            "Candela",
        }

        # Pint requires that symbols and aliases are unique.  Assign each
        # symbol to the first unit that claims it, in order of priority.
        # Within each round, SI coherent units take precedence, followed
        # by units accepted for use with SI.  Hence, "K" is Kelvin and not
        # Kayser.
        ordered = sorted(
            self.units.items(),
            key=lambda item: (
                not item[1].get("coherent", False),
                not item[1].get("siAccepted", False),
            ),
        )
        forbidden_chars = ".·/*-"
        table = str.maketrans(
            {"[": None, "]": None, " ": "_", "{": "_", "}": "_"}
        )
        symbolkeys: dict[str, str] = {}  # maps symbol to unit key
        realsymbols = set()  # symbols that are not codes or aliases

        def addsymbol(symbol, key, real=False):
            """Assign `symbol` to unit `key`, if it is valid and free."""
            if symbol and not any(c in symbol for c in forbidden_chars):
                symbol = symbol.translate(table)
                if symbol not in symbolkeys:
                    symbolkeys[symbol] = key
                    if real:
                        realsymbols.add(symbol)

        # Round 1: first symbol of each unit
        for key, unit in ordered:
            if unit.symbols:
                addsymbol(unit.symbols[0], key, real=True)
        # Round 2: other symbols
        for key, unit in ordered:
            for symbol in unit.symbols[1:]:
                addsymbol(symbol, key, real=True)
        # Round 3: UCUM codes and UNECE common codes
        for key, unit in ordered:
            for symbol in unit.ucumCodes + [unit.unitCode]:
                addsymbol(symbol, key)
        # Round 4: aliases (skos:altLabel)
        for key, unit in ordered:
            for alias in unit.aliases:
                addsymbol(alias, key)

        # Map unit keys to list of symbols
        symbols = defaultdict(list)
        for symbol, key in symbolkeys.items():
            symbols[key].append(symbol)

        for key, unit in self.units.items():
            if unit.name in skipunits:
                continue

            baseexpr = base_unit_expression(unit.dimension)
            mult = f"{unit.multiplier} * " if unit.multiplier != 1.0 else ""
            if unit.multiplier or unit.offset:
                if unit.multiplier and unit.offset:
                    s = [
                        f"{unit.name} = {mult}{baseexpr}; "
                        f"offset: {-unit.offset}"
                    ]
                elif unit.multiplier:
                    s = [f"{unit.name} = {mult}{baseexpr}"]
                elif unit.offset:
                    s = [f"{unit.name} = {baseexpr}; offset: {-unit.offset}"]
                else:
                    raise AssertionError("should never happen")
            elif baseexpr == "1":
                s = [f"{unit.name} = []"]
            else:
                s = [f"{unit.name} = {baseexpr}"]

            # The first real symbol is the Pint symbol.  Other symbols,
            # codes and labels are added as aliases.
            real = [x for x in symbols[key] if x in realsymbols]
            s.append(f" = {real[0] if real else '_'}")

            # Add snake_case name as alias, unless it is used by another unit
            snake = snake_pattern.sub("_", unit.name).lower()
            if snake != unit.name and symbolkeys.get(snake, key) == key:
                s.append(f" = {snake}")

            s.extend(
                f" = {alias}"
                for alias in symbols[key]
                if alias not in real[:1] and alias != snake
            )

            # IRIs cannot be added to unit registry since they contain
            # invalid characters like ':', '/' and '#'.
            #
            # for iri in unit.emmoIRI, unit.qudtIRI, unit.omIRI:
            #     if iri and f" = {iri}" not in s:
            #         s.append(f" = {iri}")

            content.append("".join(s))

        # Quantities
        content.append("")
        content.append("# Quantities:")
        dimensions = [getattr(Dimension, d).__doc__ for d in Dimension._fields]
        for q in self.quantities.values():
            if q.name in dimensions:
                continue
            expr = [
                f"[{dim}]" if exp == 1 else f"[{dim}]**{exp}"
                for dim, exp in zip(dimensions, q.dimension)
                if exp
            ]
            content.append(f"[{q.name}] = " + " * ".join(expr))

        # Constants
        # TODO: Add physical constants. See the PINT constants_en.txt file.

        # Unit systems
        content.extend(
            [
                "",
                "# Unit systems:",
                "@system SI",
                "    Second",
                "    Metre",
                "    Kilogram",
                "    Ampere",
                "    Kelvin",
                "    Mole",
                "    Candela",
                "@end",
            ]
        )

        with open(filename, "w", encoding="utf-8") as f:
            f.write("\n".join(content) + "\n")

    def clear_cache(self) -> None:
        """Clear caches used by this Units object."""
        cachefile = self.cachefile
        if cachefile.exists():
            cachefile.unlink()

        tsfile = self.cachedir / f"{self.name}.ntriples"
        if tsfile.exists():
            tsfile.unlink()


class Unit(pint.Unit):
    """A subclass of pint.Unit with additional methods and properties."""

    def _get_info(self) -> dict:
        """Return a dict with attribute access describing the unit.

        SeeAlso:
            tripper.units.UnitRegistry.get_unit_info()
        """
        ureg = self._REGISTRY
        return ureg.get_unit_info(str(self))

    info = property(
        lambda self: self._get_info(),
        doc="Dict with attribute access describing this unit.",
    )
    name = property(
        lambda self: self._get_info().name,
        doc="Preferred label of the unit in the ontology.",
    )
    emmoIRI = property(
        lambda self: self._get_info().emmoIRI,
        doc="IRI of the unit in the EMMO ontology.",
    )
    qudtIRI = property(
        lambda self: self._get_info().qudtIRI,
        doc="IRI of the unit in the QUDT ontology.",
    )
    omIRI = property(
        lambda self: self._get_info().omIRI,
        doc="IRI of the unit in the OM ontology.",
    )


class Quantity(pint.Quantity):
    """A subclass of pint.Quantity with support for tripper.units."""

    def _get_dimension(self) -> Dimension:
        """Return a Dimension object with the dimensionality of this
        quantity.
        """

        def asint(x):
            """Convert floats close to whole integers to int."""
            return int(x) if abs(int(x) - x) < 1e-7 else x

        q = self.to_base_units()
        return Dimension(
            *tuple(
                asint(
                    q.u.dimensionality.get(
                        f"[{getattr(Dimension, dim).__doc__}]", 0
                    )
                )
                for dim in Dimension._fields
            )
        )

    def to_ontology_units(self) -> "Quantity":
        """Return new quantity rescale to a unit with the same
        dimensionality that exists in the ontology.

        Notes:
            This function tries to select the "simplest" unit among all the
            units with compatible physical dimensionality in the ontology.

            This is done according to the following heuristics:

            1. Find units with compatible physical dimensionality in the
               ontology.
               SI coherent units and units accepted for use with SI are
               preferred.  Units with unknown conversion to SI are
               ignored.
            2. Among these units, select the unit that minimises the absolute
               value of the sum of the powers of each unit component.

               Example: among the units

                   Pa = Pa^1       -> sum=1
                   J/m^3 = J^1/m^3 -> sum=1+3=4
                   N/m^2 = N^1/m^2 -> sum=1+2=3

               Pa will be selected.
            3. If two units have the same sum, the unit that minimises
               `log10(magnitude/5)` is selected, where `magnitude` is the
               magnitude of the quantity when expressed in SI base units.
            4. Units with an UNECE common code are preferred over equally
               ranked units without.

            A quantity without unit (like `ureg.Quantity(2)`) is returned
            unchanged.

        """
        ureg = self._REGISTRY
        units = ureg._get_tripper_units()

        # A quantity without unit is returned unchanged.  There is no
        # unit individual for "one" in EMMO.
        if _is_unitless(self):
            return ureg.Quantity(self.m, "dimensionless")

        # Keep the unit if it exists in the ontology.  Check the name
        # before the symbol, since symbols may be ambiguous (e.g. "K" is
        # the symbol of both Kelvin and Kayser).
        if str(self.u) in units.units:
            return ureg.Quantity(self.m, str(self.u))
        try:
            return self.m * ureg.get_unit(symbol=f"{self.u:~P}")
        except (MissingUnitError, pint.OffsetUnitCalculusError):
            pass

        dim = self._get_dimension()
        compatible_units = []
        for info in units.units.values():
            # Skip units with unknown conversion to SI units
            if info.dimension == dim and info.multiplier is not None:
                q = self.to(info.name)
                try:
                    d = units._parse_unitname(info.name)
                except MissingUnitError:
                    d = 1.0, {q.u.name: 1}
                compatible_units.append((info.name, q.m, d))

        # Prefer SI coherent units and units accepted for use with SI
        preferred = [
            x
            for x in compatible_units
            if units.units[x[0]].get("coherent")
            or units.units[x[0]].get("siAccepted")
        ]
        if preferred:
            compatible_units = preferred

        def sortkey(x):
            """Returns sort key for `compatible_units`."""
            # This function prioritise compact unit expression with
            # small exponents.  Lower priority is given to pre-factor
            # close to five.
            name, m, (_, d) = x
            score = 100 * sum(abs(v) for v in d.values()) + abs(
                math.log10(m / 5)
            )
            return score, units.units[name].unitCode is None

        compatible_units.sort(key=sortkey)
        name, mult, _ = compatible_units[0]
        return ureg.Quantity(mult, name)

    def ito_ontology_units(self) -> None:
        """Inplace rescale to ontology units."""
        q = self.to_ontology_units()
        self.ito(q.u)

    dimension = property(
        lambda self: self._get_dimension(),
        doc="Named tuple with the SI dimensionality of the quantity.",
    )


class UnitRegistry(pint.UnitRegistry):
    """A subclass of pint.UnitRegistry with support for loading units
    from ontologies.
    """

    Unit: "TypeAlias" = Unit
    Quantity: "TypeAlias" = Quantity

    def __init__(
        self,
        *args: "Any",
        ts: "Optional[Triplestore]" = None,
        url: "Optional[Union[str, Path]]" = None,
        format: "Optional[str]" = None,
        name: "Optional[str]" = None,
        formalisation: str = "emmo",
        include_prefixed: bool = False,
        cache: "Optional[bool]" = True,
        emmo_version: "Optional[str]" = None,
        **kwargs: "Any",
    ) -> None:
        """Initialise a Units class from triplestore `ts`

        Arguments:
            args: Positional arguments passed to pint.UnitRegistry().
            ts: Triplestore object containing the ontology to load
                units from.
            url: URL (or path) to triplestore from where to load the unit
                definitions if `ts` is not given.
                Default: "https://w3id.org/emmo/{emmo_version}"
            format: Optional format of the source referred to by `url`.
            name: A (versioned) name for the triplestore. Used for caching.
                Ex: "emmo-1.0.0".
            formalisation: The ontological formalisation with which units
                and quantities are represented. Currently only "emmo" is
                supported.
            include_prefixed: Whether to also include prefixed units.
            cache: Whether to cache the unit table. If `cache` is:
                - True: Load cache if it exists, otherwise create new cache.
                - False: Don't load cache, but (over)write new cache.
                - None: Don't use cache.
            emmo_version: Version of EMMO to load units from if neither
                `ts` nor `url` are given.  Defaults to `EMMO_VERSION`.
                Ex: "1.0.3".
            kwargs: Keyword arguments passed to pint.UnitRegistry().

        Examples:
            >>> from tripper.units import UnitRegistry
            >>> ureg = UnitRegistry()
            >>> u = ureg.Metre
            >>> u
            <Unit('Metre')>

            >>> u.emmoIRI
            'https://w3id.org/emmo#Metre'

            >>> q = ureg.Quantity("3 h")
            >>> q
            <Quantity(3, 'Hour')>

            >>> q.u.qudtIRI
            'http://qudt.org/vocab/unit/HR'

        """
        url, name = _default_url_name(url, name, emmo_version)

        self._tripper_cachedir = get_cachedir(create=cache is not None)
        self._tripper_units = None
        self._tripper_unitsargs = {
            "ts": ts,
            "url": url,
            "format": format,
            "name": name,
            "formalisation": formalisation,
            "include_prefixed": include_prefixed,
            "cache": cache,
        }
        unitsfile = self._tripper_cachedir / f"units-{name}.txt"
        self._tripper_unitsfile = unitsfile

        # If no explicit `filename` is not provided, ensure that an unit
        # definition file has been created and assign `filename` to it.
        if "filename" not in kwargs:
            kwargs["filename"] = unitsfile
            if not unitsfile.exists():
                units = self._get_tripper_units()
                with atomic_write(unitsfile) as tmp:
                    units.write_pint_units(tmp)

        if cache:
            kwargs.setdefault("cache_folder", self._tripper_cachedir)

        super().__init__(*args, **kwargs)

    def parse_units(self, units, *args, **kwargs):
        """Parses a unit expression string and returns a UnitContainer object
        with canonical unit names."""
        try:
            return super().parse_units(units, *args, **kwargs)
        except pint.UndefinedUnitError:
            pass
        info = self.get_unit_info(symbol=units)
        return super().parse_units(info.name, *args, **kwargs)

    def _get_tripper_units(self) -> Units:
        """Returns a tripper.units.Units instance for the current ontology."""
        if not self._tripper_units:
            self._tripper_units = Units(
                **self._tripper_unitsargs  # type: ignore
            )
        return self._tripper_units  # type: ignore

    def get_unit(
        self,
        name: "Optional[str]" = None,
        symbol: "Optional[str]" = None,
        iri: "Optional[str]" = None,
        unitCode: "Optional[str]" = None,
    ) -> "Unit":
        """Return Pint unit matching the unit name, symbol, iri or unitCode
         as defined in the ontology.

        Arguments:
            name: Search for unit by name (prefLabel). May also be an IRI.
                Ex: "Ampere".
            symbol: Search for unit by symbol or UCUM code. Ex: "A", "km"
            iri: Search for unit by IRI.
            unitCode: Search for unit by UNECE common code. Ex: "MTS"

        Returns:
            Return matching Pint unit.

        Notes:
            The IRI of emmo:UnitOne gives `dimensionless`.  Prefixed EMMO
            units (like `emmo:MilliMetre`) are found by their IRI even if
            prefixed units are not included in the unit table.
        """
        if iri == UNIT_ONE:
            return self.dimensionless
        try:
            info = self.get_unit_info(
                name=name, symbol=symbol, iri=iri, unitCode=unitCode
            )
        except MissingUnitError:
            # Prefixed units are not included in the unit table by
            # default, but pint knows them by name
            if not (iri and iri.startswith(EMMO_IRI)):
                raise
            unitname = iri[len(EMMO_IRI) :]
            if unitname.startswith("EMMO_"):
                raise
            try:
                unit = self.parse_units(unitname)
            except (pint.UndefinedUnitError, MissingUnitError):
                raise MissingUnitError(f"iri={iri}") from None
            if str(unit) != unitname:
                raise MissingUnitError(f"iri={iri}") from None
            return unit
        return self(info.name).u

    def get_unit_info(
        self,
        name: "Optional[str]" = None,
        symbol: "Optional[str]" = None,
        iri: "Optional[str]" = None,
        unitCode: "Optional[str]" = None,
    ) -> AttrDict:
        """Return information about a unit name, symbol, iri or unitCode
         as defined in the ontology.

        Arguments:
            name: Search for unit by name (prefLabel). May also be an IRI.
                Ex: "Ampere"
            symbol: Search for unit by symbol or UCUM code. Ex: "A", "km"
            iri: Search for unit by IRI.
            unitCode: Search for unit by UNECE common code. Ex: "MTS"

        Returns:
            dict: A dict with attribute access describing the unit.
            The dict has the following keys:

            - name: Preferred label.
            - description: Unit description.
            - aliases: List of alternative labels.
            - symbols: List with unit symbols.
            - dimension: Named tuple with quantity dimension.
            - emmoIRI: IRI of the unit in the EMMO ontology.
            - qudtIRI: IRI of the unit in the QUDT ontology.
            - omIRI: IRI of the unit in the OM ontology.
            - ucumCodes: List of UCUM codes for the unit.
            - unitCode: UNECE common code for the unit.
            - multiplier: Unit multiplier for converting to the
              corresponding SI unit.
            - offset: Unit offset for converting to the corresponding SI unit.

        """
        units = self._get_tripper_units()
        return units.get_unit(
            name=name, symbol=symbol, iri=iri, unitCode=unitCode
        )

    def get_quantity(
        self,
        name: "Optional[str]" = None,
        iri: "Optional[str]" = None,
        iso80000Ref: "Optional[str]" = None,
        value: float = 1.0,
    ) -> "Quantity":
        """Convert quantity name, iri or iso80000ref in the ontology to a Pint
        quantity object.

        Arguments:
            name: Access quantity by its name (skos:prefLabel in the ontology).
                Ex: "Energy".
            iri: Access quantity by its IRI, which may refer to EMMO, QUDT,
                OM or IUPAC.
            iso80000Ref: Access quantity by its ISO80000 reference. Ex: 5-20-1
            value: Value of the quantity value in units of SI base units.

        """
        units = self._get_tripper_units()
        if name:
            if name not in units.quantities:
                raise MissingQuantityError(name)
            info = units.quantities[name]
        elif iri:
            iri_attr = "emmoIRI", "qudtIRI", "omIRI", "iupacIRI"
            found = False
            for info in units.quantities.values():
                for attr in iri_attr:
                    if info[attr] == iri:
                        found = True
                        break
                if found:
                    break
            else:
                raise MissingQuantityError(f"iri={iri}")
        elif iso80000Ref:
            for info in units.quantities.values():
                if info.iso80000Ref == iso80000Ref:
                    break
            else:
                raise MissingQuantityError(f"iso80000Ref={iso80000Ref}")
        else:
            raise ValueError(
                "Missing argument to get_quantity(). Either `name`, "
                "`iri` or `iso80000Ref` must be provided"
            )
        q = self.Quantity(value, base_unit_expression(info.dimension))
        return q.to_ontology_units()

    def load_quantity(self, ts: Triplestore, iri: str) -> Quantity:
        """Load quantity individual or (sub)class from the triplestore.

        Arguments:
            ts: Triplestore to load from.
            iri: IRI of quantity individual to load.

        Returns:
            Quantity: Pint representation of the quantity.

        Notes:
            The quantity must have a value, hence EMMO.Energy will return
            and exception since it is defined without a value in the ontology.
        """
        value, unit = load_emmo_quantity(ts, iri)
        return self.Quantity(
            value, self.get_unit(iri=unit) if ":" in unit else unit
        )

    def save_quantity(
        self,
        ts: Triplestore,
        q: Quantity,
        iri: str,
        type: "Optional[str]" = None,
        tbox: bool = False,
        si_datatype: "Optional[bool]" = None,
        annotations: "Optional[dict]" = None,
        emmo_version: str = "registry",
        nested: "Optional[bool]" = None,
    ) -> None:
        """Save a Pint quantity individual to triplestore.

        Arguments:
            ts: Triplestore to save to.
            q: Quantity to save.
            iri: IRI of the quantity in the triplestore.
            type: IRI of the type or superclass (if `tbox` is true) of the
                quantity.  Defaults to the EMMO quantity class
                corresponding to the unit of `q`.
            tbox: Whether to document the quantity in the tbox.
            si_datatype: Deprecated.  Whether to represent the value using
                the `emmo:SIQuantityDatatype` datatype, which was removed in
                EMMO 1.0.4.
            annotations: Additional annotations describing the quantity.
                Use Literal() for literal annotations.
            emmo_version: Which EMMO version the representation should be
                valid for.  Should be one of:
                - "registry": The EMMO version used by this unit registry.
                - "triplestore": The EMMO version loaded into `ts`.
                - An explicit EMMO version.  Ex: "1.0.3".
            nested: Whether to represent the value with the nested
                structure (`emmo:hasNumericalPart`).  The default is to
                use the flat structure (`emmo:dataValue`) with EMMO 1.0.4
                and later and the nested structure with earlier versions.

        """
        if emmo_version == "registry":
            emmo_version = self._get_tripper_units().emmo_version
        save_emmo_quantity(
            ts=ts,
            q=q if isinstance(q, Quantity) else as_tripper_quantity(q, self),
            iri=iri,
            type=type,
            tbox=tbox,
            si_datatype=si_datatype,
            annotations=annotations,
            emmo_version=emmo_version,
            nested=nested,
        )

    def clear_cache(self):
        """Clear caches related to this unit registry."""
        if self._tripper_unitsfile.exists():
            self._tripper_unitsfile.unlink()

        name = self._tripper_unitsargs["name"]
        include_prefixed = self._tripper_unitsargs["include_prefixed"]
        pf = "-prefixed" if include_prefixed else ""
        cachedir = self._tripper_cachedir
        ontofile = cachedir / f"units-{name}.ntriples"
        unitsfile = cachedir / f"units{pf}-{name}.pickle"
        nsfile = cachedir / f"namespace-{name}.cache"
        for path in ontofile, unitsfile, nsfile:
            if path.exists():
                path.unlink()

    def set_as_default(self) -> "Union[UnitRegistry, None]":
        """Set current unit registry as the default one.

        This unit registry can then be accessed with `get_ureg()`.

        Returns the previous default unit registry."""
        global _unit_reg
        old = _unit_reg
        _unit_reg = self
        return old
