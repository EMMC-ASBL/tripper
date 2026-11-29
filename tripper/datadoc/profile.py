"""Profiles describing the headers of documentation tables.

A *profile* consists of:

- *about*: metadata for the profile as keyword-value pairs
- *prefixes*: a dict mapping prefixes to namespaces
- *headers*: a description of each header that the profile supports

A profile can be stored as JSON or as an Excel workbook with the sheets
`about`, `prefixes` and `headers`.

See https://github.com/EMMC-ASBL/tripper/issues/606 for the specification.
"""

import datetime
import hashlib
import io
import json
import re
import warnings
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import TYPE_CHECKING, Optional, Union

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
from tripper.errors import TripperError
from tripper.literal import Literal
from tripper.namespace import OWL, RDF, RDFS, XSD, get_cachedir
from tripper.utils import expand_iri, is_curie, is_uri, split_iri

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Sequence
    from typing import Any

    from tripper.utils import AttrDict


#: Prefixes that are always known.  Prefixes in a profile take precedence.
BUILTIN_PREFIXES = {
    "rdf": str(RDF),
    "rdfs": str(RDFS),
    "owl": str(OWL),
    "xsd": str(XSD),
}

CONFORMANCE_VALUES = ("mandatory", "recommended", "optional")
PROPERTY_TYPES = ("object", "data", "annotation")
RESTRICTION_TYPES = ("some", "only", "value")

#: Fields that may be overridden with bracket options in a header.
BRACKET_OPTIONS = ("unit", "sep", "strip", "conformance")

#: Unit values meaning dimensionless.  They are normalised to "1".
DIMENSIONLESS = ("1", "-")

#: Headers that are predefined and need not be described in a profile.
PREDEFINED_HEADERS = ("@id", "@type")

NUMERIC_DATATYPES = {
    XSD[name]
    for name in (
        "decimal",
        "double",
        "float",
        "integer",
        "int",
        "long",
        "short",
        "byte",
        "nonNegativeInteger",
        "nonPositiveInteger",
        "positiveInteger",
        "negativeInteger",
        "unsignedLong",
        "unsignedInt",
        "unsignedShort",
        "unsignedByte",
    )
}

# URI schemes that look like prefixes, but are not
_URI_SCHEMES = {"urn", "mailto", "tag", "data", "file"}

# Fields whose values are stripped when a profile is parsed.  Other
# fields (e.g. `sep` and `pattern`) may have significant white-spaces.
_STRIPPED_FIELDS = {
    "header",
    "mapsTo",
    "range",
    "datatype",
    "propertyType",
    "restrictionType",
    "conformance",
    "unit",
    "iri",
}

_EMMO_NAMESPACE = "https://w3id.org/emmo"


@dataclass
class Header:
    """Description of a header in a documentation table.

    Corresponds to one row in the *headers* table of a profile.  The
    attributes are the fields of the header.
    """

    header: str
    mapsTo: Optional[str] = None
    range: Optional[str] = None
    datatype: Optional[str] = None
    inverse: bool = False
    propertyType: Optional[str] = None
    restrictionType: str = "some"
    conformance: str = "optional"
    unit: Optional[str] = None
    sep: Optional[str] = None
    strip: bool = True
    pattern: Optional[str] = None
    regex: Optional[str] = None
    default: Optional[str] = None
    choices: Optional[list] = None
    description: Optional[str] = None
    usageNote: Optional[str] = None
    example: Optional[str] = None
    iri: Optional[str] = None

    @property
    def property_type(self) -> str:
        """The property type: "object", "data" or "annotation".

        If not given explicitly, it defaults to "object" for headers with
        a unit (the value is a quantity node), "data" if `datatype` is
        given and otherwise "object".
        """
        if self.propertyType:
            return self.propertyType
        if self.unit is not None:
            return "object"
        return "data" if self.datatype else "object"

    @property
    def multivalued(self) -> bool:
        """Whether a cell may contain several values."""
        return bool(self.sep)

    def asdict(self) -> dict:
        """Return a dict with the fields that differ from their default."""
        return {
            f.name: getattr(self, f.name)
            for f in fields(self)
            if f.name == "header" or getattr(self, f.name) != f.default
        }

    def with_options(self, options: dict) -> "Header":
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
                    f"'{self.header}'. Allowed bracket options: "
                    f"{', '.join(BRACKET_OPTIONS)}"
                )
            if key == "strip":
                changes[key] = _parse_bool(value, ValidationError)
            elif key == "conformance":
                if value not in CONFORMANCE_VALUES:
                    raise ValidationError(
                        f"invalid conformance in bracket options for header "
                        f"'{self.header}': {value}"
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

        The checks are `pattern`, `regex` and `choices`.
        """
        messages = []
        if self.pattern is not None and not match_pattern(self.pattern, value):
            messages.append(f"does not match pattern '{self.pattern}'")
        if self.regex is not None and not re.fullmatch(self.regex, value):
            messages.append(
                f"does not match regular expression '{self.regex}'"
            )
        if self.choices is not None:
            choices = {_expand(c, profile) for c in self.choices}
            if _expand(value, profile) not in choices:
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

        The fields are applied in the following order: split (`sep`) →
        `strip` → `default` → checks (`pattern`, `regex`, `choices`) →
        type conversion → unit/quantity construction.

        Arguments:
            cell: The cell value.
            profile: The profile that this header belongs to.  Used for
                prefix expansion and unit resolution.
            report: A report to add issues to.  If not given, errors are
                raised as a `ValidationError` and warnings are emitted
                as `ValidationWarning` after processing the cell.
            row: Row number in the documentation table.  Only used in
                messages.
            header: The header as written in the documentation table.
                Only used in messages.  Defaults to `self.header`.

        Returns:
            A list of values.  The values are:

            - `str` for IRIs (prefixed IRIs are not expanded)
            - `Literal` for literals
            - `QuantityValue` for headers with a unit

            Values that fail the checks or the type conversion are
            reported and left out.
        """
        own_report = report is None
        rep = ValidationReport() if report is None else report
        loc = {"header": header or self.header, "row": row}

        values = self._split(_to_str(cell))
        if not values and self.default is not None:
            values = self._split(self.default)
        if not values:
            if self.conformance == "mandatory":
                rep.error("missing value for mandatory header", **loc)
            elif self.conformance == "recommended":
                rep.warning("missing value for recommended header", **loc)

        result = []
        for value in values:
            messages = self.violations(value, profile)
            for msg in messages:
                rep.error(f"value {msg}", value=value, **loc)
            if messages:
                continue
            try:
                result.append(self._convert(value, profile, rep, loc))
            except (ValueError, TypeError) as exc:
                rep.error(f"invalid value: {exc}", value=value, **loc)

        if own_report:
            rep.emit()
        return result

    def _split(self, text: str) -> "list[str]":
        """Split `text` with `sep` and strip.  Empty values are removed."""
        parts = text.split(self.sep) if self.sep else [text]
        if self.strip:
            parts = [p.strip() for p in parts]
        return [p for p in parts if p]

    def _convert(
        self,
        value: str,
        profile: "Optional[Profile]",
        report: "ValidationReport",
        loc: dict,
    ) -> "Any":
        """Convert a checked value to a str, Literal or QuantityValue."""
        if self.unit is not None:
            datatype = (
                _expand(self.datatype, profile)
                if self.datatype
                else str(XSD.double)
            )
            literal = _literal(value, datatype=datatype)
            unit = (
                profile.resolve_unit(self.unit, report=report, **loc)
                if profile
                else self.unit
            )
            quantity = _expand(self.range, profile) if self.range else None
            return QuantityValue(literal, unit, quantity)

        if self.datatype:
            if self.datatype.startswith("@"):
                return Literal(value, lang=self.datatype[1:])
            return _literal(value, datatype=_expand(self.datatype, profile))

        if (
            self.header in PREDEFINED_HEADERS
            or self.property_type == "object"
            or (self.property_type == "annotation" and self.range)
        ):
            return self.iri.replace("{}", value) if self.iri else value

        return Literal(value)


@dataclass(frozen=True)
class QuantityValue:
    """A numerical value with a unit.

    Attributes:
        value: The numerical value as a literal.
        unit: The unit.  An IRI if it could be resolved, otherwise the
            unit as given in the profile.  "1" means dimensionless.
        quantity: IRI of the quantity class (the `range` of the header).
    """

    value: Literal
    unit: str
    quantity: Optional[str] = None


@dataclass
class Issue:
    """An issue found when validating a documentation table."""

    severity: str  # "error" or "warning"
    message: str
    header: Optional[str] = None
    row: Optional[int] = None
    value: Optional[str] = None

    def __str__(self) -> str:
        loc = []
        if self.row is not None:
            loc.append(f"row {self.row}")
        if self.header:
            loc.append(f"header '{self.header}'")
        where = f"{', '.join(loc)}: " if loc else ""
        value = f" (value: {self.value!r})" if self.value is not None else ""
        return f"{self.severity}: {where}{self.message}{value}"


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
    """A profile describing the headers of documentation tables.

    Arguments:
        headers: Sequence of `Header` objects or dicts describing the
            headers.  The dicts correspond to the rows of the *headers*
            table.
        prefixes: Dict mapping prefixes to namespaces.
        about: Dict with metadata for the profile.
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
        headers: "Optional[Sequence[Union[Header, dict]]]" = None,
        prefixes: "Optional[dict]" = None,
        about: "Optional[dict]" = None,
        units: "Any" = None,
    ) -> None:
        self.about: dict = dict(about) if about else {}
        self.prefixes: dict = dict(prefixes) if prefixes else {}
        self.headers: dict[str, Header] = {}
        self._rows: dict[str, int] = {}
        self._units = units
        self._unit_cache: dict[str, AttrDict] = {}

        errors: list[str] = []
        for i, h in enumerate(headers or ()):
            row = i + 2  # row 1 is the field names in the headers table
            hdr = h if isinstance(h, Header) else _parse_row(h, row, errors)
            if hdr is None:
                continue
            if hdr.header in self.headers:
                errors.append(
                    f"headers row {row}: header '{hdr.header}' is already "
                    f"described in row {self._rows[hdr.header]}"
                )
                continue
            self.headers[hdr.header] = hdr
            self._rows[hdr.header] = row
        self._parse_errors = errors
        self.validate(check_units=False)

    def __repr__(self) -> str:
        name = self.about.get("title") or self.about.get("iri") or ""
        return f"<Profile {name!r} with {len(self.headers)} headers>"

    @property
    def dialect(self) -> "Optional[str]":
        """The dialect selected in *about*."""
        return self.about.get("dialect")

    def get_prefixes(self) -> dict:
        """Return all known prefixes, including the builtin prefixes."""
        return {**BUILTIN_PREFIXES, **self.prefixes}

    def expand(self, iri: str) -> str:
        """Expand a prefixed IRI.  Other values are returned unchanged."""
        return expand_iri(iri, self.get_prefixes())

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def validate(self, check_units: bool = True) -> None:
        """Validate the profile.

        Arguments:
            check_units: Whether to also check that unit symbols can be
                resolved and that their dimension matches `range`.  This
                requires `tripper.units` and may load EMMO.

        Raises:
            ProfileError: If the profile is invalid.  All errors are listed.
        """
        errors = list(self._parse_errors)
        for name, hdr in self.headers.items():
            where = f"headers row {self._rows[name]} ('{name}')"
            errors.extend(f"{where}: {msg}" for msg in self._check(hdr))
            if check_units and hdr.unit and hdr.unit != "1":
                errors.extend(
                    f"{where}: {msg}" for msg in self._check_unit(hdr)
                )
        if errors:
            raise ProfileError(
                "Invalid profile:\n" + "\n".join(f"  - {e}" for e in errors)
            )

    def _check(self, hdr: Header) -> "list[str]":
        """Return a list of error messages for header `hdr`."""
        errors = []

        if "[" in hdr.header or "]" in hdr.header:
            errors.append("bracket options are not allowed in `header`")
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
        if (
            hdr.restrictionType not in RESTRICTION_TYPES
            and not hdr.restrictionType.isdigit()
        ):
            errors.append(
                f"invalid restrictionType '{hdr.restrictionType}'. Should be "
                f"one of: {', '.join(RESTRICTION_TYPES)} or a non-negative "
                "integer"
            )

        for name in ("mapsTo", "range", "datatype", "unit"):
            value = getattr(hdr, name)
            if value and not value.startswith("@"):
                prefix = self._unknown_prefix(value)
                if prefix:
                    errors.append(f"unknown prefix '{prefix}' in `{name}`")

        if hdr.datatype == "@":
            errors.append("missing language code in `datatype`")
        is_lang = bool(hdr.datatype and hdr.datatype.startswith("@"))
        if (
            hdr.unit is not None
            and hdr.datatype
            and (is_lang or self.expand(hdr.datatype) not in NUMERIC_DATATYPES)
        ):
            errors.append(
                f"unit '{hdr.unit}' given for non-numeric datatype "
                f"'{hdr.datatype}'"
            )
        if (
            hdr.range
            and self.expand(hdr.range) == str(OWL.Class)
            and hdr.propertyType == "data"
        ):
            errors.append("range=owl:Class is not allowed for data properties")
        if hdr.datatype and hdr.unit is None and hdr.propertyType == "object":
            errors.append("datatype is not allowed for object properties")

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
            for value in hdr._split(hdr.default):
                errors.extend(
                    f"default {msg}"
                    for msg in hdr.violations(value, profile=self)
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

                self._units = Units(include_prefixed=True)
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
            The (expanded) unit IRI.  "1" is returned for dimensionless.
            If the unit cannot be resolved, it is returned unchanged.
        """
        unit = _normalise_unit(unit)
        if unit == "1":
            return unit
        if is_uri(unit) or is_curie(unit):
            return self.expand(unit)
        if self._get_units() is None:
            return unit
        try:
            return str(self._unit_info(unit).emmoIRI)
        except LookupError as exc:
            if report is not None:
                report.error(str(exc), value=unit, **loc)
            return unit

    def _check_unit(self, hdr: Header) -> "list[str]":
        """Return a list of error messages for the unit of `hdr`."""
        if self._get_units() is None or not hdr.unit:
            return []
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
    def lookup(self, header: str) -> Header:
        """Return the description of `header`.

        Bracket options and indices are ignored.  For a nested header
        like `distribution.title`, the most specific description is
        returned, i.e. `distribution.title` is preferred over `title`.

        Raises:
            NoSuchHeaderError: If `header` is not described in the profile.
        """
        path, _ = parse_header(header)
        for i in range(len(path)):
            name = ".".join(path[i:])
            if name in self.headers:
                return self.headers[name]
        if path[-1] in PREDEFINED_HEADERS:
            return Header(path[-1])
        raise NoSuchHeaderError(
            f"header '{header}' is not described in the profile"
        )

    def get_header(self, header: str) -> Header:
        """Return the description of `header` with bracket options applied.

        Raises:
            NoSuchHeaderError: If `header` is not described in the profile.
            ValidationError: If `header` has invalid bracket options.
        """
        _, options = parse_header(header)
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
            List of values.  See `Header.process()`.
        """
        hdr = self.get_header(header)
        return hdr.process(
            cell, profile=self, report=report, row=row, header=header
        )

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def asdict(self) -> dict:
        """Return the profile as a JSON-serialisable dict."""
        return {
            "about": dict(self.about),
            "prefixes": dict(self.prefixes),
            "headers": [h.asdict() for h in self.headers.values()],
        }

    @classmethod
    def from_dict(cls, d: dict, units: "Any" = None) -> "Profile":
        """Create a profile from a dict as returned by `asdict()`.

        A "@context" key is accepted and ignored.
        """
        unknown = set(d) - {"@context", "about", "prefixes", "headers"}
        if unknown:
            raise ProfileError(
                f"unknown keys in profile: {', '.join(sorted(unknown))}"
            )
        return cls(
            headers=d.get("headers"),
            prefixes=d.get("prefixes"),
            about=d.get("about"),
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
            source: File path, URL or prefixed IRI of the profile.
            format: Either "json" or "excel".  The default is to infer
                the format from the file extension of `source`.  Unknown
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

        if location.lower().startswith(("http://", "https://")):
            data = _fetch(location, cache=cache, timeout=timeout)
        else:
            data = Path(location).read_bytes()

        fmt = (format or _infer_format(location)).lower()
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
            path: File to save to.
            format: Either "json" or "excel".  The default is to infer
                the format from the file extension of `path`.
        """
        fmt = (format or _infer_format(str(path))).lower()
        if fmt in ("xlsx", "xlsm", "excel"):
            self._to_excel(path)
        elif fmt == "json":
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.asdict(), f, indent=2, ensure_ascii=False)
                f.write("\n")
        else:
            raise ProfileError(f"unsupported profile format: {fmt}")

    @classmethod
    def _from_excel(cls, data: bytes, units: "Any" = None) -> "Profile":
        """Create a profile from the content of an Excel file."""
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        if "headers" not in wb.sheetnames:
            raise ProfileError("Excel profile has no 'headers' sheet")

        about = {}
        if "about" in wb.sheetnames:
            for i, r in enumerate(_read_sheet(wb["about"])):
                if "keyword" not in r:
                    raise ProfileError(
                        f"about row {i + 2}: missing 'keyword' column"
                    )
                about[_to_str(r["keyword"]).strip()] = r.get("value")

        prefixes = {}
        if "prefixes" in wb.sheetnames:
            for i, r in enumerate(_read_sheet(wb["prefixes"])):
                if "prefix" not in r or "namespace" not in r:
                    raise ProfileError(
                        f"prefixes row {i + 2}: both 'prefix' and "
                        "'namespace' must be given"
                    )
                prefixes[_to_str(r["prefix"]).strip()] = _to_str(
                    r["namespace"]
                ).strip()

        headers = _read_sheet(wb["headers"])
        wb.close()
        return cls(
            headers=headers, prefixes=prefixes, about=about, units=units
        )

    def _to_excel(self, path: "Union[str, Path]") -> None:
        """Save the profile as an Excel file."""
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.title = "about"
        ws.append(["keyword", "value"])
        for key, value in self.about.items():
            ws.append([key, value])

        ws = wb.create_sheet("prefixes")
        ws.append(["prefix", "namespace"])
        for prefix, namespace in self.prefixes.items():
            ws.append([prefix, str(namespace)])

        ws = wb.create_sheet("headers")
        rows = [h.asdict() for h in self.headers.values()]
        names = [
            f.name for f in fields(Header) if any(f.name in r for r in rows)
        ]
        if "header" not in names:
            names.insert(0, "header")
        ws.append(names)
        for r in rows:
            ws.append([_excel_value(r.get(name)) for name in names])
        wb.save(path)


# ----------------------------------------------------------------------
# Help functions
# ----------------------------------------------------------------------
def parse_header(header: str) -> "tuple[list[str], dict]":
    """Parse a header in a documentation table.

    Arguments:
        header: The header, e.g. "distribution[1].downloadURL" or
            "keyword[sep=|]".

    Returns:
        A `(path, options)` tuple, where `path` is a list of the names in
        the header (without brackets) and `options` is a dict with the
        bracket options of the last name.

    Raises:
        ValidationError: If a bracket option is malformed.

    Example:

    ```python
    >>> parse_header("creator[1].name")
    (['creator', 'name'], {})
    >>> parse_header("keyword[sep=|]")
    (['keyword'], {'sep': '|'})

    ```
    """
    header = header.strip()
    if re.match(r"^[a-z][a-z0-9+.-]*://", header, re.I):
        return [header], {}

    fields_ = re.findall(r"([^.\[]+)(\[([^\]]*)\])?", header)
    if not fields_:
        raise ValidationError(f"invalid header: '{header}'")
    path = [f[0] for f in fields_]

    # The bracket of the last name may contain "label?options".  If there
    # is no "?", but an "=", the bracket contains only options.
    spec = fields_[-1][2]
    label, _, opts = spec.partition("?")
    if not opts and "=" in label:
        opts = label

    options = {}
    if opts:
        for opt in opts.split("&"):
            key, sep, value = opt.partition("=")
            if not sep or not key:
                raise ValidationError(
                    f"invalid bracket option '{opt}' in header '{header}'"
                )
            options[key.strip()] = value
    return path, options


def _parse_row(d: dict, row: int, errors: "list[str]") -> "Optional[Header]":
    """Create a Header from a row in the headers table.

    Errors are appended to `errors`.  Returns None if the row cannot be
    parsed.
    """
    where = f"headers row {row}"
    names = {f.name: f for f in fields(Header)}
    kwargs: dict[str, Any] = {}
    ok = True
    for key, value in d.items():
        if key not in names:
            errors.append(f"{where}: unknown field '{key}'")
            ok = False
            continue
        if value is None or value == "":
            continue
        if key in ("inverse", "strip"):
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

    if not kwargs.get("header"):
        errors.append(f"{where}: missing 'header' field")
        return None
    return Header(**kwargs) if ok else None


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
    literal.value  # noqa: B018  # Literal validates lazily
    return literal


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


def _read_sheet(ws: "Any") -> "list[dict]":
    """Read a worksheet with field names in the first non-empty row.

    Returns a list of dicts, one for each non-empty row.  Empty cells
    are left out.
    """
    rows = iter(ws.iter_rows(values_only=True))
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
    """Infer profile format from the file extension in `location`."""
    suffix = Path(location.split("?", 1)[0].split("#", 1)[0]).suffix
    return suffix.lstrip(".").lower() or "json"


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
