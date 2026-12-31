"""Test the dataset module."""

import pytest

pytest.importorskip("yaml")
pytest.importorskip("requests")
pytest.importorskip("pyld")


def test__get_range():
    """Test _get_default_keywords()."""
    from tripper.datadoc.dataset import _get_range

    assert _get_range("mediaType") == "dcterms:MediaType"
    assert _get_range("dcat:mediaType") == "dcterms:MediaType"
    assert _get_range("dcat:distribution") == "dcat:Distribution"


def test_told():
    """Test told()."""
    from pathlib import Path

    from tripper import DCAT, DCTERMS, RDF, Triplestore
    from tripper.datadoc.dataset import store, told
    from tripper.datadoc.errors import InvalidDatadocError
    from tripper.utils import en

    indir = Path(__file__).resolve().parent.parent / "input"
    prefixes = {"ex": "http://example.com/ex#"}
    ts = Triplestore("rdflib")

    # Single-resource representations
    descrA = {
        "@id": "ex:a",
        "@type": "ex:A",
        "title": "Dataset a",
        "distribution": {
            "mediaType": "iana:text/csv",
            "downloadURL": "http://json.org/ex.txt",
        },
        "mappingURL": str(indir / "mappings.ttl"),
        "mappings": [("@id", "rdf:type", "ex:TechnicalDataset")],
    }
    d1 = told(descrA)
    assert d1["@id"] == "ex:a"
    assert d1["@type"] == "ex:A"
    assert d1["distribution"]["@type"] == [
        "dcat:Distribution",
        "dcat:Resource",
    ]
    assert set(d1["mappings"]) == {
        (
            "http://data.com/domain#doc",
            "http://www.w3.org/2000/01/rdf-schema#subClassOf",
            "http://xmlns.com/foaf/0.1/Document",
        ),
        (  # unexpanded
            "ex:a",
            "http://www.w3.org/1999/02/22-rdf-syntax-ns#type",
            "ex:TechnicalDataset",
        ),
    }

    # Test store() on descrA
    store(ts, descrA, prefixes=prefixes)
    EX = ts.namespaces["ex"]  # store() adds the namespace to `ts`
    assert ts.has(EX.a, RDF.type, EX.A)
    # assert ts.has(EX.a, RDF.type, EX.TechnicalDataset)

    d2 = told(descrA, prefixes=prefixes)
    assert d2["@id"] == "ex:a"
    assert d2["@type"] == "ex:A"
    assert d2["distribution"]["@type"] == [
        "dcat:Distribution",
        "dcat:Resource",
    ]
    assert set(d2["mappings"]) == {
        (
            "http://data.com/domain#doc",
            "http://www.w3.org/2000/01/rdf-schema#subClassOf",
            "http://xmlns.com/foaf/0.1/Document",
        ),
        (  # expanded
            "http://example.com/ex#a",
            "http://www.w3.org/1999/02/22-rdf-syntax-ns#type",
            "http://example.com/ex#TechnicalDataset",
        ),
    }

    d3 = told(descrA, type="ex:AA")
    assert d3["@id"] == "ex:a"
    assert d3["@type"] == ["ex:A", "ex:AA"]
    assert d3["distribution"]["@type"] == [
        "dcat:Distribution",
        "dcat:Resource",
    ]

    descrB = {
        "@graph": [
            {
                "@id": "ex:a",
                "@type": "ex:A",
                "title": "Dataset a",
                "distribution": {
                    "mediaType": "iana:text/csv",
                    "downloadURL": "http://json.org/ex.txt",
                },
            },
            {
                "@id": "ex:b",
                "title": "Dataset b",
            },
        ],
    }
    d4 = told(descrB)
    assert d4["@graph"][0]["@id"] == "ex:a"
    assert d4["@graph"][1]["@id"] == "ex:b"
    assert len(d4["@graph"]) == 2
    assert d4["@graph"][0]["distribution"]["@type"] == [
        "dcat:Distribution",
        "dcat:Resource",
    ]
    assert d4["@graph"][1]["@type"] == "owl:NamedIndividual"

    # Test store() on descrB
    ts.remove()
    store(ts, descrB, prefixes=prefixes)
    EX = ts.namespaces["ex"]  # store() adds the namespace to `ts`
    assert ts.has(EX.a, DCAT.distribution)
    assert ts.has(EX.a, DCTERMS.title, en("Dataset a"))

    descrC = [
        {
            "@id": "ex:a",
            "@type": "ex:A",
            "title": "Dataset a",
            "distribution": {
                "mediaType": "iana:text/csv",
                "downloadURL": "http://json.org/ex.txt",
            },
        },
        {
            "@id": "ex:b",
            "title": "Dataset b",
        },
    ]
    d5 = told(descrC)
    assert d5 == d4

    # Test store() on descrC
    ts.remove()
    store(ts, descrC, prefixes=prefixes)
    EX = ts.namespaces["ex"]  # store() adds the namespace to `ts`
    assert ts.has(EX.a, DCAT.distribution)
    assert ts.has(EX.a, DCTERMS.title, en("Dataset a"))

    # Multi-resource representation
    descrD = {
        "prefixes": prefixes,
        "base": "http://base.com#",
        # "theme": "ddoc:datadoc",
        "Dataset": [
            {
                "@id": "ex:a",
                "@type": "ex:A",
                "title": "Dataset a",
                "distribution": {
                    "mediaType": "iana:text/csv",
                    "downloadURL": "http://json.org/ex.txt",
                },
            },
            {
                "@id": "ex:b",
                "title": "Dataset b",
            },
        ],
    }
    d6 = told(descrD)
    assert len(d6["@graph"]) == 2
    assert d6["@graph"][0]["distribution"]["@type"] == [
        "dcat:Distribution",
        "dcat:Resource",
    ]
    assert d6["@graph"][1]["@type"] == [
        "dcat:Dataset",
        "dcat:Resource",
        "emmo:EMMO_194e367c_9783_4bf5_96d0_9ad597d48d9a",
    ]

    # Test store() on descrD
    ts.remove()
    store(ts, descrD, prefixes=prefixes)
    EX = ts.namespaces["ex"]  # store() adds the namespace to `ts`
    assert ts.has(EX.a, DCAT.distribution)
    assert ts.has(EX.a, DCTERMS.title, en("Dataset a"))
    assert ts.has(EX.a, RDF.type, EX.A)
    assert ts.has(EX.b, RDF.type, DCAT.Dataset)

    # Both single-rep and multi-rep...
    descrE = {
        "prefixes": {"laz": "http://lazarus.org/reincarnated/data"},
        "@id": "laz:data",
    }
    with pytest.raises(InvalidDatadocError):
        told(descrE)

    # Single-rep with context
    descrF = {
        "@context": {"laz": "http://lazarus.org/reincarnated/data"},
        "@id": "laz:data",
    }
    d7 = told(descrF)
    assert "laz" in d7["@context"]
    assert "ddoc" in d7["@context"]
    assert d7["@id"] == "laz:data"

    # Ensure semantically equivalent @type values are deduplicated.
    # This can happen for classes when both "owl:Class" and OWL.Class are
    # introduced through different code paths (e.g. explicit @type and
    # inferred class from subClassOf).
    descrH = {
        "@id": "ex:MyClass",
        "@type": "owl:Class",
        "subClassOf": "prov:Activity",
    }
    d8 = told(descrH)
    assert d8["@type"] == "owl:Class"

    # Multi-rep with invalid root keyword
    descrG = {
        "prefixes": {"laz": "http://lazarus.org/reincarnated/data"},
        "invalid": "???",
    }
    with pytest.raises(InvalidDatadocError):
        told(descrG)

    # Nested keyword
    # descrH = {
    #     "@id": EX.data,
    #     "distribution.downloadURL": "ftp://server.org/data.zip",
    # }
    # d8 = told(descrH)
    # assert d8["distribution"] == {"downloadURL": "ftp://server.org/data.zip"}

    # Numerical cells
    descrJ = {
        "@context": {
            "@version": 1.1,
            "ex": "http://example.com/",
            "x": {"@id": "ex:x", "@type": "xsd:double"},
            "n": {"@id": "ex:n", "@type": "xsd:int"},
        },
        "@id": "ex:somedata",
        "x": 1.2,
        "n": 3,
    }
    d10 = told(descrJ)
    assert d10["x"] == 1.2
    assert d10["n"] == 3


@pytest.mark.network
def test_told_python_values():
    """Test that told() keeps date, time, duration and bytes values."""
    import datetime

    from tripper.datadoc.dataset import told
    from tripper.datadoc.errors import InvalidDatadocError

    values = {
        datetime.datetime(2025, 8, 18, 12, 30): "2025-08-18T12:30:00",
        datetime.date(2025, 8, 18): "2025-08-18",
        datetime.time(12, 30): "12:30:00",
        datetime.timedelta(days=2): "P2D",
        b"\x01\xff": "01ff",
    }
    for value, text in values.items():
        d = told({"@id": "http://example.com/ex#a", "releaseDate": value})
        assert d["releaseDate"] == text

    # Also in lists
    d = told(
        {
            "@id": "http://example.com/ex#a",
            "releaseDate": [
                datetime.date(2025, 1, 1),
                datetime.date(2025, 2, 1),
            ],
        }
    )
    assert d["releaseDate"] == ["2025-01-01", "2025-02-01"]

    # Unsupported values raise an error instead of being silently dropped
    with pytest.raises(InvalidDatadocError):
        told({"@id": "http://example.com/ex#a", "releaseDate": {1, 2}})


def test_get_jsonld_context():
    """Test get_context()."""
    import warnings

    from tripper.datadoc import get_jsonld_context
    from tripper.datadoc.dataset import CONTEXT_URL

    # Ignore deprecation warnings from testing deprecated function
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)

        context = get_jsonld_context()
        assert isinstance(context, dict)
        assert len(context) > 80
        assert context["@version"] == 1.1
        assert context["title"] == {"@id": "dcterms:title", "@language": "en"}

        # Test online context. It should equal context on disk.
        # However, since they are updated asynchronously, we do not test for
        # equality.
        online_context = get_jsonld_context(fromfile=False)
        assert isinstance(online_context, dict)
        assert len(online_context) > 80
        assert online_context["@version"] == 1.1
        assert online_context["title"] == {
            "@id": "dcterms:title",
            "@language": "en",
        }

        # Test context argument
        context2 = get_jsonld_context(context=CONTEXT_URL, fromfile=False)
        assert context2 == online_context

        assert "newkey" not in context
        context3 = get_jsonld_context(context={"newkey": "onto:newkey"})
        assert context3["newkey"] == "onto:newkey"

        with pytest.raises(TypeError):
            get_jsonld_context(context=[None])


def test_get_prefixes():
    """Test get_prefixes()."""
    import warnings

    from tripper.datadoc import get_prefixes

    # Ignore deprecation warnings from testing deprecated function
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)

        prefixes = get_prefixes()
        assert prefixes["dcat"] == "http://www.w3.org/ns/dcat#"
        assert prefixes["emmo"] == "https://w3id.org/emmo#"

        # Test context argument
        prefixes2 = get_prefixes(context={"onto": "http://example.com/onto#"})
        assert prefixes2["onto"] == "http://example.com/onto#"


def test_get_shortnames():
    """Test get_shortnames()."""
    import warnings

    from tripper import DCTERMS
    from tripper.datadoc.dataset import get_shortnames

    # Ignore deprecation warnings from testing deprecated function
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)

        shortnames = get_shortnames()
        assert shortnames[DCTERMS.title] == "title"
        assert shortnames[DCTERMS.issued] == "releaseDate"


def test_store():
    """Test store()."""
    from tripper import DCTERMS, OWL, RDF, Literal, Triplestore
    from tripper.datadoc import acquire, store
    from tripper.datadoc.errors import (
        IRIExistsError,
        IRIExistsWarning,
        UnknownKeywordWarning,
        ValidateError,
    )
    from tripper.errors import NamespaceError

    ts = Triplestore("rdflib")
    EX = ts.bind("ex", "http://example.com/ex#")
    d = {
        "@id": EX.exdata,
        "@type": EX.ExData,
        "creator": {"name": "John Doe"},
        "inSeries": EX.series,
        "distribution": {
            "downloadURL": "http://example.com/downloads/exdata.csv",
            "mediaType": (
                "https://www.iana.org/assignments/media-types/text/csv"
            ),
        },
    }
    store(ts, d, type="Dataset")

    with pytest.raises(IRIExistsError):
        store(ts, d, type="Dataset")

    d1 = acquire(ts, EX.exdata)
    assert isinstance(d1.distribution, dict)

    store(ts, d, type="Dataset", method="overwrite")
    d2 = acquire(ts, EX.exdata)
    assert isinstance(d2.distribution, dict)
    assert d2.distribution.downloadURL == d1.distribution.downloadURL

    with pytest.warns(IRIExistsWarning):
        store(ts, d, type="Dataset", method="ignore")
    d3 = acquire(ts, EX.exdata)
    assert isinstance(d3.distribution, dict)
    assert d3.distribution.downloadURL == d1.distribution.downloadURL

    store(ts, d, type="Dataset", method="merge")
    d4 = acquire(ts, EX.exdata)
    assert isinstance(d4.distribution, list)

    d_unknown = {
        "@id": EX.unknown,
        "title": "Unknown data",
        "hasModel": EX.model,
    }
    with pytest.raises(ValidateError, match="unknown keyword: 'hasModel'"):
        store(ts, d_unknown, type="Dataset")

    ts_unknown = Triplestore("rdflib")
    with pytest.warns(UnknownKeywordWarning, match="hasModel"):
        store(ts_unknown, d_unknown, type="Dataset", unknown_key="warn")
    assert not any(
        str(p).endswith("hasModel")
        for p, _ in ts_unknown.predicate_objects(EX.unknown)
    )

    ts_ignore = Triplestore("rdflib")
    store(ts_ignore, d_unknown, type="Dataset", unknown_key="ignore")
    assert not any(
        str(p).endswith("hasModel")
        for p, _ in ts_ignore.predicate_objects(EX.unknown)
    )

    with pytest.raises(ValueError):
        store(ts, d, type="Dataset", method="invalid_method_name")

    # Test baseiri
    d5 = {
        "@id": "myInstrument",
        "@type": EX.Instrument,
        "title": "My super duper exiting instrument.",
    }
    with pytest.raises(NamespaceError):
        store(ts, d5)

    # Missing base IRI now fails - maybe more desirable than allowing to
    # provide a baseiri?
    store(ts, d5, baseiri="http://example.com/devices#")

    # Custom language strings
    d6 = {
        "@context": {
            "title_it": {
                "@id": DCTERMS.title,
                "@language": "it",
            },
        },
        "@id": EX.greetingdata,
        "title": "hi",
        "title_it": "ciao",
    }
    store(ts, d6)
    assert set(ts.triples(EX.greetingdata)) == {
        (EX.greetingdata, RDF.type, OWL.NamedIndividual),
        (EX.greetingdata, DCTERMS.title, Literal("hi", lang="en")),
        (EX.greetingdata, DCTERMS.title, Literal("ciao", lang="it")),
    }


def test_store_list_validate():
    """Test that store() validates each resource in a list."""
    from tripper import Namespace, Triplestore
    from tripper.datadoc import store
    from tripper.datadoc.errors import ValidateError

    EX = Namespace("http://example.com/ex#")
    ts = Triplestore("rdflib")
    resources = [
        {"@id": EX.a, "@type": "dcat:Dataset", "releaseDate": "2025-08-18"},
        {"@id": EX.b, "@type": "dcat:Dataset", "releaseDate": "not-a-date"},
    ]

    # The error names the invalid resource, and nothing is stored
    with pytest.raises(ValidateError, match=str(EX.b)):
        store(ts, resources)
    assert not ts.has(EX.a)
    assert not ts.has(EX.b)

    # Valid resources are stored
    resources[1]["releaseDate"] = "2025-08-19T00:00:00"
    store(ts, resources)
    assert ts.has(EX.a)
    assert ts.has(EX.b)


def test_store_overwrite_invalid():
    """Test that a failed overwrite doesn't delete existing data."""
    from tripper import DCTERMS, Namespace, Triplestore
    from tripper.datadoc import store
    from tripper.datadoc.errors import ValidateError

    EX = Namespace("http://example.com/ex#")
    ts = Triplestore("rdflib")
    store(ts, {"@id": EX.a, "@type": "dcat:Dataset", "title": "Old title"})

    with pytest.raises(ValidateError):
        store(
            ts,
            {"@id": EX.a, "@type": "dcat:Dataset", "releaseDate": "invalid"},
            method="overwrite",
        )
    assert ts.has(EX.a, DCTERMS.title)


def test_store_list_ignore():
    """Test that method="ignore" only skips the existing resources."""
    from tripper import DCTERMS, Namespace, Triplestore
    from tripper.datadoc import store
    from tripper.datadoc.errors import IRIExistsWarning

    EX = Namespace("http://example.com/ex#")
    ts = Triplestore("rdflib")
    store(ts, {"@id": EX.a, "@type": "dcat:Dataset", "title": "Old title"})

    with pytest.warns(IRIExistsWarning, match=str(EX.a)):
        store(
            ts,
            [
                {"@id": EX.a, "@type": "dcat:Dataset", "title": "New title"},
                {"@id": EX.b, "@type": "dcat:Dataset", "title": "B"},
            ],
            method="ignore",
        )
    titles = {str(o) for o in ts.objects(EX.a, DCTERMS.title)}
    assert titles == {"Old title"}  # existing resource is not changed
    assert ts.has(EX.b)  # other resources are stored


def test_update_context():
    """Test update_context()."""
    from tripper import HUME, OWL, SKOS, Namespace
    from tripper.datadoc import get_context
    from tripper.datadoc.dataset import update_context

    EX = Namespace("http://example.com/")
    sources = {
        "@context": {
            "ex": str(EX),
            "hume": str(HUME),
        },
        "@graph": [
            {
                # Instances are not added to context
                "@id": "ex:instr",
                "@type": "hume:Device",
            },
            {
                # Not added to context, since there is no @type
                "@id": "ex:instr2",
            },
            {
                # Add both ex:MyDevice and hume:Device to context
                "@id": "ex:MyDevice",
                "skos:prefLabel": "MyDevice",
                "subClassOf": "hume:Device",
            },
            {
                # Check for full IRI
                "@id": EX.MyClass,
                "@type": OWL.Class,
                SKOS.prefLabel: "MyClass",
                HUME.hasPart: EX.MyDevice,
            },
        ],
    }
    context = get_context(default_theme=None)
    update_context(sources, context)
    c = context.get_context_dict()
    assert "instr" not in c
    assert "instr2" not in c
    assert "MyDevice" in c
    assert c["MyDevice"] == {"@id": EX.MyDevice, "@type": OWL.Class}
    assert c["Device"] == {"@id": HUME.Device, "@type": OWL.Class}
    assert c["MyClass"] == {"@id": EX.MyClass, "@type": OWL.Class}

    # TODO: add tests for what happens if there is mismatch between
    # previously added context and updated_context...


def test_infer_restriction_types():
    """Test infer_restriction_types()."""
    from tripper import DCTERMS, HUME, RDFS, Namespace
    from tripper.datadoc import get_context
    from tripper.datadoc.dataset import infer_restriction_types

    EX = Namespace("http://example.org#")
    ctx = get_context()
    ctx.add_context({"ex": str(EX)})

    source = {
        "@id": "ex:A",
        "@type": "owl:Class",
        "description": "Description of class A.",
        "creator": "foaf:Agent",
        "hasPart": "ex:some_part",
        "version": "0.1",
        "label": "A",
        "releaseDate": "2025-11-25",
    }
    assert infer_restriction_types(source, ctx) == {
        "http://example.org#A": {
            DCTERMS.creator: "some",
            DCTERMS.hasPart: "value",
            DCTERMS.issued: "value",  # data property with literal
        }
    }

    sources = {
        "@context": {
            "MeasuringInstrument": {
                "@id": HUME.MeasuringInstrument,
                "@type": "owl:Class",
            },
        },
        "@graph": [
            {
                # Not inferred, since hume:MeasuringSystem is not in context
                "@id": "ex:instr",
                "@type": HUME.Device,
                "isDefinedBy": HUME.MeasuringSystem,
            },
            {
                "@id": "ex:instr2",
                "isDefinedBy": HUME.MeasuringInstrument,
            },
            {
                # An individial relating to two classes and an individual.
                "@id": "ex:instr3",
                "@type": HUME.Device,
                "hasPart": [HUME.MeasuringInstrument, "MyDevice", "ex:instr"],
            },
            {
                "@id": "ex:MyDevice",
                # "@type": "owl:Class",
                "subClassOf": HUME.Device,
                "hasPart": [HUME.MeasuringInstrument, "ex:MyDevice"],
            },
        ],
    }
    assert infer_restriction_types(sources, ctx) == {
        EX.instr2: {RDFS.isDefinedBy: "some"},
        EX.instr3: {DCTERMS.hasPart: "some"},
        EX.MyDevice: {DCTERMS.hasPart: "some"},
    }


def test_update_restrictions():
    """Test update_restrictions()."""
    from copy import deepcopy

    from tripper import HUME, Namespace
    from tripper.datadoc import get_context
    from tripper.datadoc.dataset import (
        infer_restriction_types,
        update_context,
        update_restrictions,
    )

    EX = Namespace("http://example.org#")
    ctx = get_context()

    # Just a data property - nothing to update
    d1 = {"title": "About tripper"}
    r1 = d1.copy()
    update_restrictions(r1, ctx)
    assert r1 == d1

    # A class relating to a distribution individual.
    # Should be converted to a value restriction.
    d2 = {
        "@context": {"ex": "http://example.com/ex#"},
        "@id": "ex:MyClass",
        "@type": "owl:Class",
        "subClassOf": "dcat:Dataset",
        "title": "About tripper",
        "distribution": {
            "@type": "dcat:Distribution",
            "accessService": "ex:service",
        },
    }
    ctx.add_context(d2)
    r2 = deepcopy(d2)
    update_restrictions(r2, ctx)
    assert "dcat:Dataset" in r2["subClassOf"]
    assert {
        "@type": "owl:Restriction",
        # "owl:onProperty": {"@id": DCAT.distribution},  # Unnessesary nesting!
        "owl:onProperty": "dcat:distribution",
        "owl:hasValue": {
            "@type": "dcat:Distribution",
            "accessService": "ex:service",
        },
    } in r2["subClassOf"]

    # A class relating to another class.
    # Should be converted to a existential restriction.
    d3 = {
        "@context": {
            # "ex": "http://example.com/ex#",
            "ex:Car": {"@type": "owl:Class"},
            "ex:Wheel": {"@type": "owl:Class"},
        },
        "@id": "ex:Car",
        "@type": "owl:Class",
        "hasPart": "ex:Wheel",
    }
    r3 = deepcopy(d3)
    update_restrictions(r3, ctx)
    assert r3["subClassOf"] == {
        "@type": "owl:Restriction",
        # "owl:onProperty": {"@id": "http://purl.org/dc/terms/hasPart"},
        # "owl:someValuesFrom": {"@id": "http://example.com/ex#Wheel"},
        "owl:onProperty": "dcterms:hasPart",
        "owl:someValuesFrom": "ex:Wheel",
    }

    # Now, use the restriction argument to specify that we should convert
    # `hasPart` relations to cardinality restriction in all classes.
    # Should be converted to a cardinality restriction.
    r4 = deepcopy(d3)
    restrictions = infer_restriction_types(r4, ctx)
    restrictions["ex:Car"] = {"hasPart": "exactly 1"}
    update_restrictions(r4, ctx, restrictions=restrictions)
    assert r4["subClassOf"] == {
        "@type": "owl:Restriction",
        # "owl:onProperty": {"@id": "http://purl.org/dc/terms/hasPart"},
        # "owl:onClass": {"@id": "http://example.com/ex#Wheel"},
        "owl:onProperty": "dcterms:hasPart",
        "owl:onClass": "ex:Wheel",
        "owl:qualifiedCardinality": 1,
    }

    # Same as above, but apply the restriction to all classes.
    # Should be converted to a cardinality restriction.
    r4 = deepcopy(d3)
    restrictions = {"*": {"hasPart": "exactly 1"}}
    update_restrictions(r4, ctx, restrictions=restrictions)
    assert r4["subClassOf"] == {
        "@type": "owl:Restriction",
        # "owl:onProperty": {"@id": "http://purl.org/dc/terms/hasPart"},
        # "owl:onClass": {"@id": "http://example.com/ex#Wheel"},
        "owl:onProperty": "dcterms:hasPart",
        "owl:onClass": "ex:Wheel",
        "owl:qualifiedCardinality": 1,
    }

    d6 = {
        "@context": {
            "ex": str(EX),
            "hume": str(HUME),
            "MeasuringInstrument": {
                "@id": HUME.MeasuringInstrument,
                "@type": "owl:Class",
            },
        },
        "@graph": [
            {
                # An individial relating to a class.
                # Not converted, since hume:MeasuringSystem is not in
                # context (tripper therefore doesn't know that it is a
                # class)
                "@id": "ex:instr",
                "@type": HUME.Device,
                "isDefinedBy": HUME.MeasuringSystem,
            },
            {
                # An individial relating to a class.
                # Should be converted to an existential restriction.
                "@id": "ex:instr2",
                "@type": HUME.Device,
                "isDefinedBy": HUME.MeasuringInstrument,
            },
            {
                # An individial relating to two classes and an individual.
                # Should be converted to an existential restriction.
                "@id": "ex:instr3",
                "@type": HUME.Device,
                "hasPart": [
                    HUME.MeasuringInstrument,
                    "ex:MyDevice",
                    "ex:instr",
                ],
            },
            {
                # A class relating to a class.
                # Should be converted to an existential restriction.
                # Note that tripper in this case understands that ex:MyDevice
                # is a class even when @type is commented out, because of the
                # `subClassOf` relation.
                "@id": "ex:MyDevice",
                # "@type": "owl:Class",
                "subClassOf": HUME.Device,
                "label": "MyDevice",
                "hasPart": HUME.MeasuringInstrument,
            },
            {
                # A class relating to two classes
                "@id": "ex:MyDevice2",
                "@type": "owl:Class",
                "subClassOf": HUME.Device,
                "label": "MyDevice2",
                "hasPart": [HUME.MeasuringInstrument, "MyDevice"],
            },
            # TODO: for completeness, add tests for individual
            # relating to one individual and individual related to a
            # list of individuals
        ],
    }
    r6 = deepcopy(d6)
    c6 = update_context(r6, ctx.copy())
    update_restrictions(r6, c6)
    res6 = {d["@id"]: d for d in r6["@graph"]}
    assert res6["ex:instr"] == {  # Expect: no conversion
        "@id": "ex:instr",
        "@type": "https://w3id.org/emmo/hume#Device",
        "isDefinedBy": "https://w3id.org/emmo/hume#MeasuringSystem",
    }
    assert res6["ex:instr2"] == {  # Expect: existential restriction
        "@id": "ex:instr2",
        "@type": [
            "https://w3id.org/emmo/hume#Device",
            {
                "@type": "owl:Restriction",
                "owl:onProperty": "rdfs:isDefinedBy",
                "owl:someValuesFrom": "hume:MeasuringInstrument",
            },
        ],
    }
    assert res6["ex:instr3"] == {
        "@id": "ex:instr3",
        "@type": [
            "https://w3id.org/emmo/hume#Device",
            {
                "@type": "owl:Restriction",
                "owl:onProperty": "dcterms:hasPart",
                "owl:someValuesFrom": "hume:MeasuringInstrument",
            },
            {
                "@type": "owl:Restriction",
                "owl:onProperty": "dcterms:hasPart",
                "owl:someValuesFrom": "ex:MyDevice",
            },
        ],
        "hasPart": "ex:instr",
    }
    assert res6["ex:MyDevice"] == {
        "@id": "ex:MyDevice",
        "subClassOf": [
            "https://w3id.org/emmo/hume#Device",
            {
                "@type": "owl:Restriction",
                "owl:onProperty": "dcterms:hasPart",
                "owl:someValuesFrom": "hume:MeasuringInstrument",
            },
        ],
        "label": "MyDevice",
    }
    assert res6["ex:MyDevice2"] == {
        "@id": "ex:MyDevice2",
        "@type": "owl:Class",
        "subClassOf": [
            "https://w3id.org/emmo/hume#Device",
            {
                "@type": "owl:Restriction",
                "owl:onProperty": "dcterms:hasPart",
                "owl:someValuesFrom": "hume:MeasuringInstrument",
            },
            {
                "@type": "owl:Restriction",
                "owl:onProperty": "dcterms:hasPart",
                "owl:someValuesFrom": "ex:MyDevice",
            },
        ],
        "label": "MyDevice2",
    }


def test_literals_not_checked_in_context():
    """Reproduce name collision when a literal value equals a known class
    label. An expected literal should not be checked against the context,
    since it is not intended to be interpreted
    as a reference to neither a class nor an individual.
    """

    from tripper.datadoc import get_context, told
    from tripper.datadoc.dataset import update_restrictions

    prefixes = {"dummy": "https://dummyproject.eu/"}
    context = get_context()

    # Directly add the "missing" class in the context
    context.add_context(
        {"missing": {"@id": "dummy:Missing", "@type": "owl:Class"}}
    )

    assert "missing" in context

    ind = {
        "@id": "dummy:testdata",
        "@type": "https://dummyproject.eu/Dataset",
        "title": "missing",
        "description": "missing",
        "abstract": (
            "this dataset has missing as both title and description to make"
            " sure it does not create problems when there exists a class also"
            " with label missing."
        ),
    }

    doc = told(
        ind,
        context=context,
        prefixes=prefixes,
    )

    update_restrictions(doc, context)

    # Check that the description is correct
    assert doc["description"] == "missing"
    assert doc["abstract"] == (
        "this dataset has missing as both title and description to make"
        " sure it does not create problems when there exists a class also"
        " with label missing."
    )


@pytest.mark.network
def test_datadoc():
    """Test save_datadoc() and acquire()/store()."""

    from dataset_paths import indir

    from tripper import CHAMEO, DCAT, DCTERMS, EMMO, OTEIO, Triplestore
    from tripper.datadoc import acquire, save_datadoc, search, store
    from tripper.datadoc.errors import NoSuchTypeError

    pytest.importorskip("dlite")
    pytest.importorskip("rdflib")

    ts = Triplestore("rdflib")

    # Load data documentation into triplestore
    datadoc = save_datadoc(ts, indir / "semdata.yaml")
    assert isinstance(datadoc, dict)
    # assert "@context" in datadoc

    # Test load dict-representation of a dataset from the triplestore
    SEM = ts.namespaces["sem"]
    SEMDATA = ts.namespaces["semdata"]
    iri = SEMDATA["SEM_cement_batch2/77600-23-001/77600-23-001_5kV_400x_m001"]
    d = acquire(ts, iri, use_sparql=False)
    assert d["@id"] == iri
    assert set(d["@type"]) == {
        DCAT.Dataset,
        DCAT.Resource,
        EMMO.Dataset,
        SEM.SEMImage,
    }
    assert d.inSeries == SEMDATA["SEM_cement_batch2/77600-23-001"]
    assert d.distribution.mediaType == (
        "https://www.iana.org/assignments/media-types/image/tiff"
    )

    assert not acquire(ts, "non-existing")
    assert not acquire(ts, "non-existing", use_sparql=True)

    # Test load using SPARQL - this should give the same result as above
    d2 = acquire(ts, iri, use_sparql=True)
    assert d2 == d

    # Test loading a parser
    PAR = ts.namespaces["par"]
    parser = acquire(ts, PAR.sem_hitachi)
    assert parser["@id"] == PAR.sem_hitachi
    assert parser["@type"] == OTEIO.Parser
    assert parser.configuration == {"driver": "hitachi"}
    assert parser.parserType == "application/vnd.dlite-parse"
    assert parser["@id"] == d.distribution.parser

    # Add generator to distribution (in KB)
    GEN = ts.namespaces["gen"]
    ts.add((d.distribution["@id"], OTEIO.generator, GEN.sem_hitachi))

    # Test saving a generator and add it to the distribution
    dist = acquire(ts, d.distribution["@id"])
    assert dist.generator == GEN.sem_hitachi

    gen = acquire(ts, dist.generator)
    assert gen["@id"] == GEN.sem_hitachi
    assert gen["@type"] == [OTEIO.Generator, OTEIO.Parser]
    assert gen.generatorType == "application/vnd.dlite-generate"

    # Test save dict
    store(
        ts,
        source={
            "@id": SEMDATA.newdistr,
            "mediaType": (
                "https://www.iana.org/assignments/media-types/text/plain"
            ),
        },
        type="Distribution",
        prefixes={"echem": "https://w3id.org/emmo/domain/electrochemistry"},
    )
    newdistr = acquire(ts, SEMDATA.newdistr)
    assert newdistr["@type"] == [DCAT.Distribution, DCAT.Resource]
    assert (
        newdistr.mediaType
        == "https://www.iana.org/assignments/media-types/text/plain"
    )

    # Test load updated distribution
    dd = acquire(ts, iri)
    assert dd.distribution.generator == GEN.sem_hitachi
    del dd.distribution["generator"]
    assert dd == d

    # Test searching the triplestore
    SAMPLE = ts.namespaces["sample"]
    datasets = search(ts, type="Dataset")
    assert search(ts, type="dcat:Dataset") == datasets
    named_datasets = {
        SEMDATA["SEM_cement_batch2/77600-23-001/77600-23-001_5kV_400x_m001"],
        SEMDATA["SEM_cement_batch2/77600-23-001"],
        SEMDATA["SEM_cement_batch2"],
    }
    assert not named_datasets.difference(datasets)

    assert set(search(ts, criteria={"creator.name": "Sigurd Wenner"})) == {
        SEMDATA["SEM_cement_batch2/77600-23-001/77600-23-001_5kV_400x_m001"],
        SEMDATA["SEM_cement_batch2/77600-23-001"],
        SEMDATA["SEM_cement_batch2"],
    }
    assert set(search(ts, type=CHAMEO.Sample)) == {
        SAMPLE["SEM_cement_batch2/77600-23-001"],
    }

    # Filter on more than one type in the search
    assert search(ts, type=["dcat:Dataset", SEM.SEMImage]) == [
        SEMDATA["SEM_cement_batch2/77600-23-001/77600-23-001_5kV_400x_m001"]
    ]

    # Filter on one criterion, but add it as a list
    assert set(search(ts, criteria={"creator.name": ["Sigurd Wenner"]})) == {
        SEMDATA["SEM_cement_batch2/77600-23-001/77600-23-001_5kV_400x_m001"],
        SEMDATA["SEM_cement_batch2/77600-23-001"],
        SEMDATA["SEM_cement_batch2"],
    }

    # Filter on more than one value for a criterion
    assert set(
        search(
            ts,
            criteria={
                "creator.name": ["Sigurd Wenner", "Named Lab Assistant"]
            },
        )
    ) == {
        SEMDATA["SEM_cement_batch2/77600-23-001/77600-23-001_5kV_400x_m001"],
    }

    with pytest.raises(NoSuchTypeError):
        search(ts, type="invalid-type")

    # Find all individuals that has "SEM images"in the title
    assert set(search(ts, regex={"dcterms:title": "SEM images"})) == {
        SEMDATA.SEM_cement_batch2,
        SAMPLE["SEM_cement_batch2/77600-23-001"],
    }
    assert set(search(ts, regex={"dcterms:title": "SEM i[^ ]*s"})) == {
        SEMDATA.SEM_cement_batch2,
        SAMPLE["SEM_cement_batch2/77600-23-001"],
    }

    # Get individual with given IRI
    assert search(ts, criteria={"@id": SEMDATA.SEM_cement_batch2}) == [
        SEMDATA.SEM_cement_batch2,
    ]

    # IRI-valued criteria must be compared as RDF terms rather than strings.
    assert search(
        ts, criteria={"distribution.generator": GEN.sem_hitachi}
    ) == [
        iri,
    ]

    title = "Nested series of SEM images of cement batch2"
    dset = [SEMDATA.SEM_cement_batch2]
    # Search with predefined keyword
    assert search(ts, criteria={"title": title}) == dset
    # Search with prefixed IRIs
    assert search(ts, criteria={"dcterms:title": title}) == dset
    assert search(ts, criteria={DCTERMS.title: title}) == dset
    # Search with full IRI
    assert (
        search(ts, criteria={"http://purl.org/dc/terms/title": title}) == dset
    )
    assert (
        search(
            ts,
            criteria={
                "https://w3id.org/emmo#isDescriptionOf": "https://he-matchmaker.eu/material/concrete1"
            },
        )
    ) == [
        "https://he-matchmaker.eu/data/sem/SEM_cement_batch2/"
        "77600-23-001/77600-23-001_5kV_400x_m001"
    ]


def test_custom_context():
    """Test saving YAML file with custom context to triplestore."""
    from dataset_paths import indir

    from tripper import Triplestore
    from tripper.datadoc import save_datadoc

    ts = Triplestore("rdflib")
    d = save_datadoc(ts, indir / "custom_context.yaml")
    resources = d["@graph"]

    assert resources[0]["@id"] == "kb:sampleA"
    assert resources[0]["fromBatch"] == "kb:batch1"

    assert resources[1]["@id"] == "kb:sampleB"
    assert resources[1]["fromBatch"] == "kb:batch1"

    assert resources[2]["@id"] == "kb:sampleC"
    assert resources[2]["fromBatch"] == "kb:batch2"

    assert resources[3]["@id"] == "kb:batch1"
    assert resources[3]["batchNumber"] == 1

    assert resources[4]["@id"] == "kb:batch2"
    assert resources[4]["batchNumber"] == 2


def test_validate():
    """Test validate datadoc dict."""
    from tripper import Namespace
    from tripper.datadoc import validate
    from tripper.datadoc.errors import ValidateError

    EX = Namespace("http://example.com/ex#")

    d = {
        "@id": EX.data,
        "@type": EX.MyData,
        "creator": {"@id": "John Doe"},
        "title": "Special data",
        "description": "My dataset with some special data ...",
        "theme": "ex:Data",
    }
    validate(d)

    d2 = d.copy()
    d2["unknownKeyword"] = EX.unknownKeyword
    with pytest.raises(ValidateError):
        validate(d2)

    d3 = d.copy()
    d3["distribution"] = "invalid-distribution-iri"
    with pytest.raises(ValidateError):
        validate(d3)


def test_validate_class():
    """Test validate datadoc dict describing a class."""
    from tripper import DCAT, EMMO, OWL, Triplestore
    from tripper.datadoc import validate

    # from tripper.datadoc.errors import ValidateError

    ts = Triplestore("rdflib")
    EX = ts.bind("ex", "http://example.com/ex#")

    d = {
        "@id": EX.MyDataCollection,
        "@type": OWL.Class,
        "subClassOf": [DCAT.DatasetSeries, EMMO.Dataset],
        "hasPart": [DCAT.Dataset, EMMO.Dataset],
        "creator": {"name": "John Doe"},
        "title": "Data Collection",
        "description": "My collection of specialised datasets.",
        "theme": "ex:Data",
    }
    validate(d)

    # TODO: Add more tests with invalid input


def test_validate_valid_input():
    """Test that validate() accepts valid input that it used to reject."""
    from tripper.datadoc import get_context, validate

    a = "http://example.com/ex#a"

    # Multi-valued literals are checked item by item
    validate({"@id": a, "@type": "dcat:Dataset", "keyword": ["a", "b"]})
    validate({"@id": a, "@type": "dcat:Dataset", "byteSize": [1, 2]})

    # Strings that are valid values of the keyword datatype
    for key, value in (
        ("releaseDate", "2025-08-18T00:00:00"),
        ("releaseDate", "2025-08-18T00:00:00+02:00"),
        ("byteSize", "42"),
        ("temporalResolution", "P2D"),
    ):
        validate({"@id": a, "@type": "dcat:Dataset", key: value})

    # Language-tagged values. A list may mix languages: the plain string
    # gets the default language from the context ("en")
    title = {"@value": "Tittel", "@language": "no"}
    validate({"@id": a, "@type": "dcat:Dataset", "title": title})
    validate({"@id": a, "@type": "dcat:Dataset", "title": [title, "Title"]})

    # A restriction (dict) in @type must not make validate() crash.
    # Note that restrictions are not validated: their content is not
    # checked, and they are ignored when finding the resource type.
    restriction = {
        "@type": "owl:Restriction",
        "onProperty": "dcat:distribution",
        "someValuesFrom": "http://example.com/ex#C",
    }
    validate({"@id": a, "@type": restriction})

    # IRIs with query strings and other valid characters
    for iri in (
        "https://clowder.example.com/files/abc?dataset=def&space=ghi",
        "https://docs.google.com/document/d/XX/edit?usp=drive_link&sd=true",
        "https://example.com/a%20b",
        "https://example.com/~user/page",
        "mailto:john@example.com",
    ):
        validate({"@id": a, "@type": "dcat:Dataset", "documentation": iri})

    # Keywords defined only in the context, also in nested resources.
    # "myKey" has no "@type" in the context, so any string is accepted.
    # See test_validate_context_keywords() for keywords with "@type".
    context = get_context(context={"myKey": "http://example.com/ex#myKey"})
    validate(
        {"@id": a, "@type": "dcat:Dataset", "myKey": "x"},
        context=context,
    )
    validate(
        {"@id": a, "@type": "dcat:Dataset", "distribution": {"myKey": "x"}},
        context=context,
    )


def test_validate_context_keywords():
    """Test that values of keywords only defined in the context are
    validated according to the "@type" in the context."""
    from tripper import XSD
    from tripper.datadoc import get_context, validate
    from tripper.datadoc.errors import ValidateError

    EX = "http://example.com/ex#"
    datatypes = {
        "myInt": XSD.integer,
        "myNonNegInt": XSD.nonNegativeInteger,
        "myDouble": XSD.double,
        "myDecimal": XSD.decimal,
        "myBool": XSD.boolean,
        "myDate": XSD.date,
        "myDateTime": XSD.dateTime,
        "myTime": XSD.time,
        "myDuration": XSD.duration,
        "myURI": XSD.anyURI,
        "myString": XSD.string,
    }
    ctx = {k: {"@id": EX + k, "@type": str(v)} for k, v in datatypes.items()}
    ctx["myRef"] = {"@id": EX + "myRef", "@type": "@id"}
    ctx["myText"] = {"@id": EX + "myText", "@language": "en"}
    ctx["myJson"] = {"@id": EX + "myJson", "@type": "@json"}
    context = get_context(context=ctx)

    valid = [
        # "@type": "@id": value must be an IRI or a nested resource
        ("myRef", "http://example.com/ex#b?x=1&y=2"),
        ("myRef", "ex:b"),
        ("myRef", ["ex:b", "ex:c"]),
        ("myRef", {"@id": "ex:b"}),
        # "@type": datatype: value must be valid for this datatype, both
        # as a string and as a Python value
        ("myInt", "42"),
        ("myInt", 42),
        ("myNonNegInt", "0"),
        ("myDouble", "1.5"),
        ("myDouble", 1.5),
        ("myDecimal", "1.5"),
        ("myBool", "true"),
        ("myBool", "0"),
        ("myBool", True),
        ("myDate", "2025-08-18"),
        ("myDateTime", "2025-08-18T00:00:00"),
        ("myDateTime", "2025-08-18T00:00:00+02:00"),
        ("myDateTime", ["2025-08-18T00:00:00", "2025-08-19T00:00:00"]),
        ("myTime", "12:30:00"),
        ("myDuration", "P2D"),
        ("myURI", "https://example.com/a?b=1"),
        ("myString", "anything"),
        # No "@type", but "@language": any string or language-tagged value
        ("myText", "Hello"),
        ("myText", {"@value": "Hei", "@language": "no"}),
        # "@type": "@json": any JSON value, lists are not split
        ("myJson", {"a": [1, 2]}),
        ("myJson", [1, "two", None]),
    ]
    invalid = [
        ("myRef", "not an iri"),
        ("myRef", ["ex:b", "not an iri"]),
        ("myRef", 42),
        ("myInt", "4.2"),
        ("myInt", "abc"),
        ("myNonNegInt", "-1"),
        ("myNonNegInt", -1),
        ("myDouble", "abc"),
        ("myDecimal", "abc"),
        ("myDate", "2025-13-01"),
        ("myDateTime", "not-a-date"),
        ("myDateTime", ["2025-08-18T00:00:00", "not-a-date"]),
        ("myTime", "25:00"),
        ("myDuration", "2 days"),
        ("myString", 42),
    ]

    # Check both at top level and in a nested resource
    for key, value in valid:
        validate({"@id": EX + "a", key: value}, context=context)
        validate(
            {"@id": EX + "a", "distribution": {key: value}}, context=context
        )
    for key, value in invalid:
        with pytest.raises(ValidateError):
            validate({"@id": EX + "a", key: value}, context=context)
        with pytest.raises(ValidateError):
            validate(
                {"@id": EX + "a", "distribution": {key: value}},
                context=context,
            )


def test_validate_invalid_values():
    """Test that validate() rejects values not matching the datatype."""
    from tripper.datadoc import validate
    from tripper.datadoc.errors import ValidateError

    for key, value in (
        ("releaseDate", "not-a-date"),
        ("releaseDate", "2020-13-45T00:00:00"),
        ("byteSize", "abc"),
        ("byteSize", "-1"),
        ("temporalResolution", "2 days"),
    ):
        with pytest.raises(ValidateError):
            validate(
                {
                    "@id": "http://example.com/ex#a",
                    "@type": "dcat:Dataset",
                    key: value,
                }
            )


def test_validate_invalid_iri():
    """Test that validate() rejects invalid IRIs."""
    from tripper.datadoc import validate
    from tripper.datadoc.errors import ValidateError

    for iri in (
        "plainword",
        "not an iri",
        "https://example.com/a b",
        "ex:has space",
        "https://example.com/<a>",
    ):
        with pytest.raises(ValidateError):
            validate(
                {
                    "@id": "http://example.com/ex#a",
                    "@type": "dcat:Dataset",
                    "documentation": iri,
                }
            )


def test_pipeline():
    """Test creating OTEAPI pipeline."""
    pytest.skip("Skip broken OTEAPI")

    from tripper import Triplestore

    otelib = pytest.importorskip("otelib")
    from dataset_paths import indir

    from tripper.datadoc import get_partial_pipeline, save_datadoc

    # Prepare triplestore
    ts = Triplestore("rdflib")
    save_datadoc(ts, indir / "semdata.yaml")

    SEMDATA = ts.namespaces["semdata"]
    iri = SEMDATA["SEM_cement_batch2/77600-23-001/77600-23-001_5kV_400x_m001"]

    client = otelib.OTEClient("python")
    parse = get_partial_pipeline(ts, client, iri, parser=True)

    # The generator was removed for clarity
    # GEN = ts.namespaces["gen"]
    # generate = get_partial_pipeline(
    #     ts, client, iri, generator=GEN.sem_hitachi
    # )
    # assert generate

    # Entity-service doesn't work, so we skip the generate part for now...
    # pipeline = parse >> generate
    pipeline = parse

    pipeline.get()


# Uses the shared Fuseki "test_repo" dataset, see test_backends_sparql.py
@pytest.mark.xdist_group("triplestore")
def test_fuseki():
    """Test save and load dataset with Fuseki."""
    from dataset_paths import indir

    from tripper import Session
    from tripper.datadoc import acquire, delete, store
    from tripper.testutils import service_responds

    session = Session(indir / "session.yaml")
    if not service_responds("http://localhost:3030"):
        pytest.skip("Cannot connect to Fuseki server")
    ts = session.get_triplestore("FusekiTest")

    EX = ts.bind("ex", "http://example.com/ex#")
    d = {
        "@id": EX.exdata,
        "@type": EX.ExData,
        "creator": {"name": "John Doe"},
        "inSeries": EX.series,
        "distribution": {
            "downloadURL": "http://example.com/downloads/exdata.csv",
            "mediaType": (
                "https://www.iana.org/assignments/media-types/text/csv"
            ),
        },
    }

    if ts.has(EX.exdata):
        delete(ts, criteria={"@id": EX.exdata})

    store(ts, d)
    d2 = acquire(ts, EX.exdata)
    assert d2["@id"] == d["@id"]
    assert d2["@type"] == d["@type"]
    assert d2.creator.name == d["creator"]["name"]
    assert d2.inSeries == d["inSeries"]
    assert d2.distribution.downloadURL == d["distribution"]["downloadURL"]
    assert d2.distribution.mediaType == d["distribution"]["mediaType"]


def test_deprecated():
    """Test deprecated save_dict(), load_dict() and search_iris()."""
    from tripper import Triplestore
    from tripper.datadoc import load_dict, save_dict, search_iris

    ts = Triplestore("rdflib")
    EX = ts.bind("ex", "http://example.com/ex#")
    d = {
        "@id": EX.exdata,
        "@type": EX.ExData,
        "creator": {"name": "John Doe"},
        "inSeries": EX.series,
        "distribution": {
            "downloadURL": "http://example.com/downloads/exdata.csv",
            "mediaType": (
                "https://www.iana.org/assignments/media-types/text/csv"
            ),
        },
    }
    with pytest.warns(DeprecationWarning):
        save_dict(ts, d, type="Dataset", prefixes={"ex": EX})

    with pytest.warns(DeprecationWarning):
        d2 = load_dict(ts, EX.exdata)
    assert d2["@id"] == d["@id"]
    assert d2.creator.name == d["creator"]["name"]
    assert d2.distribution.downloadURL == d["distribution"]["downloadURL"]

    with pytest.warns(DeprecationWarning):
        iris = search_iris(ts, criterias={"creator.name": "John Doe"})
    assert iris == [EX.exdata]


def test_store_quantity():
    """Test storing documentation with pint quantities as values."""
    pytest.importorskip("pint")
    pytest.importorskip("rdflib")

    from tripper import RDF, Triplestore
    from tripper.datadoc import store, told
    from tripper.datadoc.errors import InvalidDatadocError
    from tripper.datadoc.keywords import Keywords
    from tripper.literal import SIQuantityDatatype
    from tripper.units import EMMO, get_ureg
    from tripper.units.units import HAS_NUMERICAL_PART

    ureg = get_ureg()
    kw = Keywords()
    kw.add(
        {
            "prefixes": {
                "ex": "http://example.com/",
                "emmo": "https://w3id.org/emmo#",
            },
            "resources": {
                "Dataset": {
                    "iri": "dcat:Dataset",
                    "keywords": {
                        "torque": {"iri": "ex:torque", "range": EMMO.Torque},
                        "length": {"iri": "ex:length", "range": "owl:Thing"},
                        "duration": {
                            "iri": "ex:duration",
                            "datatype": "xsd:double",
                        },
                        "siValue": {
                            "iri": "ex:siValue",
                            "range": "rdfs:Literal",
                            "datatype": SIQuantityDatatype,
                        },
                    },
                }
            },
        }
    )

    # The type of the quantity is taken from the keyword range if given
    d = told({"@id": "ex:d", "torque": ureg.Quantity("3 J")}, keywords=kw)
    assert d["torque"]["@type"] == EMMO.Torque

    with pytest.raises(InvalidDatadocError, match="Datatype property"):
        told({"@id": "ex:d", "duration": ureg.Quantity("3 s")}, keywords=kw)

    # Deprecated emmo:SIQuantityDatatype
    with pytest.deprecated_call():
        d = told({"@id": "ex:d", "siValue": ureg.Quantity("3 s")}, keywords=kw)
    assert d["siValue"] == "3 s"

    ts = Triplestore("rdflib")
    EX = ts.bind("ex", "http://example.com/")
    store(
        ts,
        {
            "@id": "ex:d",
            "@type": "Dataset",
            "torque": ureg.Quantity("3 J"),
            "length": [ureg.Quantity("2 m"), ureg.Quantity("3 m")],
        },
        keywords=kw,
    )
    torque = ts.value(EX.d, EX.torque)
    assert ts.has(torque, RDF.type, EMMO.Torque)
    assert ureg.load_quantity(ts, torque) == ureg.Quantity("3 J")
    lengths = list(ts.objects(EX.d, EX.length))
    assert all(ts.has(iri, RDF.type, EMMO.Length) for iri in lengths)
    assert sorted(ureg.load_quantity(ts, iri).m for iri in lengths) == [2, 3]

    store(
        ts,
        {"@id": "ex:d2", "length": ureg.Quantity("4 m")},
        keywords=kw,
        emmo_version="1.0.3",
    )
    length = ts.value(EX.d2, EX.length)
    assert ts.has(length, HAS_NUMERICAL_PART)
    assert ureg.load_quantity(ts, length) == ureg.Quantity("4 m")


# Context and source used by the tests of the restriction rules below.
# The rules are documented in docs/datadoc/classdoc.md.
RESTRICTION_CONTEXT = {
    "ex": "http://example.com/",
    "hasPart": {"@id": "ex:hasPart", "@type": "@id"},
    "temp": {"@id": "ex:temp", "@type": "xsd:integer"},
    "code": {"@id": "ex:code", "@type": "xsd:string"},
    "note": {"@id": "ex:note"},
    "config": {"@id": "ex:config", "@type": "@json"},
    "ex:Part": {"@type": "owl:Class"},
}


def infer_restrictions(*resources):
    """Return the inferred restriction types for `resources`."""
    from tripper.datadoc.dataset import infer_restriction_types

    source = {
        "@context": RESTRICTION_CONTEXT,
        "@graph": list(resources),
    }
    return infer_restriction_types(source)


def test_restriction_annotation_property():
    """Annotation properties never give restrictions."""
    restrictions = infer_restrictions(
        {"@id": "ex:A", "@type": "owl:Class", "note": "ex:Part"},
        {"@id": "ex:a", "note": "ex:Part"},
    )
    assert restrictions == {}


def test_restriction_object_property_class():
    """An object property with a class value gives a `some` restriction,
    on both classes and individuals."""
    restrictions = infer_restrictions(
        {"@id": "ex:A", "@type": "owl:Class", "hasPart": "ex:Part"},
        {"@id": "ex:a", "hasPart": "ex:Part"},
    )
    assert restrictions == {
        "http://example.com/A": {"http://example.com/hasPart": "some"},
        "http://example.com/a": {"http://example.com/hasPart": "some"},
    }


def test_restriction_object_property_individual():
    """An object property with individuals as values gives a `value`
    restriction on a class, also for a list without classes, but an
    ordinary triple on an individual."""
    restrictions = infer_restrictions(
        {"@id": "ex:A", "@type": "owl:Class", "hasPart": "ex:i1"},
        {"@id": "ex:B", "@type": "owl:Class", "hasPart": ["ex:i1", "ex:i2"]},
        {"@id": "ex:b", "hasPart": ["ex:i1", "ex:i2"]},
    )
    assert restrictions == {
        "http://example.com/A": {"http://example.com/hasPart": "value"},
        "http://example.com/B": {"http://example.com/hasPart": "value"},
    }


def test_restriction_data_property_literal():
    """A data property with a literal value gives a `value` restriction
    on a class, but an ordinary triple on an individual."""
    restrictions = infer_restrictions(
        {
            "@id": "ex:A",
            "@type": "owl:Class",
            "temp": [1, 2],
            "code": "ab:c",  # a literal, even if it looks like a CURIE
            "config": {"driver": "hitachi"},  # a JSON literal
        },
        {"@id": "ex:a", "temp": 3, "code": "abc"},
    )
    assert restrictions == {
        "http://example.com/A": {
            "http://example.com/temp": "value",
            "http://example.com/code": "value",
            "http://example.com/config": "value",
        },
    }


def test_restriction_type_mismatch():
    """An object property with a literal value or a data property with a
    documented resource as value is an error."""
    import pytest

    from tripper.datadoc.errors import DatadocValueError

    with pytest.raises(DatadocValueError):
        infer_restrictions({"@id": "ex:a", "hasPart": 3})

    with pytest.raises(DatadocValueError):
        infer_restrictions({"@id": "ex:a", "temp": {"@id": "ex:t"}})


def test_restriction_data_property_store():
    """A value restriction on a data property is stored with a literal."""
    from tripper import OWL, XSD, Literal, Namespace, Triplestore
    from tripper.datadoc import store

    EX = Namespace("http://example.com/")
    source = {
        "@context": RESTRICTION_CONTEXT,
        "@id": "ex:A",
        "@type": "owl:Class",
        "code": "ab:c",
    }
    ts = Triplestore("rdflib")
    store(ts, source)

    # The value is the literal "ab:c", not the IRI <ab:c>
    (r,) = ts.subjects(OWL.onProperty, EX.code)
    assert ts.value(r, OWL.hasValue) == Literal("ab:c", datatype=XSD.string)
