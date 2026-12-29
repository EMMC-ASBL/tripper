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
    Keyword,
    Profile,
    QuantityValue,
    ValidationReport,
    parse_header,
)
from tripper.literal import Literal
from tripper.namespace import OWL, XSD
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
    assert profile.profile_metadata["title"] == "Wooden box profile"
    assert profile.prefixes["dcat"] == "http://www.w3.org/ns/dcat#"
    assert list(profile.keywords)[:5] == [
        "@id",
        "@type",
        "keyword",
        "length",
        "creator",
    ]
    length = profile.keywords["length"]
    assert length.mapsTo == "emmo:hasProperty"
    assert length.unit == "m"
    assert length.conformance == "mandatory"
    assert length.strip is True
    assert length.inverse is False
    assert profile.keywords["availability"].choices == [
        "avail:STABLE",
        "avail:EXPERIMENTAL",
    ]
    assert profile.keywords["availability"].maxCount == 1
    assert profile.emmo_version == "registry"
    assert profile.lookup_enabled is False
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
    ws.title = "keywords"
    ws.append([None])  # leading empty row is skipped
    ws.append(
        [
            "keyword",
            "mapsTo",
            "range",
            "strip",
            "restrictionType",
            "default",
            "maxCount",
        ]
    )
    ws.append(["a", "rdfs:label", "xsd:int", False, 2, 1.0, 2.0])
    ws.append([None] * 7)  # empty row is skipped
    ws.append(["b", "rdfs:comment", "xsd:double", "TRUE", "some", 0.5, None])
    ws = wb.create_sheet("prefixes")
    ws.append(["prefix", "namespace", "comment"])
    ws.append(["ex", "http://example.com/", "Used in examples."])
    ws = wb.create_sheet("profile_metadata")
    ws.append(["title", "Excel profile"])
    ws.append([None, None])  # empty row is skipped
    ws.append(["version", 2.0])
    ws.append(["lookup", False])
    path = tmp_path / "profile.xlsx"
    wb.save(path)

    p = Profile.load(path, units=False)
    assert p.profile_metadata == {
        "title": "Excel profile",
        "version": "2",
        "lookup": "false",
    }
    assert p.lookup_enabled is False
    assert p.prefixes == {"ex": "http://example.com/"}
    assert p.keywords["a"].strip is False
    assert p.keywords["a"].restrictionType == "2"
    assert p.keywords["a"].default == "1"
    assert p.keywords["a"].maxCount == 2
    assert p.keywords["b"].strip is True
    assert p.keywords["b"].default == "0.5"


def test_excel_missing_keywords_sheet(tmp_path):
    """Test that the keywords sheet is required."""
    openpyxl = pytest.importorskip("openpyxl")
    path = tmp_path / "profile.xlsx"
    openpyxl.Workbook().save(path)
    with pytest.raises(ProfileError, match="no 'keywords' sheet"):
        Profile.load(path)


def test_from_dict():
    """Test creating a profile from a dict."""
    p = Profile.from_dict(
        {
            "@context": "https://example.com/context",
            "keywords": [{"keyword": "a"}],
        }
    )
    assert list(p.keywords) == ["a"]
    with pytest.raises(ProfileError, match="unknown keys in profile: foo"):
        Profile.from_dict({"foo": 1})


def test_load_unsupported_format(tmp_path):
    """Test loading and saving in an unsupported format."""
    path = tmp_path / "profile.txt"
    path.write_text("{}")
    with pytest.raises(ProfileError, match="unsupported profile format"):
        Profile.load(path)
    assert Profile.load(path, format="json").keywords == {}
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
    assert "length" in p1.keywords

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
            profile_metadata={"iri": "xx:profile", "emmoVersion": "latest"},
            keywords=[
                {"keyword": "a", "foo": "x"},
                {"mapsTo": "ex:a"},
                {"keyword": "c", "strip": "yes"},
                {"keyword": "d", "conformance": "required"},
                {"keyword": "d"},
                {"keyword": "e", "propertyType": "datatype"},
                {"keyword": "f", "restrictionType": "many"},
                {"keyword": "g", "mapsTo": "unknown:g"},
                {"keyword": "h", "range": "xsd:double", "unit": "m"},
                {"keyword": "i", "range": "@en", "unit": "m"},
                {"keyword": "j", "range": "owl:Class", "propertyType": "data"},
                {
                    "keyword": "k",
                    "range": "xsd:int",
                    "propertyType": "object",
                },
                {"keyword": "l", "pattern": "abc\\"},
                {"keyword": "m", "regex": "(abc"},
                {"keyword": "n", "iri": "https://orcid.org/"},
                {
                    "keyword": "o",
                    "pattern": "##",
                    "default": "abc",
                    "propertyType": "data",
                },
                {"keyword": "p[sep=;]"},
                {"keyword": "q", "range": "@"},
                {"keyword": "r", "maxCount": "0"},
                {"keyword": "s", "restrictionType": "min x"},
                {"keyword": "t", "pattern": "(a|b"},
                {"keyword": "u", "default": "xx:a", "propertyType": "object"},
                {
                    "keyword": "v",
                    "default": "ex:a;ex:b",
                    "sep": ";",
                    "maxCount": 1,
                },
            ],
        )
    msg = str(excinfo.value)
    expected = [
        "profile_metadata: unknown prefix 'xx' in `iri`",
        "profile_metadata: invalid emmoVersion 'latest'",
        "keywords row 2: unknown field 'foo'",
        "keywords row 3: missing 'keyword' field",
        "keywords row 4: field 'strip': expected 'true' or 'false'",
        "keywords row 5 ('d'): invalid conformance 'required'",
        "keywords row 6: keyword 'd' is already described in row 5",
        "keywords row 7 ('e'): invalid propertyType 'datatype'",
        "keywords row 8 ('f'): invalid restrictionType 'many'",
        "keywords row 9 ('g'): unknown prefix 'unknown' in `mapsTo`",
        "keywords row 10 ('h'): unit 'm' given together with datatype "
        "'xsd:double' as range",
        "keywords row 11 ('i'): unit 'm' given together with language tag",
        "keywords row 12 ('j'): range=owl:Class is not allowed for data",
        "keywords row 13 ('k'): datatype 'xsd:int' as range is not allowed "
        "for object properties",
        "keywords row 14 ('l'): pattern ends with an unescaped backslash",
        "keywords row 15 ('m'): invalid regex '(abc'",
        "keywords row 16 ('n'): iri template 'https://orcid.org/' has no '{}'",
        "keywords row 17 ('o'): default value does not match pattern '##'",
        "keywords row 18 ('p[sep=;]'): bracket options are not allowed",
        "keywords row 19 ('q'): invalid language tag '@' in `range`",
        "keywords row 20: field 'maxCount': expected a positive integer",
        "keywords row 21 ('s'): invalid restrictionType 'min x'",
        "keywords row 22 ('t'): unclosed '(' in pattern",
        "keywords row 23 ('u'): default undefined prefix 'xx'",
        "keywords row 24 ('v'): default too many values (2), maxCount is 1",
    ]
    for e in expected:
        assert e in msg
    assert msg.count("\n  - ") == len(expected)
    with pytest.raises(ProfileError, match="`lookup`: expected 'true'"):
        Profile(profile_metadata={"lookup": "yes"})
    with pytest.raises(ProfileError, match="invalid maxCount 0"):
        Profile(keywords=[Keyword("a", maxCount=0)])


def test_valid_profile_details():
    """Test cases that are valid."""
    p = Profile(
        keywords=[
            Keyword("a", restrictionType="3"),
            Keyword("a2", restrictionType="min 2"),
            Keyword("a3", restrictionType="max 0"),
            {"keyword": "b", "mapsTo": "urn:example:b"},  # URI, not a prefix
            {"keyword": "c", "mapsTo": "http://example.com/c"},
            {"keyword": "d", "unit": "-"},
            {"keyword": "e", "unit": " 1 "},
            {"keyword": "f", "sep": " "},  # white-space separator is kept
            {"keyword": "g", "choices": " a | b "},
            {"keyword": "h", "mapsTo": "", "default": None},  # empty fields
            {
                "keyword": "i",
                "range": "http://example.com/Length",
                "propertyType": "object",
                "unit": "m",
            },
            {"keyword": "j", "range": "@en-GB"},
            {
                "keyword": "k",
                "range": "http://www.opengis.net/ont/geosparql#wktLiteral",
                "propertyType": "data",
            },
            {"keyword": "l", "maxCount": 3},
        ],
        profile_metadata={
            "emmoVersion": "1.0.3",
            "lookup": "False",
            "foo": "bar",
        },
        units=False,
    )
    assert p.emmo_version == "1.0.3"
    assert p.profile_metadata["foo"] == "bar"
    assert p.keywords["l"].maxCount == 3
    assert p.keywords["d"].unit == "1"
    assert p.keywords["e"].unit == "1"
    assert p.keywords["f"].sep == " "
    assert p.keywords["g"].choices == ["a", "b"]
    assert p.keywords["h"].mapsTo is None
    p.validate()


def test_validate_units(profile):
    """Test validation of units with fake units."""
    profile.validate()

    def make(unit, range=None):
        return Profile(
            prefixes={"emmo": EMMO},
            keywords=[{"keyword": "x", "unit": unit, "range": range}],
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
    p = Profile(keywords=[{"keyword": "x", "unit": "m"}])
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

    p = Profile(keywords=[], units=False)
    assert p.resolve_unit("m") == "m"


# ----------------------------------------------------------------------
# Headers
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "header,path,labels,options",
    [
        ("keyword", ["keyword"], [None], {}),
        (" keyword ", ["keyword"], [None], {}),
        ("keyword[sep=|]", ["keyword"], [None], {"sep": "|"}),
        ("keyword[sep=.]", ["keyword"], [None], {"sep": "."}),
        (
            "keyword[?sep=;&strip=false]",
            ["keyword"],
            [None],
            {"sep": ";", "strip": "false"},
        ),
        ("@type[1]", ["@type"], ["1"], {}),
        ("@type[]", ["@type"], [None], {}),
        ("creator.name", ["creator", "name"], [None, None], {}),
        ("creator[a].name", ["creator", "name"], ["a", None], {}),
        ("creator[a.b c].name", ["creator", "name"], ["a.b c", None], {}),
        (
            "creator.name[a?unit=m]",
            ["creator", "name"],
            [None, "a"],
            {"unit": "m"},
        ),
        (
            "creator[a].name[?sep=;]",
            ["creator", "name"],
            ["a", None],
            {"sep": ";"},
        ),
        ("a[x].b.c[y]", ["a", "b", "c"], ["x", None, "y"], {}),
        ("dcterms:title", ["dcterms:title"], [None], {}),
        (
            "http://purl.org/dc/terms/title",
            ["http://purl.org/dc/terms/title"],
            [None],
            {},
        ),
        (
            "http://purl.org/dc/terms/title[en?sep=;]",
            ["http://purl.org/dc/terms/title"],
            ["en"],
            {"sep": ";"},
        ),
    ],
)
def test_parse_header(header, path, labels, options):
    """Test parse_header()."""
    parsed = parse_header(header)
    assert parsed == (path, labels, options)
    assert parsed.path == path
    assert parsed.labels == labels
    assert parsed.label == labels[-1]
    assert parsed.options == options


def test_parse_header_invalid():
    """Test parse_header() with malformed headers."""
    with pytest.raises(ValidationError, match="invalid bracket option"):
        parse_header("keyword[?sep]")
    with pytest.raises(ValidationError, match="invalid header"):
        parse_header("")
    with pytest.raises(ValidationError, match="invalid header"):
        parse_header("creator..name")
    with pytest.raises(ValidationError, match="only allowed at the end"):
        parse_header("creator[sep=;].name")
    with pytest.raises(ValidationError, match="followed by a dot"):
        parse_header("creator[1]name")
    with pytest.raises(ValidationError, match="only allowed at the end"):
        parse_header("keyword[sep=;][a]")
    with pytest.raises(ValidationError, match="invalid label 'a=b'"):
        parse_header("keyword[a=b?sep=;]")


def test_lookup(profile):
    """Test lookup()."""
    assert profile.lookup("keyword").keyword == "keyword"
    assert profile.lookup("keyword[sep=|]").keyword == "keyword"
    assert profile.lookup("name").keyword == "name"
    # Most specific match
    assert profile.lookup("creator.name").keyword == "creator.name"
    assert profile.lookup("creator.name[1]").keyword == "creator.name"
    assert profile.lookup("distribution.name").keyword == "name"
    assert profile.lookup("a.creator.name").keyword == "creator.name"
    # Predefined headers
    assert profile.lookup("@id").conformance == "mandatory"
    p = Profile()
    assert p.lookup("@id") == Keyword("@id")
    assert p.lookup("distribution.@id") == Keyword("@id")
    # Full IRIs and CURIEs with a known prefix give literals
    dcterms = "http://purl.org/dc/terms/"
    assert profile.lookup("dcterms:title") == Keyword(
        "dcterms:title", mapsTo=f"{dcterms}title", propertyType="data"
    )
    assert profile.lookup(f"{dcterms}title[sep=;]") == Keyword(
        f"{dcterms}title", mapsTo=f"{dcterms}title", propertyType="data"
    )
    assert profile.process("dcterms:title", "Box") == [Literal("Box")]
    with pytest.raises(NoSuchHeaderError):
        profile.lookup("xx:title")
    with pytest.raises(NoSuchHeaderError, match="'title' is not described"):
        profile.lookup("title")
    with pytest.raises(KeyError):
        profile.lookup("creator.title")


def test_get_keyword(profile):
    """Test get_keyword() with bracket options."""
    assert profile.get_keyword("keyword").sep == ";"
    assert profile.get_keyword("keyword[sep=|]").sep == "|"
    assert profile.get_keyword("keyword[sep=]").sep is None
    assert profile.get_keyword("keyword[strip=FALSE]").strip is False
    assert profile.get_keyword("length[unit=-]").unit == "1"
    assert profile.get_keyword("length[unit=mm]").unit == "mm"
    hdr = profile.get_keyword("keyword[conformance=mandatory]")
    assert hdr.conformance == "mandatory"
    # The profile itself is not changed
    assert profile.keywords["keyword"].sep == ";"
    with pytest.raises(ValidationError, match="'regex' is not allowed"):
        profile.get_keyword("keyword[regex=a]")
    with pytest.raises(ValidationError, match="invalid conformance"):
        profile.get_keyword("keyword[conformance=always]")
    with pytest.raises(ValidationError, match="expected 'true' or 'false'"):
        profile.get_keyword("keyword[strip=no]")


def test_property_type():
    """Test the default property type."""
    # Without range, like a JSON-LD term without @type
    assert Keyword("a").property_type == "annotation"
    # Values that are IRIs or nodes
    assert Keyword("a", iri="https://orcid.org/{}").property_type == "object"
    assert Keyword("a", inverse=True).property_type == "object"
    assert Keyword("a", unit="m").property_type == "object"
    # Depending on range
    assert Keyword("a", range="foaf:Agent").property_type == "object"
    assert Keyword("a", range="owl:Class").property_type == "object"
    assert Keyword("a", range="xsd:string").property_type == "data"
    assert Keyword("a", range="@en").property_type == "data"
    assert Keyword("a", range="rdfs:Literal").property_type == "data"
    assert Keyword("a", range="rdf:JSON").property_type == "data"
    assert Keyword("a", range=str(XSD.date)).property_type == "data"
    # The datatypes recognised in JSON-LD contexts are also recognised
    wkt = "http://www.opengis.net/ont/geosparql#wktLiteral"
    assert Keyword("a", range=wkt).property_type == "data"
    assert Keyword("a", range=str(OWL.real)).property_type == "data"
    # Other datatypes are not recognised without a lookup
    mytype = "http://example.com/myDatatype"
    assert Keyword("a", range=mytype).property_type == "object"
    assert Keyword("a", range="emmo:Length", unit="m").property_type == (
        "object"
    )
    assert Keyword("a", propertyType="annotation").property_type == (
        "annotation"
    )
    # Prefixes in the profile are used, if given
    p = Profile(prefixes={"xs": str(XSD)}, units=False)
    hdr = Keyword("a", range="xs:string")
    assert hdr.property_type == "object"
    assert hdr.get_property_type(p) == "data"
    assert Keyword("a").multivalued is False
    assert Keyword("a", sep=";").multivalued is True


def test_unspecified_property_type_warning():
    """Mapped keywords without `propertyType` and `range` give a warning,
    since they are taken as annotation properties with literal values."""
    keywords = [
        {"keyword": "title", "mapsTo": "ex:title"},
        {"keyword": "note", "mapsTo": "ex:note"},
        {
            "keyword": "hasPart",
            "mapsTo": "ex:hasPart",
            "propertyType": "object",
        },
        {"keyword": "date", "mapsTo": "ex:date", "range": "xsd:date"},
        {
            "keyword": "orcid",
            "mapsTo": "ex:orcid",
            "iri": "https://orcid.org/{}",
        },
        {"keyword": "partOf", "mapsTo": "ex:hasPart", "inverse": True},
        {"keyword": "unmapped"},
    ]
    prefixes = {"ex": "http://example.com/"}
    with pytest.warns(ProfileWarning) as record:
        Profile(keywords, prefixes=prefixes, units=False)
    [message] = [str(w.message) for w in record]
    assert "with literal values: title, note. Give `propertyType`" in message


def test_value_kind():
    """Test value_kind()."""
    assert Keyword("@id").value_kind() == "iri"
    assert Keyword("@type", range="xsd:string").value_kind() == "iri"
    assert Keyword("a").value_kind() == "literal"
    assert Keyword("a", propertyType="object").value_kind() == "iri"
    assert Keyword("a", iri="https://orcid.org/{}").value_kind() == "iri"
    # Annotation properties: literals without range, otherwise IRIs
    assert Keyword("a", propertyType="annotation").value_kind() == "literal"
    assert (
        Keyword(
            "a", propertyType="annotation", range="foaf:Agent"
        ).value_kind()
        == "iri"
    )
    assert Keyword("a", range="owl:Class").value_kind() == "iri"
    assert Keyword("a", unit="m").value_kind() == "quantity"
    assert Keyword("a", range="@en").value_kind() == "lang"
    assert Keyword("a", range="xsd:int").value_kind() == "literal"
    assert Keyword("a", propertyType="data").value_kind() == "literal"
    assert (
        Keyword("a", range="xsd:int", propertyType="annotation").value_kind()
        == "literal"
    )


# ----------------------------------------------------------------------
# Processing of cells
# ----------------------------------------------------------------------
KB = "https://example.com/kb/"
ONTO = "https://example.com/onto#"
AVAIL = "http://data.europa.eu/r5r/availability/"


def test_process_example(profile):
    """Test processing the wooden box example from the issue."""
    assert profile.process("@id", "kb:wooden_box") == [f"{KB}wooden_box"]
    assert profile.process("@type", "onto:WoodenItem") == [f"{ONTO}WoodenItem"]
    assert profile.process("keyword", "wood;deposit box") == [
        Literal("wood", lang="en"),
        Literal("deposit box", lang="en"),
    ]
    [length] = profile.process("length", "0.25")
    assert length == QuantityValue(
        Literal("0.25", datatype=XSD.double),
        f"{EMMO}Metre",
        f"{EMMO}EMMO_cd2cd0de",  # resolved from the label
    )
    assert length.value.value == 0.25
    assert profile.process("creator", "kb:me") == [f"{KB}me"]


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
    # The whole cell is stripped before splitting
    hdr = Keyword("a", propertyType="data", sep=" ")
    assert hdr.process("  x  y ") == [Literal("x"), Literal("y")]


def test_process_default(profile):
    """Test default values."""
    assert profile.process("availability", "") == [f"{AVAIL}STABLE"]
    assert profile.process("availability", None) == [f"{AVAIL}STABLE"]
    assert profile.process("availability", "  ") == [f"{AVAIL}STABLE"]
    assert profile.process("availability", "avail:EXPERIMENTAL") == [
        f"{AVAIL}EXPERIMENTAL"
    ]
    # A mandatory header with a default never fails
    hdr = Keyword(
        "a", conformance="mandatory", default=" x ", propertyType="data"
    )
    assert hdr.process(None) == [Literal("x")]
    hdr = Keyword(
        "a",
        default=" x ",
        propertyType="data",
        strip=False,
    )
    assert hdr.process(None) == [Literal(" x ")]


def test_process_conformance(profile):
    """Test missing values for mandatory and recommended headers."""
    with pytest.raises(ValidationError, match="missing value for mandatory"):
        profile.process("length", "")
    with pytest.raises(
        ValidationError, match=r"row 5, header 'creator.name\[1\]'"
    ):
        profile.process("creator.name[1]", None, row=5)
    with pytest.warns(ValidationWarning, match="missing value for recommend"):
        assert profile.process("@type", "") == []
    assert profile.process("keyword[conformance=recommended]", "a") == [
        Literal("a", lang="en")
    ]
    with pytest.warns(ValidationWarning):
        profile.process("keyword[conformance=recommended]", "")


def test_process_iri(profile):
    """Test CURIE expansion and IRI templates."""
    # Full IRIs are kept
    for iri in (
        "https://example.com/x",
        "urn:example:x",
        "mailto:me@example.com",
        "_:b1",
    ):
        assert profile.process("creator", iri) == [iri]
    with pytest.raises(ValidationError, match="undefined prefix 'xx'"):
        profile.process("creator", "xx:me")
    with pytest.raises(ValidationError, match="neither an IRI nor a CURIE"):
        profile.process("creator", "me")

    # The IRI template is applied to values that are not IRIs or
    # CURIEs with a known prefix
    hdr = Keyword("a", iri="https://example.com/{}")
    assert hdr.process("x") == ["https://example.com/x"]
    assert hdr.process("xx:y") == ["https://example.com/xx:y"]
    assert hdr.process("xsd:int") == [str(XSD.int)]
    assert hdr.process("https://other.org/x") == ["https://other.org/x"]
    assert profile.process("@id[sep=;]", "kb:a; https://example.com/b") == [
        f"{KB}a",
        "https://example.com/b",
    ]

    # CURIEs in literal values are not expanded
    assert profile.process("name", "kb:me") == [
        Literal("kb:me", datatype=XSD.string)
    ]


def test_process_checks(profile):
    """Test pattern, regex and choices."""
    orcid = "https://orcid.org/0000-0002-1825-009X"
    assert profile.process("orcid", "0000-0002-1825-009X") == [orcid]
    assert profile.process("orcid", orcid) == [orcid]
    with pytest.raises(ValidationError, match="does not match pattern"):
        profile.process("orcid", "0000-0002-1825-009Y")

    # Choices are compared after prefix expansion
    full = f"{AVAIL}STABLE"
    assert profile.process("availability", full) == [full]
    with pytest.raises(ValidationError, match="is not one of the choices"):
        profile.process("availability", "avail:OP_DATPRO")

    hdr = Keyword(
        "a", regex=r"[a-z]+", pattern="a*", sep=",", propertyType="data"
    )
    assert hdr.process("abc,ab") == [Literal("abc"), Literal("ab")]
    with pytest.raises(ValidationError) as excinfo:
        hdr.process("abc,Abc,b1")
    msg = str(excinfo.value)
    assert "value does not match regular expression '[a-z]+'" in msg
    assert "value does not match pattern 'a*'" in msg
    assert "(value: 'Abc')" in msg
    assert "(value: 'b1')" in msg

    # Choices without a profile use only the builtin prefixes
    hdr = Keyword("a", choices=["xsd:string"], propertyType="object")
    assert hdr.process(str(XSD.string)) == [str(XSD.string)]
    assert hdr.process("xsd:string") == [str(XSD.string)]

    # Choices of literals are not expanded
    hdr = Keyword("a", choices=["xsd:string"], range="xsd:string")
    assert hdr.process("xsd:string") == [
        Literal("xsd:string", datatype=XSD.string)
    ]
    with pytest.raises(ValidationError, match="is not one of the choices"):
        hdr.process(str(XSD.string))


def test_process_max_count(profile):
    """Test maxCount."""
    with pytest.raises(ValidationError, match=r"too many values \(2\)"):
        profile.process("availability[sep=;]", "avail:STABLE;avail:STABLE")
    hdr = Keyword("a", propertyType="data", sep=";", maxCount=2)
    assert hdr.process("x;y") == [Literal("x"), Literal("y")]
    with pytest.raises(ValidationError, match="maxCount is 2"):
        hdr.process("x;y;z")


def test_process_conversion(profile):
    """Test type conversion."""
    with pytest.raises(ValidationError, match="invalid value"):
        profile.process("length", "abc")
    hdr = Keyword("date", range="xsd:date")
    [date] = hdr.process(datetime.datetime(2026, 11, 28))
    assert date == Literal("2026-11-28", datatype=XSD.date)
    assert date.value == datetime.date(2026, 11, 28)
    assert Keyword("n", range="xsd:integer").process(3.0) == [
        Literal("3", datatype=XSD.integer)
    ]
    assert Keyword("b", range="xsd:boolean").process(True) == [
        Literal("true", datatype=XSD.boolean)
    ]
    assert Keyword("a", range="rdfs:Literal").process("x") == [Literal("x")]
    # Data property without range gives a plain literal
    assert Keyword("a", propertyType="data").process("x") == [Literal("x")]
    # Annotation property: a literal if range is a datatype or language,
    # otherwise an IRI
    assert Keyword("a", propertyType="annotation", range="xsd:string").process(
        "x"
    ) == [Literal("x", datatype=XSD.string)]
    assert Keyword("a", propertyType="annotation", range="@nb").process(
        "x"
    ) == [Literal("x", lang="nb")]
    [value] = Keyword(
        "a", propertyType="annotation", range="owl:Class"
    ).process("owl:Thing")
    assert value == "http://www.w3.org/2002/07/owl#Thing"
    assert not isinstance(value, Literal)
    assert Keyword("a", propertyType="annotation").process("owl:Thing") == [
        Literal("owl:Thing")
    ]
    # Unit gives xsd:double
    [q] = Keyword("a", unit="kg").process("2")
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
        "'https://orcid.org/####-####-####-###[0-9X]' "
        "(value: 'https://orcid.org/x')",
    ]
    with pytest.raises(ValidationError):
        report.raise_for_errors()
    assert ValidationReport().ok
    ValidationReport().raise_for_errors()


def test_profile_metadata(monkeypatch):
    """Test keys in profile_metadata."""
    assert Profile().emmo_version == "registry"
    assert Profile(
        profile_metadata={"emmoVersion": "triplestore"}
    ).emmo_version == ("triplestore")
    assert (
        Profile(profile_metadata={"emmoVersion": "1.1.0"}).emmo_version
        == "1.1.0"
    )
    assert Profile(
        profile_metadata={"emmoVersion": "1.0.0-beta7"}
    ).emmo_version == ("1.0.0-beta7")
    with pytest.warns(ProfileWarning, match="lookup .* is not implemented"):
        p = Profile(profile_metadata={"lookup": "TRUE"})
    assert p.lookup_enabled is True

    # The EMMO version is passed to Units
    import tripper.units.units

    calls = []
    monkeypatch.setattr(
        tripper.units.units,
        "Units",
        lambda **kw: calls.append(kw) or FakeUnits(),
    )
    Profile(profile_metadata={"emmoVersion": "1.0.3"})._get_units()
    Profile(profile_metadata={"emmoVersion": "registry"})._get_units()
    assert [c["emmo_version"] for c in calls] == ["1.0.3", None]


def test_excel_invalid_sheets(tmp_path):
    """Test errors in the profile_metadata and prefixes sheets."""
    openpyxl = pytest.importorskip("openpyxl")

    def save(sheet, rows):
        wb = openpyxl.Workbook()
        wb.active.title = "keywords"
        wb.active.append(["keyword"])
        ws = wb.create_sheet(sheet)
        for r in rows:
            ws.append(r)
        path = tmp_path / f"{sheet}.xlsx"
        wb.save(path)
        return path

    with pytest.raises(
        ProfileError, match="profile_metadata row 2: expected a key and a"
    ):
        Profile.load(
            save("profile_metadata", [["title", "x"], ["a", "b", "c"]])
        )
    with pytest.raises(
        ProfileError, match="profile_metadata row 1: expected a key and a"
    ):
        Profile.load(save("profile_metadata", [[None, "x"]]))
    with pytest.raises(ProfileError, match="prefixes row 2: both 'prefix'"):
        Profile.load(save("prefixes", [["prefix"], ["ex"]]))


def test_process_datetime_cells():
    """Test conversion of date and time cell values."""
    hdr = Keyword("t", range="xsd:dateTime")
    assert hdr.process(datetime.datetime(2026, 11, 28, 12, 30)) == [
        Literal("2026-11-28T12:30:00", datatype=XSD.dateTime)
    ]
    assert Keyword("d", range="xsd:date").process(
        datetime.date(2026, 11, 28)
    ) == [Literal("2026-11-28", datatype=XSD.date)]
    assert Keyword("t", range="xsd:time").process(datetime.time(12, 30)) == [
        Literal("12:30:00", datatype=XSD.time)
    ]
