"""Test the generators in tripper.datadoc.generate.

The Markdown and HTML snapshots are stored in
tests/input/profiles/snapshots/.  To update them after an intended
change, run the tests with the environment variable
TRIPPER_UPDATE_SNAPSHOTS=1 and review the diff.
"""

import json
import os
import warnings

import pytest

pytest.importorskip("pyld")  # needed by tripper.datadoc
pytest.importorskip("rdflib")

import rdflib
from dataset_paths import indir

from tripper import Triplestore
from tripper.datadoc import store
from tripper.datadoc.errors import ProfileWarning
from tripper.datadoc.generate import (
    generate_context,
    generate_csv_template,
    generate_html,
    generate_markdown,
    generate_r2rml,
    generate_shacl,
    generate_template,
)
from tripper.datadoc.generate.shacl import _xsd_regex
from tripper.datadoc.pattern import pattern_to_regex
from tripper.datadoc.profile import Profile, ValidationReport

PROFILE = indir / "profiles" / "wooden_box.json"
SNAPSHOTS = indir / "profiles" / "snapshots"
EMMO = "https://w3id.org/emmo#"
HAS_PROPERTY = f"{EMMO}EMMO_e1097637_70d2_4895_973f_2396f04fa204"
LENGTH = f"{EMMO}EMMO_cd2cd0de_e0cc_4ef1_b27e_2e88db027bac"
DATA_VALUE = f"{EMMO}EMMO_b6292331_94af_4f00_976b_ea55960c2f1c"
HAS_MEASUREMENT_UNIT = f"{EMMO}EMMO_bed1d005_b04e_4a90_94cf_02bc678a8569"
SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")
RR = rdflib.Namespace("http://www.w3.org/ns/r2rml#")
KB = rdflib.Namespace("https://example.com/kb/")
DCAT = rdflib.Namespace("http://www.w3.org/ns/dcat#")
DCTERMS = rdflib.Namespace("http://purl.org/dc/terms/")
FOAF = rdflib.Namespace("http://xmlns.com/foaf/0.1/")

HEADERS = ["@id", "@type", "keyword", "length", "creator.name"]
ROWS = [["kb:wooden_box", "onto:WoodenItem", "wood;deposit box", "0.25", "Me"]]


@pytest.fixture
def profile():
    """The wooden box profile, without unit resolution."""
    return Profile.load(PROFILE, units=False)


@pytest.fixture(scope="module")
def unit_profile():
    """The wooden box profile, with unit resolution (loads EMMO)."""
    pytest.importorskip("pint")
    return Profile.load(PROFILE)


def graph(ts):
    """Return the content of triplestore `ts` as a rdflib graph."""
    return rdflib.Graph().parse(data=ts.serialize(), format="turtle")


def check_snapshot(name, content):
    """Compare `content` with the snapshot file `name`."""
    path = SNAPSHOTS / name
    if os.environ.get("TRIPPER_UPDATE_SNAPSHOTS"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    assert content == path.read_text(encoding="utf-8")


# ----------------------------------------------------------------------
# Markdown and HTML
# ----------------------------------------------------------------------
def test_markdown_snapshot(profile):
    """Test the Markdown documentation against a snapshot."""
    md = generate_markdown(profile, html_link="wooden_box.html")
    check_snapshot("wooden_box.md", md)


def test_html_snapshot(profile):
    """Test the HTML documentation against a snapshot."""
    check_snapshot("wooden_box.html", generate_html(profile))


def test_markdown_escaping():
    """Pipes and HTML in field values don't break the Markdown tables."""
    profile = Profile(
        [
            {"keyword": "@id"},
            {
                "keyword": "file",
                "description": "A <data> file",
                "mapsTo": "dcat:downloadURL",
                "propertyType": "data",
                "pattern": "*.(csv|xlsx)",
            },
        ],
        prefixes={"dcat": str(DCAT)},
        units=False,
    )
    md = generate_markdown(profile)
    assert "<code>*.(csv&#124;xlsx)</code>" in md
    assert "A &lt;data&gt; file |" in md
    assert "one table" not in md  # no html_link
    for line in md.splitlines():
        if line.startswith("|"):
            assert "|xlsx" not in line

    page = generate_html(profile)
    assert page.startswith("<!DOCTYPE html>")
    assert '<tr id="keyword-file" class="optional">' in page
    assert "<code>*.(csv&#124;xlsx)</code>" in page


def test_anchors_are_unique():
    """Headers that give the same slug get unique anchors."""
    profile = Profile(
        [
            {"keyword": "@id"},
            {"keyword": "a_b", "mapsTo": "ex:x"},
            {"keyword": "a-b", "mapsTo": "ex:y"},
        ],
        prefixes={"ex": "http://example.com/"},
        units=False,
    )
    md = generate_markdown(profile)
    assert '<a id="keyword-a-b"></a>' in md
    assert '<a id="keyword-a-b-1"></a>' in md


# ----------------------------------------------------------------------
# Excel template
# ----------------------------------------------------------------------
def test_template(profile, tmp_path):
    """Read back the Excel template with openpyxl."""
    from openpyxl import load_workbook

    path = tmp_path / "template.xlsx"
    generate_template(profile, path)
    wb = load_workbook(path)
    assert wb.sheetnames == ["data"]
    ws = wb["data"]
    headers = [c.value for c in ws[1]]
    assert headers == list(profile.keywords)
    assert ws.max_row == 1  # no data rows

    cells = dict(zip(headers, ws[1]))
    assert cells["length"].comment.text == "Measured length in metre."
    assert cells["keyword"].comment is None
    assert cells["length"].font.bold
    assert cells["length"].fill.fgColor.rgb.endswith("F4B6B6")
    assert cells["@type"].fill.fgColor.rgb.endswith("FFE699")
    assert not cells["keyword"].font.bold
    assert cells["keyword"].fill.fill_type is None

    validations = ws.data_validations.dataValidation
    assert len(validations) == 1
    dv = validations[0]
    assert dv.formula1 == '"avail:STABLE,avail:EXPERIMENTAL"'
    col = cells["availability"].column_letter
    assert str(dv.sqref) == f"{col}2:{col}1001"
    assert dv.showErrorMessage


def test_template_options(tmp_path):
    """Test selected headers and fields, long choices and multivalued
    headers."""
    from openpyxl import load_workbook

    choices = [f"value number {i}" for i in range(30)]
    profile = Profile(
        [
            {"keyword": "@id"},
            {
                "keyword": "keyword",
                "description": "A keyword.",
                "usageNote": "Use lower case.",
                "mapsTo": "ex:keyword",
                "propertyType": "data",
                "choices": choices,
                "sep": ";",
            },
            {"keyword": "title", "mapsTo": "ex:title", "propertyType": "data"},
        ],
        prefixes={"ex": "http://example.com/"},
        units=False,
    )
    path = tmp_path / "template.xlsx"
    generate_template(
        profile,
        path,
        headers=["keyword[sep=|]"],
        fields=["description", "usageNote"],
        rows=10,
    )
    wb = load_workbook(path)
    assert wb.sheetnames == ["data", "choices"]
    assert wb["choices"].sheet_state == "hidden"
    assert [c.value for c in wb["choices"]["A"]] == [
        "keyword[sep=|]"
    ] + choices

    ws = wb["data"]
    assert [c.value for c in ws[1]] == ["@id", "keyword[sep=|]"]
    assert ws["B1"].comment.text == (
        "description: A keyword.\nusageNote: Use lower case."
    )
    (dv,) = ws.data_validations.dataValidation
    assert dv.formula1 == "choices!$A$2:$A$31"
    assert str(dv.sqref) == "B2:B11"
    assert not dv.showErrorMessage  # several choices may be combined

    with pytest.raises(ValueError, match="unknown fields: xxx"):
        generate_template(profile, fields=["xxx"])


def test_generate_csv_template():
    """CSV template for a profile without structure."""
    profile = Profile(
        [
            {"keyword": "title", "mapsTo": "ex:title", "range": "@en"},
            {
                "keyword": "keyword",
                "mapsTo": "ex:keyword",
                "range": "@en",
                "sep": ";",
            },
        ],
        prefixes={"ex": "http://example.com/"},
    )

    # All keywords, with `@id` first
    assert generate_csv_template(profile) == {"data": "@id,title,keyword\n"}

    # Selected headers, name and delimiter
    templates = generate_csv_template(
        profile, headers=["keyword[sep=|]"], name="boxes", delimiter=";"
    )
    assert templates == {"boxes": "@id;keyword[sep=|]\n"}

    with pytest.raises(ValueError, match="profile has no structure"):
        generate_csv_template(profile, nodes=["boxes"])


def test_template_include_profile(profile, tmp_path):
    """A template with the profile sheets can be read with TableDoc."""
    pytest.importorskip("tablestack")
    from openpyxl import load_workbook

    from tripper.datadoc import TableDoc

    path = tmp_path / "template.xlsx"
    wb = generate_template(
        profile, headers=HEADERS, include_profile=True, sheet="boxes"
    )
    assert wb.sheetnames == [
        "boxes",
        "profile_metadata",
        "prefixes",
        "keywords",
    ]
    ws = wb["boxes"]
    for row in ROWS:
        ws.append(row)
    wb.save(path)

    assert Profile.from_excel(path).asdict() == profile.asdict()
    td = TableDoc.parse_excel(path)
    assert td.headers == HEADERS
    assert td.data == ROWS
    assert td.profile.asdict() == profile.asdict()
    assert load_workbook(path).sheetnames[0] == "boxes"


# ----------------------------------------------------------------------
# JSON-LD context
# ----------------------------------------------------------------------
def test_context_roundtrip(unit_profile, tmp_path):
    """The generated context gives the same RDF as the profile."""
    from tripper.datadoc import Context

    path = tmp_path / "context.json"
    path.write_text(generate_context(unit_profile), encoding="utf-8")
    ctx = json.loads(path.read_text(encoding="utf-8"))
    assert list(ctx) == ["@context"]
    assert ctx["@context"] == unit_profile.get_context()

    # Load with tripper
    context = Context(context=ctx["@context"])
    assert context.expand("keyword") == str(DCAT.keyword)
    assert context.expand("length") == HAS_PROPERTY

    # Expand a JSON-LD document generated from a table with the context
    dicts = unit_profile.table_to_dicts(HEADERS, ROWS)
    doc = {"@context": ctx["@context"], "@graph": dicts}
    g = rdflib.Graph().parse(data=json.dumps(doc), format="json-ld")
    box = KB.wooden_box
    assert set(g.objects(box, DCAT.keyword)) == {
        rdflib.Literal("wood", lang="en"),
        rdflib.Literal("deposit box", lang="en"),
    }
    (creator,) = g.objects(box, DCTERMS.creator)
    assert g.value(creator, FOAF.name) == rdflib.Literal(
        "Me", datatype=rdflib.XSD.string
    )
    (length,) = g.objects(box, rdflib.URIRef(HAS_PROPERTY))
    assert (length, rdflib.RDF.type, rdflib.URIRef(LENGTH)) in g
    assert g.value(length, rdflib.URIRef(DATA_VALUE)).toPython() == 0.25

    # Same triples as stored via the profile
    ts = Triplestore("rdflib")
    store(ts, dicts, context=context)
    stored = graph(ts)
    for triple in g:
        if not any(isinstance(t, rdflib.BNode) for t in triple):
            assert triple in stored


# ----------------------------------------------------------------------
# SHACL
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "pattern,regex",
    [
        ("####-##-##", "([0-9][0-9][0-9][0-9]\\-[0-9][0-9]\\-[0-9][0-9])"),
        ("*.(csv|xlsx)", "(.*\\.(csv|xlsx))"),
        ("*\\@*.*", "(.*@.*\\..*)"),
        ("a#[]x]", "(a[0-9][\\]x])"),
    ],
)
def test_xsd_regex(pattern, regex):
    """Patterns are converted to XPath regular expressions."""
    assert _xsd_regex(pattern_to_regex(pattern)) == regex


def test_xsd_regex_sets():
    """Groups inside character sets are left unchanged."""
    assert _xsd_regex("[(?:]x(?:y)") == "[(?:]x(y)"
    assert _xsd_regex("[^]]") == "[^]]"


def test_shacl_structure(unit_profile):
    """Test the generated shapes."""
    g = graph(generate_shacl(unit_profile, target_classes=["onto:WoodenItem"]))
    (shape,) = g.subjects(rdflib.RDF.type, SH.NodeShape)
    assert shape == rdflib.URIRef(
        "https://example.com/profiles/wooden_box#shape"
    )
    assert g.value(shape, SH.targetClass) == rdflib.URIRef(
        "https://example.com/onto#WoodenItem"
    )

    def shapes(name):
        return [
            ps
            for ps in g.objects(None, SH.property)
            if g.value(ps, SH.name) == rdflib.Literal(name)
        ]

    (length,) = shapes("length")
    assert g.value(length, SH.path) == rdflib.URIRef(HAS_PROPERTY)
    assert g.value(length, SH["class"]) == rdflib.URIRef(LENGTH)
    assert g.value(length, SH.minCount).toPython() == 1

    # recommended: an extra shape with severity warning
    main, warning = sorted(
        shapes("@type"), key=lambda s: g.value(s, SH.severity) is not None
    )
    assert g.value(main, SH.minCount) is None
    assert g.value(warning, SH.minCount).toPython() == 1
    assert g.value(warning, SH.severity) == SH.Warning

    (keyword,) = shapes("keyword")
    assert g.value(keyword, SH.datatype) == rdflib.RDF.langString
    langs = rdflib.collection.Collection(g, g.value(keyword, SH.languageIn))
    assert list(langs) == [rdflib.Literal("en")]

    (availability,) = shapes("availability")
    assert g.value(availability, SH.maxCount).toPython() == 1
    choices = rdflib.collection.Collection(g, g.value(availability, SH["in"]))
    assert len(list(choices)) == 2

    (orcid,) = shapes("orcid")
    assert str(g.value(orcid, SH.pattern)).startswith("^(https://orcid\\.org/")

    # Nested header in a node shape for the creator
    (creator,) = shapes("creator")
    node = g.value(creator, SH.node)
    (name,) = g.objects(node, SH.property)
    assert g.value(name, SH.name) == rdflib.Literal("creator.name")
    assert g.value(name, SH.minCount).toPython() == 1


def test_shacl_targets():
    """Target classes from @type and a warning if there are none."""
    profile = Profile(
        [
            {"keyword": "@id"},
            {
                "keyword": "@type",
                "default": "ex:A",
                "choices": ["ex:A", "ex:B"],
            },
            {"keyword": "cls", "mapsTo": "ex:p", "range": "owl:Class"},
            {
                "keyword": "both",
                "mapsTo": "ex:q",
                "propertyType": "data",
                "pattern": "##",
                "regex": "1.",
                "inverse": False,
            },
        ],
        prefixes={"ex": "http://example.com/"},
        units=False,
    )
    g = graph(generate_shacl(profile))
    (shape,) = g.subjects(rdflib.RDF.type, SH.NodeShape)
    assert isinstance(shape, rdflib.BNode)  # no iri in profile_metadata
    assert set(g.objects(shape, SH.targetClass)) == {
        rdflib.URIRef("http://example.com/A"),
        rdflib.URIRef("http://example.com/B"),
    }
    names = {str(g.value(ps, SH.name)) for ps in g.objects(shape, SH.property)}
    assert "cls" not in names  # gives restrictions
    patterns = {str(p) for p in g.objects(None, SH.pattern)}
    assert patterns == {"^([0-9][0-9])$", "^(1.)$"}

    del profile.keywords["@type"]
    with pytest.warns(ProfileWarning, match="no target class"):
        generate_shacl(profile)


def test_shacl_inverse():
    """Inverse headers give an inverse path."""
    profile = Profile(
        [
            {"keyword": "@id"},
            {"keyword": "part", "mapsTo": "ex:hasPart", "inverse": True},
        ],
        prefixes={"ex": "http://example.com/"},
        units=False,
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ProfileWarning)
        g = graph(generate_shacl(profile))
    (ps,) = g.objects(None, SH.property)
    path = g.value(ps, SH.path)
    assert g.value(path, SH.inversePath) == rdflib.URIRef(
        "http://example.com/hasPart"
    )


def test_shacl_validation(unit_profile):
    """Validate generated RDF with pyshacl."""
    pyshacl = pytest.importorskip("pyshacl")
    shapes = graph(
        generate_shacl(unit_profile, target_classes=["onto:WoodenItem"])
    )

    def validate(headers, rows, extra=()):
        ts = Triplestore("rdflib")
        report = ValidationReport()  # don't raise on errors
        dicts = unit_profile.table_to_dicts(headers, rows, report=report)
        store(ts, dicts, context=unit_profile.get_context())
        g = graph(ts)
        for triple in extra:
            g.add(triple)
        conforms, results, _ = pyshacl.validate(g, shacl_graph=shapes)
        severities = set(results.objects(None, SH.resultSeverity))
        return conforms, severities

    assert validate(HEADERS, ROWS) == (True, set())

    # Missing mandatory length -> violation
    conforms, severities = validate(
        ["@id", "@type"], [["kb:box2", "onto:WoodenItem"]]
    )
    assert not conforms
    assert severities == {SH.Violation}

    # Invalid ORCID -> violation
    orcid = (KB.wooden_box, DCTERMS.identifier, rdflib.URIRef("http://x/1"))
    conforms, severities = validate(HEADERS, ROWS, extra=[orcid])
    assert not conforms
    assert severities == {SH.Violation}


# ----------------------------------------------------------------------
# R2RML
# ----------------------------------------------------------------------
def test_r2rml(unit_profile):
    """Structural test of the R2RML mapping."""
    with pytest.warns(ProfileWarning) as record:
        ts = generate_r2rml(unit_profile, "boxes", columns={"@id": "id"})
    # Loading the ontology for label lookup may emit unrelated warnings
    (warning,) = [w for w in record if w.category is ProfileWarning]
    assert "keyword (multivalued, `sep`)" in str(warning.message)
    assert "creator.name (nested header)" in str(warning.message)

    g = graph(ts)
    tmap = rdflib.URIRef("urn:tripper:r2rml:boxes")
    assert (tmap, rdflib.RDF.type, RR.TriplesMap) in g
    assert "keyword" in str(g.value(tmap, rdflib.RDFS.comment))
    table = g.value(tmap, RR.logicalTable)
    assert g.value(table, RR.tableName) == rdflib.Literal("boxes")
    subject = g.value(tmap, RR.subjectMap)
    assert g.value(subject, RR.column) == rdflib.Literal("id")

    def objmap(tm, predicate):
        for pom in g.objects(tm, RR.predicateObjectMap):
            if g.value(pom, RR.predicate) == rdflib.URIRef(predicate):
                return g.value(pom, RR.objectMap)
        raise AssertionError(f"no predicate-object map for {predicate}")

    orcid = objmap(tmap, DCTERMS.identifier)
    assert g.value(orcid, RR.template) == rdflib.Literal(
        "https://orcid.org/{orcid}"
    )
    assert g.value(orcid, RR.termType) == RR.IRI

    typemap = objmap(tmap, rdflib.RDF.type)
    assert g.value(typemap, RR.column) == rdflib.Literal('"@type"')

    name = objmap(tmap, FOAF.name)
    assert g.value(name, RR.datatype) == rdflib.XSD.string

    # Quantity node
    length = objmap(tmap, HAS_PROPERTY)
    template = rdflib.Literal("{id}/length/{length}")
    assert g.value(length, RR.template) == template
    assert g.value(length, RR.termType) == RR.BlankNode
    qmap = rdflib.URIRef("urn:tripper:r2rml:boxes/length")
    qsubject = g.value(qmap, RR.subjectMap)
    assert g.value(qsubject, RR.template) == template
    assert g.value(qsubject, RR["class"]) == rdflib.URIRef(LENGTH)
    value = objmap(qmap, DATA_VALUE)
    assert g.value(value, RR.column) == rdflib.Literal("length")
    assert g.value(value, RR.datatype) == rdflib.XSD.double
    unit = objmap(qmap, HAS_MEASUREMENT_UNIT)
    assert g.value(unit, RR.constant) == rdflib.URIRef(f"{EMMO}Metre")


def test_r2rml_templates():
    """Subject template, class from @type and old EMMO versions."""
    pytest.importorskip("pint")
    profile = Profile(
        [
            {"keyword": "@id", "iri": "https://example.com/{x}/{}"},
            {"keyword": "@type", "default": "ex:Box"},
            {"keyword": "title", "mapsTo": "ex:title", "range": "@en"},
            {"keyword": "part", "mapsTo": "ex:hasPart", "inverse": True},
            {"keyword": "mass", "mapsTo": "ex:mass", "unit": "kg"},
        ],
        prefixes={"ex": "http://example.com/"},
        profile_metadata={"emmoVersion": "1.0.0"},
    )
    with pytest.warns(ProfileWarning, match=r"part \(inverse\)"):
        g = graph(generate_r2rml(profile, "my boxes", base="http://ex.org/"))
    tmap = rdflib.URIRef("http://ex.org/my%20boxes")
    assert g.value(g.value(tmap, RR.logicalTable), RR.tableName) == (
        rdflib.Literal('"my boxes"')
    )
    subject = g.value(tmap, RR.subjectMap)
    assert g.value(subject, RR.template) == rdflib.Literal(
        'https://example.com/\\{x\\}/{"@id"}'
    )
    assert g.value(subject, RR["class"]) == rdflib.URIRef(
        "http://example.com/Box"
    )
    (title,) = [
        g.value(pom, RR.objectMap)
        for pom in g.objects(tmap, RR.predicateObjectMap)
        if g.value(pom, RR.predicate)
        == rdflib.URIRef("http://example.com/title")
    ]
    assert g.value(title, RR.language) == rdflib.Literal("en")

    # Before EMMO 1.0.4, the number is a nested numerical node
    numerical = rdflib.URIRef("http://ex.org/my%20boxes/mass/1")
    assert (numerical, rdflib.RDF.type, RR.TriplesMap) in g
    template = str(g.value(g.value(numerical, RR.subjectMap), RR.template))
    assert template == '{"@id"}/mass/{mass}/1'


# ----------------------------------------------------------------------
# Coverage of less common paths
# ----------------------------------------------------------------------
def test_shacl_choices():
    """Test sh:in for language-tagged, typed and plain literals."""
    from rdflib.collection import Collection

    profile = Profile(
        [
            {"keyword": "@type", "default": "ex:A"},
            {
                "keyword": "lang",
                "mapsTo": "ex:lang",
                "range": "@en",
                "choices": ["red", "blue"],
            },
            {
                "keyword": "num",
                "mapsTo": "ex:num",
                "range": "xsd:integer",
                "choices": ["1", "2"],
            },
            {
                "keyword": "plain",
                "mapsTo": "ex:plain",
                "propertyType": "data",
                "choices": ["x"],
            },
        ],
        prefixes={"ex": "http://example.com/"},
        units=False,
    )
    g = graph(generate_shacl(profile))
    choices = {}
    for ps in g.subjects(SH.name, None):
        lst = g.value(ps, SH["in"])
        if lst is not None:
            choices[str(g.value(ps, SH.name))] = list(Collection(g, lst))

    # Each kind of literal keeps its language or datatype
    assert choices["lang"] == [
        rdflib.Literal("red", lang="en"),
        rdflib.Literal("blue", lang="en"),
    ]
    assert choices["num"] == [
        rdflib.Literal("1", datatype=rdflib.XSD.integer),
        rdflib.Literal("2", datatype=rdflib.XSD.integer),
    ]
    assert choices["plain"] == [rdflib.Literal("x")]


def test_r2rml_unsupported():
    """Test that unsupported headers are reported."""
    profile = Profile(
        [
            {"keyword": "@id"},
            {"keyword": "nomap"},
            {
                "keyword": "kw",
                "mapsTo": "ex:kw",
                "propertyType": "data",
                "sep": ";",
            },
            {"keyword": "part", "mapsTo": "ex:hasPart", "inverse": True},
            {"keyword": "cls", "mapsTo": "ex:cls", "range": "owl:Class"},
            {"keyword": "len", "mapsTo": "ex:len", "unit": "furlong"},
        ],
        prefixes={"ex": "http://example.com/"},
        units=False,
    )
    with pytest.warns(ProfileWarning) as record:
        g = graph(generate_r2rml(profile, "boxes"))

    # All unsupported headers are listed in the warning and the comment
    msg = str(record[0].message)
    for expected in [
        "nomap (no mapsTo)",
        "kw (multivalued, `sep`)",
        "part (inverse)",
        "cls (range owl:Class)",
        "len (unknown unit 'furlong')",
    ]:
        assert expected in msg
    comment = str(next(g.objects(None, rdflib.RDFS.comment)))
    assert "len (unknown unit 'furlong')" in comment


def test_template_include_profile_with_choices():
    """Test that the choices sheet is kept last with include_profile."""
    pytest.importorskip("openpyxl")
    choices = [f"value number {i}" for i in range(30)]  # too long for inline
    profile = Profile(
        [
            {"keyword": "@id"},
            {
                "keyword": "colour",
                "mapsTo": "ex:colour",
                "propertyType": "data",
                "choices": choices,
            },
        ],
        prefixes={"ex": "http://example.com/"},
        units=False,
    )
    wb = generate_template(profile, include_profile=True)
    assert wb.sheetnames == [
        "data",
        "profile_metadata",
        "prefixes",
        "keywords",
        "choices",
    ]
