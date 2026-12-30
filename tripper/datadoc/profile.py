"""Profiles defining what is expected when documenting resources.

A *profile* consists of:

- *profile_metadata*: metadata for the profile as key-value pairs
- *prefixes*: a dict mapping prefixes to namespaces
- *keywords*: a description of each keyword used to document the
  resources.  The headers of documentation tables refer to keywords.
- *structure*: the types of documented resources and how they relate
  to each other (optional, see `tripper.datadoc.structure`).

A profile can be stored as JSON, as an Excel workbook with the sheets
`profile_metadata`, `prefixes`, `keywords` and `structure` or as a
directory with CSV files with the same names.

See https://github.com/EMMC-ASBL/tripper/issues/606 for the specification.
"""

import contextlib
import csv
import datetime
import hashlib
import io
import json
import re
import warnings
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, Optional, Union

from tripper.datadoc.context import is_datatype
from tripper.datadoc.errors import (
    NoSuchHeaderError,
    PatternError,
    ProfileError,
    ProfileWarning,
    UnitWarning,
    ValidationError,
    ValidationWarning,
)
from tripper.datadoc.pattern import match_pattern, pattern_to_regex
from tripper.datadoc.structure import Node, Structure
from tripper.errors import NoSuchIRIError, TripperError
from tripper.literal import Literal
from tripper.namespace import (
    OWL,
    RDF,
    RDFS,
    SKOS,
    XSD,
    Namespace,
    get_cachedir,
)
from tripper.utils import (
    expand_iri,
    is_curie,
    is_uri,
    prefix_iri,
    split_iri,
)

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Iterable, Mapping, Sequence
    from typing import Any, BinaryIO

    from tripper.datadoc.context import Context
    from tripper.triplestore import Triplestore
    from tripper.utils import AttrDict


#: Prefixes that are always known.  Prefixes in a profile take precedence.
BUILTIN_PREFIXES = {
    "rdf": str(RDF),
    "rdfs": str(RDFS),
    "owl": str(OWL),
    "xsd": str(XSD),
}

#: Arguments of `tripper.Namespace` that may be given in the `options`
#: column of the prefixes table.
NAMESPACE_OPTIONS = (
    "label_annotations",
    "check",
    "reload",
    "triplestore",
    "format",
    "cachename",
)

#: The label annotations used by `tripper.Namespace` for
#: `label_annotations=True`.
_DEFAULT_LABEL_ANNOTATIONS = (
    str(SKOS.prefLabel),
    str(RDF.label),
    str(SKOS.altLabel),
)

CONFORMANCE_VALUES = ("mandatory", "recommended", "optional")
PROPERTY_TYPES = ("object", "data", "annotation")
RESTRICTION_TYPES = ("some", "only", "value")

#: Fields that may be overridden with bracket options in a header.
BRACKET_OPTIONS = ("unit", "sep", "strip", "conformance")

#: Unit values meaning dimensionless.  They are normalised to "1".
DIMENSIONLESS = ("1", "-")

_CONFORMANCE_LEVEL = {"optional": 0, "recommended": 1, "mandatory": 2}

#: Names of the tables of a profile (Excel sheets or CSV files).
PROFILE_SHEETS = ("profile_metadata", "prefixes", "keywords", "structure")

#: Keywords that are predefined and need not be described in a profile.
PREDEFINED_KEYWORDS = ("@id", "@type")

#: Special values of `emmoVersion` in *profile_metadata*.
EMMO_VERSION_SOURCES = ("registry", "triplestore")

# URI schemes that look like prefixes, but are not
_URI_SCHEMES = {"urn", "mailto", "tag", "data", "file"}

# Fields whose values are stripped when a profile is parsed.  Other
# fields (e.g. `sep` and `pattern`) may have significant white-spaces.
_STRIPPED_FIELDS = {
    "keyword",
    "mapsTo",
    "range",
    "propertyType",
    "restrictionType",
    "conformance",
    "unit",
    "maxCount",
    "iri",
}

_EMMO_NAMESPACE = "https://w3id.org/emmo"

# emmo:UnitOne and emmo:ISQDimensionlessQuantity.  The same as
# tripper.units.units.UNIT_ONE, but defined here since tripper.units
# requires pint.
_UNIT_ONE = f"{_EMMO_NAMESPACE}#EMMO_5ebd5e01_0ed3_49a2_a30d_cd05cbe72978"
_ISQ_DIMENSIONLESS = f"{_EMMO_NAMESPACE}#ISQDimensionlessQuantity"
_RESTRICTION_TYPE_RE = re.compile(r"(some|only|value|\d+|(min|max) +\d+)")
_LANGUAGE_RE = re.compile(r"@[a-zA-Z]{1,8}(-[a-zA-Z0-9]{1,8})*")
_VERSION_RE = re.compile(r"\d+(\.\d+)+([.+-][0-9A-Za-z.+-]*)?")


@dataclass
class Keyword:
    """Description of a keyword used to document resources.

    Corresponds to one row in the *keywords* table of a profile.  The
    attributes are the fields of the keyword.  A header in a
    documentation table refers to a keyword.
    """

    keyword: str
    description: Optional[str] = None
    usageNote: Optional[str] = None
    example: Optional[str] = None
    mapsTo: Optional[str] = None
    range: Optional[str] = None
    inverse: bool = False
    propertyType: Optional[str] = None
    restrictionType: str = "some"
    conformance: str = "optional"
    unit: Optional[str] = None
    sep: Optional[str] = None
    maxCount: Optional[int] = None
    strip: bool = True
    pattern: Optional[str] = None
    regex: Optional[str] = None
    default: Optional[str] = None
    choices: Optional[list] = None
    iri: Optional[str] = None

    @property
    def property_type(self) -> str:
        """The property type: "object", "data" or "annotation".

        See `get_property_type()`.  Only the builtin prefixes are used
        for expanding `range`.
        """
        return self.get_property_type()

    def get_property_type(self, profile: "Optional[Profile]" = None) -> str:
        """Return the property type: "object", "data" or "annotation".

        If `propertyType` is not given, it defaults to

        - "object" for headers with a unit (the value is a quantity
          node), an `iri` template or `inverse` (the value is the
          subject of the triple),
        - "data" if `range` is a language tag or a known datatype,
        - "object" if `range` is something else (e.g. a class) and
        - "annotation" if there is no `range`.

        The defaults are consistent with how the property type is
        decided from a JSON-LD context, where a term without `@type`
        is an annotation property.

        Arguments:
            profile: Profile used for expanding prefixes in `range`.
        """
        if self.propertyType:
            return self.propertyType
        if self.unit is not None or self.iri or self.inverse:
            return "object"
        if not self.range:
            return "annotation"
        return "data" if self.has_datatype_range(profile) else "object"

    def has_datatype_range(self, profile: "Optional[Profile]" = None) -> bool:
        """Return whether `range` is a language tag, `rdfs:Literal` or a
        recognised datatype.

        The recognised datatypes are the same as for JSON-LD contexts,
        see `tripper.datadoc.context.is_datatype()`.  Other datatypes
        cannot be recognised without an ontology lookup.
        """
        if not self.range:
            return False
        if self.range.startswith("@"):
            return True
        rng = _expand(self.range, profile)
        return rng == str(RDFS.Literal) or is_datatype(rng)

    def value_kind(self, profile: "Optional[Profile]" = None) -> str:
        """Return what the values of this header are.

        Returns:
            One of:

            - "iri": an IRI
            - "lang": a literal with a language tag
            - "literal": a (typed) literal
            - "quantity": a numerical value with a unit

            Values of annotation properties are literals if there is no
            `range` or `iri` template, otherwise IRIs.
        """
        if self.keyword in PREDEFINED_KEYWORDS:
            return "iri"
        if self.unit is not None:
            return "quantity"
        if self.range and self.range.startswith("@"):
            return "lang"
        if self.has_datatype_range(profile):
            return "literal"
        ptype = self.get_property_type(profile)
        if ptype == "data":
            return "literal"
        if ptype == "annotation" and not self.range and not self.iri:
            # Like a JSON-LD term without @type
            return "literal"
        return "iri"

    @property
    def multivalued(self) -> bool:
        """Whether a cell may contain several values."""
        return bool(self.sep)

    def asdict(self) -> dict:
        """Return a dict with the fields that differ from their default."""
        return {
            f.name: getattr(self, f.name)
            for f in fields(self)
            if f.name == "keyword" or getattr(self, f.name) != f.default
        }

    def with_options(self, options: dict) -> "Keyword":
        """Return a copy with fields overridden by bracket options.

        Arguments:
            options: Dict mapping field names to string values, as parsed
                from the brackets of a header.

        Raises:
            ValidationError: If an option is not allowed in brackets or
                has an invalid value.
        """
        if not options:
            return self
        changes: dict[str, Any] = {}
        for key, value in options.items():
            if key not in BRACKET_OPTIONS:
                raise ValidationError(
                    f"'{key}' is not allowed as bracket option in header "
                    f"'{self.keyword}'. Allowed bracket options: "
                    f"{', '.join(BRACKET_OPTIONS)}"
                )
            if key == "strip":
                changes[key] = _parse_bool(value, ValidationError)
            elif key == "conformance":
                if value not in CONFORMANCE_VALUES:
                    raise ValidationError(
                        f"invalid conformance in bracket options for header "
                        f"'{self.keyword}': {value}"
                    )
                changes[key] = value
            elif key == "unit":
                changes[key] = _normalise_unit(value)
            else:
                changes[key] = value if value else None
        return replace(self, **changes)

    def violations(
        self, value: str, profile: "Optional[Profile]" = None
    ) -> "list[str]":
        """Return a list of messages for each check that `value` violates.

        The checks are `pattern`, `regex` and `choices`.  For IRI values,
        `value` is expected to be expanded and the choices are expanded
        before comparison.
        """
        messages = []
        if self.pattern is not None and not match_pattern(self.pattern, value):
            messages.append(f"does not match pattern '{self.pattern}'")
        if self.regex is not None and not re.fullmatch(self.regex, value):
            messages.append(
                f"does not match regular expression '{self.regex}'"
            )
        if self.choices is not None:
            if self.value_kind(profile) == "iri":
                choices = {_expand(c, profile) for c in self.choices}
            else:
                choices = set(self.choices)
            if value not in choices:
                messages.append(
                    f"is not one of the choices: {'|'.join(self.choices)}"
                )
        return messages

    def process(
        self,
        cell: "Any",
        profile: "Optional[Profile]" = None,
        report: "Optional[ValidationReport]" = None,
        row: "Optional[int]" = None,
        header: "Optional[str]" = None,
    ) -> list:
        """Process the value of a cell and return a list of values.

        The fields are applied in the following order:

        1. For the whole cell: `strip` → `default` (if the cell is empty)
           → conformance check (only whether there is a value).
        2. The cell is split (`sep`).  For each value: `strip` → CURIE
           expansion → IRI template → checks (`pattern`, `regex`,
           `choices`) → type conversion → unit/quantity construction.
           CURIE expansion and the IRI template only apply to IRI values.
        3. The number of values is checked against `maxCount`.

        Arguments:
            cell: The cell value.  None means that the header is missing
                from the documentation table.
            profile: The profile that this header belongs to.  Used for
                prefix expansion and unit resolution.
            report: A report to add issues to.  If not given, errors are
                raised as a `ValidationError` and warnings are emitted
                as `ValidationWarning` after processing the cell.
            row: Row number in the documentation table.  Only used in
                messages.
            header: The header as written in the documentation table.
                Only used in messages.  Defaults to `self.keyword`.

        Returns:
            A list of values.  The values are:

            - `str` for IRIs (CURIEs are expanded)
            - `Literal` for literals
            - `QuantityValue` for headers with a unit

            Values that fail the checks or the type conversion are
            reported and left out.
        """
        own_report = report is None
        rep = ValidationReport() if report is None else report
        loc = {"header": header or self.keyword, "row": row}

        result = []
        for value in self._values(cell, profile, rep, loc):
            try:
                result.append(self._convert(value, profile, rep, loc))
            except (ValueError, TypeError) as exc:
                rep.error(f"invalid value: {exc}", value=value, **loc)

        if own_report:
            rep.emit()
        return result

    def _values(
        self,
        cell: "Any",
        profile: "Optional[Profile]",
        report: "ValidationReport",
        loc: dict,
    ) -> "list[str]":
        """Return a list of the values in `cell` that pass the checks.

        This is the processing pipeline, except for the type conversion.
        """
        text = _to_str(cell)
        if self.strip:
            text = text.strip()
        if not text and self.default is not None:
            text = self.default.strip() if self.strip else self.default
        if not text:
            if self.conformance == "mandatory":
                report.error("missing value for mandatory header", **loc)
            elif self.conformance == "recommended":
                report.warning("missing value for recommended header", **loc)
            return []

        parts = text.split(self.sep) if self.sep else [text]
        if self.strip:
            parts = [p.strip() for p in parts]
        parts = [p for p in parts if p]

        is_iri = self.value_kind(profile) == "iri"
        values = []
        for part in parts:
            value = part
            if is_iri:
                try:
                    value = self._to_iri(part, profile)
                except ValueError as exc:
                    report.error(str(exc), value=part, **loc)
                    continue
            messages = self.violations(value, profile)
            for msg in messages:
                report.error(f"value {msg}", value=value, **loc)
            if not messages:
                values.append(value)

        if self.maxCount is not None and len(parts) > self.maxCount:
            report.error(
                f"too many values ({len(parts)}), maxCount is {self.maxCount}",
                value=text,
                **loc,
            )
        return values

    def _to_iri(self, value: str, profile: "Optional[Profile]") -> str:
        """Return `value` as a full IRI.

        Full IRIs are returned unchanged and CURIEs with a known prefix
        are expanded.  Otherwise the IRI template is applied, if given.

        Raises:
            ValueError: If `value` is neither a full IRI nor a CURIE with
                a known prefix, and there is no IRI template.
        """
        if _is_full_iri(value):
            return value
        if is_curie(value):
            prefix = value.split(":", 1)[0]
            prefixes = profile.get_prefixes() if profile else BUILTIN_PREFIXES
            if prefix in prefixes:
                return _expand(value, profile)
            if not self.iri:
                raise ValueError(f"undefined prefix '{prefix}'")
        if self.iri:
            return self.iri.replace("{}", value)
        raise ValueError("value is neither an IRI nor a CURIE")

    def _convert(
        self,
        value: str,
        profile: "Optional[Profile]",
        report: "ValidationReport",
        loc: dict,
    ) -> "Any":
        """Convert a checked value to a str, Literal or QuantityValue."""
        kind = self.value_kind(profile)
        if kind == "quantity":
            literal = _literal(value, datatype=str(XSD.double))
            unit = str(self.unit)
            if profile:
                unit = profile.resolve_unit(unit, report=report, **loc)
            quantity = None
            if self.range:
                quantity = (
                    profile.resolve_quantity(self.range)
                    if profile
                    else _expand(self.range, profile)
                )
            return QuantityValue(literal, unit, quantity)  # type: ignore
        if kind == "lang":
            return Literal(value, lang=self.range[1:])  # type: ignore
        if kind == "literal":
            datatype = _expand(self.range, profile) if self.range else None
            if datatype and datatype != str(RDFS.Literal):
                return _literal(value, datatype=datatype)
            return Literal(value)
        return value


@dataclass(frozen=True)
class QuantityValue:
    """A numerical value with a unit.

    Attributes:
        value: The numerical value as a literal.
        unit: The unit.  An IRI if it could be resolved, otherwise the
            unit as given in the profile.  "1" means dimensionless.
        quantity: IRI of the quantity class (the `range` of the header).
        properties: Dict with the values of nested headers of the
            quantity, e.g. `std` for the header `density.std`.  A key
            maps to a single value or, for several values, a list.  The
            properties can also be accessed as attributes.  See
            `Profile.process_cells()`.
    """

    value: Literal
    unit: str
    quantity: Optional[str] = None
    properties: dict = field(default_factory=dict, hash=False)

    def __getattr__(self, name: str) -> "Any":
        properties = self.__dict__.get("properties", {})
        if name.startswith("_") or name not in properties:
            raise AttributeError(
                f"'{type(self).__name__}' object has no attribute '{name}'"
            )
        return properties[name]


@dataclass
class Issue:
    """An issue found when validating a documentation table."""

    severity: str  # "error" or "warning"
    message: str
    header: Optional[str] = None
    row: Optional[int] = None
    value: Optional[str] = None
    hint: Optional[str] = None  # how the issue may be fixed

    def __str__(self) -> str:
        loc = []
        if self.row is not None:
            loc.append(f"row {self.row}")
        if self.header:
            loc.append(f"header '{self.header}'")
        where = f"{', '.join(loc)}: " if loc else ""
        value = f" (value: {self.value!r})" if self.value is not None else ""
        hint = f". {self.hint}" if self.hint else ""
        return f"{self.severity}: {where}{self.message}{value}{hint}"


class ValidationReport:
    """Collects issues found when validating a documentation table."""

    def __init__(self) -> None:
        self.issues: list[Issue] = []

    def error(self, message: str, **loc: "Any") -> None:
        """Add an error."""
        self.issues.append(Issue("error", message, **loc))

    def warning(self, message: str, **loc: "Any") -> None:
        """Add a warning."""
        self.issues.append(Issue("warning", message, **loc))

    @property
    def errors(self) -> "list[Issue]":
        """List of errors."""
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> "list[Issue]":
        """List of warnings."""
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def ok(self) -> bool:
        """Whether there are no errors."""
        return not self.errors

    def __str__(self) -> str:
        return "\n".join(str(issue) for issue in self.issues)

    def raise_for_errors(self) -> None:
        """Raise a ValidationError listing all errors, if there are any."""
        errors = self.errors
        if errors:
            raise ValidationError("\n".join(str(e) for e in errors))

    def emit(self) -> None:
        """Emit warnings as `ValidationWarning` and raise errors."""
        for issue in self.warnings:
            warnings.warn(str(issue), ValidationWarning, stacklevel=3)
        self.raise_for_errors()


class Profile:
    """A profile defining what is expected when documenting resources.

    Arguments:
        keywords: Sequence of `Keyword` objects or dicts describing the
            keywords.  The dicts correspond to the rows of the *keywords*
            table.
        prefixes: Dict mapping prefixes to namespaces.  A namespace may
            be given as a string with its IRI, as a `tripper.Namespace`
            object or as a dict with the key "namespace" (the IRI) and
            arguments for creating a `tripper.Namespace` object, e.g.
            `{"namespace": "https://w3id.org/emmo#",
            "label_annotations": True, "check": True}`.  Allowed
            arguments are listed in `NAMESPACE_OPTIONS`.  The arguments
            may also be given as a string with the key "options", e.g.
            `"label_annotations=true&check=true"`, as in the `options`
            column of the prefixes table.  The key "iri" is accepted as
            an alias for "namespace".
        profile_metadata: Dict with metadata for the profile.
        structure: The structure of the profile.  Either a `Structure`
            object or a sequence of dicts (the JSON representation, see
            `Structure`).
        units: Object used for resolving unit symbols, normally a
            `tripper.units.units.Units` instance.  If None, a `Units`
            instance is created when first needed.  If False, unit
            symbols are not resolved.

    Raises:
        ProfileError: If the profile is invalid.  All errors are listed.
            Units are not checked here.  Call `validate()` for that.
    """

    def __init__(
        self,
        keywords: "Optional[Sequence[Union[Keyword, dict]]]" = None,
        prefixes: "Optional[dict]" = None,
        profile_metadata: "Optional[dict]" = None,
        structure: "Optional[Union[Structure, Sequence[dict]]]" = None,
        units: "Any" = None,
    ) -> None:
        self.profile_metadata: dict = (
            dict(profile_metadata) if profile_metadata else {}
        )
        self.keywords: dict[str, Keyword] = {}
        self._rows: dict[str, int] = {}
        self._units = units
        self._unit_cache: dict[str, AttrDict] = {}
        self._iri_cache: dict[str, Optional[str]] = {}
        self._failed_namespaces: set[str] = set()

        errors: list[str] = []

        #: Dict mapping prefixes to namespaces.  The namespaces are either
        #: strings or `tripper.Namespace` objects.
        self.prefixes: dict[str, Union[str, Namespace]] = {}
        #: Dict mapping prefixes to the arguments used for creating their
        #: `tripper.Namespace` objects.
        self.prefix_options: dict[str, dict] = {}
        self._set_prefixes(prefixes or {}, errors)

        for i, h in enumerate(keywords or ()):
            row = i + 2  # row 1 is the field names in the keywords table
            hdr = h if isinstance(h, Keyword) else _parse_row(h, row, errors)
            if hdr is None:
                continue
            if hdr.keyword in self.keywords:
                errors.append(
                    f"keywords row {row}: keyword '{hdr.keyword}' is already "
                    f"described in row {self._rows[hdr.keyword]}"
                )
                continue
            self.keywords[hdr.keyword] = hdr
            self._rows[hdr.keyword] = row

        #: The structure, or None if the profile has no structure.
        self.structure: Optional[Structure] = None
        if isinstance(structure, Structure):
            self.structure = structure
        elif structure:
            if isinstance(structure, (str, dict)):
                errors.append("structure: expected a list of statements")
            else:
                self.structure = Structure(structure, errors=errors)
        self._parse_errors = errors
        self.validate(check_units=False)
        if self.lookup_enabled:
            warnings.warn(
                "lookup of vocabularies and ontologies is not implemented "
                "yet. The `lookup` key in profile_metadata is ignored.",
                ProfileWarning,
            )
        unspecified = [
            name
            for name, hdr in self.keywords.items()
            if name not in PREDEFINED_KEYWORDS
            and hdr.mapsTo
            and not hdr.propertyType
            and not hdr.range
            and hdr.unit is None
            and not hdr.iri
            and not hdr.inverse
        ]
        if unspecified:
            warnings.warn(
                "keywords without `propertyType` and `range` are taken as "
                "annotation properties with literal values: "
                + ", ".join(unspecified)
                + ". Give `propertyType` or `range` to make the property "
                "type explicit.",
                ProfileWarning,
            )

    def __repr__(self) -> str:
        name = (
            self.profile_metadata.get("title")
            or self.profile_metadata.get("iri")
            or ""
        )
        return f"<Profile {name!r} with {len(self.keywords)} keywords>"

    @property
    def emmo_version(self) -> str:
        """The `emmoVersion` in *profile_metadata*.

        Either "registry", "triplestore" or an explicit EMMO version.
        Defaults to "registry".
        """
        return (
            _to_str(self.profile_metadata.get("emmoVersion")).strip()
            or "registry"
        )

    @property
    def lookup_enabled(self) -> bool:
        """Whether lookup of vocabularies and ontologies is requested
        with `lookup` in *profile_metadata*."""
        value = self.profile_metadata.get("lookup")
        if value is None or value == "":
            return False
        try:
            return _parse_bool(value, ProfileError)
        except ProfileError:
            return False  # reported by validate()

    def _set_prefixes(self, prefixes: dict, errors: "list[str]") -> None:
        """Set `self.prefixes` and `self.prefix_options` from `prefixes`.

        See the `prefixes` argument of `Profile`.  Errors are appended to
        `errors`.
        """
        # The namespace IRIs, used for expanding CURIEs in the options
        iris = {}
        for prefix, value in prefixes.items():
            if isinstance(value, dict):
                # "iri" is accepted as an alias, like the first argument
                # of tripper.Namespace
                if "namespace" in value and "iri" in value:
                    errors.append(
                        f"prefix '{prefix}': both 'namespace' and 'iri' given"
                    )
                iri = value.get("namespace", value.get("iri"))
                iris[prefix] = _to_str(iri).strip()
                if not iris[prefix]:
                    errors.append(f"prefix '{prefix}': missing namespace")
            else:
                iris[prefix] = str(value).strip()
        curie_prefixes = {**BUILTIN_PREFIXES, **iris}

        for prefix, value in prefixes.items():
            if isinstance(value, Namespace):
                self.prefixes[prefix] = value
                self.prefix_options[prefix] = _namespace_options(value)
                continue
            if not isinstance(value, dict):
                self.prefixes[prefix] = iris[prefix]
                continue
            messages: list[str] = []
            options = _parse_namespace_options(
                {
                    k: v
                    for k, v in value.items()
                    if k not in ("namespace", "iri")
                },
                curie_prefixes,
                messages,
            )
            errors.extend(f"prefix '{prefix}': {msg}" for msg in messages)
            if options and not messages and iris[prefix]:
                self.prefixes[prefix] = Namespace(iris[prefix], **options)
                self.prefix_options[prefix] = options
            else:
                self.prefixes[prefix] = iris[prefix]

    def get_prefixes(self) -> dict:
        """Return all known prefixes, including the builtin prefixes.

        The namespaces are either strings or `tripper.Namespace` objects
        (for prefixes with options).
        """
        return {**BUILTIN_PREFIXES, **self.prefixes}

    def _iri_prefixes(self) -> "dict[str, str]":
        """Return all known prefixes, with the namespaces as strings."""
        return {k: str(v) for k, v in self.get_prefixes().items()}

    def expand(self, iri: str) -> str:
        """Expand a prefixed IRI.  Other values are returned unchanged.

        Labels are not resolved, see `resolve_iri()` for that.
        """
        return expand_iri(iri, self._iri_prefixes())

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def validate(self, check_units: bool = True) -> None:
        """Validate the profile.

        Arguments:
            check_units: Whether to also check that unit symbols can be
                resolved, that their dimension matches `range` and that
                labels in `mapsTo` and `range` can be resolved.  This
                requires `tripper.units` and may load EMMO and the
                ontologies of prefixes with label lookup.

        Raises:
            ProfileError: If the profile is invalid.  All errors are listed.
        """
        errors = list(self._parse_errors)
        errors.extend(
            f"profile_metadata: {msg}"
            for msg in self._check_profile_metadata()
        )
        for name, hdr in self.keywords.items():
            where = f"keywords row {self._rows[name]} ('{name}')"
            errors.extend(f"{where}: {msg}" for msg in self._check(hdr))
            if check_units and hdr.unit and hdr.unit != "1":
                errors.extend(
                    f"{where}: {msg}" for msg in self._check_unit(hdr)
                )
            if check_units:
                errors.extend(
                    f"{where}: {msg}" for msg in self._check_labels(hdr)
                )
        if self.structure is not None:
            errors.extend(self.structure.check(self))
        if errors:
            raise ProfileError(
                "Invalid profile:\n" + "\n".join(f"  - {e}" for e in errors)
            )

    def _check_profile_metadata(self) -> "list[str]":
        """Return a list of error messages for *profile_metadata*."""
        errors = []
        for key in ("iri", "versionIri"):
            value = self.profile_metadata.get(key)
            if value:
                prefix = self._unknown_prefix(_to_str(value).strip())
                if prefix:
                    errors.append(f"unknown prefix '{prefix}' in `{key}`")
        version = self.emmo_version
        if version not in EMMO_VERSION_SOURCES and not _VERSION_RE.fullmatch(
            version
        ):
            errors.append(
                f"invalid emmoVersion '{version}'. Should be one of: "
                f"{', '.join(EMMO_VERSION_SOURCES)} or a version number"
            )
        value = self.profile_metadata.get("lookup")
        if value is not None and value != "":
            try:
                _parse_bool(value, ProfileError)
            except ProfileError as exc:
                errors.append(f"`lookup`: {exc}")
        return errors

    def _check(self, hdr: Keyword) -> "list[str]":
        """Return a list of error messages for keyword `hdr`."""
        errors = []

        if "[" in hdr.keyword or "]" in hdr.keyword:
            errors.append("bracket options are not allowed in `keyword`")
        if hdr.conformance not in CONFORMANCE_VALUES:
            errors.append(
                f"invalid conformance '{hdr.conformance}'. Should be one of: "
                f"{', '.join(CONFORMANCE_VALUES)}"
            )
        if hdr.propertyType and hdr.propertyType not in PROPERTY_TYPES:
            errors.append(
                f"invalid propertyType '{hdr.propertyType}'. Should be one "
                f"of: {', '.join(PROPERTY_TYPES)}"
            )
        if not _RESTRICTION_TYPE_RE.fullmatch(hdr.restrictionType):
            errors.append(
                f"invalid restrictionType '{hdr.restrictionType}'. Should be "
                f"one of: {', '.join(RESTRICTION_TYPES)}, n, 'min n' or "
                "'max n', where n is a non-negative integer"
            )
        if hdr.maxCount is not None and (
            not isinstance(hdr.maxCount, int)
            or isinstance(hdr.maxCount, bool)
            or hdr.maxCount < 1
        ):
            errors.append(
                f"invalid maxCount {hdr.maxCount!r}. Should be a positive "
                "integer"
            )

        for name in ("mapsTo", "range", "unit"):
            value = getattr(hdr, name)
            if value and not value.startswith("@"):
                prefix = self._unknown_prefix(value)
                if prefix:
                    errors.append(f"unknown prefix '{prefix}' in `{name}`")

        is_lang = bool(hdr.range and hdr.range.startswith("@"))
        if is_lang and not _LANGUAGE_RE.fullmatch(hdr.range):  # type: ignore
            errors.append(f"invalid language tag '{hdr.range}' in `range`")
        is_datatype = hdr.has_datatype_range(self)
        if hdr.unit is not None and is_datatype:
            errors.append(
                f"unit '{hdr.unit}' given together with "
                f"{'language tag' if is_lang else 'datatype'} "
                f"'{hdr.range}' as range"
            )
        if (
            hdr.range
            and self.expand(hdr.range) == str(OWL.Class)
            and hdr.propertyType == "data"
        ):
            errors.append("range=owl:Class is not allowed for data properties")
        if is_datatype and hdr.unit is None and hdr.propertyType == "object":
            errors.append(
                f"{'language tag' if is_lang else 'datatype'} "
                f"'{hdr.range}' as range is not allowed for object properties"
            )

        if hdr.pattern is not None:
            try:
                pattern_to_regex(hdr.pattern)
            except PatternError as exc:
                errors.append(str(exc))
        if hdr.regex is not None:
            try:
                re.compile(hdr.regex)
            except re.error as exc:
                errors.append(f"invalid regex '{hdr.regex}': {exc}")
        if hdr.iri is not None and "{}" not in hdr.iri:
            errors.append(f"iri template '{hdr.iri}' has no '{{}}'")

        # Check the default, unless the checks themselves are invalid
        if hdr.default is not None and not errors:
            report = ValidationReport()
            hdr._values(hdr.default, self, report, {})
            errors.extend(
                f"default {issue.message}"
                + (f" (value: {issue.value!r})" if issue.value else "")
                for issue in report.errors
            )
        return errors

    def _unknown_prefix(self, iri: str) -> "Optional[str]":
        """Return the prefix of `iri` if it is prefixed with an unknown
        prefix.  Otherwise None is returned."""
        if not is_curie(iri) or is_uri(iri):
            return None
        prefix = iri.split(":", 1)[0]
        if prefix in self.get_prefixes() or prefix in _URI_SCHEMES:
            return None
        return prefix

    # ------------------------------------------------------------------
    # Units
    # ------------------------------------------------------------------
    def _get_units(self) -> "Any":
        """Return the units object, or None if units are not available."""
        if self._units is None:
            try:
                from tripper.units.units import Units

                version = self.emmo_version
                self._units = Units(
                    include_prefixed=True,
                    emmo_version=(
                        None if version in EMMO_VERSION_SOURCES else version
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                warnings.warn(
                    f"cannot load units, unit symbols are not resolved: {exc}",
                    UnitWarning,
                )
                self._units = False
        return self._units or None

    def _unit_info(self, unit: str) -> "AttrDict":
        """Return a dict describing `unit`.

        Raises:
            LookupError: If `unit` is unknown or units are not available.
        """
        if unit in self._unit_cache:
            return self._unit_cache[unit]
        units = self._get_units()
        if units is None:
            raise LookupError("units are not available")
        try:
            if is_uri(unit) or is_curie(unit):
                info = units.get_unit(iri=self.expand(unit))
            else:
                info = units.get_unit(symbol=unit)
        except (LookupError, ValueError, TripperError) as exc:
            # MissingUnitError is a TripperError
            raise LookupError(f"unknown unit: {unit}") from exc
        self._unit_cache[unit] = info
        return info

    def resolve_unit(
        self,
        unit: str,
        report: "Optional[ValidationReport]" = None,
        **loc: "Any",
    ) -> str:
        """Return the IRI of `unit`.

        Arguments:
            unit: A unit symbol or IRI (possibly prefixed).
            report: If given, an unknown unit is reported as an error.
            loc: Location (`header` and `row`) for the report.

        Returns:
            The (expanded) unit IRI.  "1" is returned for dimensionless,
            including `emmo:UnitOne`.  If the unit cannot be resolved, it
            is returned unchanged.
        """
        unit = _normalise_unit(unit)
        if unit == "1":
            return unit
        if is_uri(unit) or is_curie(unit):
            iri = self.resolve_iri(unit)
            return "1" if iri == _UNIT_ONE else self.expand(unit)
        if self._get_units() is None:
            return unit
        try:
            return str(self._unit_info(unit).emmoIRI)
        except LookupError as exc:
            if report is not None:
                report.error(str(exc), value=unit, **loc)
            return unit

    def _check_labels(self, hdr: Keyword) -> "list[str]":
        """Return a list of error messages for labels in `mapsTo` and
        `range` of `hdr` that cannot be resolved."""
        errors = []
        for name in ("mapsTo", "range"):
            value = getattr(hdr, name)
            if not value or value.startswith("@"):
                continue
            expanded = self.expand(value)
            if self._resolve_label(expanded) is None:
                hint = self._cache_hint(expanded)
                errors.append(
                    f"unknown {_term_kind(expanded)} in `{name}`: {value}"
                    + (f". {hint}" if hint else "")
                )
        return errors

    def _check_unit(self, hdr: Keyword) -> "list[str]":
        """Return a list of error messages for the unit of `hdr`."""
        if self._get_units() is None or not hdr.unit:
            return []
        if self.resolve_unit(hdr.unit) == "1":
            return []  # dimensionless
        try:
            info = self._unit_info(hdr.unit)
        except LookupError as exc:
            return [str(exc)]
        quantity = self._quantity_info(hdr.range) if hdr.range else None
        if quantity is not None and info.dimension != quantity.dimension:
            return [
                f"the dimension of unit '{hdr.unit}' does not match the "
                f"dimension of range '{hdr.range}'"
            ]
        return []

    def resolve_quantity(self, iri: str) -> str:
        """Return the IRI of the quantity class `iri`.

        EMMO quantity classes may be referred to by their label, e.g.
        `emmo:Length`.  If `iri` is a known EMMO quantity, its real IRI
        (like `emmo:EMMO_cd2cd0de_e0cc_4ef1_b27e_2e88db027bac`) is
        returned.  Otherwise `iri` is resolved with `resolve_iri()`.
        """
        info = self._quantity_info(iri)
        return str(info.emmoIRI) if info else self.resolve_iri(iri)

    def resolve_iri(self, iri: str) -> str:
        """Return `iri` expanded, with labels resolved.

        Terms may be referred to by their label, e.g. `emmo:hasProperty`,
        if their prefix has label lookup, i.e. is a `tripper.Namespace`
        object created with `label_annotations` (see the `options` column
        of the prefixes table).  They are resolved to their real IRI
        (like `emmo:EMMO_e1097637_70d2_4895_973f_2396f04fa204`).

        EMMO terms are resolved using the EMMO ontology that the units
        are loaded from, unless the `emmo` prefix has options.

        Other IRIs, and labels that cannot be resolved, are only
        expanded.
        """
        expanded = self.expand(iri)
        resolved = self._resolve_label(expanded)
        return resolved if resolved else expanded

    def _resolve_value(
        self, iri: str, report: "ValidationReport", **loc: "Any"
    ) -> str:
        """Return IRI value `iri` of a cell expanded, with labels
        resolved, like `resolve_iri()`.

        A label that cannot be resolved is reported as an error.
        """
        expanded = self.expand(iri)
        resolved = self._resolve_label(expanded)
        if resolved is not None:
            return resolved
        report.error(
            f"unknown {_term_kind(expanded)}",
            value=prefix_iri(expanded, self._iri_prefixes()),
            hint=self._cache_hint(expanded),
            **loc,
        )
        return expanded

    def _cache_hint(self, iri: str) -> "Optional[str]":
        """Return a hint about removing the label cache, if full IRI
        `iri` was looked up in a namespace with a cache file.

        A term added to an ontology after its labels were cached is not
        found until the cache file is removed.
        """
        ns = self._label_namespace(iri)
        if ns is None:
            return None
        try:
            cachefile = ns._get_cachefile()
            if not cachefile.exists():
                return None
        except OSError:
            return None
        return f"Maybe the label cache is outdated.  If so, remove {cachefile}"

    def _label_namespace(self, iri: str) -> "Optional[Namespace]":
        """Return the namespace object with label lookup or checking that
        full IRI `iri` belongs to, or None.  The longest match wins."""
        candidates = [
            ns
            for ns in self.prefixes.values()
            if isinstance(ns, Namespace)
            and (ns._label_annotations or ns._check)
            and iri.startswith(str(ns))
            and str(ns) not in self._failed_namespaces
        ]
        return max(candidates, key=lambda ns: len(str(ns)), default=None)

    def _resolve_label(self, iri: str) -> "Optional[str]":
        """Return the real IRI of full IRI `iri`, which may use a label.

        Labels are looked up in the namespace objects of the prefixes.
        EMMO labels are looked up in the EMMO ontology that the units are
        loaded from, unless the `emmo` prefix has label lookup.

        Returns None if `iri` is a label that cannot be resolved.  If
        labels cannot be looked up, `iri` is returned.
        """
        ns = self._label_namespace(iri)
        if ns is None:
            if getattr(self._get_units(), "ns", None) is None:
                return iri
            return self._resolve_emmo_label(iri)
        if iri not in self._iri_cache:
            name = iri[len(str(ns)) :]
            try:
                resolved: Optional[str] = str(ns[name])
            except NoSuchIRIError:
                resolved = None
            except Exception as exc:  # noqa: BLE001
                # E.g. the ontology cannot be loaded
                warnings.warn(
                    f"cannot look up labels in namespace {ns}, labels are "
                    f"not resolved: {exc}",
                    ProfileWarning,
                )
                self._failed_namespaces.add(str(ns))
                return self._resolve_label(iri)
            self._iri_cache[iri] = resolved
        return self._iri_cache[iri]

    def _resolve_emmo_label(self, iri: str) -> "Optional[str]":
        """Return the real IRI of EMMO IRI `iri`.

        Returns `iri` if it is not in the EMMO namespace or already is
        a real EMMO IRI.  Returns None if `iri` is an EMMO label that
        cannot be resolved or units are not available.
        """
        namespace = f"{_EMMO_NAMESPACE}#"
        if not iri.startswith(namespace):
            return iri
        name = iri[len(namespace) :]
        if name.startswith("EMMO_"):
            return iri
        if iri not in self._iri_cache:
            ns = getattr(self._get_units(), "ns", None)
            resolved = None
            if ns is not None:
                with contextlib.suppress(TripperError):  # NoSuchIRIError
                    resolved = str(ns[name])
            self._iri_cache[iri] = resolved
        return self._iri_cache[iri]

    def _quantity_info(self, iri: str) -> "Optional[AttrDict]":
        """Return a dict describing the EMMO quantity `iri` or None if
        `iri` is not a known EMMO quantity."""
        units = self._get_units()
        expanded = self.expand(iri)
        if units is None or not expanded.startswith(_EMMO_NAMESPACE):
            return None
        name = split_iri(expanded)[1]
        for q in units.quantities.values():
            if str(q.emmoIRI) == expanded or q.name == name:
                return q
        return None

    # ------------------------------------------------------------------
    # Headers
    # ------------------------------------------------------------------
    def lookup(self, header: str) -> Keyword:
        """Return the keyword that `header` refers to.

        Bracket options and labels are ignored.  For a nested header like
        `distribution.title`, the most specific keyword is returned,
        i.e. a path-qualified `distribution.title` keyword is preferred
        over a `title` keyword.

        A header that is not described in the profile, but is a full IRI
        or a CURIE with a known prefix, maps to that IRI and produces
        literals.

        Raises:
            NoSuchHeaderError: If `header` is not described in the profile.
        """
        path = parse_header(header).path
        for i in range(len(path)):
            name = ".".join(path[i:])
            if name in self.keywords:
                return self.keywords[name]
        name = path[-1]
        if name in PREDEFINED_KEYWORDS:
            return Keyword(name)
        if _is_full_iri(name) or (
            is_curie(name) and name.split(":", 1)[0] in self.get_prefixes()
        ):
            return Keyword(name, mapsTo=self.expand(name), propertyType="data")
        raise NoSuchHeaderError(
            f"header '{header}' is not described in the profile"
        )

    def get_keyword(self, header: str) -> Keyword:
        """Return the keyword that `header` refers to, with the bracket
        options of `header` applied.

        Raises:
            NoSuchHeaderError: If `header` is not described in the profile.
            ValidationError: If `header` has invalid bracket options.
        """
        options = parse_header(header).options
        return self.lookup(header).with_options(options)

    def process(
        self,
        header: str,
        cell: "Any",
        row: "Optional[int]" = None,
        report: "Optional[ValidationReport]" = None,
    ) -> list:
        """Process the value of a cell in a documentation table.

        Arguments:
            header: The header of the column, as written in the
                documentation table (possibly with bracket options).
            cell: The cell value.
            row: Row number in the documentation table.  Only used in
                messages.
            report: A report to add issues to.  If not given, errors are
                raised and warnings are emitted.

        Returns:
            List of values.  See `Keyword.process()`.
        """
        hdr = self.get_keyword(header)
        return hdr.process(
            cell, profile=self, report=report, row=row, header=header
        )

    def process_cells(
        self,
        cells: dict,
        row: "Optional[int]" = None,
        report: "Optional[ValidationReport]" = None,
    ) -> "dict[str, list]":
        """Process several cells of a row in a documentation table.

        Each cell is processed with `process()`.  In addition, nested
        headers of a header with a unit, like `density.std`, are added to
        the `properties` of its `QuantityValue`, such that the standard
        deviation is available as `density.std`.  Like in
        `table_to_dicts()`, labels tell which quantity a nested header
        belongs to, e.g. `density[a].std` belongs to `density[a]`.

        Arguments:
            cells: Dict mapping headers (as written in the documentation
                table) to cell values.
            row: Row number in the documentation table.  Only used in
                messages.
            report: A report to add issues to.  If not given, errors are
                raised and warnings are emitted.

        Returns:
            Dict mapping the headers to lists of values.  Nested headers
            of headers with a unit are left out, since their values are
            added to the quantity values.
        """
        own_report = report is None
        rep = ValidationReport() if report is None else report

        result = {}
        quantities: dict = {}  # maps node keys to quantity value headers
        for header, cell in cells.items():
            try:
                values = self.process(header, cell, row=row, report=rep)
            except (NoSuchHeaderError, ValidationError) as exc:
                rep.error(str(exc), header=header, row=row)
                continue
            result[header] = values
            if values and isinstance(values[0], QuantityValue):
                quantities[_node_key(parse_header(header))] = header

        for header in list(result):
            parsed = parse_header(header)
            parent = _parent_key(parsed)
            if not parent or not self._is_quantity_path(parent):
                continue
            values = result.pop(header)
            if not values:
                continue
            target = quantities.get(parent)
            if target is None or len(result[target]) != 1:
                self._report_no_quantity(parent, header, rep, row)
                continue
            [qv] = result[target]
            properties = dict(qv.properties)
            for value in values:
                _add(properties, parsed.path[-1], value)
            result[target] = [replace(qv, properties=properties)]

        if own_report:
            rep.emit()
        return result

    def _is_quantity_path(self, key: tuple) -> bool:
        """Return whether the nested node with the given key corresponds
        to a header with a unit, i.e. is a quantity node."""
        try:
            hdr = self.lookup(".".join(name for name, _ in key))
        except NoSuchHeaderError:
            return False
        return hdr.value_kind(self) == "quantity"

    @staticmethod
    def _report_no_quantity(
        key: tuple,
        header: "Optional[str]",
        report: "ValidationReport",
        row: "Optional[int]",
    ) -> None:
        """Report that there is not exactly one quantity value for the
        nested header `header`."""
        name = _key_to_header(key)
        report.error(
            f"requires exactly one value for '{name}'",
            header=header,
            row=row,
        )

    # ------------------------------------------------------------------
    # RDF generation
    # ------------------------------------------------------------------
    def get_context(self) -> dict:
        """Return a JSON-LD context for documentation tables.

        The context has the prefixes of the profile and one term for each
        keyword with a `mapsTo` field.  The term name is the `keyword`
        field, so path-qualified keywords (like "creator.name") give
        dotted term names.
        """
        context: dict = {k: str(v) for k, v in self.prefixes.items()}
        for name, hdr in self.keywords.items():
            if name in PREDEFINED_KEYWORDS or not hdr.mapsTo:
                continue
            context[name] = self._term(hdr)
        return context

    def _term(self, hdr: Keyword) -> dict:
        """Return the JSON-LD term definition for header `hdr`."""
        iri = self.resolve_iri(hdr.mapsTo)  # type: ignore[arg-type]
        term: dict = {"@reverse": iri} if hdr.inverse else {"@id": iri}
        kind = hdr.value_kind(self)
        if kind in ("iri", "quantity"):
            term["@type"] = "@id"
        elif kind == "lang":
            term["@language"] = hdr.range[1:]  # type: ignore[index]
        elif kind == "literal" and hdr.range:
            datatype = self.expand(hdr.range)
            if datatype not in (str(RDFS.Literal), str(RDF.langString)):
                term["@type"] = datatype
        return term

    def get_restrictions(self) -> dict:
        """Return a dict with the restriction types of the profile.

        Restrictions are created for object properties with
        `range=owl:Class`.  The returned dict has the format of the
        `restrictions` argument of `tripper.datadoc.dataset.store()`,
        with the key "*" meaning any subject:

            {"*": {property_iri: restriction_type, ...}}

        The restriction types are "some", "only", "value",
        "exactly n", "min n" and "max n".
        """
        restrictions = {}
        for hdr in self.keywords.values():
            if self._is_class_header(hdr) and hdr.mapsTo and not hdr.inverse:
                restrictions[self.resolve_iri(hdr.mapsTo)] = _restriction_type(
                    hdr.restrictionType
                )
        return {"*": restrictions} if restrictions else {}

    def _is_class_header(self, hdr: Keyword) -> bool:
        """Return whether the values of `hdr` are classes that should
        be related to with restrictions."""
        return (
            bool(hdr.range)
            and self.expand(hdr.range) == str(OWL.Class)  # type: ignore
            and hdr.get_property_type(self) == "object"
        )

    def resolve_emmo_version(self, ts: "Optional[Triplestore]" = None) -> str:
        """Return the EMMO version selected by `emmoVersion` in
        *profile_metadata*.

        Arguments:
            ts: The triplestore that the RDF is written to.  Required if
                `emmoVersion` is "triplestore".

        Raises:
            ProfileError: If `emmoVersion` is "triplestore" and `ts` is
                not given.
        """
        from tripper.units.units import resolve_emmo_version

        version = self.emmo_version
        if version == "triplestore" and ts is None:
            raise ProfileError(
                "emmoVersion is 'triplestore', but no triplestore is given"
            )
        return resolve_emmo_version(version, ts=ts)

    def quantity_node(self, value: "QuantityValue", emmo_version: str) -> dict:
        """Return a JSON-LD node object representing a quantity.

        The node is an anonymous instance of the quantity class
        (`value.quantity`), with the numerical value and the unit
        represented according to the EMMO quantity convention for the
        given EMMO version.  For EMMO 1.0.4 and later:

            {
              "@type": quantity,
              emmo:dataValue: number,
              emmo:hasMeasurementUnit: {"@id": unit},
            }

        For earlier versions, the number is an `emmo:Numerical` related
        with `emmo:hasNumericalPart` and the unit (a class) is related
        with `emmo:hasReferencePart`.  All keys are full IRIs.

        Arguments:
            value: The quantity value, as returned by `process()`.
            emmo_version: The EMMO version.  See `resolve_emmo_version()`.

        Returns:
            A dict.  Dimensionless quantities (unit "1") get the unit
            `emmo:UnitOne` and, if `value.quantity` is not given, the type
            `emmo:ISQDimensionlessQuantity`.
        """
        from tripper.units.units import (
            DATA_VALUE,
            EMMO_INDIVIDUAL_UNITS_VERSION,
            HAS_MEASUREMENT_UNIT,
            HAS_NUMERICAL_PART,
            HAS_REFERENCE_PART,
            NUMBER_VALUE,
            NUMERICAL,
            PHYSICAL_QUANTITY,
            _version_tuple,
        )

        flat = _version_tuple(emmo_version) >= _version_tuple(
            EMMO_INDIVIDUAL_UNITS_VERSION
        )
        number = value.value.value
        node: dict = {"@type": value.quantity or self._quantity_type(value)}
        if flat:
            node[DATA_VALUE] = number
        else:
            node[HAS_NUMERICAL_PART] = {
                "@type": NUMERICAL,
                NUMBER_VALUE: number,
            }
        unitprop = HAS_MEASUREMENT_UNIT if flat else HAS_REFERENCE_PART
        node[unitprop] = {
            "@id": _UNIT_ONE if value.unit == "1" else value.unit
        }
        if node["@type"] is None:
            node["@type"] = PHYSICAL_QUANTITY
        return node

    def _quantity_type(self, value: "QuantityValue") -> "Optional[str]":
        """Return the quantity class corresponding to the unit of `value`,
        or None if it cannot be determined."""
        if value.unit == "1":
            # emmo:ISQDimensionlessQuantity, if it exists in this version
            return self._resolve_emmo_label(_ISQ_DIMENSIONLESS)
        units = self._get_units()
        if not hasattr(units, "get_quantity_type"):
            return None
        try:
            return units.get_quantity_type(value.unit)
        except Exception:  # noqa: BLE001
            return None

    def table_to_dicts(
        self,
        headers: "Sequence[str]",
        rows: "Sequence[Sequence[Any]]",
        context: "Optional[Context]" = None,
        ts: "Optional[Triplestore]" = None,
        report: "Optional[ValidationReport]" = None,
        first_row: int = 2,
        node: "Optional[str]" = None,
    ) -> "list[dict]":
        """Convert a documentation table to a list of JSON-LD dicts.

        Each row is converted to a nested dict, using the term names of
        `get_context()` as keys.  Nested headers (like `creator.name`)
        give nested dicts, whose type is the range of the parent header.
        Nested headers with the same parent path and labels belong to the
        same nested node, e.g. `creator[a].name` and `creator[a].@id`.
        Nested headers of a header with a unit (like `density.std`) are
        added to its quantity node.  A nested node is only created if at
        least one of its cells is non-empty.

        Arguments:
            headers: The headers of the table.
            rows: The rows of the table.
            context: Optional user-defined context.  Headers that are not
                described in the profile are accepted if they are defined
                in this context.  Their cell values are used as they are.
            ts: The triplestore that the RDF will be written to.  Only
                used if `emmoVersion` is "triplestore".
            report: A report to add issues to.  If not given, errors are
                raised as a `ValidationError` and warnings are emitted as
                `ValidationWarning` after processing the whole table.
            first_row: Row number of the first row.  Only used in
                messages.
            node: Label of the node in the structure that the table
                documents.  The table is then checked against the node:
                the conformance of the properties of the node overrides
                the `conformance` field of the keywords (but not bracket
                options), and keywords that the node doesn't list are
                optional (except `@id`).  The class of the node is
                added to `@type` of the documented resources and nested
                blank nodes.  For class nodes, `owl:Class` is added to
                `@type` and the parent class as `rdfs:subClassOf`.

        Returns:
            A list of JSON-LD dicts, one for each non-empty row.

        Raises:
            ValueError: If `node` is not a node in the structure.
        """
        own_report = report is None
        rep = ValidationReport() if report is None else report
        emmo_version = None  # resolved when needed

        columns = []
        for index, header in enumerate(headers):
            column = self._column(index, header, context, rep)
            if column:
                columns.append(column)

        # Expected properties when checking against a structure node
        snode = self._structure_node(node)
        expected: dict = {}
        nested_types: dict = {}
        if snode is not None:
            assert self.structure is not None  # noqa: S101
            expected = self.structure.expected(snode.label)
            nested_types = {
                k: self.resolve_iri(self.expand(v))
                for k, v in self.structure.nested_classes(snode.label).items()
            }
            columns = [_structure_column(c, expected) for c in columns]
        col_paths = {_column_path(c) for c in columns}

        # Headers in the profile that are missing in the table.  Their
        # default and conformance apply to the documented resource.
        present = {c.hdr.keyword for c in columns if not c.parents and c.hdr}
        if snode is not None:
            # Also count properties given by nested headers only
            present.update(c.parents[0][0] for c in columns if c.parents)
        missing = [
            (
                replace(hdr, conformance=_node_conformance((name,), expected))
                if snode is not None and name != "@id"
                else hdr
            )
            for name, hdr in self.keywords.items()
            if "." not in name and name not in present
        ]
        missing_names = {hdr.keyword for hdr in missing}

        # Keys of the quantity nodes created by the columns.  Nested
        # headers of a header with a unit (like `density.std`) are added
        # to its quantity node.
        node_keys = [_node_key(parse_header(c.header)) for c in columns]

        result = []
        for i, row in enumerate(rows):
            rownum = first_row + i
            cells = [row[c.col] if c.col < len(row) else None for c in columns]
            if all(_to_str(c).strip() == "" for c in cells):
                continue

            # Nested nodes that have at least one non-empty cell
            existing = set()
            for column, cell in zip(columns, cells):
                if _to_str(cell).strip():
                    for n in range(1, len(column.parents) + 1):
                        existing.add(column.parents[:n])

            nodes: dict = {(): {}}
            quantity_nodes: dict = {}  # maps node keys to quantity nodes
            # Maps (parents, key) to [conformance, filled, header]
            conformance: dict = {}
            for column, cell, node_key in zip(columns, cells, node_keys):
                if column.parents and column.parents not in existing:
                    continue
                target = nodes.setdefault(column.parents, {})
                if column.hdr is not None:
                    c = conformance.setdefault(
                        (column.parents, column.key),
                        ["optional", False, column.header],
                    )
                    if (
                        _CONFORMANCE_LEVEL[column.conformance]
                        > (_CONFORMANCE_LEVEL[c[0]])
                    ):
                        c[0], c[2] = column.conformance, column.header
                    c[1] = c[1] or bool(
                        _to_str(cell).strip() or column.hdr.default
                    )
                if column.hdr is None:  # defined in the user context
                    values = _split_raw(cell, column.options)
                else:
                    values = column.hdr.process(
                        cell,
                        profile=self,
                        report=rep,
                        row=rownum,
                        header=column.header,
                    )
                for value in values:
                    if isinstance(value, QuantityValue):
                        if not is_uri(value.unit) and value.unit != "1":
                            continue  # unknown unit, already reported
                        if emmo_version is None:
                            emmo_version = self.resolve_emmo_version(ts)
                        value = self.quantity_node(value, emmo_version)
                        quantity_nodes.setdefault(node_key, []).append(value)
                    elif isinstance(value, Literal):
                        value = str(value)
                    elif column.hdr is not None:  # IRI
                        value = self._resolve_value(
                            value, rep, header=column.header, row=rownum
                        )
                        if self._is_class_header(column.hdr):
                            value = {"@id": value, "@type": "owl:Class"}
                    _add(target, column.key, value)

            for level, filled, header in conformance.values():
                if filled:
                    continue
                if level == "mandatory":
                    rep.error(
                        "missing value for mandatory header",
                        header=header,
                        row=rownum,
                    )
                elif level == "recommended":
                    rep.warning(
                        "missing value for recommended header",
                        header=header,
                        row=rownum,
                    )

            # Expected properties of the structure node that have no
            # column and are not handled as missing keywords below
            exists = {tuple(n for n, _ in k) for k in existing}
            for path, level in expected.items():
                if (
                    path in col_paths
                    or path in exists
                    or path[0] in missing_names
                    or (len(path) > 1 and path[:-1] not in exists)
                ):
                    continue
                if level == "mandatory":
                    rep.error(
                        "missing value for mandatory property of node "
                        f"'{snode.label}'",  # type: ignore[union-attr]
                        header=".".join(path),
                        row=rownum,
                    )
                elif level == "recommended":
                    rep.warning(
                        "missing value for recommended property of node "
                        f"'{snode.label}'",  # type: ignore[union-attr]
                        header=".".join(path),
                        row=rownum,
                    )

            for hdr in missing:
                values = hdr.process(
                    None, profile=self, report=rep, row=rownum
                )
                if (
                    values
                    and not hdr.mapsTo
                    and hdr.keyword not in (PREDEFINED_KEYWORDS)
                ):
                    rep.error("header has no mapsTo", header=hdr.keyword)
                    continue
                for value in values:
                    if isinstance(value, Literal):
                        value = str(value)
                    else:  # IRI
                        value = self._resolve_value(
                            value, rep, header=hdr.keyword, row=rownum
                        )
                        if self._is_class_header(hdr):
                            value = {"@id": value, "@type": "owl:Class"}
                    _add(nodes[()], hdr.keyword, value)

            # Insert the nested nodes into their parents.  Deepest first.
            for key in sorted(nodes, key=len, reverse=True):
                if not key:
                    continue
                if self._is_quantity_path(key):
                    # Add the properties to the quantity node
                    targets = quantity_nodes.get(key, [])
                    if len(targets) == 1:
                        for k, v in nodes[key].items():
                            _add(targets[0], k, v)
                    else:
                        header = next(
                            (c.header for c in columns if c.parents == key),
                            None,
                        )
                        self._report_no_quantity(key, header, rep, rownum)
                    continue
                parent = nodes.setdefault(key[:-1], {})
                term, nodetype = self._nested_term(key, context)
                nested = nodes[key]
                nodetype = (
                    nested_types.get(tuple(n for n, _ in key)) or nodetype
                )
                if nodetype and "@type" not in nested:
                    nested["@type"] = nodetype
                _add(parent, term, nested)

            root = nodes[()]
            if snode is not None:
                self._add_node_type(root, snode.label)
            if "@id" not in root:
                if conformance.get(((), "@id"), ["optional"])[0] != (
                    "mandatory"
                ):
                    rep.error("missing value for @id", row=rownum)
                continue
            if isinstance(root["@id"], list):
                rep.error("several values for @id", row=rownum)
                continue
            result.append(root)

        if own_report:
            rep.emit()
        return result

    def _column(
        self,
        index: int,
        header: str,
        context: "Optional[Context]",
        report: "ValidationReport",
    ) -> "Optional[_Column]":
        """Return a description of the column with the given header.

        Problems are added to `report` and None is returned.
        """
        try:
            parsed = parse_header(header)
        except ValidationError as exc:
            report.error(str(exc), header=header)
            return None
        names = parsed.path[:-1]
        leaf = parsed.path[-1]

        # The labels of the parents tell which nodes the header belongs to
        parents = _parent_key(parsed)

        # Check that the parents are described
        for n in range(1, len(names) + 1):
            path = ".".join(names[:n])
            try:
                parent = self.lookup(path)
            except NoSuchHeaderError:
                if context is not None and names[n - 1] in context:
                    continue
                report.error(
                    f"'{path}' is not described in the profile",
                    header=header,
                )
                return None
            if not parent.mapsTo:
                report.error(f"'{path}' has no mapsTo", header=header)
                return None

        try:
            hdr = self.get_keyword(header)
        except NoSuchHeaderError:
            if context is not None and leaf in context:
                return _Column(
                    index, header, None, leaf, parents, parsed.options
                )
            report.error(
                "header is not described in the profile", header=header
            )
            return None
        except ValidationError as exc:
            report.error(str(exc), header=header)
            return None
        if hdr.keyword not in PREDEFINED_KEYWORDS and not hdr.mapsTo:
            report.error("header has no mapsTo", header=header)
            return None
        if "unit" in parsed.options and hdr.unit not in (None, "1"):
            # Check that a unit given as bracket option is known and
            # matches the range
            messages = self._check_unit(hdr)
            for msg in messages:
                report.error(msg, header=header)
            if messages:
                return None
        # The conformance is checked per node by table_to_dicts(), since
        # several columns may have the same header
        return _Column(
            index,
            header,
            replace(hdr, conformance="optional"),
            hdr.keyword,
            parents,
            parsed.options,
            hdr.conformance,
        )

    def check_relations(
        self,
        tables: "Mapping[str, Sequence[dict]]",
        ts: "Optional[Triplestore]" = None,
        report: "Optional[ValidationReport]" = None,
    ) -> None:
        """Check the relations between documentation tables.

        For each relation in the structure from a node to another
        (non-blank) node, the related resources must be documented in
        the table of the related node (i.e. their IRI is the `@id` of a
        row) or, if `ts` is given, be of the class of the related node
        in `ts`.  If several relations of a node have the same keyword
        (e.g. `hasInput` to both substances and instruments), it is
        enough that a resource is documented for one of them.

        Relations to shared resources and class nodes are not checked,
        since shared resources are documented elsewhere and the values
        of class nodes are classes.  Relations to nodes without a table
        in `tables` are only checked if `ts` is given.

        Arguments:
            tables: Dict mapping node labels to the JSON-LD dicts of
                their documentation tables, as returned by
                `table_to_dicts()`.
            ts: Triplestore with resources that are documented
                elsewhere, e.g. in previously added tables.  The classes
                are compared without inference.
            report: A report to add issues to.  If not given, errors are
                raised as a `ValidationError`.

        Raises:
            ValueError: If the profile has no structure, or `tables`
                has a label that is not a node label.
        """
        if self.structure is None:
            raise ValueError("the profile has no structure")
        structure = self.structure
        for label in tables:
            self._structure_node(label)  # check the label
        own_report = report is None
        rep = ValidationReport() if report is None else report

        ids = {
            label: {d["@id"] for d in dicts if isinstance(d.get("@id"), str)}
            for label, dicts in tables.items()
        }
        classes = {
            label: self.resolve_iri(self.expand(cls))
            for label in structure.nodes
            if (cls := structure.class_iri(label))
        }

        def documented(iri: str, target: str) -> bool:
            if iri in ids.get(target, ()):
                return True
            return bool(
                ts is not None
                and target in classes
                and ts.has(iri, RDF.type, classes[target])
            )

        def visit(d: dict, label: str, table: str) -> None:
            targets: dict[str, list] = {}  # maps keywords to nodes
            for st in structure.nodes[label].properties:
                if st.object and st.predicate in d:
                    targets.setdefault(st.predicate, []).append(
                        structure.nodes[st.object]
                    )
            for key, nodes in targets.items():
                values = d[key] if isinstance(d[key], list) else [d[key]]
                for node in nodes:
                    if node.is_bnode:
                        for v in values:
                            if isinstance(v, dict):
                                visit(v, node.label, table)
                if any(
                    node.shared
                    or node.kind == "class"
                    or (node.label not in ids and ts is None)
                    for node in nodes
                    if not node.is_bnode
                ):
                    continue  # cannot be checked
                labels = [n.label for n in nodes if not n.is_bnode]
                if not labels:
                    continue
                for v in values:
                    iri = v.get("@id") if isinstance(v, dict) else v
                    if not isinstance(iri, str) or any(
                        documented(iri, t) for t in labels
                    ):
                        continue
                    where = " or ".join(f"'{t}'" for t in labels)
                    rep.error(
                        f"in table '{table}': the value is not documented "
                        f"in the table of node {where}"
                        + (
                            ", and is not of the expected class in the "
                            "triplestore"
                            if ts is not None
                            else ""
                        ),
                        header=key,
                        value=iri,
                    )

        for label, dicts in tables.items():
            for d in dicts:
                visit(d, label, label)

        if own_report:
            rep.emit()

    def _structure_node(self, label: "Optional[str]") -> "Optional[Node]":
        """Return the structure node with the given label, or None if
        `label` is None.

        Raises:
            ValueError: If there is no such node, or if it is a blank node.
        """
        if label is None:
            return None
        if self.structure is None:
            raise ValueError(
                f"cannot check against node '{label}': the profile has no "
                "structure"
            )
        if label not in self.structure.nodes:
            raise ValueError(
                f"no node '{label}' in the structure.  Nodes: "
                + ", ".join(self.structure.template_nodes())
            )
        snode = self.structure.nodes[label]
        if snode.is_bnode:
            raise ValueError(
                f"node '{label}' is a blank node and is documented in the "
                "tables of the nodes referring to it"
            )
        return snode

    def _add_node_type(self, d: dict, label: str) -> None:
        """Add the class of structure node `label` to resource `d`.

        For individuals, the class is added to `@type`, unless it is a
        class node.  For class nodes, `owl:Class` is added to `@type`
        and the parent class (or its closest ancestor that is not a
        class node) as `rdfs:subClassOf`.
        """
        assert self.structure is not None  # noqa: S101
        node = self.structure.nodes[label]
        if node.kind == "class":
            _add_type(d, str(OWL.Class))
            parent = self.structure.class_iri(label)
            if parent:
                key = str(RDFS.subClassOf)
                value = {"@id": self.resolve_iri(self.expand(parent))}
                values = d.get(key, [])
                values = values if isinstance(values, list) else [values]
                if value not in values:
                    values.append(value)
                d[key] = values[0] if len(values) == 1 else values
            return
        if node.type and node.type not in self.structure.nodes:
            _add_type(d, self.resolve_iri(self.expand(node.type)))

    def _nested_term(
        self, key: tuple, context: "Optional[Context]"
    ) -> "tuple[str, Optional[str]]":
        """Return the term and type of the nested node with the given key.

        The type is the range of the parent header, if it is a class.
        """
        names = [name for name, _ in key]
        try:
            hdr = self.lookup(".".join(names))
        except NoSuchHeaderError:
            return names[-1], None  # defined in the user context
        nodetype = None
        if (
            hdr.range
            and hdr.value_kind(self) == "iri"
            and self.expand(hdr.range) != str(OWL.Class)
        ):
            nodetype = self.resolve_iri(hdr.range)
        return hdr.keyword, nodetype

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def asdict(self) -> dict:
        """Return the profile as a JSON-serialisable dict."""
        return {
            "profile_metadata": dict(self.profile_metadata),
            "prefixes": {
                prefix: (
                    {"namespace": str(ns), **self.prefix_options[prefix]}
                    if self.prefix_options.get(prefix)
                    else str(ns)
                )
                for prefix, ns in self.prefixes.items()
            },
            "keywords": [h.asdict() for h in self.keywords.values()],
            **(
                {"structure": self.structure.asdicts()}
                if self.structure
                else {}
            ),
        }

    @classmethod
    def from_dict(cls, d: dict, units: "Any" = None) -> "Profile":
        """Create a profile from a dict as returned by `asdict()`.

        A "@context" key is accepted and ignored.
        """
        unknown = set(d) - {"@context", *PROFILE_SHEETS}
        if unknown:
            raise ProfileError(
                f"unknown keys in profile: {', '.join(sorted(unknown))}"
            )
        return cls(
            keywords=d.get("keywords"),
            prefixes=d.get("prefixes"),
            profile_metadata=d.get("profile_metadata"),
            structure=d.get("structure"),
            units=units,
        )

    @classmethod
    def load(
        cls,
        source: "Union[str, Path]",
        format: "Optional[str]" = None,
        prefixes: "Optional[dict]" = None,
        cache: bool = True,
        timeout: float = 10,
        units: "Any" = None,
    ) -> "Profile":
        """Load a profile.

        Arguments:
            source: File path, URL or prefixed IRI of the profile.  A CSV
                profile is a directory with the files
                `profile_metadata.csv`, `prefixes.csv`, `keywords.csv`
                and `structure.csv` (only `keywords.csv` is required).
                It may also be given as the directory name with a ".csv"
                extension, e.g.
                "density.csv" for the directory "density".
            format: Either "json", "excel" or "csv".  The default is to
                infer the format from the file extension of `source`.  Local
                directories and URLs ending with a slash are CSV.  Unknown
                extensions are treated as JSON.
            prefixes: Prefixes used to expand `source` if it is a
                prefixed IRI.
            cache: Whether to cache profiles loaded from a URL.  A cached
                copy is used if the URL cannot be accessed.
            timeout: Timeout in seconds when loading from a URL.
            units: See the `units` argument of `Profile`.

        Returns:
            The loaded profile.
        """
        location = str(source)
        if (
            not Path(location).exists()
            and is_curie(location)
            and not is_uri(location)
        ):
            # Note that expand_iri() doesn't accept dots in the name
            prefix, _, name = location.partition(":")
            if prefix not in (prefixes or {}):
                raise ProfileError(
                    f"unknown prefix '{prefix}' in profile source: {source}"
                )
            location = f"{prefixes[prefix]}{name}"  # type: ignore[index]

        is_url = location.lower().startswith(("http://", "https://"))
        fmt = (format or _infer_format(location)).lower()
        if fmt == "csv":
            return cls._from_csv(
                location, is_url, cache=cache, timeout=timeout, units=units
            )

        if is_url:
            data = _fetch(location, cache=cache, timeout=timeout)
        else:
            data = Path(location).read_bytes()

        if fmt in ("xlsx", "xlsm", "excel"):
            return cls._from_excel(data, units=units)
        if fmt == "json":
            return cls.from_dict(json.loads(data), units=units)
        raise ProfileError(f"unsupported profile format: {fmt}")

    def save(
        self, path: "Union[str, Path]", format: "Optional[str]" = None
    ) -> None:
        """Save the profile.

        Arguments:
            path: File to save to.  A CSV profile is saved as a directory
                with the files `profile_metadata.csv`, `prefixes.csv`,
                `keywords.csv` and `structure.csv` (if the profile has a
                structure).  A ".csv" extension is removed from the
                directory name.
            format: Either "json", "excel" or "csv".  The default is to
                infer the format from the file extension of `path`.
                Existing directories are CSV.
        """
        fmt = (format or _infer_format(str(path))).lower()
        if fmt in ("xlsx", "xlsm", "excel"):
            self._to_excel(path)
        elif fmt == "csv":
            self._to_csv(path)
        elif fmt == "json":
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.asdict(), f, indent=2, ensure_ascii=False)
                f.write("\n")
        else:
            raise ProfileError(f"unsupported profile format: {fmt}")

    @classmethod
    def from_excel(
        cls,
        source: "Union[str, Path, bytes, BinaryIO]",
        units: "Any" = None,
    ) -> "Profile":
        """Create a profile from an Excel workbook.

        The workbook must have a `keywords` sheet and may have
        `profile_metadata`, `prefixes` and `structure` sheets.  Other
        sheets are ignored.

        Arguments:
            source: Path to the Excel file, its content or a binary
                stream.
            units: See the `units` argument of `Profile`.
        """
        if isinstance(source, (str, Path)):
            data = Path(source).read_bytes()
        elif isinstance(source, (bytes, bytearray)):
            data = bytes(source)
        else:
            data = source.read()
        return cls._from_excel(data, units=units)

    @classmethod
    def _from_excel(cls, data: bytes, units: "Any" = None) -> "Profile":
        """Create a profile from the content of an Excel file."""
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        if "keywords" not in wb.sheetnames:
            raise ProfileError("Excel profile has no 'keywords' sheet")
        tables = {
            name: list(wb[name].iter_rows(values_only=True))
            for name in PROFILE_SHEETS
            if name in wb.sheetnames
        }
        wb.close()
        return cls._from_tables(tables, units=units)

    @classmethod
    def _from_csv(
        cls,
        location: str,
        is_url: bool,
        cache: bool = True,
        timeout: float = 10,
        units: "Any" = None,
    ) -> "Profile":
        """Create a profile from a directory with CSV files.

        Arguments:
            location: Path or URL of the directory.  A ".csv" extension
                is removed.
            is_url: Whether `location` is a URL.
            cache: Whether to cache files loaded from a URL.
            timeout: Timeout in seconds when loading from a URL.
            units: See the `units` argument of `Profile`.
        """
        if location.lower().endswith(".csv"):
            location = location[:-4]

        tables = {}
        for name in PROFILE_SHEETS:
            if is_url:
                url = f"{location.rstrip('/')}/{name}.csv"
                try:
                    data = _fetch(url, cache=cache, timeout=timeout)
                except OSError:  # requests.RequestException is an OSError
                    if name == "keywords":
                        raise
                    continue  # profile_metadata and prefixes are optional
            else:
                path = Path(location) / f"{name}.csv"
                if not path.exists():
                    if name == "keywords":
                        raise ProfileError(f"CSV profile has no {path}")
                    continue
                data = path.read_bytes()
            text = data.decode("utf-8-sig")
            tables[name] = list(csv.reader(io.StringIO(text)))
        return cls._from_tables(tables, units=units)

    @classmethod
    def _from_tables(cls, tables: dict, units: "Any" = None) -> "Profile":
        """Create a profile from tables.

        Arguments:
            tables: Dict mapping the table names "profile_metadata",
                "prefixes", "keywords" and "structure" to lists of rows,
                as read from a worksheet or a CSV file.  The
                *profile_metadata* table has no header row.  Its rows are
                key-value pairs.  The other tables have the column names
                in the first row.
            units: See the `units` argument of `Profile`.
        """
        profile_metadata = {}
        for i, r in enumerate(tables.get("profile_metadata", ()), start=1):
            values = [_to_str(v) for v in r]
            if not any(v.strip() for v in values):
                continue
            key = values[0].strip()
            if not key or any(v.strip() for v in values[2:]):
                raise ProfileError(
                    f"profile_metadata row {i}: expected a key and a value"
                )
            profile_metadata[key] = values[1] if len(values) > 1 else ""

        prefixes = {}
        for i, r in enumerate(_read_rows(tables.get("prefixes", ()))):
            if "prefix" not in r or "namespace" not in r:
                raise ProfileError(
                    f"prefixes row {i + 2}: both 'prefix' and "
                    "'namespace' must be given"
                )
            namespace = _to_str(r["namespace"]).strip()
            options = _to_str(r.get("options")).strip()
            prefixes[_to_str(r["prefix"]).strip()] = (
                {"namespace": namespace, "options": options}
                if options
                else namespace
            )

        return cls(
            keywords=_read_rows(tables.get("keywords", ())),
            prefixes=prefixes,
            profile_metadata=profile_metadata,
            structure=_read_rows(tables.get("structure", ())),
            units=units,
        )

    def _to_excel(self, path: "Union[str, Path]") -> None:
        """Save the profile as an Excel file."""
        from openpyxl import Workbook

        wb = Workbook()
        wb.remove(wb.active)
        self.write_sheets(wb)
        wb.save(path)

    def _to_csv(self, path: "Union[str, Path]") -> None:
        """Save the profile as a directory with CSV files."""
        directory = Path(path)
        if directory.suffix.lower() == ".csv":
            directory = directory.with_suffix("")
        directory.mkdir(parents=True, exist_ok=True)
        for name, rows in self.tables().items():
            with open(
                directory / f"{name}.csv", "w", encoding="utf-8", newline=""
            ) as f:
                writer = csv.writer(f, lineterminator="\n")
                for row in rows:
                    writer.writerow(["" if v is None else v for v in row])

    def tables(self) -> "dict[str, list[list]]":
        """Return the profile as tables.

        Returns:
            Dict mapping the table names "profile_metadata", "prefixes",
            "keywords" and "structure" (if the profile has a structure)
            to lists of rows.  The *profile_metadata*
            table has no header row.  Its rows are key-value pairs.  For
            the other tables the first row holds the column names.
        """
        rows = [h.asdict() for h in self.keywords.values()]
        names = [
            f.name for f in fields(Keyword) if any(f.name in r for r in rows)
        ]
        if "keyword" not in names:
            names.insert(0, "keyword")
        result = {
            "profile_metadata": [
                [k, v] for k, v in self.profile_metadata.items()
            ],
            "prefixes": self._prefixes_table(),
            "keywords": [
                names,
                *([_excel_value(r.get(n)) for n in names] for r in rows),
            ],
        }
        if self.structure:
            result["structure"] = self.structure.table()
        return result

    def _prefixes_table(self) -> "list[list]":
        """Return the prefixes table as a list of rows."""
        if not any(self.prefix_options.values()):
            return [
                ["prefix", "namespace"],
                *([p, str(ns)] for p, ns in self.prefixes.items()),
            ]
        return [
            ["prefix", "namespace", "options"],
            *(
                [
                    p,
                    str(ns),
                    _format_namespace_options(self.prefix_options.get(p, {})),
                ]
                for p, ns in self.prefixes.items()
            ),
        ]

    def write_sheets(self, wb: "Any") -> None:
        """Add the sheets `profile_metadata`, `prefixes`, `keywords` and
        `structure` (if the profile has a structure) to `wb`.

        Arguments:
            wb: An openpyxl workbook.
        """
        for name, rows in self.tables().items():
            ws = wb.create_sheet(name)
            for row in rows:
                ws.append(row)


# ----------------------------------------------------------------------
# Help functions
# ----------------------------------------------------------------------
class ParsedHeader(NamedTuple):
    """A parsed header.  See `parse_header()`."""

    path: "list[str]"
    labels: "list[Optional[str]]"
    options: dict

    @property
    def label(self) -> "Optional[str]":
        """The label of the last name in the path."""
        return self.labels[-1]


# A name in a dotted header, optionally followed by brackets
_HEADER_PART_RE = re.compile(r"([^.\[\]]*)(?:\[([^\]]*)\])?")


def parse_header(header: str) -> ParsedHeader:
    """Parse a header in a documentation table.

    Each name in a dotted header may be followed by a label in brackets,
    e.g. `creator[a].name`.  The brackets after the last name may also
    contain bracket options, written as `[label?key1=value1&key2=value2]`.

    Arguments:
        header: The header, e.g. "distribution.downloadURL",
            "keyword[sep=|]" or "creator[a].name[?conformance=mandatory]".

    Returns:
        A `(path, labels, options)` named tuple, where `path` is a list
        of the names in the header (split at dots), `labels` is a list
        with the label of each name (None for names without a label) and
        `options` is a dict with the bracket options.  The `label`
        attribute is the label of the last name.

    Raises:
        ValidationError: If the header or a bracket option is malformed.

    Example:

    ```python
    >>> parse_header("creator[a].name")
    ParsedHeader(path=['creator', 'name'], labels=['a', None], options={})
    >>> parse_header("keyword[sep=|]")
    ParsedHeader(path=['keyword'], labels=[None], options={'sep': '|'})

    ```
    """
    stripped = header.strip()
    # The regex always matches
    base, spec = re.fullmatch(  # type: ignore[union-attr]
        r"(.*?)(?:\[([^\]]*)\])?", stripped, re.DOTALL
    ).groups()

    path: list[str] = []
    labels: list[Optional[str]] = []
    if _is_full_iri(base):
        path.append(base)
        labels.append(None)
    else:
        pos = 0
        while True:
            m = _HEADER_PART_RE.match(base, pos)
            name, part_spec = m.groups()  # type: ignore[union-attr]
            if part_spec and ("?" in part_spec or "=" in part_spec):
                raise ValidationError(
                    f"invalid header '{header}': bracket options are only "
                    "allowed at the end of a header"
                )
            path.append(name)
            labels.append(part_spec or None)
            pos = m.end()  # type: ignore[union-attr]
            if pos == len(base):
                break
            if base[pos] != ".":
                raise ValidationError(
                    f"invalid header '{header}': brackets must be followed "
                    "by a dot or end the header"
                )
            pos += 1
    if not all(path):
        raise ValidationError(f"invalid header: '{header}'")

    # The last brackets may contain "label?options".  Without a "?", the
    # brackets contain options if they contain a "=", otherwise a label.
    label: Optional[str] = None
    opts = ""
    if spec is not None:
        if "?" in spec:
            label, _, opts = spec.partition("?")
        elif "=" in spec:
            opts = spec
        else:
            label = spec
    if "=" in (label or ""):
        raise ValidationError(f"invalid label '{label}' in header '{header}'")
    labels[-1] = label or None

    options = {}
    if opts:
        for opt in opts.split("&"):
            key, sep, value = opt.partition("=")
            if not sep or not key.strip():
                raise ValidationError(
                    f"invalid bracket option '{opt}' in header '{header}'"
                )
            options[key.strip()] = value
    return ParsedHeader(path, labels, options)


class _Column(NamedTuple):
    """A column in a documentation table.  Used by `table_to_dicts()`."""

    col: int  # index of the column
    header: str  # the header as written in the table
    hdr: "Optional[Keyword]"  # None if the header is only in the context
    key: str  # key in the JSON-LD dict
    parents: tuple  # ((name, label), ...) of the node it belongs to
    options: dict  # bracket options
    conformance: str = "optional"  # checked per node, not per column


def _parent_key(parsed: ParsedHeader) -> tuple:
    """Return the key of the nested node that a header is a property of.

    The key is a tuple of `(name, label)` pairs, one for each parent in
    the path, e.g. `(("creator", "a"),)` for `creator[a].name`.  The key
    is empty for headers without dots.
    """
    return tuple(zip(parsed.path[:-1], parsed.labels[:-1]))


def _structure_column(column: _Column, expected: dict) -> _Column:
    """Return `column` with the conformance given by the structure.

    Arguments:
        column: The column.
        expected: Dict mapping property paths to conformance, as
            returned by `Structure.expected()`.  Headers that are not
            properties of the node are optional (except `@id`).
    """
    path = _column_path(column)
    if (
        column.hdr is None
        or path == ("@id",)
        or "conformance" in column.options  # bracket options win
    ):
        return column
    return column._replace(conformance=_node_conformance(path, expected))


def _node_conformance(path: tuple, expected: dict) -> str:
    """Return the conformance of the property at `path` when a table is
    checked against a structure node.  Properties that the node doesn't
    list are optional."""
    return expected.get(path, "optional")


def _add_type(d: dict, iri: str) -> None:
    """Add `iri` to the `@type` of `d`, if it is not already there."""
    types = d.get("@type")
    if types is None:
        d["@type"] = iri
    elif isinstance(types, list):
        if iri not in types:
            types.append(iri)
    elif types != iri:
        d["@type"] = [types, iri]


def _column_path(column: _Column) -> tuple:
    """Return the path of the names in the header of `column` (without
    labels and options), e.g. `("distribution", "title")` for
    `distribution[a].title`."""
    return tuple(parse_header(column.header).path)


def _node_key(parsed: ParsedHeader) -> tuple:
    """Return the key of the nested node that a header with a unit
    creates, i.e. the key that its nested headers have as parent key.

    For example, `density[a]` and `density[a].std` both give
    `(("density", "a"),)`.
    """
    return tuple(zip(parsed.path, parsed.labels))


def _key_to_header(key: tuple) -> str:
    """Return the header corresponding to a node key, e.g.
    "density[a]" for `(("density", "a"),)`."""
    return ".".join(
        f"{name}[{label}]" if label else name for name, label in key
    )


def _add(d: dict, key: str, value: "Any") -> None:
    """Add `value` to `key` in dict `d`.  Several values give a list."""
    if key not in d:
        d[key] = value
    elif isinstance(d[key], list):
        d[key].append(value)
    else:
        d[key] = [d[key], value]


def _split_raw(cell: "Any", options: dict) -> "list[str]":
    """Split and strip a cell value of a header that is not described in
    the profile."""
    text = _to_str(cell).strip()
    sep = options.get("sep")
    parts = text.split(sep) if sep else [text]
    return [p.strip() for p in parts if p.strip()]


def _restriction_type(restriction_type: str) -> str:
    """Convert a `restrictionType` field to the restriction type used
    by `tripper.datadoc.dataset.update_restrictions()`."""
    rtype = " ".join(restriction_type.split())
    return f"exactly {rtype}" if rtype.isdigit() else rtype


def _parse_row(d: dict, row: int, errors: "list[str]") -> "Optional[Keyword]":
    """Create a Keyword from a row in the keywords table.

    Errors are appended to `errors`.  Returns None if the row cannot be
    parsed.
    """
    where = f"keywords row {row}"
    names = {f.name: f for f in fields(Keyword)}
    kwargs: dict[str, Any] = {}
    ok = True
    for key, value in d.items():
        if key not in names:
            errors.append(f"{where}: unknown field '{key}'")
            ok = False
            continue
        if value is None or value == "":
            continue
        if key == "maxCount":
            s = _to_str(value).strip()
            if s.isdigit() and int(s) > 0:
                kwargs[key] = int(s)
            else:
                errors.append(
                    f"{where}: field 'maxCount': expected a positive "
                    f"integer, got {value!r}"
                )
                ok = False
        elif key in ("inverse", "strip"):
            try:
                kwargs[key] = _parse_bool(value, ProfileError)
            except ProfileError as exc:
                errors.append(f"{where}: field '{key}': {exc}")
                ok = False
        elif key == "choices":
            if isinstance(value, (list, tuple)):
                kwargs[key] = [_to_str(v) for v in value]
            else:
                kwargs[key] = [v.strip() for v in _to_str(value).split("|")]
        else:
            s = _to_str(value)
            if key in _STRIPPED_FIELDS:
                s = s.strip()
            if s == "" and key != "sep":
                continue
            kwargs[key] = _normalise_unit(s) if key == "unit" else s

    if not kwargs.get("keyword"):
        errors.append(f"{where}: missing 'keyword' field")
        return None
    return Keyword(**kwargs) if ok else None


def _parse_bool(value: "Any", exc_class: type) -> bool:
    """Parse a boolean.  Only "true" and "false" (case-insensitive) and
    Python booleans are accepted."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return value.strip().lower() == "true"
    raise exc_class(f"expected 'true' or 'false', got {value!r}")


def _normalise_unit(unit: str) -> str:
    """Return "1" for dimensionless units, otherwise `unit`."""
    unit = unit.strip()
    return "1" if unit in DIMENSIONLESS else unit


def _to_str(value: "Any") -> str:
    """Convert a cell value (e.g. from Excel) to a string."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime.datetime):
        if value.time() == datetime.time(0):
            return value.date().isoformat()
        return value.isoformat()
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    return str(value)


def _literal(value: str, datatype: str) -> Literal:
    """Return a literal with the given datatype.

    Raises:
        ValueError: If `value` is not valid for `datatype`.
    """
    literal = Literal(value, datatype=datatype)
    if datatype.startswith(str(XSD)):
        literal.value  # noqa: B018  # Literal validates lazily
    return literal


def _is_full_iri(value: str) -> bool:
    """Return whether `value` is a full IRI (not a CURIE)."""
    return bool(
        re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", value)
        or value.split(":", 1)[0] in _URI_SCHEMES
        or value.startswith("_:")
    )


def _term_kind(iri: str) -> str:
    """Return "EMMO term" for IRIs in the EMMO namespace and otherwise
    "term".  Used in messages."""
    return "EMMO term" if iri.startswith(f"{_EMMO_NAMESPACE}#") else "term"


def _parse_namespace_options(
    options: dict, prefixes: dict, errors: "list[str]"
) -> dict:
    """Return the arguments for creating a `tripper.Namespace` object.

    Arguments:
        options: Dict with arguments, see `NAMESPACE_OPTIONS`.  Values
            may be strings, as in the `options` column of the prefixes
            table.  The key "options" may hold a string with all
            arguments, e.g. "label_annotations=true&check=true".
        prefixes: Prefixes for expanding CURIEs in `label_annotations`.
        errors: List that error messages are appended to.

    Returns:
        Dict with the arguments.  `label_annotations` is either a bool or
        a list of IRIs, `check` and `reload` are bools and the other
        arguments are strings.
    """
    options = dict(options)
    spec = options.pop("options", None)
    if spec is not None and _to_str(spec).strip():
        for opt in _to_str(spec).split("&"):
            key, sep, value = opt.partition("=")
            if not sep or not key.strip():
                errors.append(
                    f"invalid option '{opt}'. Should be written as key=value"
                )
                continue
            options[key.strip()] = value.strip()

    result: dict = {}
    for key, value in options.items():
        if key not in NAMESPACE_OPTIONS:
            errors.append(
                f"unknown option '{key}'. Should be one of: "
                f"{', '.join(NAMESPACE_OPTIONS)}"
            )
        elif value is None or value == "":
            continue
        elif key == "label_annotations":
            if isinstance(value, bool) or _to_str(value).strip().lower() in (
                "true",
                "false",
            ):
                result[key] = _parse_bool(value, ProfileError)
            else:
                values = (
                    value
                    if isinstance(value, (list, tuple))
                    else _to_str(value).split("|")
                )
                result[key] = [
                    expand_iri(_to_str(v).strip(), prefixes) for v in values
                ]
        elif key in ("check", "reload"):
            try:
                result[key] = _parse_bool(value, ProfileError)
            except ProfileError as exc:
                errors.append(f"option '{key}': {exc}")
        else:
            result[key] = _to_str(value).strip()
    return result


def _namespace_options(ns: Namespace) -> dict:
    """Return the serialisable arguments that namespace object `ns` was
    created with."""
    options: dict = {}
    labels = [str(a) for a in ns._label_annotations]
    if labels:
        options["label_annotations"] = (
            True if tuple(labels) == _DEFAULT_LABEL_ANNOTATIONS else labels
        )
    if ns._check:
        options["check"] = True
    if ns._reload is not None:
        options["reload"] = ns._reload
    if isinstance(ns._triplestore, str):
        options["triplestore"] = ns._triplestore
    if ns._format:
        options["format"] = ns._format
    if ns._cachename:
        options["cachename"] = ns._cachename
    return options


def _format_namespace_options(options: dict) -> str:
    """Format namespace arguments as in the `options` column of the
    prefixes table, e.g. "label_annotations=true&check=true"."""

    def fmt(value: "Any") -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (list, tuple)):
            return "|".join(str(v) for v in value)
        return str(value)

    return "&".join(f"{k}={fmt(v)}" for k, v in options.items())


def _expand(iri: str, profile: "Optional[Profile]") -> str:
    """Expand `iri` using the prefixes in `profile` (if given)."""
    if profile is not None:
        return profile.expand(iri)
    return expand_iri(iri, BUILTIN_PREFIXES)


def _excel_value(value: "Any") -> "Any":
    """Convert a field value to an Excel cell value."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "|".join(value)
    return value


def _read_rows(rows: "Iterable[Sequence[Any]]") -> "list[dict]":
    """Read a table with field names in the first non-empty row.

    Arguments:
        rows: The rows of a worksheet or CSV file.

    Returns a list of dicts, one for each non-empty row.  Empty cells
    are left out.
    """
    rows = iter(rows)
    names: list = []
    for r in rows:
        if any(v is not None and _to_str(v).strip() for v in r):
            names = [_to_str(v).strip() if v is not None else None for v in r]
            break
    result = []
    for r in rows:
        d = {
            name: value
            for name, value in zip(names, r)
            if name and value is not None and _to_str(value) != ""
        }
        if d:
            result.append(d)
    return result


def _infer_format(location: str) -> str:
    """Infer profile format from the file extension in `location`.

    Local directories and URLs ending with a slash are CSV.
    """
    path = location.split("?", 1)[0].split("#", 1)[0]
    if path.endswith("/") or (
        not path.lower().startswith(("http://", "https://"))
        and Path(path).is_dir()
    ):
        return "csv"
    return Path(path).suffix.lstrip(".").lower() or "json"


def _fetch(url: str, cache: bool, timeout: float) -> bytes:
    """Return the content of `url`.

    If `cache` is true, the content is cached and the cached copy is
    returned if `url` cannot be accessed.
    """
    import requests

    digest = hashlib.sha256(url.encode()).hexdigest()[:16]
    cachefile = (
        get_cachedir() / "profiles" / f"{digest}{Path(url).suffix.lower()}"
    )
    try:
        r = requests.get(url, timeout=timeout)
        r.raise_for_status()
    except requests.RequestException as exc:
        if cache and cachefile.exists():
            warnings.warn(
                f"cannot access {url} ({exc}). Using cached copy.",
                ProfileWarning,
            )
            return cachefile.read_bytes()
        raise
    if cache:
        cachefile.parent.mkdir(parents=True, exist_ok=True)
        cachefile.write_bytes(r.content)
    return r.content
