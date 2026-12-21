"""Test RDF generation from documentation tables with a profile."""

import tempfile
from pathlib import Path

import pytest

pytest.importorskip("pyld")  # needed by tripper.datadoc
pytest.importorskip("pint")  # needed for quantities
pytest.importorskip("rdflib")

import rdflib
from dataset_paths import indir

from tripper import Triplestore
from tripper.datadoc import TableDoc
from tripper.datadoc.errors import ProfileError, ValidationError
from tripper.datadoc.profile import Keyword, Profile, QuantityValue
from tripper.literal import Literal
from tripper.namespace import OWL, SKOS, XSD

PROFILE = indir / "profiles" / "wooden_box.json"
EXAMPLES = Path(__file__).resolve().parents[2] / "docs" / "examples"
EMMO = "https://w3id.org/emmo#"
DATA_VALUE = f"{EMMO}EMMO_b6292331_94af_4f00_976b_ea55960c2f1c"
HAS_MEASUREMENT_UNIT = f"{EMMO}EMMO_bed1d005_b04e_4a90_94cf_02bc678a8569"
HAS_NUMERICAL_PART = f"{EMMO}EMMO_8ef3cd6d_ae58_4a8d_9fc0_ad8f49015cd0"
HAS_REFERENCE_PART = f"{EMMO}EMMO_eeb06032_dd4f_476e_9da6_aa24302b7588"
NUMERICAL = f"{EMMO}EMMO_4ce76d7f_03f8_45b6_9003_90052a79bfaa"
NUMBER_VALUE = f"{EMMO}EMMO_faf79f53_749d_40b2_807c_d34244c192f4"
HAS_PROPERTY = f"{EMMO}EMMO_e1097637_70d2_4895_973f_2396f04fa204"
LENGTH = f"{EMMO}EMMO_cd2cd0de_e0cc_4ef1_b27e_2e88db027bac"
UNIT_ONE = f"{EMMO}EMMO_5ebd5e01_0ed3_49a2_a30d_cd05cbe72978"

PREFIXES = """
@prefix kb: <https://example.com/kb/> .
@prefix onto: <https://example.com/onto#> .
@prefix ex: <http://example.com/> .
@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix emmo: <https://w3id.org/emmo#> .
@prefix foaf: <http://xmlns.com/foaf/0.1/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix avail: <http://data.europa.eu/r5r/availability/> .
"""


def graph(ts):
    """Return the content of triplestore `ts` as a rdflib graph."""
    return rdflib.Graph().parse(data=ts.serialize(), format="turtle")


def assert_isomorphic(ts, turtle):
    """Assert that the content of `ts` is isomorphic to `turtle`."""
    from rdflib.compare import graph_diff, isomorphic, to_isomorphic

    expected = rdflib.Graph().parse(data=PREFIXES + turtle, format="turtle")
    got = graph(ts)
    if not isomorphic(got, expected):
        _, only_got, only_expected = graph_diff(
            to_isomorphic(got), to_isomorphic(expected)
        )
        raise AssertionError(
            "Graphs differ.\n\nOnly in result:\n"
            + only_got.serialize(format="nt")
            + "\nOnly in expected:\n"
            + only_expected.serialize(format="nt")
        )


def save(profile, headers, rows, ts=None, **kwargs):
    """Save a table with `profile` and return the triplestore."""
    if ts is None:
        ts = Triplestore("rdflib")
    td = TableDoc(headers=headers, data=rows, profile=profile, **kwargs)
    td.save(ts)
    return ts


# ----------------------------------------------------------------------
# Context and restrictions
# ----------------------------------------------------------------------
def test_get_context():
    """Test Profile.get_context()."""
    p = Profile.load(PROFILE, units=False)
    ctx = p.get_context()
    assert ctx["dcat"] == "http://www.w3.org/ns/dcat#"
    assert "@id" not in ctx
    assert ctx["keyword"] == {
        "@id": "http://www.w3.org/ns/dcat#keyword",
        "@language": "en",
    }
    assert ctx["length"] == {"@id": f"{EMMO}hasProperty", "@type": "@id"}

    # With units, EMMO labels are resolved
    p = Profile.load(PROFILE)
    assert p.get_context()["length"] == {"@id": HAS_PROPERTY, "@type": "@id"}
    assert ctx["creator"] == {
        "@id": "http://purl.org/dc/terms/creator",
        "@type": "@id",
    }
    assert ctx["creator.name"] == {
        "@id": "http://xmlns.com/foaf/0.1/name",
        "@type": str(XSD.string),
    }

    p = Profile(
        prefixes={"ex": "http://example.com/"},
        keywords=[
            {"keyword": "a", "mapsTo": "ex:a", "inverse": True},
            {"keyword": "b", "mapsTo": "ex:b", "propertyType": "data"},
            {"keyword": "c", "mapsTo": "ex:c", "range": "rdfs:Literal"},
            {"keyword": "d", "mapsTo": "ex:d", "range": "rdf:langString"},
            {"keyword": "e"},  # no mapsTo
        ],
        units=False,
    )
    assert p.get_context() == {
        "ex": "http://example.com/",
        "a": {"@reverse": "http://example.com/a", "@type": "@id"},
        "b": {"@id": "http://example.com/b"},
        "c": {"@id": "http://example.com/c"},
        "d": {"@id": "http://example.com/d"},
    }


def test_get_restrictions():
    """Test Profile.get_restrictions()."""
    p = Profile(
        prefixes={"ex": "http://example.com/"},
        keywords=[
            {"keyword": "a", "mapsTo": "ex:a", "range": "owl:Class"},
            {
                "keyword": "b",
                "mapsTo": "ex:b",
                "range": "owl:Class",
                "restrictionType": "only",
            },
            {
                "keyword": "c",
                "mapsTo": "ex:c",
                "range": "owl:Class",
                "restrictionType": "3",
            },
            {
                "keyword": "d",
                "mapsTo": "ex:d",
                "range": "owl:Class",
                "restrictionType": "min  2",
            },
            {
                "keyword": "e",
                "mapsTo": "ex:e",
                "range": "owl:Class",
                "propertyType": "annotation",
            },
            {"keyword": "f", "mapsTo": "ex:f", "range": "ex:Thing"},
        ],
        units=False,
    )
    assert p.get_restrictions() == {
        "*": {
            "http://example.com/a": "some",
            "http://example.com/b": "only",
            "http://example.com/c": "exactly 3",
            "http://example.com/d": "min 2",
        }
    }
    assert Profile(units=False).get_restrictions() == {}


# ----------------------------------------------------------------------
# Quantities
# ----------------------------------------------------------------------
def test_quantity_node():
    """Test Profile.quantity_node() for different EMMO versions."""
    p = Profile(units=False)
    qv = QuantityValue(
        Literal("0.25", datatype=XSD.double), f"{EMMO}Metre", f"{EMMO}Length"
    )
    assert p.quantity_node(qv, "1.1.0") == {
        "@type": f"{EMMO}Length",
        DATA_VALUE: 0.25,
        HAS_MEASUREMENT_UNIT: {"@id": f"{EMMO}Metre"},
    }
    assert p.quantity_node(qv, "1.0.3") == {
        "@type": f"{EMMO}Length",
        HAS_NUMERICAL_PART: {"@type": NUMERICAL, NUMBER_VALUE: 0.25},
        HAS_REFERENCE_PART: {"@id": f"{EMMO}Metre"},
    }
    # Dimensionless, without range.  Without units, the type defaults to
    # emmo:PhysicalQuantity
    qv = QuantityValue(Literal("2", datatype=XSD.double), "1")
    assert p.quantity_node(qv, "1.1.0") == {
        "@type": f"{EMMO}EMMO_02c0621e_a527_4790_8a0f_2bb51973c819",
        DATA_VALUE: 2.0,
        HAS_MEASUREMENT_UNIT: {"@id": UNIT_ONE},
    }
    assert p.quantity_node(qv, "1.0.3")[HAS_REFERENCE_PART] == {
        "@id": UNIT_ONE
    }


def test_dimensionless():
    """Test dimensionless quantities."""
    from tripper.units import get_ureg

    p = Profile(
        prefixes={"emmo": EMMO, "kb": "https://example.com/kb/"},
        keywords=[
            {"keyword": "n", "mapsTo": "emmo:hasProperty", "unit": "1"},
            {"keyword": "m", "mapsTo": "emmo:hasProperty", "unit": "-"},
            {
                "keyword": "f",
                "mapsTo": "emmo:hasProperty",
                "range": "emmo:VolumeFraction",
                "unit": "emmo:UnitOne",
            },
        ],
    )
    p.validate()
    assert p.resolve_unit("emmo:UnitOne") == "1"
    assert p.resolve_unit(UNIT_ONE) == "1"

    # Without range, the type is emmo:ISQDimensionlessQuantity
    [q] = p.process("n", "1.5")
    node = p.quantity_node(q, "1.1.0")
    assert node["@type"] == p.resolve_iri("emmo:ISQDimensionlessQuantity")
    assert node["@type"].startswith(f"{EMMO}EMMO_")
    assert node[HAS_MEASUREMENT_UNIT] == {"@id": UNIT_ONE}
    [q] = p.process("f", "0.3")
    assert p.quantity_node(q, "1.1.0")["@type"] == p.resolve_iri(
        "emmo:VolumeFraction"
    )

    # Roundtrip via the triplestore
    ts = save(p, ["@id", "n"], [["kb:a", "1.5"]])
    qnode = ts.value("https://example.com/kb/a", HAS_PROPERTY)
    q = get_ureg().load_quantity(ts, qnode)
    assert q.m == 1.5
    assert str(q.u) == "dimensionless"


def test_resolve_emmo_version():
    """Test Profile.resolve_emmo_version()."""
    assert Profile(
        profile_metadata={"emmoVersion": "1.0.3"}
    ).resolve_emmo_version() == ("1.0.3")
    p = Profile(profile_metadata={"emmoVersion": "triplestore"})
    with pytest.raises(ProfileError, match="no triplestore is given"):
        p.resolve_emmo_version()
    ts = Triplestore("rdflib")
    ts.add(
        (
            "https://w3id.org/emmo",
            OWL.versionIRI,
            "https://w3id.org/emmo/1.0.2",
        )
    )
    assert p.resolve_emmo_version(ts) == "1.0.2"


# ----------------------------------------------------------------------
# Documentation tables
# ----------------------------------------------------------------------
def test_wooden_box():
    """Test the wooden box example from the issue, end to end."""
    ts = save(
        PROFILE,
        ["@id", "@type", "keyword", "length", "creator"],
        [
            [
                "kb:wooden_box",
                "onto:WoodenItem",
                "wood;deposit box",
                "0.25",
                "kb:me",
            ]
        ],
    )
    assert_isomorphic(
        ts,
        f"""
        kb:wooden_box a onto:WoodenItem ;
            dcat:keyword "wood"@en , "deposit box"@en ;
            emmo:EMMO_e1097637_70d2_4895_973f_2396f04fa204 [
                a emmo:EMMO_cd2cd0de_e0cc_4ef1_b27e_2e88db027bac ;
                <{HAS_MEASUREMENT_UNIT}> emmo:Metre ;
                <{DATA_VALUE}> "0.25"^^xsd:double
            ] ;
            dcterms:creator kb:me ;
            dcat:availability avail:STABLE .
        """,
    )


def test_bracket_options_and_iri_headers():
    """Test bracket options, IRI headers and rows without type."""
    ts = save(
        PROFILE,
        [
            "@id",
            "keyword[sep=|]",
            "length[unit=mm]",
            "dcterms:title",
            "http://purl.org/dc/terms/description",
        ],
        [["kb:box", "a;b|c", "250", "Box", "A box."]],
    )
    assert_isomorphic(
        ts,
        f"""
        kb:box a owl:NamedIndividual ;
            dcat:keyword "a;b"@en , "c"@en ;
            emmo:EMMO_e1097637_70d2_4895_973f_2396f04fa204 [
                a emmo:EMMO_cd2cd0de_e0cc_4ef1_b27e_2e88db027bac ;
                <{HAS_MEASUREMENT_UNIT}> emmo:MilliMetre ;
                <{DATA_VALUE}> "250"^^xsd:double
            ] ;
            dcterms:title "Box" ;
            dcterms:description "A box." ;
            dcat:availability avail:STABLE .
        """,
    )


def test_nested_headers():
    """Test nested headers with labels and sep."""
    profile = Profile.load(PROFILE)
    ts = save(
        profile,
        [
            "@id",
            "length",
            "creator[a].name",
            "creator[a].@id",
            "creator[b].name[sep=;]",
            "creator",
        ],
        [
            ["kb:box1", "1", "Ann", "kb:ann", "Bob;Robert", "kb:me"],
            ["kb:box2", "2", "", "", "", ""],
        ],
    )
    assert_isomorphic(
        ts,
        f"""
        kb:box1 a owl:NamedIndividual ;
            emmo:EMMO_e1097637_70d2_4895_973f_2396f04fa204 [
                a emmo:EMMO_cd2cd0de_e0cc_4ef1_b27e_2e88db027bac ;
                <{HAS_MEASUREMENT_UNIT}> emmo:Metre ;
                <{DATA_VALUE}> "1"^^xsd:double
            ] ;
            dcterms:creator kb:ann, kb:me, [
                a foaf:Agent ;
                foaf:name "Bob"^^xsd:string, "Robert"^^xsd:string
            ] ;
            dcat:availability avail:STABLE .

        kb:ann a foaf:Agent ;
            foaf:name "Ann"^^xsd:string .

        kb:box2 a owl:NamedIndividual ;
            emmo:EMMO_e1097637_70d2_4895_973f_2396f04fa204 [
                a emmo:EMMO_cd2cd0de_e0cc_4ef1_b27e_2e88db027bac ;
                <{HAS_MEASUREMENT_UNIT}> emmo:Metre ;
                <{DATA_VALUE}> "2"^^xsd:double
            ] ;
            dcat:availability avail:STABLE .
        """,
    )

    # Conformance of a nested header only applies when its parent exists
    with pytest.raises(
        ValidationError,
        match=r"row 2, header 'creator.name': missing value for mandatory",
    ):
        save(
            profile,
            ["@id", "length", "creator.name", "creator.@id"],
            [["kb:box1", "1", "", "kb:ann"]],
        )


def test_inverse_and_annotation():
    """Test inverse headers, annotation properties and restrictions."""
    profile = Profile(
        prefixes={
            "kb": "https://example.com/kb/",
            "ex": "http://example.com/",
        },
        keywords=[
            {"keyword": "madeBy", "mapsTo": "ex:makes", "inverse": True},
            {
                "keyword": "seeAlso",
                "mapsTo": "rdfs:seeAlso",
                "range": "owl:Class",
                "propertyType": "annotation",
            },
            {"keyword": "comment", "mapsTo": "ex:comment", "range": "@en"},
            {
                "keyword": "material",
                "mapsTo": "ex:material",
                "range": "owl:Class",
            },
            {
                "keyword": "part",
                "mapsTo": "ex:part",
                "range": "owl:Class",
                "restrictionType": "only",
            },
            {
                "keyword": "leg",
                "mapsTo": "ex:leg",
                "range": "owl:Class",
                "restrictionType": "4",
            },
        ],
    )
    ts = save(
        profile,
        ["@id", "madeBy", "seeAlso", "comment", "material", "part", "leg"],
        [
            [
                "kb:box",
                "kb:factory",
                "ex:Box",
                "Nice",
                "ex:Wood",
                "ex:Lid",
                "ex:Leg",
            ]
        ],
    )
    assert_isomorphic(
        ts,
        """
        kb:factory ex:makes kb:box .
        kb:box a owl:NamedIndividual ;
            a [ a owl:Restriction ;
                owl:onProperty ex:material ;
                owl:someValuesFrom ex:Wood ] ;
            a [ a owl:Restriction ;
                owl:onProperty ex:part ;
                owl:allValuesFrom ex:Lid ] ;
            a [ a owl:Restriction ;
                owl:onProperty ex:leg ;
                owl:onClass ex:Leg ;
                owl:qualifiedCardinality 4 ] ;
            <http://www.w3.org/2000/01/rdf-schema#seeAlso> ex:Box ;
            ex:comment "Nice"@en .
        ex:Wood a owl:Class .
        ex:Lid a owl:Class .
        ex:Leg a owl:Class .
        """,
    )


def test_emmo_versions():
    """Test the EMMO version of the quantity nodes."""
    profile = Profile.load(PROFILE)
    profile.profile_metadata["emmoVersion"] = "1.0.3"
    ts = save(profile, ["@id", "length"], [["kb:box", "1"]])
    assert_isomorphic(
        ts,
        f"""
        kb:box a owl:NamedIndividual ;
            emmo:EMMO_e1097637_70d2_4895_973f_2396f04fa204 [
                a emmo:EMMO_cd2cd0de_e0cc_4ef1_b27e_2e88db027bac ;
                <{HAS_REFERENCE_PART}> emmo:Metre ;
                <{HAS_NUMERICAL_PART}> [
                    a <{NUMERICAL}> ;
                    <{NUMBER_VALUE}> "1"^^xsd:double
                ]
            ] ;
            dcat:availability avail:STABLE .
        """,
    )

    # EMMO version from the triplestore
    profile.profile_metadata["emmoVersion"] = "triplestore"
    ts = Triplestore("rdflib")
    with pytest.raises(Exception, match="does not contain EMMO"):
        save(profile, ["@id", "length"], [["kb:box", "1"]], ts=ts)
    ts.add(
        (
            "https://w3id.org/emmo",
            OWL.versionIRI,
            "https://w3id.org/emmo/1.0.0",
        )
    )
    save(profile, ["@id", "length"], [["kb:box", "1"]], ts=ts)
    g = graph(ts)
    assert (None, rdflib.URIRef(HAS_NUMERICAL_PART), None) in g


def test_context_only_headers():
    """Test headers that are only defined in the user context."""
    ts = save(
        PROFILE,
        ["@id", "length", "label", "seeAlso[sep=;]"],
        [["kb:box", "1", "Box", "kb:a;kb:b"]],
        context={
            "label": "http://www.w3.org/2000/01/rdf-schema#label",
            "seeAlso": {
                "@id": "http://www.w3.org/2000/01/rdf-schema#seeAlso",
                "@type": "@id",
            },
        },
    )
    g = graph(ts)
    box = rdflib.URIRef("https://example.com/kb/box")
    assert (box, rdflib.RDFS.label, rdflib.Literal("Box")) in g
    assert (
        box,
        rdflib.RDFS.seeAlso,
        rdflib.URIRef("https://example.com/kb/b"),
    ) in g


def test_table_errors():
    """Test that all errors in a table are reported together."""
    profile = Profile.load(PROFILE)
    with pytest.raises(ValidationError) as excinfo:
        profile.table_to_dicts(
            [
                "@id",
                "length",
                "length[unit=mm]",
                "title",
                "foo.name",
                "orcid",
                "keyword[sep=;][a]",
            ],
            [
                ["kb:box1", "", "", "x", "y", "0000", "a"],
                ["", "1", "", "", "", "", ""],
                ["kb:box3", "abc", "2", "", "", "", ""],
                ["", "", "", "", "", "", ""],  # empty rows are ignored
            ],
        )
    msg = str(excinfo.value)
    expected = [
        "header 'title': header is not described in the profile",
        "header 'foo.name': 'foo' is not described in the profile",
        "header 'keyword[sep=;][a]': invalid header",
        "row 2, header 'orcid': value does not match pattern",
        "row 2, header 'length': missing value for mandatory header",
        "row 3, header '@id': missing value for mandatory header",
        "row 4, header 'length': invalid value",
    ]
    for e in expected:
        assert e in msg
    assert len(msg.splitlines()) == len(expected)

    # Missing @id when @id isn't mandatory
    p = Profile(
        prefixes={"kb": "https://example.com/kb/"},
        keywords=[
            {"keyword": "a", "mapsTo": "rdfs:label", "propertyType": "data"}
        ],
    )
    with pytest.raises(ValidationError, match="row 2: missing value for @id"):
        p.table_to_dicts(["a"], [["x"]])
    with pytest.raises(ValidationError, match="several values for @id"):
        p.table_to_dicts(["@id[sep=;]"], [["kb:a;kb:b"]])

    # Keyword without mapsTo
    p = Profile(
        keywords=[
            {"keyword": "a", "default": "x", "propertyType": "data"},
            Keyword("b", propertyType="data"),
        ]
    )
    with pytest.raises(ValidationError) as excinfo:
        p.table_to_dicts(["@id", "b"], [["http://example.com/x", "y"]])
    assert "header 'b': header has no mapsTo" in str(excinfo.value)
    assert "header 'a': header has no mapsTo" in str(excinfo.value)


def test_missing_headers():
    """Test defaults and conformance of headers missing in the table."""
    profile = Profile.load(PROFILE)
    [d] = profile.table_to_dicts(["@id", "length"], [["kb:box", "1"]])
    assert d["availability"] == "http://data.europa.eu/r5r/availability/STABLE"
    with pytest.raises(ValidationError, match="'length': missing value"):
        profile.table_to_dicts(["@id"], [["kb:box"]])


def test_parse_excel_with_profile(tmp_path):
    """Test that profile sheets in the workbook are picked up."""
    pytest.importorskip("tablestack")
    openpyxl = pytest.importorskip("openpyxl")

    path = tmp_path / "boxes.xlsx"
    Profile.load(PROFILE, units=False).save(path)
    wb = openpyxl.load_workbook(path)
    ws = wb.create_sheet("boxes")
    ws.append(["@id", "@type", "keyword", "length", "creator"])
    ws.append(["kb:box", "onto:WoodenItem", "wood", 0.5, "kb:me"])
    wb.save(path)

    td = TableDoc.parse_excel(path)
    assert td.profile is not None
    assert td.profile.profile_metadata["title"] == "Wooden box profile"
    ts = Triplestore("rdflib")
    td.save(ts)
    g = graph(ts)
    box = rdflib.URIRef("https://example.com/kb/box")
    assert (
        box,
        rdflib.URIRef("http://www.w3.org/ns/dcat#keyword"),
        rdflib.Literal("wood", lang="en"),
    ) in g

    # Binary stream and explicit profile
    with open(path, "rb") as f:
        td = TableDoc.parse_excel(f, profile=PROFILE)
    assert td.headers[0] == "@id"

    # A workbook with only profile sheets
    path2 = tmp_path / "profile.xlsx"
    Profile.load(PROFILE, units=False).save(path2)
    with pytest.raises(ValueError, match="no sheet with a documentation"):
        TableDoc.parse_excel(path2)


def test_tabledoc_without_profile():
    """Test that TableDoc without a profile is unchanged."""
    td = TableDoc(
        headers=["@id", "title"],
        data=[["http://example.com/a", "A"]],
        prefixes={"ex": "http://example.com/"},
    )
    assert td.profile is None
    ts = Triplestore("rdflib")
    td.save(ts)
    assert (
        rdflib.URIRef("http://example.com/a"),
        rdflib.DCTERMS.title,
        None,
    ) in graph(ts)


def test_table_details():
    """Test special cases in table_to_dicts()."""
    from tripper.datadoc.profile import ValidationReport

    profile = Profile(
        prefixes={
            "kb": "https://example.com/kb/",
            "ex": "http://example.com/",
            "emmo": EMMO,
        },
        keywords=[
            {"keyword": "mass", "mapsTo": "ex:mass", "unit": "kg"},
            {
                "keyword": "weight",
                "mapsTo": "ex:weight",
                "range": "emmo:Mass",
                "unit": "kg",
            },
            {
                "keyword": "tag",
                "mapsTo": "ex:tag",
                "propertyType": "data",
                "conformance": "recommended",
            },
            {
                "keyword": "kind",
                "mapsTo": "ex:kind",
                "range": "owl:Class",
                "default": "ex:Box",
            },
            {"keyword": "noMap"},
        ],
    )
    report = ValidationReport()
    dicts = profile.table_to_dicts(
        [
            "@id",
            "mass",
            "mass[unit=xyzzy]",
            "weight[unit=m]",
            "mass[regex=x]",
            "agent.name",
            "noMap.tag",
        ],
        [["kb:a", "2", "3", "4", "", "Ann", ""]],
        context={
            "agent": {"@id": "http://example.com/agent", "@type": "@id"},
            "name": "http://example.com/name",
        },
        report=report,
    )
    messages = str(report)
    assert "header 'mass[unit=xyzzy]': unknown unit: xyzzy" in messages
    assert "header 'mass[regex=x]': 'regex' is not allowed" in messages
    assert "header 'weight[unit=m]': the dimension of unit 'm' does not" in (
        messages
    )
    assert "header 'noMap.tag': 'noMap' has no mapsTo" in messages
    assert "warning: row 2, header 'tag': missing value for recommended" in (
        messages
    )
    [d] = dicts
    # The quantity type is inferred from the unit
    assert (
        d["mass"]["@type"]
        == f"{EMMO}EMMO_ed4af7ae_63a2_497e_bb88_2309619ea405"
    )
    assert d["kind"] == {"@id": "http://example.com/Box", "@type": "owl:Class"}
    assert d["agent"] == {"name": "Ann"}


def test_from_excel(tmp_path):
    """Test Profile.from_excel()."""
    pytest.importorskip("openpyxl")
    path = tmp_path / "profile.xlsx"
    Profile.load(PROFILE, units=False).save(path)
    expected = Profile.load(PROFILE, units=False).asdict()
    assert Profile.from_excel(path, units=False).asdict() == expected
    assert Profile.from_excel(path.read_bytes(), units=False).asdict() == (
        expected
    )
    with open(path, "rb") as f:
        assert Profile.from_excel(f, units=False).asdict() == expected


def test_csv_profile():
    """Test saving and loading a CSV profile."""
    expected = Profile.load(PROFILE, units=False).asdict()
    with tempfile.TemporaryDirectory() as tmpdir:
        directory = Path(tmpdir) / "profile"
        Profile.load(PROFILE, units=False).save(directory, format="csv")

        # A CSV profile is a directory with one file for each table
        assert sorted(p.name for p in directory.iterdir()) == [
            "keywords.csv",
            "prefixes.csv",
            "profile_metadata.csv",
        ]

        # Loaded from the directory or from its name with a .csv extension
        assert Profile.load(directory, units=False).asdict() == expected
        assert Profile.load(f"{directory}.csv", units=False).asdict() == (
            expected
        )

        # A .csv extension is removed from the directory name when saving
        Profile.load(PROFILE, units=False).save(Path(tmpdir) / "p2.csv")
        assert (Path(tmpdir) / "p2" / "keywords.csv").exists()

        # Only keywords.csv is required
        (directory / "keywords.csv").unlink()
        with pytest.raises(ProfileError, match="has no"):
            Profile.load(directory, units=False)


@pytest.mark.network  # loads EMMO for label lookup
def test_example_profile():
    """Test the CSV profile and documentation table in docs/examples."""
    pytest.importorskip("tablestack")
    profile = Profile.load(EXAMPLES / "density")
    profile.validate()
    td = TableDoc.parse_csv(EXAMPLES / "measurement.csv", profile=profile)
    ts = Triplestore("rdflib")
    td.save(ts)
    g = graph(ts)
    kb = "https://example.com/kb/"
    has_participant = rdflib.URIRef(
        f"{EMMO}EMMO_ae2d1a96_bfa1_409a_a7d2_03d69e8a125a"
    )

    # The cell with two participants is split
    assert set(
        g.objects(rdflib.URIRef(f"{kb}measurement"), has_participant)
    ) == {
        rdflib.URIRef(f"{kb}beer"),
        rdflib.URIRef(f"{kb}hydrometer"),
    }

    # The density is a quantity with a unit
    density = g.value(rdflib.URIRef(f"{kb}beer"), rdflib.URIRef(HAS_PROPERTY))
    assert g.value(density, rdflib.URIRef(HAS_MEASUREMENT_UNIT)) == (
        rdflib.URIRef(f"{EMMO}KilogramPerCubicMetre")
    )
    assert float(g.value(density, rdflib.URIRef(DATA_VALUE))) == 1052

    # The beer and the hydrometer have creators, but not the measurement
    creator = rdflib.URIRef("http://purl.org/dc/terms/creator")
    name = rdflib.URIRef("http://xmlns.com/foaf/0.1/name")
    for resource, expected in [
        ("beer", "Carlsberg"),
        ("hydrometer", "Acme Inc"),
    ]:
        agent = g.value(rdflib.URIRef(f"{kb}{resource}"), creator)
        assert str(g.value(agent, name)) == expected
    assert g.value(rdflib.URIRef(f"{kb}measurement"), creator) is None


def test_prefix_options():
    """Test prefixes with options for creating Namespace objects."""
    from tripper import Namespace

    onto = "http://example.com/onto#"
    p = Profile(
        prefixes={
            "kb": "https://example.com/kb/",
            "skos": "http://www.w3.org/2004/02/skos/core#",
            "onto": {
                "namespace": onto,
                "options": "label_annotations=skos:prefLabel&check=true",
            },
            "emmo": {"namespace": EMMO, "label_annotations": True},
        },
        units=False,
    )

    # Prefixes with options give Namespace objects, others strings
    assert p.prefixes["kb"] == "https://example.com/kb/"
    assert isinstance(p.prefixes["onto"], Namespace)
    assert isinstance(p.prefixes["emmo"], Namespace)
    assert p.prefix_options["onto"] == {
        "label_annotations": ["http://www.w3.org/2004/02/skos/core#prefLabel"],
        "check": True,
    }

    # Prefixes are expanded without label lookup
    assert p.expand("onto:Box") == f"{onto}Box"
    assert p.get_context()["onto"] == onto

    # The options are kept when the profile is serialised
    d = p.asdict()
    assert d["prefixes"]["kb"] == "https://example.com/kb/"
    assert d["prefixes"]["emmo"] == {
        "namespace": EMMO,
        "label_annotations": True,
    }
    assert Profile.from_dict(d, units=False).asdict() == d
    assert p.tables()["prefixes"][0] == ["prefix", "namespace", "options"]
    assert ["emmo", EMMO, "label_annotations=true"] in p.tables()["prefixes"]

    # Namespace objects are accepted as they are
    ns = Namespace(onto, label_annotations=True, check=True)
    p2 = Profile(prefixes={"onto": ns}, units=False)
    assert p2.prefixes["onto"] is ns
    assert p2.prefix_options["onto"] == {
        "label_annotations": True,
        "check": True,
    }

    # "iri" is an alias for "namespace", like in tripper.Namespace
    p3 = Profile(
        prefixes={"emmo": {"iri": EMMO, "label_annotations": True}},
        units=False,
    )
    assert isinstance(p3.prefixes["emmo"], Namespace)
    assert p3.asdict()["prefixes"]["emmo"]["namespace"] == EMMO

    # Invalid options are reported
    with pytest.raises(ProfileError) as excinfo:
        Profile(
            prefixes={
                "a": {"namespace": onto, "options": "labels=true"},
                "b": {"namespace": onto, "options": "check=yes"},
                "c": {"namespace": onto, "options": "check"},
                "d": {"label_annotations": True},
                "e": {"namespace": onto, "iri": onto},
            },
        )
    msg = str(excinfo.value)
    assert "prefix 'a': unknown option 'labels'" in msg
    assert "prefix 'b': option 'check': expected 'true' or 'false'" in msg
    assert "prefix 'c': invalid option 'check'" in msg
    assert "prefix 'd': missing namespace" in msg
    assert "prefix 'e': both 'namespace' and 'iri' given" in msg


def test_prefix_label_lookup():
    """Test resolving labels with a Namespace object with label lookup."""
    from tripper import Namespace

    # Use a unique namespace and reload, to not use a cached label lookup
    onto = "http://example.com/profile-label-lookup#"
    ts = Triplestore("rdflib")
    ts.add((f"{onto}ONTO_123", str(SKOS.prefLabel), Literal("Hydrometer")))
    ns = Namespace(
        onto, label_annotations=True, check=True, triplestore=ts, reload=True
    )
    p = Profile(
        prefixes={"kb": "https://example.com/kb/", "onto": ns}, units=False
    )

    # Labels in cells are resolved
    assert p.resolve_iri("onto:Hydrometer") == f"{onto}ONTO_123"
    [d] = p.table_to_dicts(["@id", "@type"], [["kb:h", "onto:Hydrometer"]])
    assert d["@type"] == f"{onto}ONTO_123"

    # Unknown labels are reported
    with pytest.raises(ValidationError, match="unknown term"):
        p.table_to_dicts(["@id", "@type"], [["kb:h", "onto:Thermometer"]])

    # Labels in `mapsTo` and `range` are checked by validate()
    p2 = Profile(
        prefixes={"onto": ns},
        keywords=[{"keyword": "a", "mapsTo": "onto:hasNoSuchProperty"}],
        units=False,
    )
    with pytest.raises(ProfileError, match="unknown term in `mapsTo`"):
        p2.validate()


def test_label_cache_hint():
    """Test that unknown labels give a hint about an outdated cache."""
    from tripper import Namespace

    onto = "http://example.com/profile-cache-hint#"
    ts = Triplestore("rdflib")
    ts.add((f"{onto}ONTO_1", str(SKOS.prefLabel), Literal("Hydrometer")))
    with tempfile.TemporaryDirectory() as tmpdir:
        cachename = str(Path(tmpdir) / "onto")
        ns = Namespace(
            onto,
            label_annotations=True,
            check=True,
            triplestore=ts,
            cachename=cachename,
        )
        p = Profile(
            prefixes={"kb": "https://example.com/kb/", "onto": ns}, units=False
        )

        # No hint if there is no cache file
        with pytest.raises(ValidationError) as excinfo:
            p.table_to_dicts(["@id", "@type"], [["kb:h", "onto:Thermometer"]])
        assert "cache" not in str(excinfo.value)

        # A hint if there is a cache file
        ns._save_cache()
        with pytest.raises(ValidationError, match="label cache is outdated"):
            p.table_to_dicts(["@id", "@type"], [["kb:h", "onto:Thermometer"]])
        ns._iris = None  # avoid saving the cache when ns is deleted


def test_save_keeps_namespace_objects():
    """Test that TableDoc.save() binds the namespace objects of the
    profile in the triplestore."""
    from tripper import Namespace

    # Use a unique namespace and reload, to not use a cached label lookup
    onto = "http://example.com/profile-save-namespaces#"
    labels = Triplestore("rdflib")
    labels.add((f"{onto}ONTO_123", str(SKOS.prefLabel), Literal("Hydrometer")))
    ns = Namespace(
        onto,
        label_annotations=True,
        check=True,
        triplestore=labels,
        reload=True,
    )
    profile = Profile(
        prefixes={"kb": "https://example.com/kb/", "onto": ns}, units=False
    )
    td = TableDoc(
        headers=["@id", "@type"],
        data=[["kb:h", "onto:Hydrometer"]],
        profile=profile,
    )
    ts = Triplestore("rdflib")
    td.save(ts)

    # The namespace object with label lookup is kept
    assert ts.namespaces["onto"] is ns
    assert ts.namespaces["onto"].Hydrometer == f"{onto}ONTO_123"

    # Other prefixes are bound as usual
    assert ts.namespaces["kb"].h == "https://example.com/kb/h"


def test_csv_profile_with_prefix_options():
    """Test that prefix options are kept in CSV profiles."""
    p = Profile(
        prefixes={
            "kb": "https://example.com/kb/",
            "emmo": {
                "namespace": EMMO,
                "options": "label_annotations=true&check=true",
            },
        },
        units=False,
    )
    with tempfile.TemporaryDirectory() as tmpdir:
        p.save(Path(tmpdir) / "profile", format="csv")
        text = (Path(tmpdir) / "profile" / "prefixes.csv").read_text()
        assert (
            "emmo,https://w3id.org/emmo#,label_annotations=true&check=true"
            in (text)
        )
        p2 = Profile.load(Path(tmpdir) / "profile", units=False)
    assert p2.asdict() == p.asdict()


def test_unknown_emmo_term_in_cell():
    """Test that unknown EMMO labels in cells are reported."""
    p = Profile(prefixes={"emmo": EMMO, "kb": "https://example.com/kb/"})
    with pytest.raises(ValidationError, match="unknown EMMO term"):
        p.table_to_dicts(["@id", "@type"], [["kb:a", "emmo:NoSuchClass"]])

    # Without units, EMMO labels cannot be checked and are only expanded
    p2 = Profile(
        prefixes={"emmo": EMMO, "kb": "https://example.com/kb/"}, units=False
    )
    [d] = p2.table_to_dicts(["@id", "@type"], [["kb:a", "emmo:NoSuchClass"]])
    assert d["@type"] == f"{EMMO}NoSuchClass"


def test_resolve_iri():
    """Test resolving EMMO labels."""
    p = Profile(prefixes={"emmo": EMMO, "ex": "http://example.com/"})
    assert p.resolve_iri("emmo:hasProperty") == HAS_PROPERTY
    assert p.resolve_iri(f"{EMMO}Length") == LENGTH
    assert p.resolve_iri(LENGTH) == LENGTH
    assert p.resolve_iri("emmo:NoSuchTerm") == f"{EMMO}NoSuchTerm"
    assert p.resolve_iri("ex:a") == "http://example.com/a"
    assert p.resolve_quantity("emmo:Length") == LENGTH
    assert p.resolve_quantity("emmo:hasProperty") == HAS_PROPERTY

    # Without units, EMMO labels are only expanded
    p2 = Profile(prefixes={"emmo": EMMO}, units=False)
    assert p2.resolve_iri("emmo:hasProperty") == f"{EMMO}hasProperty"

    # Unknown EMMO labels are reported by validate()
    p3 = Profile(
        prefixes={"emmo": EMMO},
        keywords=[
            {"keyword": "a", "mapsTo": "emmo:hasPropertyX"},
            {
                "keyword": "b",
                "mapsTo": "emmo:hasProperty",
                "range": "emmo:Foo",
            },
        ],
    )
    with pytest.raises(ProfileError) as excinfo:
        p3.validate()
    msg = str(excinfo.value)
    assert "('a'): unknown EMMO term in `mapsTo`: emmo:hasPropertyX" in msg
    assert "('b'): unknown EMMO term in `range`: emmo:Foo" in msg

    # EMMO labels in cell values are resolved
    p4 = Profile(
        prefixes={"emmo": EMMO, "kb": "https://example.com/kb/"},
        keywords=[{"keyword": "@type", "default": "emmo:Length"}],
    )
    mass = f"{EMMO}EMMO_ed4af7ae_63a2_497e_bb88_2309619ea405"
    [d] = p4.table_to_dicts(["@id", "@type[1]"], [["kb:a", "emmo:Mass"]])
    assert d["@type"] == mass
    [d] = p4.table_to_dicts(["@id"], [["kb:a"]])  # default
    assert d["@type"] == LENGTH


# ----------------------------------------------------------------------
# Nested headers of quantities
# ----------------------------------------------------------------------
STD_PROFILE = Profile(
    prefixes={
        "kb": "https://example.com/kb/",
        "ex": "http://example.com/",
        "emmo": EMMO,
    },
    keywords=[
        {
            "keyword": "length",
            "mapsTo": "emmo:hasProperty",
            "range": "emmo:Length",
            "unit": "m",
        },
        {"keyword": "std", "mapsTo": "ex:std", "range": "xsd:double"},
    ],
)


def test_quantity_nested_header():
    """Test that `length.std` is added to the quantity node of `length`."""
    ts = save(
        STD_PROFILE, ["@id", "length", "length.std"], [["kb:a", "2", "1"]]
    )
    assert_isomorphic(
        ts,
        f"""
        kb:a a owl:NamedIndividual ;
            emmo:EMMO_e1097637_70d2_4895_973f_2396f04fa204 [
                a emmo:EMMO_cd2cd0de_e0cc_4ef1_b27e_2e88db027bac ;
                <{HAS_MEASUREMENT_UNIT}> emmo:Metre ;
                <{DATA_VALUE}> "2"^^xsd:double ;
                ex:std "1"^^xsd:double
            ] .
        """,
    )


def test_quantity_nested_header_labels():
    """Test that labels connect nested headers to their quantity."""
    [d] = STD_PROFILE.table_to_dicts(
        ["@id", "length[a]", "length[a].std", "length[b]", "length[b].std"],
        [["kb:a", "2", "1", "3", "4"]],
    )
    stds = {q[DATA_VALUE]: q["std"] for q in d["length"]}
    assert stds == {2.0: "1.0", 3.0: "4.0"}


def test_quantity_nested_header_without_quantity():
    """Test that `length.std` without a length value is an error."""
    with pytest.raises(
        ValidationError,
        match=r"row 2, header 'length.std': requires exactly one value for "
        r"'length'",
    ):
        STD_PROFILE.table_to_dicts(
            ["@id", "length", "length.std"], [["kb:a", "", "1"]]
        )


def test_process_cells():
    """Test that process_cells() adds nested headers to quantity values."""
    cells = STD_PROFILE.process_cells(
        {"@id": "kb:a", "length": "2", "length.std": "1"}
    )

    # The nested header is added to the quantity value
    assert set(cells) == {"@id", "length"}
    assert cells["@id"] == ["https://example.com/kb/a"]
    [length] = cells["length"]
    assert length.std == Literal("1", datatype=XSD.double)
    assert length.properties == {"std": length.std}

    # Labels connect nested headers to their quantity
    cells = STD_PROFILE.process_cells(
        {"length[a]": "2", "length[a].std": "1", "length[b]": "3"}
    )
    assert cells["length[a]"][0].std == Literal("1", datatype=XSD.double)
    assert cells["length[b]"][0].properties == {}


def test_process_cells_without_quantity():
    """Test that process_cells() reports a nested header without quantity."""
    with pytest.raises(
        ValidationError,
        match=r"header 'length.std': requires exactly one value for 'length'",
    ):
        STD_PROFILE.process_cells({"length": "", "length.std": "1"})


def test_quantity_value_attributes():
    """Test attribute access to the properties of a QuantityValue."""
    qv = QuantityValue(
        Literal("2", datatype=XSD.double), "m", properties={"std": 1}
    )
    assert qv.std == 1
    with pytest.raises(AttributeError):
        qv.mean  # noqa: B018


# ----------------------------------------------------------------------
# Coverage of less common paths
# ----------------------------------------------------------------------
def test_csv_profile_from_url():
    """Test loading a CSV profile from a URL."""
    from unittest import mock

    files = {
        "https://example.com/density/keywords.csv": (
            b"keyword,mapsTo,propertyType\ntitle,http://example.com/t,data\n"
        ),
        "https://example.com/density/profile_metadata.csv": (
            b"title,Density\n"
        ),
    }

    def fetch(url, cache, timeout):
        if url not in files:
            raise OSError(f"not found: {url}")
        return files[url]

    # The optional prefixes.csv is missing
    with mock.patch("tripper.datadoc.profile._fetch", side_effect=fetch):
        profile = Profile.load("https://example.com/density/", units=False)
    assert profile.profile_metadata == {"title": "Density"}
    assert profile.prefixes == {}
    assert list(profile.keywords) == ["title"]

    # keywords.csv is required
    del files["https://example.com/density/keywords.csv"]
    with (
        mock.patch("tripper.datadoc.profile._fetch", side_effect=fetch),
        pytest.raises(OSError, match="keywords.csv"),
    ):
        Profile.load("https://example.com/density/", units=False)


def test_csv_profile_without_keywords():
    """Test that a CSV profile directory must have keywords.csv."""
    with tempfile.TemporaryDirectory() as tmpdir:
        Path(tmpdir, "profile_metadata.csv").write_text("title,X\n")
        with pytest.raises(ProfileError, match="CSV profile has no"):
            Profile.load(Path(tmpdir), format="csv", units=False)


def test_label_namespace_cannot_be_loaded():
    """Test that labels are left unresolved if the ontology cannot be
    loaded."""
    from tripper import Namespace
    from tripper.datadoc.errors import ProfileWarning

    onto = "http://example.com/profile-missing-ontology#"
    with tempfile.TemporaryDirectory() as tmpdir:
        ns = Namespace(
            onto,
            label_annotations=True,
            check=True,
            triplestore=str(Path(tmpdir) / "missing.ttl"),
            reload=True,
        )
        p = Profile(prefixes={"onto": ns}, units=False)

        # The label is only expanded, with a warning
        with pytest.warns(ProfileWarning, match="cannot look up labels"):
            assert p.resolve_iri("onto:Hydrometer") == f"{onto}Hydrometer"

        # The namespace is not tried again
        assert p.resolve_iri("onto:Thermometer") == f"{onto}Thermometer"
        ns._iris = None  # avoid saving the cache when ns is deleted


def test_process_cells_details():
    """Test process_cells() with an unknown header and an empty nested
    cell."""
    from tripper.datadoc.profile import ValidationReport

    # An empty nested cell adds nothing
    cells = STD_PROFILE.process_cells({"length": "2", "length.std": ""})
    assert set(cells) == {"length"}
    assert cells["length"][0].properties == {}

    # An unknown header is reported
    report = ValidationReport()
    cells = STD_PROFILE.process_cells(
        {"length": "2", "width": "3"}, row=4, report=report
    )
    assert set(cells) == {"length"}
    assert "row 4, header 'width'" in str(report)


def test_conformance_of_missing_and_empty_headers():
    """Test a recommended header with an empty cell and a missing header
    with a literal default."""
    from tripper.datadoc.profile import ValidationReport

    p = Profile(
        prefixes={
            "kb": "https://example.com/kb/",
            "ex": "http://example.com/",
        },
        keywords=[
            {
                "keyword": "status",
                "mapsTo": "ex:status",
                "propertyType": "data",
                "conformance": "recommended",
            },
            {
                "keyword": "language",
                "mapsTo": "ex:language",
                "range": "xsd:string",
                "default": "en",
            },
        ],
        units=False,
    )
    report = ValidationReport()
    [d] = p.table_to_dicts(["@id", "status"], [["kb:a", ""]], report=report)

    # The empty recommended cell gives a warning
    [warning] = report.warnings
    assert warning.message == "missing value for recommended header"
    assert warning.header == "status"

    # The default of the missing header is used
    assert d["language"] == "en"
