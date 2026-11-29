"""Test the profile module."""

import datetime
import json
import sys

import pytest

pytest.importorskip("pyld")  # needed by tripper.datadoc

from dataset_paths import indir

from tripper.datadoc.errors import (
    NoSuchHeaderError,
    ProfileError,
    ProfileWarning,
    UnitWarning,
    ValidationError,
    ValidationWarning,
)
from tripper.datadoc.profile import (
    Header,
    Profile,
    QuantityValue,
    ValidationReport,
    parse_header,
)
from tripper.literal import Literal
from tripper.namespace import XSD
from tripper.utils import AttrDict

PROFILE = indir / "profiles" / "wooden_box.json"
EMMO = "https://w3id.org/emmo#"
LENGTH_DIM = "T0 L+1 M0 I0 Θ0 N0 J0"
MASS_DIM = "T0 L0 M+1 I0 Θ0 N0 J0"


class FakeUnits:
    """Stand-in for tripper.units.units.Units, without loading EMMO."""

    def __init__(self):
        self.units = {
            "Metre": AttrDict(
                name="Metre",
                symbols=["m"],
                ucumCodes=["m"],
                emmoIRI=f"{EMMO}Metre",
                dimension=LENGTH_DIM,
            ),
            "Kilogram": AttrDict(
                name="Kilogram",
                symbols=["kg"],
                ucumCodes=["kg"],
                emmoIRI=f"{EMMO}Kilogram",
                dimension=MASS_DIM,
            ),
        }
        self.quantities = {
            "Length": AttrDict(
                name="Length",
                emmoIRI=f"{EMMO}EMMO_cd2cd0de",
                dimension=LENGTH_DIM,
            ),
        }

    def get_unit(self, symbol=None, iri=None):
        """Find unit by symbol or IRI."""
        for unit in self.units.values():
            if symbol in unit.symbols or iri == unit.emmoIRI:
                return unit
        raise KeyError(symbol or iri)


@pytest.fixture
def profile():
    """The wooden box profile, with fake units."""
    return Profile.load(PROFILE, units=FakeUnits())


# ----------------------------------------------------------------------
# Loading and saving
# ----------------------------------------------------------------------
def test_load_json(profile):
    """Test loading a profile from JSON."""
    assert profile.about["title"] == "Wooden box profile"
    assert profile.prefixes["dcat"] == "http://www.w3.org/ns/dcat#"
    assert list(profile.headers)[:5] == [
        "@id",
        "@type",
        "keyword",
        "length",
        "creator",
    ]
    length = profile.headers["length"]
    assert length.mapsTo == "emmo:hasProperty"
    assert length.unit == "m"
    assert length.conformance == "mandatory"
    assert length.strip is True
    assert length.inverse is False
    assert profile.headers["availability"].choices == [
        "avail:STABLE",
        "avail:EXPERIMENTAL",
    ]
    assert profile.dialect is None
    assert "Wooden box profile" in repr(profile)


def test_json_roundtrip(profile, tmp_path):
    """Test saving and loading a profile as JSON."""
    path = tmp_path / "profile.json"
    profile.save(path)
    loaded = Profile.load(path, units=False)
    assert loaded.asdict() == profile.asdict()
    assert json.loads(path.read_text()) == json.loads(PROFILE.read_text())


def test_excel_roundtrip(profile, tmp_path):
    """Test saving and loading a profile as Excel."""
    pytest.importorskip("openpyxl")
    path = tmp_path / "profile.xlsx"
    profile.save(path)
    loaded = Profile.load(path, units=False)
    assert loaded.asdict() == profile.asdict()


def test_excel_cell_types(tmp_path):
    """Test that Excel booleans and numbers are converted."""
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "headers"
    ws.append([None])  # leading empty row is skipped
    ws.append(["header", "mapsTo", "strip", "restrictionType", "default"])
    ws.append(["a", "rdfs:label", False, 2, 1.0])
    ws.append([None, None, None, None, None])  # empty row is skipped
    ws.append(["b", "rdfs:comment", "TRUE", "some", 0.5])
    ws = wb.create_sheet("prefixes")
    ws.append(["prefix", "namespace", "comment"])
    ws.append(["ex", "http://example.com/", "Used in examples."])
    ws = wb.create_sheet("about")
    ws.append(["keyword", "value"])
    ws.append(["title", "Excel profile"])
    path = tmp_path / "profile.xlsx"
    wb.save(path)

    p = Profile.load(path, units=False)
    assert p.about == {"title": "Excel profile"}
    assert p.prefixes == {"ex": "http://example.com/"}
    assert p.headers["a"].strip is False
    assert p.headers["a"].restrictionType == "2"
    assert p.headers["a"].default == "1"
    assert p.headers["b"].strip is True
    assert p.headers["b"].default == "0.5"


def test_excel_missing_headers_sheet(tmp_path):
    """Test that the headers sheet is required."""
    openpyxl = pytest.importorskip("openpyxl")
    path = tmp_path / "profile.xlsx"
    openpyxl.Workbook().save(path)
    with pytest.raises(ProfileError, match="no 'headers' sheet"):
        Profile.load(path)


def test_from_dict():
    """Test creating a profile from a dict."""
    p = Profile.from_dict(
        {
            "@context": "https://example.com/context",
            "headers": [{"header": "a"}],
        }
    )
    assert list(p.headers) == ["a"]
    with pytest.raises(ProfileError, match="unknown keys in profile: foo"):
        Profile.from_dict({"foo": 1})


def test_load_unsupported_format(tmp_path):
    """Test loading and saving in an unsupported format."""
    path = tmp_path / "profile.txt"
    path.write_text("{}")
    with pytest.raises(ProfileError, match="unsupported profile format"):
        Profile.load(path)
    assert Profile.load(path, format="json").headers == {}
    with pytest.raises(ProfileError, match="unsupported profile format"):
        Profile().save(path)


class FakeResponse:
    """Stand-in for requests.Response."""

    def __init__(self, content=None, error=None):
        self.content = content
        self.error = error

    def raise_for_status(self):
        """Raise the error, if any."""
        if self.error:
            raise self.error


def test_load_url(monkeypatch, tmp_path):
    """Test loading a profile from a URL, with caching."""
    requests = pytest.importorskip("requests")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    url = "https://example.com/profiles/wooden_box.json"
    content = PROFILE.read_bytes()

    monkeypatch.setattr(
        requests, "get", lambda *args, **kw: FakeResponse(content)
    )
    p1 = Profile.load(url, units=False)
    assert "length" in p1.headers

    # Load via a prefixed IRI
    p2 = Profile.load(
        "pf:wooden_box.json",
        prefixes={"pf": "https://example.com/profiles/"},
        units=False,
    )
    assert p2.asdict() == p1.asdict()

    # Fall back to the cached copy if the URL cannot be accessed
    def fail(*args, **kw):
        raise requests.ConnectionError("no network")

    monkeypatch.setattr(requests, "get", fail)
    with pytest.warns(ProfileWarning, match="Using cached copy"):
        p3 = Profile.load(url, units=False)
    assert p3.asdict() == p1.asdict()

    # No cache
    with pytest.raises(requests.ConnectionError):
        Profile.load(url, cache=False)
    with pytest.raises(requests.ConnectionError):
        Profile.load("https://example.com/other.json")
    with pytest.raises(ProfileError, match="unknown prefix 'xx'"):
        Profile.load("xx:wooden_box.json")


# ----------------------------------------------------------------------
# Validation of the profile
# ----------------------------------------------------------------------
def test_invalid_profile():
    """Test that all errors are reported, with row numbers."""
    with pytest.raises(ProfileError) as excinfo:
        Profile(
            prefixes={"ex": "http://example.com/"},
            headers=[
                {"header": "a", "foo": "x"},
                {"mapsTo": "ex:a"},
                {"header": "c", "strip": "yes"},
                {"header": "d", "conformance": "required"},
                {"header": "d"},
                {"header": "e", "propertyType": "datatype"},
                {"header": "f", "restrictionType": "many"},
                {"header": "g", "mapsTo": "unknown:g"},
                {"header": "h", "datatype": "xsd:string", "unit": "m"},
                {"header": "i", "datatype": "@en", "unit": "m"},
                {"header": "j", "range": "owl:Class", "propertyType": "data"},
                {
                    "header": "k",
                    "datatype": "xsd:int",
                    "propertyType": "object",
                },
                {"header": "l", "pattern": "abc\\"},
                {"header": "m", "regex": "(abc"},
                {"header": "n", "iri": "https://orcid.org/"},
                {"header": "o", "pattern": "##", "default": "abc"},
                {"header": "p[sep=;]"},
                {"header": "q", "datatype": "@"},
            ],
        )
    msg = str(excinfo.value)
    expected = [
        "headers row 2: unknown field 'foo'",
        "headers row 3: missing 'header' field",
        "headers row 4: field 'strip': expected 'true' or 'false'",
        "headers row 5 ('d'): invalid conformance 'required'",
        "headers row 6: header 'd' is already described in row 5",
        "headers row 7 ('e'): invalid propertyType 'datatype'",
        "headers row 8 ('f'): invalid restrictionType 'many'",
        "headers row 9 ('g'): unknown prefix 'unknown' in `mapsTo`",
        "headers row 10 ('h'): unit 'm' given for non-numeric datatype",
        "headers row 11 ('i'): unit 'm' given for non-numeric datatype",
        "headers row 12 ('j'): range=owl:Class is not allowed for data",
        "headers row 13 ('k'): datatype is not allowed for object",
        "headers row 14 ('l'): pattern ends with an unescaped backslash",
        "headers row 15 ('m'): invalid regex '(abc'",
        "headers row 16 ('n'): iri template 'https://orcid.org/' has no '{}'",
        "headers row 17 ('o'): default does not match pattern '##'",
        "headers row 18 ('p[sep=;]'): bracket options are not allowed",
        "headers row 19 ('q'): missing language code in `datatype`",
    ]
    for e in expected:
        assert e in msg
    assert msg.count("\n  - ") == len(expected)


def test_valid_profile_details():
    """Test cases that are valid."""
    p = Profile(
        headers=[
            Header("a", restrictionType="3"),
            {"header": "b", "mapsTo": "urn:example:b"},  # URI, not a prefix
            {"header": "c", "mapsTo": "http://example.com/c"},
            {"header": "d", "unit": "-"},
            {"header": "e", "unit": " 1 "},
            {"header": "f", "sep": " "},  # white-space separator is kept
            {"header": "g", "choices": " a | b "},
            {"header": "h", "mapsTo": "", "default": None},  # empty fields
            {
                "header": "i",
                "datatype": "xsd:double",
                "propertyType": "object",
                "unit": "m",
            },
        ],
        units=False,
    )
    assert p.headers["d"].unit == "1"
    assert p.headers["e"].unit == "1"
    assert p.headers["f"].sep == " "
    assert p.headers["g"].choices == ["a", "b"]
    assert p.headers["h"].mapsTo is None
    p.validate()


def test_validate_units(profile):
    """Test validation of units with fake units."""
    profile.validate()

    def make(unit, range=None):
        return Profile(
            prefixes={"emmo": EMMO},
            headers=[{"header": "x", "unit": unit, "range": range}],
            units=FakeUnits(),
        )

    make("kg").validate()
    make("m", range="emmo:Length").validate()
    make("emmo:Metre", range="emmo:Length").validate()
    make("1", range="emmo:Length").validate()  # dimensionless is skipped
    make("kg", range="emmo:Unknown").validate()  # unknown quantity
    make("kg", range="https://example.com/Length").validate()  # not EMMO
    with pytest.raises(ProfileError, match="unknown unit: furlong"):
        make("furlong").validate()
    with pytest.raises(ProfileError, match="dimension of unit 'kg' does not"):
        make("kg", range="emmo:Length").validate()


def test_units_unavailable(monkeypatch):
    """Test that units are skipped with a warning if they can't be loaded."""
    monkeypatch.setitem(sys.modules, "tripper.units.units", None)
    p = Profile(headers=[{"header": "x", "unit": "m"}])
    with pytest.warns(UnitWarning, match="cannot load units"):
        p.validate()
    assert p.resolve_unit("m") == "m"
    assert p.process("x", "2") == [
        QuantityValue(Literal("2", datatype=XSD.double), "m")
    ]


def test_resolve_unit(profile):
    """Test resolve_unit()."""
    assert profile.resolve_unit("m") == f"{EMMO}Metre"
    assert profile.resolve_unit("-") == "1"
    assert profile.resolve_unit("emmo:Metre") == f"{EMMO}Metre"
    assert profile.resolve_unit("furlong") == "furlong"
    report = ValidationReport()
    assert profile.resolve_unit("furlong", report=report, row=3) == "furlong"
    assert "row 3: unknown unit: furlong" in str(report)

    p = Profile(headers=[], units=False)
    assert p.resolve_unit("m") == "m"


# ----------------------------------------------------------------------
# Headers
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "header,path,options",
    [
        ("keyword", ["keyword"], {}),
        (" keyword ", ["keyword"], {}),
        ("keyword[sep=|]", ["keyword"], {"sep": "|"}),
        ("keyword[sep=.]", ["keyword"], {"sep": "."}),
        (
            "keyword[?sep=;&strip=false]",
            ["keyword"],
            {"sep": ";", "strip": "false"},
        ),
        ("creator[1].name", ["creator", "name"], {}),
        ("creator[1].name[label?unit=m]", ["creator", "name"], {"unit": "m"}),
        ("dcterms:title", ["dcterms:title"], {}),
        (
            "http://purl.org/dc/terms/title",
            ["http://purl.org/dc/terms/title"],
            {},
        ),
    ],
)
def test_parse_header(header, path, options):
    """Test parse_header()."""
    assert parse_header(header) == (path, options)


def test_parse_header_invalid():
    """Test parse_header() with malformed headers."""
    with pytest.raises(ValidationError, match="invalid bracket option"):
        parse_header("keyword[?sep]")
    with pytest.raises(ValidationError, match="invalid header"):
        parse_header("")


def test_lookup(profile):
    """Test lookup()."""
    assert profile.lookup("keyword").header == "keyword"
    assert profile.lookup("keyword[sep=|]").header == "keyword"
    assert profile.lookup("name").header == "name"
    # Most specific match
    assert profile.lookup("creator.name").header == "creator.name"
    assert profile.lookup("creator[1].name").header == "creator.name"
    assert profile.lookup("distribution.name").header == "name"
    assert profile.lookup("a.creator.name").header == "creator.name"
    # Predefined headers
    assert profile.lookup("@id").conformance == "mandatory"
    p = Profile()
    assert p.lookup("@id") == Header("@id")
    assert p.lookup("distribution.@id") == Header("@id")
    with pytest.raises(NoSuchHeaderError, match="'title' is not described"):
        profile.lookup("title")
    with pytest.raises(KeyError):
        profile.lookup("creator.title")


def test_get_header(profile):
    """Test get_header() with bracket options."""
    assert profile.get_header("keyword").sep == ";"
    assert profile.get_header("keyword[sep=|]").sep == "|"
    assert profile.get_header("keyword[sep=]").sep is None
    assert profile.get_header("keyword[strip=FALSE]").strip is False
    assert profile.get_header("length[unit=-]").unit == "1"
    assert profile.get_header("length[unit=mm]").unit == "mm"
    hdr = profile.get_header("keyword[conformance=mandatory]")
    assert hdr.conformance == "mandatory"
    # The profile itself is not changed
    assert profile.headers["keyword"].sep == ";"
    with pytest.raises(ValidationError, match="'regex' is not allowed"):
        profile.get_header("keyword[regex=a]")
    with pytest.raises(ValidationError, match="invalid conformance"):
        profile.get_header("keyword[conformance=always]")
    with pytest.raises(ValidationError, match="expected 'true' or 'false'"):
        profile.get_header("keyword[strip=no]")


def test_property_type():
    """Test the default property type."""
    assert Header("a").property_type == "object"
    assert Header("a", datatype="xsd:string").property_type == "data"
    assert Header("a", datatype="@en").property_type == "data"
    assert Header("a", datatype="xsd:double", unit="m").property_type == (
        "object"
    )
    assert Header("a", propertyType="annotation").property_type == (
        "annotation"
    )
    assert Header("a").multivalued is False
    assert Header("a", sep=";").multivalued is True


# ----------------------------------------------------------------------
# Processing of cells
# ----------------------------------------------------------------------
def test_process_example(profile):
    """Test processing the wooden box example from the issue."""
    assert profile.process("@id", "kb:wooden_box") == ["kb:wooden_box"]
    assert profile.process("@type", "onto:WoodenItem") == ["onto:WoodenItem"]
    assert profile.process("keyword", "wood;deposit box") == [
        Literal("wood", lang="en"),
        Literal("deposit box", lang="en"),
    ]
    [length] = profile.process("length", "0.25")
    assert length == QuantityValue(
        Literal("0.25", datatype=XSD.double),
        f"{EMMO}Metre",
        f"{EMMO}Length",
    )
    assert length.value.value == 0.25
    assert profile.process("creator", "kb:me") == ["kb:me"]


def test_process_split_strip(profile):
    """Test splitting and stripping."""
    assert profile.process("keyword", " a ; ;b; ") == [
        Literal("a", lang="en"),
        Literal("b", lang="en"),
    ]
    assert profile.process("keyword[strip=false]", " a ;b") == [
        Literal(" a ", lang="en"),
        Literal("b", lang="en"),
    ]
    assert profile.process("keyword[sep=|]", "a;b|c") == [
        Literal("a;b", lang="en"),
        Literal("c", lang="en"),
    ]
    assert profile.process("keyword", None) == []
    assert profile.process("keyword", "  ") == []


def test_process_default(profile):
    """Test default values."""
    assert profile.process("availability", "") == ["avail:STABLE"]
    assert profile.process("availability", None) == ["avail:STABLE"]
    assert profile.process("availability", "avail:EXPERIMENTAL") == [
        "avail:EXPERIMENTAL"
    ]
    # A mandatory header with a default never fails
    hdr = Header("a", conformance="mandatory", default="x")
    assert hdr.process(None) == ["x"]


def test_process_conformance(profile):
    """Test missing values for mandatory and recommended headers."""
    with pytest.raises(ValidationError, match="missing value for mandatory"):
        profile.process("length", "")
    with pytest.raises(
        ValidationError, match=r"row 5, header 'creator\[1\].name'"
    ):
        profile.process("creator[1].name", None, row=5)
    with pytest.warns(ValidationWarning, match="missing value for recommend"):
        assert profile.process("@type", "") == []
    assert profile.process("keyword[conformance=recommended]", "a") == [
        Literal("a", lang="en")
    ]
    with pytest.warns(ValidationWarning):
        profile.process("keyword[conformance=recommended]", "")


def test_process_checks(profile):
    """Test pattern, regex and choices."""
    assert profile.process("orcid", "0000-0002-1825-009X") == [
        "https://orcid.org/0000-0002-1825-009X"
    ]
    with pytest.raises(ValidationError, match="does not match pattern"):
        profile.process("orcid", "https://orcid.org/0000-0002-1825-009X")

    # Choices are compared after prefix expansion
    full = "http://data.europa.eu/r5r/availability/STABLE"
    assert profile.process("availability", full) == [full]
    with pytest.raises(ValidationError, match="is not one of the choices"):
        profile.process("availability", "avail:OP_DATPRO")

    hdr = Header("a", regex=r"[a-z]+", pattern="a*", sep=",")
    assert hdr.process("abc,ab") == [Literal("abc"), Literal("ab")]
    with pytest.raises(ValidationError) as excinfo:
        hdr.process("abc,Abc,b1")
    msg = str(excinfo.value)
    assert "value does not match regular expression '[a-z]+'" in msg
    assert "value does not match pattern 'a*'" in msg
    assert "(value: 'Abc')" in msg
    assert "(value: 'b1')" in msg

    # Choices without a profile use only the builtin prefixes
    hdr = Header("a", choices=["xsd:string"], propertyType="object")
    assert hdr.process(str(XSD.string)) == [str(XSD.string)]


def test_process_conversion(profile):
    """Test type conversion."""
    with pytest.raises(ValidationError, match="invalid value"):
        profile.process("length", "abc")
    hdr = Header("date", datatype="xsd:date")
    [date] = hdr.process(datetime.datetime(2026, 11, 28))
    assert date == Literal("2026-11-28", datatype=XSD.date)
    assert date.value == datetime.date(2026, 11, 28)
    assert Header("n", datatype="xsd:integer").process(3.0) == [
        Literal("3", datatype=XSD.integer)
    ]
    assert Header("b", datatype="xsd:boolean").process(True) == [
        Literal("true", datatype=XSD.boolean)
    ]
    # Data property without datatype gives a plain literal
    assert Header("a", propertyType="data").process("x") == [Literal("x")]
    # Annotation property: IRI if range is given, otherwise a literal
    assert Header("a", propertyType="annotation").process("x") == [
        Literal("x")
    ]
    [value] = Header(
        "a", propertyType="annotation", range="owl:Class"
    ).process("onto:A")
    assert value == "onto:A"
    assert not isinstance(value, Literal)
    # Unit without datatype defaults to xsd:double
    [q] = Header("a", unit="kg").process("2")
    assert q == QuantityValue(Literal("2", datatype=XSD.double), "kg")


def test_process_report(profile):
    """Test collecting issues in a report."""
    report = ValidationReport()
    assert profile.process("length", "abc", row=2, report=report) == []
    assert profile.process("@type", None, row=3, report=report) == []
    assert profile.process("orcid", "x", row=4, report=report) == []
    assert profile.process("keyword", "a", row=5, report=report) == [
        Literal("a", lang="en")
    ]
    assert not report.ok
    assert len(report.errors) == 2
    assert len(report.warnings) == 1
    assert str(report).splitlines() == [
        "error: row 2, header 'length': invalid value: could not convert "
        "string to float: Literal('abc', datatype="
        "'http://www.w3.org/2001/XMLSchema#double') (value: 'abc')",
        "warning: row 3, header '@type': missing value for recommended header",
        "error: row 4, header 'orcid': value does not match pattern "
        "'####-####-####-###[0-9X]' (value: 'x')",
    ]
    with pytest.raises(ValidationError):
        report.raise_for_errors()
    assert ValidationReport().ok
    ValidationReport().raise_for_errors()


def test_excel_invalid_sheets(tmp_path):
    """Test errors in the about and prefixes sheets."""
    openpyxl = pytest.importorskip("openpyxl")

    def save(sheet, rows):
        wb = openpyxl.Workbook()
        wb.active.title = "headers"
        wb.active.append(["header"])
        ws = wb.create_sheet(sheet)
        for r in rows:
            ws.append(r)
        path = tmp_path / f"{sheet}.xlsx"
        wb.save(path)
        return path

    with pytest.raises(ProfileError, match="about row 2: missing 'keyword'"):
        Profile.load(save("about", [["key", "value"], ["title", "x"]]))
    with pytest.raises(ProfileError, match="prefixes row 2: both 'prefix'"):
        Profile.load(save("prefixes", [["prefix"], ["ex"]]))


def test_process_datetime_cells():
    """Test conversion of date and time cell values."""
    hdr = Header("t", datatype="xsd:dateTime")
    assert hdr.process(datetime.datetime(2026, 11, 28, 12, 30)) == [
        Literal("2026-11-28T12:30:00", datatype=XSD.dateTime)
    ]
    assert Header("d", datatype="xsd:date").process(
        datetime.date(2026, 11, 28)
    ) == [Literal("2026-11-28", datatype=XSD.date)]
    assert Header("t", datatype="xsd:time").process(datetime.time(12, 30)) == [
        Literal("12:30:00", datatype=XSD.time)
    ]
