"""Module for documenting datasets with Tripper.

The dataset documentation follows the [DCAT] structure and is exposed
as Python dicts with attribute access in this module.  The semantic
meaning of the keywords in this dict are defined by a [JSON-LD context].

High-level function for populating the triplestore from YAML documentation:

  - `save_datadoc()`: Save documentation from YAML file to the triplestore.

Functions for searching the triplestore:

  - `search()`: Get IRIs of matching entries in the triplestore.

Functions for working with the dict-representation:

  - `read_datadoc()`: Read documentation from YAML file and return it as dict.
  - `store()`: Store documentation to the triplestore.
  - `acquire()`: Load documentation from the triplestore.
  - `told()`: Extend documention to valid JSON-LD (represented as a Python
    dict)
  - `delete_iri()`: Remove documentation of resource with given IRI.
  - `delete()`: Remove documentation of matching resources.

---

[DCAT]: https://www.w3.org/TR/vocab-dcat-3/
[JSON-LD context]: https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tripper/context/0.2/context.json

"""

from __future__ import annotations

import contextlib
import datetime
import json
import logging
import re
import warnings
from pathlib import Path
from typing import TYPE_CHECKING

from tripper import (
    OWL,
    RDF,
    RDFS,
    XSD,
    Literal,
    Namespace,
    Triplestore,
)
from tripper.datadoc.context import Context, get_context
from tripper.datadoc.errors import (
    DatadocValueError,
    InvalidDatadocError,
    IRIExistsError,
    IRIExistsWarning,
    NoSuchTypeError,
    UnknownKeywordWarning,
    ValidateError,
)
from tripper.datadoc.keywords import Keywords, get_keywords
from tripper.datadoc.utils import add, asseq, get, getlabel, iriname
from tripper.errors import NamespaceError
from tripper.literal import Quantity, SIQuantityDatatype
from tripper.utils import (
    AttrDict,
    as_python,
    expand_iri,
    openfile,
    parse_literal,
)

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Sequence

    from tripper.datadoc.context import ContextType


# Local path (for fast loading) and URL to the JSON-LD context
CONTEXT_PATH = (
    Path(__file__).parent.parent / "context" / "0.3" / "context.json"
)
# TODO: fix IRI when merged to master
CONTEXT_URL = (
    "https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/"
    "master/tripper/context/0.3/context.json"
)

# Matches a full IRI (e.g. "https://example.com/a?b=c&d=e") or a prefixed
# IRI (e.g. "ex:a").  After the colon, any character is allowed except
# whitespace and the characters that are not allowed in IRIs (RFC 3987).
MATCH_IRI = re.compile(r'^([a-zA-Z_][a-zA-Z0-9_.+-]*)?:[^\s<>"{}|\\^`]+$')

# Python types (other than str, int, float and bool) that are converted
# to literals by told().  They are stored as the text that represents
# them in RDF, e.g. "2025-08-18T00:00:00" for a datetime.
LITERAL_TYPES: tuple = (
    datetime.datetime,
    datetime.date,
    datetime.time,
    datetime.timedelta,
    bytes,
    bytearray,
)

logger = logging.getLogger(__name__)


def _get_range(keyword: str, keywords: Keywords | None = None):
    """Return the range of `keyword`.

    If `keywords` is None, the keywords for the default theme are used.
    """
    keywords = get_keywords(keywords=keywords)
    return keywords[keyword].range


def show(obj, indent=2) -> None:
    """Print object to screen as pretty json."""
    if isinstance(obj, (bytes, str)):
        d = json.loads(obj)
    elif isinstance(obj, Keywords):
        d = obj.get_context()
    elif isinstance(obj, Context):
        d = obj.get_context_dict()
    else:
        d = obj
    print(json.dumps(d, indent=indent))  # noqa: T201


def told(
    descr: dict | list,
    type: str | None = None,
    theme: str | Sequence[str] | None = "ddoc:datadoc",
    keywords: Keywords | None = None,
    context: Context | None = None,
    prefixes: dict | None = None,
    emmo_version: str = "registry",
) -> AttrDict:
    """Return an updated copy of data description `descr` as valid JSON-LD.

    The following transformations are performed:

    - insert @type keywords
    - expand IRIs and substitute @id and @type in `statements` keyword
    - expand IRIs and substitute @id and @type in `mappings` keyword
    - insert mappings from `mappingURL` keyword (uses `mappingFormat`)
    - convert pint quantities to anonymous EMMO quantity individuals

    Arguments:
        descr: Documenting of one or several resources to be represented as
            JSON-LD.  Supports both single- and multi-resource dicts.
        type: Type of data to save.  Should be one of the resource types
            defined in `keywords`.
        keywords: Keywords object with keywords definitions.  If not provided,
            only default keywords are considered.
        context: Optional context object. It will be updated from the input
            data documentation `descr`.
        prefixes: Dict with prefixes in addition to those known in keywords
            or included in the JSON-LD context.
        emmo_version: Which EMMO version the representation of pint
            quantities should be valid for.  Should be either "registry"
            (the EMMO version used by the unit registry) or an explicit
            EMMO version.  Ex: "1.0.3".

    Returns:
        Dict with an updated copy of `descr` as valid JSON-LD.

    """

    single = "@id", "@type", "@graph"
    multi = "keywordfile", "prefixes", "base"
    singlerepr = isinstance(descr, list) or any(s in descr for s in single)
    multirepr = any(s in descr for s in multi)
    if singlerepr and multirepr:
        raise InvalidDatadocError(
            "invalid mixture of single- and multi-resource dict"
        )

    if not singlerepr and "theme" in descr:
        keywords = get_keywords(
            keywords=keywords,
            theme=descr["theme"],  # type: ignore
        )
    else:
        keywords = get_keywords(keywords=keywords, theme=theme)

    if prefixes:
        keywords.add(prefixes, redefine="allow")

    resources = keywords.data.resources

    # Whether the context has been copied. Used within addcontext()
    context_copied = False

    def addcontext(d: dict):
        """Make a copy of context (but only once) and add `d` to it."""
        nonlocal context, context_copied
        if context:
            if not context_copied:
                context = context.copy()
            if d:
                context.add_context(d)

    context = get_context(
        theme=theme,
        context=context,
        keywords=keywords,
        prefixes=prefixes,
        default_theme=None,
    )
    if isinstance(descr, dict) and "@context" in descr:
        addcontext(descr["@context"])

    if singlerepr:  # single-resource representation
        d = {"@context": context.get_context_dict()} if context else {}
        if isinstance(descr, list):
            d["@graph"] = descr  # type: ignore
        else:
            if "@context" in descr:
                descr = descr.copy()
                del descr["@context"]
            d.update(descr)
    else:  # multi-resource representation
        graph = []
        for k, v in descr.items():  # type: ignore
            if k in ("@context", "theme"):
                pass  # already handled
            elif k == "prefixes":
                addcontext(v)
            elif k == "base":
                addcontext({})  # make sure that context is copied
                context.base = v
            elif k in resources:
                if isinstance(v, list):
                    for dct in v:
                        add(dct, "@type", resources[k].iri)
                        graph.append(dct)
                else:
                    graph.append(v)
            else:
                raise InvalidDatadocError(
                    f"Invalid keyword in root of multi-resource dict: {k}"
                )
        d = {"@context": context.get_context_dict()} if context else {}
        d["@graph"] = graph  # type: ignore

    return _told(
        d,
        type=type,
        keywords=keywords,
        context=context,
        root=True,
        hasid=False,
        emmo_version=emmo_version,
    )


def _told(
    descr: dict | list | str,
    type: str | None,
    keywords: Keywords,
    context: Context,
    root: bool = False,  # true at first recursive call
    hasid: bool = True,  # whether description has an @id
    emmo_version: str = "registry",
):
    """Recursive help function for told()."""

    def torange(kw):
        return keywords[kw].range if kw in keywords else None

    def quantity(q, rng):
        """Return pint quantity `q` as a JSON-LD node object.

        The node is an individual of `rng` if it is a class, otherwise of
        the EMMO quantity class corresponding to the unit of `q`."""
        # pylint: disable=import-outside-toplevel
        from tripper.units.units import emmo_quantity_jsonld

        qtype = context.expand(rng) if rng else None
        if qtype and qtype.startswith(
            (str(XSD), str(RDF), str(RDFS), str(OWL))
        ):
            qtype = None
        return emmo_quantity_jsonld(q, type=qtype, emmo_version=emmo_version)

    def addsuperclasses(d, cls):
        """Add `cls` and its superclasses to key "@type" in dict `d`."""
        classes = cls if isinstance(cls, list) else [cls]
        missing = []
        for c in classes:
            prefixed = context.prefixed(c, strict=False)
            try:
                add(d, "@type", keywords.superclasses(c))
            except NoSuchTypeError:
                missing.append(prefixed)
                add(d, "@type", prefixed)
            if missing:
                # Using logging.info() here, since warnings is too verbose
                logging.info(
                    f"Class not in keywords: {', '.join(missing)}",
                )

    def _deduplicate_types(d):
        """Remove semantically duplicated type values in ``d['@type']``.

        Duplicates are detected by comparing expanded IRIs, so lexical
        variants like ``owl:Class`` and ``http://.../owl#Class`` collapse.
        """
        if "@type" not in d:
            return

        uniq = {}
        for t in get(d, "@type"):
            expanded = context.expand(t) if isinstance(t, str) else t
            if expanded not in uniq or (
                isinstance(t, str)
                and isinstance(uniq[expanded], str)
                # Prefer shorter lexical forms (typically prefixed IRIs).
                and len(t) < len(uniq[expanded])
            ):
                uniq[expanded] = t

        values = list(uniq.values())
        d["@type"] = values[0] if len(values) == 1 else values

    if isinstance(descr, (str, int, float, bool)):
        return descr

    if Quantity and isinstance(descr, Quantity):
        return quantity(descr, type)

    if isinstance(descr, LITERAL_TYPES):
        return str(Literal(descr))

    if isinstance(descr, list):
        lst = [
            _told(token, type, keywords, context, emmo_version=emmo_version)
            for token in descr
        ]
        return {"@graph": lst} if root else lst

    if not isinstance(descr, dict):
        # Other values supported by Literal (e.g. datetime) are converted
        # to the text that represents them in RDF
        if descr is not None and isinstance(descr, tuple(Literal.datatypes)):
            return str(Literal(descr))
        raise InvalidDatadocError(
            "Malformed data documentation. Expected dict, list, string, "
            "int, float, bool, date, time, datetime, timedelta or bytes. "
            f"Got: {descr!r}"
        )

    # From hereon `descr` must be a dict.
    # Check that it has an "@id" or "@graph" key
    if not hasid and "@id" not in descr and "@graph" not in descr:
        raise InvalidDatadocError("Missing '@id' key in data documentation.")

    # A node reference (a dict with only an "@id") refers to a resource
    # documented elsewhere.  Don't add a type to it.
    if not root and set(descr) == {"@id"}:
        return dict(descr)

    # Create returned dict with @context, @id and @type as the first items
    d = {}
    for k in "@context", "@id":
        if k in descr:
            d[k] = descr[k]

    if "@type" in descr:
        addsuperclasses(d, descr["@type"])
    if type:
        addsuperclasses(d, type)
    elif "@type" not in descr and "@graph" not in descr:
        d["@type"] = "owl:NamedIndividual"

    for k, v in descr.items():
        if not k.startswith("@") and k not in keywords:
            logging.info(f"Property not in keywords: {k}")

        if k == "subClassOf":
            add(d, "@type", OWL.Class)

        if k in ("@context", "@id", "@type"):
            pass
        elif k == "@graph":
            d[k] = _told(v, type, keywords, context, emmo_version=emmo_version)
        elif k == "mappingURL":
            for url in get(descr, k):
                with Triplestore("rdflib") as ts:
                    ts.parse(url, format=descr.get("mappingFormat"))
                    add(d, "mappings", list(ts.triples()))
        elif k in ("statements", "mappings"):
            lst = [
                [
                    context.expand(get(descr, e, e)[0] if e[0] == "@" else e)
                    for e in spo
                ]
                for i, spo in enumerate(descr[k])
            ]
            add(d, k, [tuple(t) for t in lst])
        #
        # The below works fine. It is commented out since it is doubtable
        # whether it is a good idea to invent new shortcuts for json-ld.
        #
        # elif "." in k and "/" not in k:
        #     # Convert keys with dots to nested dicts
        #     keys = k.split(".")
        #     dct, val = {}, v
        #     for key in reversed(keys[1:]):
        #         dct[key] = val
        #         dct, val = {}, dct
        #     add(d, keys[0], val)
        #
        elif isinstance(v, (str, int, float, bool, None.__class__)):
            d[k] = v
        elif Quantity and isinstance(v, Quantity):
            datatype = keywords[k].get("datatype") if k in keywords else None
            if datatype and context.expand(datatype) == SIQuantityDatatype:
                # Deprecated. Literal() emits a DeprecationWarning
                d[k] = str(Literal(v))
            elif datatype:
                raise InvalidDatadocError(
                    f"Datatype property '{k}' cannot have a pint quantity "
                    f"as value: {v!r}"
                )
            else:
                d[k] = quantity(v, torange(k))
        elif isinstance(v, LITERAL_TYPES):
            d[k] = str(Literal(v))
        elif isinstance(v, list):
            d[k] = _told(
                v, torange(k), keywords, context, emmo_version=emmo_version
            )
        elif isinstance(v, dict):
            if k in keywords and "datatype" in keywords[k]:
                d[k] = v
            else:
                d[k] = _told(
                    v, torange(k), keywords, context, emmo_version=emmo_version
                )
        elif isinstance(v, tuple(Literal.datatypes)):
            # Other values supported by Literal (e.g. datetime) are
            # converted to the text that represents them in RDF
            d[k] = str(Literal(v))  # type: ignore[arg-type]
        else:
            raise InvalidDatadocError(
                f"Unsupported value for '{k}' in data documentation: {v!r} "
                f"(of type {v.__class__.__name__})"
            )

    _deduplicate_types(d)

    return d


def store(
    ts: Triplestore,
    source: dict | list,
    type: str | None = None,
    theme: str | Sequence[str] | None = "ddoc:datadoc",
    keywords: Keywords | None = None,
    context: Context | None = None,
    prefixes: dict | None = None,
    method: str = "raise",
    restrictions: dict | None = None,
    baseiri: str | None = None,
    unknown_key: str = "raise",
    emmo_version: str = "registry",
) -> dict:
    """Store documentation of a resource to a triplestore.

    Arguments:
        ts: Triplestore to store to.
        source: Dict or list with the resource documentation to store.
        type: Type of documented resource.  Should be one of the resource types
            defined in `keywords`.
        theme: IRI of one or more themes to load keywords for.
        keywords: Keywords object with additional keywords definitions.
            If not provided, only default keywords are considered.
        context: Context object defining keywords in addition to those defined
            in the default [JSON-LD context].
            Complementing the `keywords` argument.
        prefixes: Dict with prefixes in addition to those included in the
            JSON-LD context.  Should map namespace prefixes to IRIs.
        method: How to handle the case where `ts` already contains a document
            with the same id as `source`. Possible values are:
            - "overwrite": Remove existing documentation before storing.
            - "raise": Raise an `IRIExistsError` if the IRI of `source`
              already exits in the triplestore (default).
            - "merge": Merge `source` with existing documentation. This will
              duplicate non-literal properties with no explicit `@id`. If this
              is unwanted, merge manually and use "overwrite".
            - "ignore": If the IRI of `source` already exists, do nothing but
              issueing an `IRIExistsWarning`.
        unknown_key: How to handle unknown keywords and relations in `source`.
                Possible values are:
                - "raise": Raise a `ValidateError` if an unknown keyword is
                    encountered (default).
                - "warn": Drop unknown keywords and emit an
                    `UnknownKeywordWarning`.
                - "ignore": Drop unknown keywords silently.
        restrictions: A dict describing how properties of classes in
            `source` should be mapped to restrictions.  The default is
            to call `infer_restriction_types()`.
        baseiri: If given, it will be used as a base iri to
            resolve relative IRIs. (I.e. Not valid URLs).
        emmo_version: Which EMMO version the representation of pint
            quantities should be valid for.  Should be one of:
            - "registry": The EMMO version used by the unit registry.
            - "triplestore": The EMMO version loaded into `ts`.
            - An explicit EMMO version.  Ex: "1.0.3".

    Returns:
        A copy of `source` updated to valid JSON-LD.

    Notes:
        The keywords should either be one of the [default keywords] or defined
        by the `context` or `keywords` arguments.

    References:
    [default keywords]: https://emmc-asbl.github.io/tripper/latest/datadoc/keywords/
    [JSON-LD context]: https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tripper/context/0.3/context.json
    """
    keywords = get_keywords(keywords, theme=theme)
    context = get_context(
        keywords=keywords,
        context=context,
        prefixes=prefixes,
        default_theme=None,
        copy=True,  # we are calling update_context() below
    )
    context.sync_prefixes(ts)
    if emmo_version == "triplestore":
        # pylint: disable=import-outside-toplevel
        from tripper.units.units import get_emmo_version

        emmo_version = get_emmo_version(ts)
    doc = told(
        source,
        type=type,
        theme=theme,
        keywords=keywords,
        context=context,
        prefixes=prefixes,
        emmo_version=emmo_version,
    )
    update_context(doc, context)

    _handle_unknown_keywords(
        doc,
        keywords,
        context,
        unknown_key=unknown_key,
    )

    update_restrictions(doc, context=context, restrictions=restrictions)

    # Validate each resource before changing anything in the triplestore
    docs = doc if isinstance(doc, list) else doc.get("@graph", [doc])
    for d in docs:
        try:
            validate(d, type=type, keywords=keywords, context=context)
        except ValidateError as exc:
            raise ValidateError(
                f"invalid resource '{d.get('@id')}': {exc}"
            ) from exc

    # Handle resources that already exist in the triplestore
    existing = [d["@id"] for d in docs if ts.has(d["@id"])]
    tostore = doc
    if existing:
        if method == "overwrite":
            for iri in existing:
                delete_iri(ts, iri)
        elif method == "raise":
            raise IRIExistsError(
                f"Cannot overwrite existing IRI: {', '.join(existing)}"
            )
        elif method == "merge":
            pass
        elif method == "ignore":
            for iri in existing:
                warnings.warn(iri, category=IRIExistsWarning)
            if not isinstance(doc, dict) or "@graph" not in doc:
                return doc  # single resource that already exists
            # Only store the resources that don't exist
            tostore = {
                **doc,
                "@graph": [d for d in docs if d["@id"] not in existing],
            }
        else:
            raise ValueError(
                f"Invalid storage method: '{method}'. "
                "Should be one of: 'overwrite', 'raise', 'ignore' or "
                "'merge'"
            )

    context.to_triplestore(ts, tostore, baseiri=baseiri)

    # Add statements and data models to triplestore
    save_extra_content(ts, tostore)  # FIXME: SLOW!!

    return doc


def save_dict(
    ts: Triplestore,
    source: dict | list,
    type: str | None = None,
    context: Context | None = None,
    keywords: Keywords | None = None,
    prefixes: dict | None = None,
    method: str = "merge",
    unknown_key: str = "raise",
    # The unnecessary strictness of the "build documentation" CI enforces us
    # to add a `restrictions` argument to save_dict(), although this argument
    # came after that save_dict() was renamed.
    restrictions: dict | None = None,
) -> dict:
    """This function is deprecated. Use store() instead."""
    warnings.warn(
        "tripper.datadoc.save_dict() is deprecated. "
        "Please use tripper.datadoc.store() instead.",
        category=DeprecationWarning,
        stacklevel=2,
    )
    return store(
        ts=ts,
        source=source,
        type=type,
        context=context,
        keywords=keywords,
        prefixes=prefixes,
        method=method,
        unknown_key=unknown_key,
        restrictions=restrictions,
    )


def _isclassdoc(d):
    """Help function. Return true if `d` documents a class."""
    return (
        any(t in ("owl:Class", OWL.Class) for t in asseq(d.get("@type", ())))
        or "subClassOf" in d
        or "rdfs:subClassOf" in d
        or RDFS.subClassOf in d
    )


def _isclass(d, context):
    """Help function. Return true if `d` is or documents a class."""
    return (
        context.is_class(d)
        if isinstance(d, str)
        else _isclassdoc(d)
        if isinstance(d, dict)
        else False
    )


def update_context(
    source: dict | list,
    context: Context,
) -> Context:
    """Update `context` with information from `source`.

    Currently this only adds classes defined in `source` to `context`.

    Returns the updated context.

    Note:
        For situations in which multiple resources are involved,
        see [multi-table workflows]:
        https://emmc-asbl.github.io/tripper/latest/datadoc/documentation-tables/#multi-table-workflows
    """
    subclassof = (RDFS.subClassOf, "rdfs:subClassOf", "subClassOf")

    if isinstance(source, dict) and "@context" in source:
        context.add_context(source["@context"])

    sources = (
        source if isinstance(source, list) else source.get("@graph", [source])
    )

    for d in sources:
        if not isinstance(d, dict):
            continue
        if "@id" in d:
            seq = asseq(d.get("@type"))
            isclass = OWL.Class in seq or "owl:Class" in seq
            if isclass or "subClassOf" in d or "rdfs:subClassOf" in d:
                try:
                    iri = context.expand(d["@id"], strict=True)
                except NamespaceError:
                    continue
                label = getlabel(d)
                if "/" in label:
                    continue  # do not add IDs with slash to context
                superclasses = [d[s] for s in subclassof if s in d]
                if isclass:
                    context.add_context(
                        {label: {"@id": iri, "@type": d["@type"]}}
                    )
                elif superclasses:
                    supercl = context.expand(superclasses[0], strict=True)
                    context.add_context(
                        {
                            label: {"@id": iri, "@type": OWL.Class},
                            iriname(supercl): {
                                "@id": supercl,
                                "@type": OWL.Class,
                            },
                        }
                    )
    return context


def _isjson(prop: str, context: Context) -> bool:
    """Help function. Return true if `prop` is a data property with JSON
    values.  The whole value of such a property is one JSON literal."""
    return context.is_data_property(prop) and context.getdef(prop).get(
        "@type"
    ) in ("@json", str(RDF.JSON))


def _infer_restriction_type(
    prop: str, value, isclass: bool, context: Context
) -> str | None:
    """Help function for infer_restriction_types().

    Return the restriction type for property `prop` with value `value`
    on a class (if `isclass` is true) or an individual.  Returns None if
    no restriction should be created.
    """
    if _isjson(prop, context):
        return "value" if isclass else None

    isobject = context.is_object_property(prop)
    isdata = context.is_data_property(prop)
    types = set()
    for e in value if isinstance(value, list) else [value]:
        if isinstance(e, dict) and "@value" not in e:
            # Documented resource
            if isdata:
                raise DatadocValueError(
                    f"data property '{prop}' has a value that is not a "
                    f"literal: {e}"
                )
            types.add("some" if _isclassdoc(e) else "value")
        elif isinstance(e, str) and not isdata:
            # IRI (object property) or unknown property
            if _isclass(e, context):
                types.add("some")
            elif isobject:
                types.add("value")
        elif isobject:
            raise DatadocValueError(
                f"object property '{prop}' has a literal value: {e!r}"
            )
        elif isdata:
            types.add("value")

    if "some" in types:
        return "some"
    if isclass and "value" in types:
        return "value"
    return None


def infer_restriction_types(
    source: dict | list,
    context: Context | None = None,
) -> dict:
    """Return a dict that describes default restriction types used by
    update_restrictions().

    The following rules are used (see also the [restriction rules]):

    | Documented resource | Property type       | Value        | Result      |
    |---------------------|---------------------|--------------|-------------|
    | any                 | annotation property | any          | triple      |
    | any                 | object property     | class        | "some"      |
    | class               | object property     | individual   | "value"     |
    | class               | data property       | literal      | "value"     |
    | anything else       |                     |              | triple      |

    The property type is decided from the definition of the keyword in
    the context: no `@type` or a `@language` gives an annotation
    property, `"@type": "@id"` an object property and a datatype as
    `@type` a data property.  The rules apply to each element of a
    list value.  A property not defined in the context only gives a
    restriction if its value is a class.

    Arguments:
        source: JSON-LD dict or list of JSON-LD dicts to analyse.
        context: Optional JSON-LD context object used for providing
            hints about classes and relation types.

    Returns:
        A dict that maps the IRIs or classes/individuals in `source`
        to dicts that associate property IRIs to restriction
        types. For example:

            {
              "ClassA": {"prop1": "some", "prop2": "value"},
              "ClassB": {"prop3": "only"},
              "indv": {"prop4": "some"},
            }

        The following restriction types are supported:
          - "some": existential restriction
          - "only": universal restriction
          - "exactly <N>": exact cardinality restriction
          - "min <N>": minimum cardinality restriction
          - "max <N>": maximum cardinality restriction
          - "value": value restriction

        where `<N>` is a non-negative integer.

    Raises:
        DatadocValueError: If an object property has a literal value or
            a data property has a value that is not a literal.

    Note:
        For situations in which multiple resources are involved,
        see [multi-table workflows]:
        https://emmc-asbl.github.io/tripper/latest/datadoc/documentation-tables/#multi-table-workflows

    References:
    [restriction rules]: https://emmc-asbl.github.io/tripper/latest/datadoc/classdoc/#how-the-restriction-type-is-chosen

    """

    context = get_context(context=context)
    if isinstance(source, dict) and "@context" in source:
        context = context.copy()
        context.add_context(source["@context"])

    if isinstance(source, dict):
        source = source.get("@graph", [source])

    ignored = (
        "rdfs:subClassOf",
        "rdfs:range",
        "rdfs:domain",
    )
    all_ignored = set()
    for term in ignored:
        all_ignored.add(iriname(term))
        all_ignored.add(term)
        all_ignored.add(context.expand(term, strict=False))

    restrictions: dict = {}
    for src in source:
        if "@id" not in src:
            continue
        iri = (
            src["@id"]
            if src["@id"].startswith("_:")
            else context.expand(src["@id"], strict=False)
        )
        isclass = _isclassdoc(src)
        d = {}
        for k, v in src.items():
            if k.startswith("@") or k in all_ignored:
                continue
            if context.is_annotation_property(k):
                continue
            rtype = _infer_restriction_type(k, v, isclass, context)
            if rtype:
                d[context.expand(k, strict=False)] = rtype

            # Infer restriction types of documented values
            if _isjson(k, context):
                continue
            for e in v if isinstance(v, list) else [v]:
                if isinstance(e, dict) and "@value" not in e:
                    dct = infer_restriction_types(e, context=context)
                    dct.update(restrictions)
                    restrictions.update(dct)

        if d:
            restrictions[iri] = d

    return restrictions


def update_restrictions(
    source: dict | list,
    context: Context | None = None,
    restrictions: dict | None = None,
) -> dict | list:
    """Update `source`, ensuring that relations on and to classes
    are correctly represented as restrictions in OWL.

    Arguments:
        source: Input documentation of one or more resources. This dict
            will be updated in-place. It is typically a dict returned by
            `told()`.
        context: Context object defining the keywords.
        restrictions: An optional dict describing how properties in
            `source` should be mapped to restrictions.  The default is
            to call `infer_restriction_types()`.

    Returns:
        The updated version of `source`.

    """

    def asiri(v, strict=False):
        """Return `v` as prefixed IRI(s)."""
        if isinstance(v, str):
            return context.prefixed(v, strict=strict)
        if isinstance(v, list):
            return [asiri(e, strict=strict) for e in v]
        return v

    def asliteral(prop, value):
        """Return `value` of data property `prop` as a JSON-LD literal.

        Needed since the value of owl:hasValue is otherwise taken as an IRI.
        """
        if isinstance(value, dict) and "@value" in value:
            return value
        return {"@value": value, "@type": context.getdef(prop)["@type"]}

    def addrestriction(source, prop, value):
        """Add restriction to `source`."""

        iri = context.expand(source["@id"]) if "@id" in source else "*"
        propiri = context.expand(prop)
        isjson = _isjson(prop, context)
        if value is None or prop.startswith("@"):
            return
        elif isinstance(value, dict) and not isjson:
            update_restrictions(value, context, restrictions)
        elif isinstance(value, list) and not isjson:
            for val in value:
                addrestriction(source, prop, val)
            return

        restrictionType = restrictions.get(iri, {}).get(
            propiri
        ) or restrictions.get("*", {}).get(propiri)

        if not restrictionType:
            return

        d = {
            "@type": "owl:Restriction",
            # We expand here, since JSON-LD doesn't expand values.
            "owl:onProperty": asiri(prop, strict=True),
        }
        if _isclass(value, context):
            if restrictionType == "only":
                d["owl:allValuesFrom"] = asiri(value)
            elif restrictionType.startswith(("exactly", "min", "max")):
                d["owl:onClass"] = asiri(value)
                ctype, n = restrictionType.split()
                ctypes = {
                    "exactly": "owl:qualifiedCardinality",
                    "min": "owl:minQualifiedCardinality",
                    "max": "owl:maxQualifiedCardinality",
                }
                d[ctypes[ctype]] = int(n)
            elif restrictionType == "value":
                d["owl:hasValue"] = asiri(value)
            else:  # default: some
                d["owl:someValuesFrom"] = asiri(value)
        elif _isclass(source, context):
            d["owl:hasValue"] = (
                asliteral(prop, value)
                if context.is_data_property(prop)
                else asiri(value)
            )
        else:
            add(source, prop, value)
            return

        # Replace source[prop] with restriction
        if prop in source:  # Avoid removing prop more than once
            del source[prop]
        add(source, "subClassOf" if _isclassdoc(source) else "@type", d)

    # Local context
    context = get_context(context=context)
    if "@context" in source:
        context = context.copy()
        context.add_context(source["@context"])  # type: ignore

    if restrictions is None:
        restrictions = infer_restriction_types(source, context)
    else:
        restrictions = {
            "*" if ckey == "*" else context.expand(ckey, strict=False): {
                context.expand(pkey, strict=False): pval
                for pkey, pval in cval.items()
            }
            for ckey, cval in restrictions.items()
        }

    # Handle lists and graphs
    if isinstance(source, list) or "@graph" in source:
        sources = source if isinstance(source, list) else source["@graph"]
        if isinstance(sources, dict):
            sources = [sources]
        for src in sources:
            update_restrictions(src, context, restrictions)
        return source

    # Ensure that source is only of type owl:Class
    # Move all other types to subClassOf
    types = {context.expand(t): t for t in get(source, "@type")}
    if OWL.Class in types:
        for e, t in types.items():
            if e == OWL.Class:
                source["@type"] = t
            else:
                add(source, "subClassOf", e)

    for k, v in source.copy().items():
        # no restrictions for annotation properties or special classes
        if (
            k.startswith("@")
            or k in ("subClassOf",)
            or context.is_annotation_property(k)
        ):
            continue

        # Convert relations to restrictions
        addrestriction(source, k, v)

    return source


def save_extra_content(ts: Triplestore, source: dict) -> None:
    """Save extra content in `source` to the triplestore.

    Currently, this includes:
    - statements and mappings

    Arguments:
        ts: Triplestore to load data from.
        source: Dict in multi-resource format.

    """

    # Save statements and mappings
    statements = get_values(source, "statements")
    statements.extend(get_values(source, "mappings"))
    if statements:
        ts.add_triples(statements)


def acquire(
    ts: Triplestore,
    iri: str,
    use_sparql: bool | None = None,
    context: ContextType | None = None,
) -> dict:
    """Load description of a resource from the triplestore.

    Arguments:
        ts: Triplestore to load description from.
        iri: IRI of the to resource.
        use_sparql: Whether to access the triplestore with SPARQL.
            Defaults to the value of `ts.prefer_sparql`.
        context: Context object defining keywords in addition to those defined
            in the default [JSON-LD context].

    Returns:
        Dict describing the resource identified by `iri`.
    """
    context = get_context(context, theme=None)

    if use_sparql is None:
        use_sparql = ts.prefer_sparql
    if use_sparql:
        return _load_sparql(ts, iri)

    d = AttrDict()
    dct = _load_triples(ts, iri, context=context)
    for key, val in dct.items():
        if key in ("mappings", "statements"):
            add(d, key, val)
        else:
            if not isinstance(val, list):
                val = [val]
            for v in val:
                if key != "@id" and isinstance(v, str) and v.startswith("_:"):
                    add(
                        d,
                        key,
                        acquire(
                            ts, iri=v, context=context, use_sparql=use_sparql
                        ),
                    )
                else:
                    add(d, key, v)

    return d


def load_dict(
    ts: Triplestore,
    iri: str,
    use_sparql: bool | None = None,
) -> dict:
    """This function is deprecated. Use acquire() instead."""
    warnings.warn(
        "tripper.datadoc.load_dict() is deprecated. "
        "Please use tripper.datadoc.acquire() instead.",
        category=DeprecationWarning,
        stacklevel=2,
    )
    return acquire(ts=ts, iri=iri, use_sparql=use_sparql)


def _load_triples(
    ts: Triplestore,
    iri: str,
    context: Context | None = None,
) -> dict:
    """Load `iri` from triplestore by calling `ts.triples()`."""
    if context is None:
        context = get_context()
    dct: dict = {}
    for p, o in ts.predicate_objects(ts.expand_iri(iri)):
        add(dct, context.shortname(p, strict=False), as_python(o))
    if dct:
        d = {"@id": iri}
        d.update(dct)
        return d
    return dct


def _load_sparql(ts: Triplestore, iri: str) -> dict:
    """Load `iri` from triplestore by calling `ts.query()`."""
    # The match-all pattern `(:|!:)*` in the query string below
    # ensures that the returned triples include nested structures,
    # like distributions in a dataset. However, it does not include
    # references to named resources, like parsers and generators.
    # This choice was made because it limits the number of returned triples.
    # The `recur()` function will load such named resources recursively.
    #
    # Note that this implementation completely avoids querying for
    # blank nodes, which avoids problems with backends that renames
    # blank nodes.
    subj = iri if iri.startswith("_:") else f"<{ts.expand_iri(iri)}>"
    query = f"""
    # Some backends requires the prefix to be defined...
    PREFIX : <http://example.com#>
    CONSTRUCT {{ ?s ?p ?o }}
    WHERE {{
      {subj} (:|!:)* ?s .
      ?s ?p ?o .
    }}
    """
    triples = ts.query(query)
    with Triplestore(backend="rdflib") as ts2:
        for prefix, namespace in ts.namespaces.items():
            ts2.bind(prefix, str(namespace))
        ts2.add_triples(triples)  # type: ignore
        dct = acquire(ts2, iri, use_sparql=False)
    return dct


def get_values(data: dict | list, key: str, extend: bool = True) -> list:
    """Parse `data` recursively and return a list with the values
    corresponding to the given key.

    If `extend` is true, the returned list will be extended with
    values that themselves are list, instead of appending them in a
    nested manner.

    """
    values = []
    if isinstance(data, dict):
        val = data.get(key)
        if extend and isinstance(val, list):
            values.extend(val)
        elif val:
            values.append(val)
        for k, v in data.items():
            if k != "@context" and isinstance(v, (dict, list)):
                values.extend(get_values(v, key))
    elif isinstance(data, list):
        for ele in data:
            if isinstance(ele, (dict, list)):
                values.extend(get_values(ele, key))
    return values


def get_jsonld_context(
    context: str | dict | Sequence[str | dict] | None = None,
    timeout: float = 5,
    fromfile: bool = True,
) -> dict:
    """Returns the JSON-LD context as a dict.

    The JSON-LD context maps all the keywords that can be used as keys
    in the dict-representation of a dataset to properties defined in
    common vocabularies and ontologies.

    Arguments:
        context: Additional user-defined context that should be returned
            on top of the default context.  It may be a string with an URL
            to the user-defined context, a dict with the user-defined context
            or a sequence of strings and dicts.
        timeout: Number of seconds before timing out.
        fromfile: Whether to load the context from local file.

    """
    import requests

    warnings.warn(
        "`dataset.get_jsonld_context()` is deprecated, use `get_context()` "
        "instead",
        category=DeprecationWarning,
        stacklevel=2,
    )

    if fromfile:
        with open(CONTEXT_PATH, encoding="utf-8") as f:
            ctx = json.load(f)["@context"]
    else:
        r = requests.get(CONTEXT_URL, allow_redirects=True, timeout=timeout)
        ctx = json.loads(r.content)["@context"]

    if isinstance(context, (str, dict)):
        context = [context]

    if context:
        for token in context:
            if isinstance(token, str):
                with openfile(token, timeout=timeout, mode="rt") as f:
                    content = f.read()
                ctx.update(json.loads(content)["@context"])
            elif isinstance(token, dict):
                ctx.update(token)
            else:
                raise TypeError(
                    "`context` must be a string (URL), dict or a sequence of "
                    f"strings and dicts.  Not '{type(token)}'"
                )

    return ctx


def get_prefixes(
    context: str | dict | Sequence[str | dict] | None = None,
    timeout: float = 5,
    fromfile: bool = True,
) -> dict:
    """Loads the JSON-LD context and returns a dict mapping prefixes to
    their namespace URL.

    Arguments are passed to `get_jsonld_context()`.
    """
    warnings.warn(
        "`dataset.get_prefixes()` is deprecated, use `Context.prefixes()` "
        "instead",
        category=DeprecationWarning,
        stacklevel=2,
    )

    if isinstance(context, Context):
        return context.get_prefixes()

    ctx = get_jsonld_context(
        context=context, timeout=timeout, fromfile=fromfile
    )
    prefixes = {
        k: str(v)
        for k, v in ctx.items()
        if isinstance(v, (str, Namespace)) and str(v).endswith(("#", "/"))
    }
    return prefixes


def get_shortnames(
    context: str | dict | Sequence[str | dict] | None = None,
    timeout: float = 5,
    fromfile: bool = True,
) -> dict:
    """Loads the JSON-LD context and returns a dict mapping IRIs to their
    short names defined in the context.

    Arguments are passed to `get_jsonld_context()`.
    """
    warnings.warn(
        "`dataset.get_shortnames()` is deprecated, use `Context.shortname()` "
        "instead",
        category=DeprecationWarning,
        stacklevel=2,
    )

    ctx = get_jsonld_context(
        context=context, timeout=timeout, fromfile=fromfile
    )
    prefixes = get_prefixes(context=ctx)
    shortnames = {
        expand_iri(v["@id"] if isinstance(v, dict) else v, prefixes): k
        for k, v in ctx.items()
        if (
            (isinstance(v, str) and not v.endswith(("#", "/")))
            or isinstance(v, dict)
        )
    }
    shortnames.setdefault(RDF.type, "@type")
    return shortnames


def load_list(ts: Triplestore, iri: str):
    """Load and return RDF list whose first node is `iri`."""
    lst = []
    for p, o in ts.predicate_objects(iri):
        if p == RDF.first:
            lst.append(o)
        elif p == RDF.rest:
            lst.extend(load_list(ts, o))
    return lst


def read_datadoc(filename: str | Path) -> dict:
    """Read YAML data documentation and return it as a dict.

    The filename may also be an URL to a file accessible with HTTP GET.
    """
    import yaml  # type: ignore

    with openfile(filename, mode="rt", encoding="utf-8") as f:
        d = yaml.safe_load(f)
    return told(d)
    # return prepare_datadoc(d)


def save_datadoc(
    ts: Triplestore,
    file_or_dict: str | Path | dict,
    keywords: Keywords | None = None,
    context: Context | None = None,
    baseiri: str | None = None,
    unknown_key: str = "raise",
) -> dict:
    """Populate triplestore with data documentation.

    Arguments:
        ts: Triplestore to save dataset documentation to.
        file_or_dict: Data documentation dict or name of a YAML file to read
            the data documentation from.  It may also be an URL to a file
            accessible with HTTP GET.
        keywords: Optional Keywords object with keywords definitions.
            The default is to infer the keywords from the `theme` or
            `keywordfile` keys in the YAML file.
        context: Optional Context object with mappings. By default it is
            inferred from `keywords`.
        baseiri: If given, it will be used as a base iri to
            resolve relative IRIs. (I.e. Not valid URLs).

    Returns:
        Dict-representation of the loaded dataset.
    """
    import yaml  # type: ignore

    if isinstance(file_or_dict, dict):
        d = file_or_dict
    else:
        with openfile(file_or_dict, mode="rt", encoding="utf-8") as f:
            d = yaml.safe_load(f)

    if "theme" in d:
        keywords = get_keywords(keywords, theme=d["theme"])
        context = get_context(
            keywords=keywords, context=context, theme=d["theme"]
        )

    return store(
        ts,
        d,
        keywords=keywords,
        context=context,
        baseiri=baseiri,
        unknown_key=unknown_key,
    )


def _handle_unknown_keywords(
    source: dict | list,
    keywords: Keywords,
    context: Context,
    unknown_key: str = "raise",
) -> None:
    """Handle unknown keys in a JSON-LD document in place."""

    if unknown_key not in {"raise", "warn", "ignore"}:
        raise ValueError(
            f"Invalid unknown-key handling mode: '{unknown_key}'. "
            "Should be one of: 'raise', 'warn' or 'ignore'"
        )

    def recurse(value):
        if isinstance(value, list):
            for item in value:
                if isinstance(item, (dict, list)):
                    recurse(item)
            return

        if not isinstance(value, dict):
            return

        for key in list(value.keys()):
            if key == "@context":
                continue
            item = value[key]
            if key in keywords:
                if "datatype" in keywords[key]:
                    continue
                if isinstance(item, (dict, list)):
                    recurse(item)
                continue
            if key in context:
                if context.is_object_property(key) and isinstance(
                    item, (dict, list)
                ):
                    recurse(item)
                continue
            if re.match(MATCH_IRI, key):
                if isinstance(item, (dict, list)):
                    recurse(item)
                continue
            if key.startswith("@"):
                if isinstance(item, (dict, list)):
                    recurse(item)
                continue

            msg = f"unknown keyword: '{key}'"
            if unknown_key == "raise":
                raise ValidateError(msg)
            if unknown_key == "warn":
                warnings.warn(
                    msg,
                    category=UnknownKeywordWarning,
                    stacklevel=3,
                )
            del value[key]

    recurse(source)


def validate(
    dct: dict,
    type: str | None = None,
    context: Context | None = None,
    keywords: Keywords | None = None,
) -> None:
    """Validates single-resource dict `dct`.

    Arguments
        dct: Single-resource dict to validate.
        type: The type of resource to validate. Ex: "Dataset", "Agent", ...
        keywords: Keywords object defining the keywords used in `dct`.

    Raises:
        ValidateError: If the validation fails.
    """
    if keywords is None:
        keywords = Keywords()

    if context is None:
        context = Context(keywords=keywords)

    effective_type: str | Sequence[str] | None = type

    if effective_type is None and "@type" in dct:
        # Skip restrictions (dicts) when finding the type.  Restrictions
        # are not validated, since keys starting with "@" are not checked.
        detected_types = [t for t in get(dct, "@type") if isinstance(t, str)]
        if len(detected_types) > 1:
            effective_type = detected_types
        elif detected_types:
            with contextlib.suppress(NoSuchTypeError):
                effective_type = keywords.typename(detected_types[0])

    # Resolve datatypes using prefixes from the active context only.
    prefixes = {k: str(v) for k, v in context.get_prefixes().items()}

    resources = keywords.data.resources

    def check_keyword(keyword, type):
        """Check that the resource type `type` has keyword `keyword`."""
        if isinstance(type, list):
            return any(check_keyword(keyword, item) for item in type)
        if keyword not in keywords:  # e.g. keywords only in the context
            return False
        try:
            typename = keywords.typename(type)
        except NoSuchTypeError:
            return False
        name = keywords.shortname(keyword)
        if (
            "keywords" in resources[typename]
            and name in resources[typename].keywords
        ):
            return True
        if "subClassOf" in resources[typename]:
            subclass = resources[typename].subClassOf
            return check_keyword(name, subclass)
        return False

    # Map datatype IRIs to Python types.  Used to compare datatypes.
    pytypes = {dt: t for t, seq in Literal.datatypes.items() for dt in seq}

    def _check_keywords(k, v):
        """Check value `v` of keyword `k`.

        What is checked is taken from the keyword definition, or from the
        context if `k` is only defined in the context.
        """
        if k in keywords:
            r = keywords[k]
            datatype = (
                expand_iri(r.datatype, prefixes) if "datatype" in r else None
            )
            isref = r.range != "rdfs:Literal"  # value should be an IRI
            rtype = r.get("range")
        elif re.match(MATCH_IRI, k):
            return
        elif k in context:
            # Keyword only defined in the context.  The "@type" of the
            # context definition tells whether the value is an IRI ("@id"),
            # JSON ("@json") or a literal of a given datatype.  No "@type"
            # means a plain or language-tagged string.
            t = context.getdef(k, strict=False).get("@type")
            isref = t in ("@id", "@vocab")
            if t == "@json":
                datatype = RDF.JSON
            elif t and not isref and t not in (OWL.Class, RDFS.Class):
                datatype = expand_iri(t, prefixes)
            else:
                datatype = None
            rtype = None
        else:
            raise ValidateError(f"unknown keyword: '{k}'")

        if isinstance(v, list) and datatype != RDF.JSON:
            # Multi-valued keyword. Check each value.
            for it in v:
                _check_keywords(k, it)
        elif isinstance(v, dict) and "@value" in v:
            # Value object. Language-tagged values and values with an
            # explicit datatype are accepted as they are.
            if "@language" not in v and "@type" not in v:
                _check_keywords(k, v["@value"])
        elif datatype:
            # A non-string value (e.g. an int) must have a Python type
            # matching `datatype`
            if not isinstance(v, str) or datatype == RDF.JSON:
                literal = parse_literal(v)
                if pytypes.get(literal.datatype) != pytypes.get(datatype):
                    raise ValidateError(
                        f"invalid datatype for '{v}'. "
                        f"Got '{literal.datatype}', expected '{datatype}'"
                    )
            # The value must be a valid value of `datatype`
            if datatype != RDF.JSON:
                try:
                    Literal(v, datatype=datatype).value  # noqa: B018
                except (ValueError, TypeError) as exc:
                    raise ValidateError(
                        f"invalid value for '{k}': '{v}' is not a valid "
                        f"'{datatype}'"
                    ) from exc
        elif isinstance(v, dict):
            # Nested resource
            validate(v, type=rtype, keywords=keywords, context=context)
        elif isref and not (isinstance(v, str) and re.match(MATCH_IRI, v)):
            raise ValidateError(f"value of '{k}' is an invalid IRI: '{v}'")

    # Check the keyword-value pairs in `dct`
    for k, v in dct.items():
        if k.startswith("@"):
            continue
        _check_keywords(k, v)

    if effective_type:
        keyword_check_type: str | Sequence[str]
        if isinstance(effective_type, list):
            typename = None
            for t in effective_type:
                try:
                    typename = keywords.typename(t)
                    break
                except NoSuchTypeError:
                    continue
            if typename is None:
                return
            keyword_check_type = effective_type
        else:
            try:
                typename = keywords.typename(effective_type)
            except NoSuchTypeError:
                return
            keyword_check_type = typename

        for k in dct:
            if not k.startswith("@"):
                if re.match(MATCH_IRI, k):
                    continue
                if not check_keyword(k, keyword_check_type):
                    logger.info(
                        "unexpected keyword '%s' provided for type: '%s'",
                        k,
                        effective_type,
                    )

        for kr, vr in resources[typename].items():
            if (
                "conformance" in vr
                and vr.conformance == "mandatory"
                and kr not in dct
            ):
                raise ValidateError(
                    "missing mandatory keyword "
                    f"'{kr}' for type: '{effective_type}'"
                )


def get_partial_pipeline(
    ts: Triplestore,
    client,
    iri: str,
    context: Context | None = None,
    parser: bool | str | None = None,
    generator: bool | str | None = None,
    distribution: str | None = None,
    use_sparql: bool | None = None,
) -> bytes:
    """Returns a OTELib partial pipeline.

    Note: This method is outdated and will be removed.

    Arguments:
        ts: Triplestore to load data from.
        client: OTELib client to create pipeline with.
        iri: IRI of the dataset to load.
        context: Context object.
        parser: Whether to return a datasource partial pipeline.
            Should be True or an IRI of parser to use in case the
            distribution has multiple parsers.  By default the first
            parser will be selected.
        generator: Whether to return a datasink partial pipeline.
            Should be True or an IRI of generator to use in case the
            distribution has multiple generators.  By default the first
            generator will be selected.
        distribution: IRI of distribution to use in case the dataset
            dataset has multiple distributions.  By default any of
            the distributions will be picked.
        use_sparql: Whether to access the triplestore with SPARQL.
            Defaults to `ts.prefer_sparql`.

    Returns:
        OTELib partial pipeline.
    """
    context = get_context(context=context, theme="ddoc:datadoc")

    dct = acquire(ts, iri, use_sparql=use_sparql)

    if isinstance(distribution, str):
        for distr in get(dct, "distribution"):
            if distr["@id"] == distribution:
                break
        else:
            raise ValueError(
                f"dataset '{iri}' has no such distribution: {distribution}"
            )
    else:
        distr = get(dct, "distribution")[0]

    accessService = (
        distr.accessService.get("endpointURL")
        if "accessService" in distr
        else None
    )

    # OTEAPI still puts the parse configurations into the dataresource
    # instead of a in a separate parse strategy...
    if parser:
        if parser is True:
            par = get(distr, "parser")[0]
        elif isinstance(parser, str):
            for par in get(distr, "parser"):
                if par.get("@id") == parser:
                    break
            else:
                raise ValueError(
                    f"dataset '{iri}' has no such parser: {parser}"
                )
        if isinstance(par, str):
            par = acquire(ts, par)
        configuration = par.get("configuration")
    else:
        configuration = None

    mediaType = distr.get("mediaType")
    mediaTypeShort = (
        mediaType[45:]
        if mediaType.startswith(
            "https://www.iana.org/assignments/media-types/"
        )
        else mediaType
    )
    dataresource = client.create_dataresource(
        downloadUrl=distr.get("downloadURL"),
        mediaType=mediaTypeShort,
        accessUrl=distr.get("accessURL"),
        accessService=accessService,
        configuration=dict(configuration) if configuration else {},
    )

    statements = dct.get("statements", [])
    statements.extend(dct.get("mappings", []))
    if statements:
        mapping = client.create_mapping(
            mappingType="triples",
            # The OTEAPI datamodels very strict, requireing us
            # to cast the data ts.namespaces and statements
            prefixes={k: str(v) for k, v in ts.namespaces.items()},
            triples=[tuple(t) for t in statements],
        )

    if parser:
        pipeline = dataresource
        if statements:
            pipeline = pipeline >> mapping
    elif generator:
        if generator is True:
            gen = get(distr, "generator")[0]
        elif isinstance(generator, str):
            for gen in get(distr, "generator"):
                if gen.get("@id") == generator:
                    break
            else:
                raise ValueError(
                    f"dataset '{iri}' has no such generator: {generator}"
                )

        conf = gen.get("configuration")
        if gen.generatorType == "application/vnd.dlite-generate":
            conf.setdefault("datamodel", dct.get("datamodel"))

        function = client.create_function(
            functionType=gen.generatorType,
            configuration=conf,
        )
        if statements:
            pipeline = mapping >> function >> dataresource
        else:
            pipeline = function >> dataresource

    return pipeline


def delete_iri(ts: Triplestore, iri: str) -> None:
    """Delete `iri` from triplestore using SPARQL."""
    subj = iri if iri.startswith("_:") else f"<{ts.expand_iri(iri)}>"
    query = f"""
    # Some backends requires the prefix to be defined...
    PREFIX : <http://example.com#>
    DELETE {{ ?s ?p ?o }}
    WHERE {{
      {subj} (:|!:)* ?s .
      ?s ?p ?o .
    }}
    """
    ts.update(query)


def make_query(
    ts: Triplestore,
    type=None,
    criterias: dict | None = None,  # deprecated
    criteria: dict | None = None,  # new preferred name
    regex: dict | None = None,
    flags: str | None = None,
    keywords: Keywords | None = None,
    query_type: str | None = "SELECT DISTINCT",
) -> str:
    """Help function for creating a SPARQL query.

    See search() for description of arguments.

    The `query_type` argument is typically one of "SELECT DISTINCT"
    "SELECT", or "DELETE".
    """

    if criterias is not None:
        warnings.warn(
            "`criterias` is deprecated, use `criteria` instead",
            category=DeprecationWarning,
            stacklevel=2,
        )
        # if caller didn’t supply the new name, adopt the old one
        if criteria is None:
            criteria = criterias

    keywords = get_keywords(keywords=keywords)
    context = get_context(keywords=keywords)
    context._create_caches()
    expanded = context._expanded

    # Add prefixes to triplestore
    ts.namespaces.update(keywords.get_prefixes())

    # Initiate variables
    criteria = criteria or {}
    regex = regex or {}
    crit = []
    filters = []
    n = 0  # counter for creating new unique sparql variables
    flags_arg = f", {flags}" if flags else ""

    # Special handling of @id
    cid = criteria.pop("@id", criteria.pop("_id", None))
    rid = regex.pop("@id", regex.pop("_id", None))
    if cid:
        filters.append(f'FILTER(STR(?iri) = "{ts.expand_iri(cid)}") .')
    elif rid:
        filters.append(
            f'FILTER REGEX(STR(?iri), "{ts.expand_iri(rid)}"{flags_arg}) .'
        )

    if type:
        types = [type] if not isinstance(type, list) else type
        for t in types:
            if ":" in t:
                expanded_iri = ts.expand_iri(t)
                crit.append(f"?iri rdf:type <{expanded_iri}> .")
            else:
                if keywords is None:
                    keywords = Keywords()
                typ = keywords.superclasses(t)
                if not isinstance(typ, str):
                    typ = typ[0]
                crit.append(f"?iri rdf:type <{ts.expand_iri(typ)}> .")  # type: ignore

    def add_crit(k, v, regex=False, s="iri"):
        """Add criteria to SPARQL query."""
        nonlocal n
        key = f"@{k[1:]}" if k.startswith("_") else k
        if isinstance(v, list):
            for ele in v:
                add_crit(key, ele, regex=regex, s=s)
            return
        if re.match(r"^[_a-zA-Z0.9]+\.", key):
            newkey, restkey = key.split(".", 1)
            if newkey in expanded:
                newkey = expanded[newkey]
            n += 1
            var = f"v{n}"
            crit.append(f"?{s} <{ts.expand_iri(newkey)}> ?{var} .")
            add_crit(restkey, v, s=var)
        else:
            if key in expanded:
                key = expanded[key]

            is_iri_value = False
            if v in expanded:
                value = f"<{expanded[v]}>"
                is_iri_value = True
            elif isinstance(v, str):
                expanded_v = ts.expand_iri(v)
                if re.match("^[a-z][a-z0-9.+-]*://", expanded_v):
                    value = f"<{expanded_v}>"
                    is_iri_value = True
                else:
                    value = f'"{v}"'
            else:
                value = v
            n += 1
            var = f"v{n}"
            crit.append(f"?{s} <{ts.expand_iri(key)}> ?{var} .")
            if regex:
                filters.append(
                    f"FILTER REGEX(STR(?{var}), {value}{flags_arg}) ."
                )
            else:
                if is_iri_value:
                    filters.append(f"FILTER(?{var} = {value}) .")
                else:
                    filters.append(f"FILTER(STR(?{var}) = {value}) .")

    for k, v in criteria.items():
        add_crit(k, v)

    if not crit:
        crit.append("?iri ?p ?o .")

    for k, v in regex.items():
        add_crit(k, v, regex=True)

    where_statements = "\n      ".join(crit + filters)
    query = f"""
    PREFIX rdf: <{RDF}>
    {query_type} ?iri
    WHERE {{
      {where_statements}
    }}
    """
    return query


def search(
    ts: Triplestore,
    type=None,
    criterias: dict | None = None,  # deprecated
    criteria: dict | None = None,  # new preferred name
    regex: dict | None = None,
    flags: str | None = None,
    keywords: Keywords | None = None,
    skipblanks: bool = True,
) -> list[str]:
    """Return a list of IRIs for all matching resources.

    Arguments:
        ts: Triplestore to search.
        type: Either a [resource type] (ex: "Dataset", "Distribution", ...)
            or the IRI of a class to limit the search to.
        criteria: Exact match criteria. A dict of IRI, value pairs, where the
            IRIs refer to data properties on the resource match. The IRIs
            may use any prefix defined in `ts`. E.g. if the prefix `dcterms`
            is in `ts`, it is expanded and the match criteria `dcterms:title`
            is correctly parsed.
        regex: Like `criteria` but the values in the provided dict are regular
            expressions used for the matching.
        flags: Flags passed to regular expressions.
            - `s`: Dot-all mode. The . matches any character.  The default
              doesn't match newline or carriage return.
            - `m`: Multi-line mode. The ^ and $ characters matches beginning
              or end of line instead of beginning or end of string.
            - `i`: Case-insensitive mode.
            - `q`: Special characters representing themselves.
        keywords: Keywords instance defining the resource types used with
            the `type` argument.
        skipblanks: Whether to skip blank nodes.

    Returns:
        List of IRIs for matching resources.

    Examples:
        List all data resources IRIs:

            search(ts)

        List IRIs of all resources with John Doe as `contactPoint`:

            search(ts, criteria={"contactPoint.hasName": "John Doe"})

        List IRIs of all samples:

            search(ts, type=CHAMEO.Sample)

        List IRIs of all datasets with John Doe as `contactPoint` AND are
        measured on a given sample:

            search(
                ts,
                type=DCAT.Dataset,
                criteria={
                    "contactPoint.hasName": "John Doe",
                    "fromSample": SAMPLE.batch2/sample3,
                },
            )

        List IRIs of all datasets who's title matches the regular expression
        "[Mm]agnesium":

            search(
                ts, type=DCAT.Dataset, regex={"title": "[Mm]agnesium"},
            )

    SeeAlso:
        [resource type]: https://emmc-asbl.github.io/tripper/latest/datadoc/introduction/#resource-types
    """

    if criterias is not None:
        warnings.warn(
            "`criterias` is deprecated, use `criteria` instead",
            category=DeprecationWarning,
            stacklevel=2,
        )
        # if caller didn’t supply the new name, adopt the old one
        if criteria is None:
            criteria = criterias

    # normalize defaults
    criteria = criteria or {}
    regex = regex or {}

    query = make_query(
        ts=ts,
        type=type,
        criteria=criteria,
        regex=regex,
        flags=flags,
        keywords=keywords,
        query_type="SELECT DISTINCT",
    )
    if skipblanks:
        return [
            r[0]
            for r in ts.query(query)
            if not r[0].startswith("_:")  # type: ignore
        ]
    return [r[0] for r in ts.query(query)]  # type: ignore


def search_iris(
    ts: Triplestore,
    type=None,
    criterias: dict | None = None,
    regex: dict | None = None,
    flags: str | None = None,
    keywords: Keywords | None = None,
    skipblanks: bool = True,
) -> list[str]:
    """This function is deprecated. Use search() instead."""
    warnings.warn(
        "tripper.datadoc.search_iris() is deprecated. "
        "Please use tripper.datadoc.search() instead.",
        category=DeprecationWarning,
        stacklevel=2,
    )
    return search(
        ts=ts,
        type=type,
        criterias=criterias,
        regex=regex,
        flags=flags,
        keywords=keywords,
        skipblanks=skipblanks,
    )


def delete(
    ts: Triplestore,
    type=None,
    criterias: dict | None = None,  # deprecated
    criteria: dict | None = None,  # new preferred name
    regex: dict | None = None,
    flags: str | None = None,
    keywords: Keywords | None = None,
) -> None:
    """Delete matching resources.

    See `search()` for a description of arguments.
    """

    if criterias is not None:
        warnings.warn(
            "`criterias` is deprecated, use `criteria` instead",
            category=DeprecationWarning,
            stacklevel=2,
        )
        # if caller didn’t supply the new name, adopt the old one
        if criteria is None:
            criteria = criterias

    # normalize defaults
    criteria = criteria or {}
    regex = regex or {}

    iris = search(
        ts=ts,
        type=type,
        criteria=criteria,
        regex=regex,
        flags=flags,
        keywords=keywords,
    )
    for iri in iris:
        delete_iri(ts, iri)
