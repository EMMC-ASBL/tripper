"""Test context module."""

import pytest

pytest.importorskip("pyld")

from tripper.datadoc.context import Context, get_context

# A fixture used by all the tests
ctx = Context()


def test_copy():
    """Test copy() method."""
    copy = ctx.copy()
    assert id(copy) != id(ctx)
    assert copy.ctx == ctx.ctx


def test_add_context():
    """Test add_context() method with dict input."""
    context = {
        "fam": "http://example.com/family#",
        "hasSon": {"@id": "fam:hasSon", "@type": "@id"},
        "hasDaughter": {"@id": "fam:hasDaughter", "@type": "@id"},
        "Son": "fam:Son",
        "Daughter": "fam:Daughter",
    }
    copy = ctx.copy()
    copy.add_context(context)
    assert "fam" in copy.ctx["mappings"]
    assert copy.ctx["mappings"]["fam"]["@id"] == "http://example.com/family#"
    assert copy.ctx["mappings"]["fam"]["_prefix"] is True

    assert "hasSon" in copy.ctx["mappings"]
    assert copy.ctx["mappings"]["hasSon"]["@id"] == (
        "http://example.com/family#hasSon"
    )
    assert copy.ctx["mappings"]["hasSon"]["_prefix"] is False


def test_add_context_seq():
    """Test add_context() method with list input."""
    from dataset_paths import indir

    c = Context(theme=None)
    assert c.get_mappings() == {}

    c.add_context(ctx)
    assert c.get_mappings() == ctx.get_mappings()

    c = Context(theme=None)
    c.add_context(
        [
            str(indir / "semdata-context.json"),
            {"pixel": "http:example.com/pixel"},
        ]
    )
    assert set(c.get_mappings().keys()) == {"fromSample", "pixel"}
    prefixes = c.get_prefixes()
    assert "micro" in prefixes
    assert "dcat" not in prefixes


def test_add_context_invalid():
    """Test add_context() method with invalid input."""
    c = Context(theme=None)
    with pytest.raises(TypeError):
        c.add_context(3)


def test_get_context_dict():
    """Test get_context_dict() method."""
    context = ctx.get_context_dict()
    assert context["adms"] == "http://www.w3.org/ns/adms#"
    assert context["mediaType"] == {
        "@id": "http://www.w3.org/ns/dcat#mediaType",
        "@type": "@id",
    }


def test_get_mappings():
    """Test get_mappings() method."""
    mappings = ctx.get_mappings()
    assert "adms" not in mappings
    assert mappings["mediaType"] == "http://www.w3.org/ns/dcat#mediaType"


def test_get_prefixes():
    """Test get_prefixes() method."""
    prefixes = ctx.get_prefixes()
    assert prefixes["adms"] == "http://www.w3.org/ns/adms#"
    assert "mediaType" not in prefixes


def test_get_properties():
    """Test get_properties() method."""
    properties = ctx.get_properties()
    assert "adms" not in properties  # prefix is not a property
    assert "Document" not in properties  # class is not a property
    assert properties["mediaType"] == "http://www.w3.org/ns/dcat#mediaType"


def test_get_object_properties():
    """Test get_object_properties() method."""
    from tripper import DCTERMS

    objprop = ctx.get_object_properties()
    assert "adms" not in objprop  # prefix is not an object property
    assert "Document" not in objprop  # class is not an object property
    assert "title" not in objprop  # annotation is not an object property
    assert objprop["hasPart"] == DCTERMS.hasPart


def test_get_classes():
    """Test get_prefixes() method."""
    classes = ctx.get_classes()
    assert "adms" not in classes
    assert "mediaType" not in classes
    assert classes["Document"] == "http://xmlns.com/foaf/0.1/Document"


def test_sync_prefixes():
    """Test sync_prefixes() method."""
    from tripper import Triplestore

    ts = Triplestore("rdflib")
    ctx.sync_prefixes(ts)
    ns2 = ts.namespaces.copy()
    pf2 = ctx.get_prefixes().copy()
    # xml cannot be added to `ctx` since it doesn't end with a slash or hash
    # Remove prefixes not ending with slash or hash from ns2
    for prefix, ns in ns2.copy().items():
        if str(ns)[-1] not in "/#":
            del ns2[prefix]
    assert pf2 == ns2

    # Test update=False
    ts.bind("ex", "http://example.com/")
    ctx.add_prefixes({"ex": "http://www.ex.com/"})
    ctx.sync_prefixes(ts, update=False)
    assert str(ts.namespaces["ex"]) == "http://www.ex.com/"
    assert ctx.get_prefixes()["ex"] == "http://www.ex.com/"

    # Test update=True
    ts.bind("ex", "http://example.com/")
    ctx.add_prefixes({"ex": "http://www.ex.com/"})
    ctx.sync_prefixes(ts, update=True)
    assert str(ts.namespaces["ex"]) == "http://example.com/"
    assert ctx.get_prefixes()["ex"] == "http://example.com/"


def test_expand():
    """Test expand() method."""
    from tripper import DCAT, DCTERMS, EMMO
    from tripper.errors import NamespaceError

    assert ctx.expand("mediaType") == DCAT.mediaType
    assert ctx.expand("dcat:mediaType") == DCAT.mediaType
    assert ctx.expand("dcterms:title") == DCTERMS.title
    assert ctx.expand(DCAT.mediaType) == DCAT.mediaType
    assert ctx.expand(DCAT.distribution) == DCAT.distribution
    assert ctx.expand("non-existing") == "non-existing"
    assert ctx.expand("emmo:Atom") == "https://w3id.org/emmo#Atom"

    # Perform namespace expansion as well
    ctx.add_prefixes({"emmo": EMMO})
    assert ctx.expand("emmo:Atom") == EMMO.Atom

    with pytest.raises(NamespaceError):
        ctx.expand("non-existing", strict=True)


def test_prefixed():
    """Test prefixed() method."""
    from tripper.errors import NamespaceError

    prefixed = "dcat:mediaType"
    assert ctx.prefixed("mediaType") == prefixed
    assert ctx.prefixed(prefixed) == prefixed
    assert ctx.prefixed("http://www.w3.org/ns/dcat#mediaType") == prefixed
    assert ctx.prefixed("non-existing", strict=False) == "non-existing"

    with pytest.raises(NamespaceError):
        ctx.prefixed("non-existing")


def test_shortname():
    """Test shortname() method."""
    from tripper.errors import NamespaceError

    assert ctx.shortname("mediaType") == "mediaType"
    assert ctx.shortname("dcat:mediaType") == "mediaType"
    assert ctx.shortname("http://www.w3.org/ns/dcat#mediaType") == "mediaType"
    assert ctx.prefixed("non-existing", strict=False) == "non-existing"

    with pytest.raises(NamespaceError):
        ctx.prefixed("non-existing")


def test_type():
    """Test type() method."""
    from tripper import OWL, RDF, XSD

    assert ctx.type("mediaType") == "@id"
    assert ctx.type("creationDate") == XSD.dateTime
    assert ctx.type("Document") == OWL.Class
    assert ctx.type("format") == RDF.PlainLiteral
    assert not ctx.type("some-individual")  # not in context
    assert (
        ctx.type("some-individual", OWL.NamedIndividual) == OWL.NamedIndividual
    )


def test_expanddoc_compactdoc():
    """Test expanddoc() method."""
    doc = {
        "@context": {
            "@base": "http://example1.com/",
            "@vocab": "http://example2.com/",
            "knows": {"@id": "http://example2.com/knows", "@type": "@vocab"},
        },
        "@id": "fred",
        "knows": [{"@id": "barney", "mnemonic": "the sidekick"}, "barney"],
    }

    context = get_context(context=doc)
    exp = context.expanddoc(doc)

    # PyLD 3.x resolves node @id values against @base during expansion,
    # while older versions may keep relative @id values here.
    legacy_exp = [
        {
            "@id": "fred",
            "http://example2.com/knows": [
                {
                    "@id": "barney",
                    "http://example2.com/mnemonic": [
                        {"@value": "the sidekick"}
                    ],
                },
                {"@id": "http://example2.com/barney"},
            ],
        }
    ]
    modern_exp = [
        {
            "@id": "http://example1.com/fred",
            "http://example2.com/knows": [
                {
                    "@id": "http://example1.com/barney",
                    "http://example2.com/mnemonic": [
                        {"@value": "the sidekick"}
                    ],
                },
                {"@id": "http://example2.com/barney"},
            ],
        }
    ]
    assert exp in (legacy_exp, modern_exp)
    compact = context.compactdoc(exp)
    assert compact == doc


def test_isref():
    """Test isref() method."""
    assert ctx.isref("dcat:distribution") is True
    assert ctx.isref("dcterms:title") is False


def test_is_object_property():
    """Test is_object_property() method."""
    assert ctx.is_object_property("dcat:theme")
    assert not ctx.is_object_property("dcterms:issued")
    assert not ctx.is_object_property("dcterms:title")
    assert not ctx.is_object_property("foaf:Agent")
    assert not ctx.is_object_property("rdfs:subClassOf")
    assert not ctx.is_object_property("rdfs:subPropertyOf")


def test_is_data_property():
    """Test is_data_property() method."""
    assert not ctx.is_data_property("dcat:theme")
    assert ctx.is_data_property("dcterms:issued")
    assert not ctx.is_data_property("dcterms:title")
    assert not ctx.is_data_property("foaf:Agent")
    assert not ctx.is_data_property("rdfs:subClassOf")
    assert not ctx.is_data_property("rdfs:subPropertyOf")


def test_is_datatype():
    """Test is_datatype()."""
    from tripper import OWL, RDF, XSD
    from tripper.datadoc.context import is_datatype
    from tripper.namespace import GEO

    # All IRIs in the XSD namespace and the listed IRIs are datatypes
    assert is_datatype(XSD.double)
    assert is_datatype(XSD.anyURI)
    assert is_datatype("@json")
    assert is_datatype(RDF.JSON)
    assert is_datatype(RDF.langString)
    assert is_datatype(OWL.rational)
    assert is_datatype(GEO.wktLiteral)

    # Classes and other IRIs are not
    assert not is_datatype("@id")
    assert not is_datatype(OWL.Class)
    assert not is_datatype("http://example.com/Foo")


def test_is_data_property_datatype():
    """Test that is_data_property() requires a recognised datatype."""
    from tripper.datadoc import get_context

    c = get_context()
    c.add_context(
        {
            "ex": "http://example.com/",
            "geo": "http://www.opengis.net/ont/geosparql#",
            "temp": {"@id": "ex:temp", "@type": "xsd:double"},
            "shape": {"@id": "ex:shape", "@type": "geo:wktLiteral"},
            "config": {"@id": "ex:config", "@type": "@json"},
            "other": {"@id": "ex:other", "@type": "ex:Foo"},
        }
    )

    # Datatypes given as CURIEs, IRIs or JSON-LD keywords
    assert c.is_data_property("temp")
    assert c.is_data_property("shape")
    assert c.is_data_property("config")

    # A @type that is not a recognised datatype
    assert not c.is_data_property("other")


def test_is_annotation_property():
    """Test is_annotation_property() method."""
    assert not ctx.is_annotation_property("dcat:theme")
    assert not ctx.is_annotation_property("dcterms:issued")
    assert ctx.is_annotation_property("dcterms:title")
    assert not ctx.is_annotation_property("foaf:Agent")
    assert not ctx.is_annotation_property("rdfs:subClassOf")
    assert not ctx.is_annotation_property("rdfs:subPropertyOf")


def test_is_class():
    """Test is_class() method."""
    assert not ctx.is_class("dcat:theme")
    assert not ctx.is_class("dcterms:issued")
    assert not ctx.is_class("dcterms:title")
    assert ctx.is_class("foaf:Agent")
    assert not ctx.is_class("rdfs:subClassOf")
    assert not ctx.is_class("rdfs:subPropertyOf")


def test_to_triplestore():
    """Test to_triplestore() method."""
    from tripper import OWL, RDF, RDFS, Namespace, Triplestore
    from tripper.errors import NamespaceError

    PERS = Namespace("http://example.com/person#")
    FAM = Namespace("http://example.com/family#")
    context = {
        "pers": str(PERS),
        "fam": str(FAM),
        "owl": str(OWL),
        "son": {"@id": "fam:son", "@type": "@id"},
        "daughter": {"@id": "fam:daughter", "@type": "@id"},
        "Son": {"@id": "fam:Son", "@type": "owl:Class"},
        "Daughter": {"@id": "fam:Daughter", "@type": "owl:Class"},
    }
    ctx = get_context(context=context)

    doc1 = {
        "@id": "pers:ada",
        "daughter": "pers:britt",
        "son": "pers:cyril",
    }
    ts1 = Triplestore("rdflib")
    ctx.to_triplestore(ts1, doc1)
    assert set(ts1.triples()) == {
        (PERS.ada, FAM.daughter, PERS.britt),
        (PERS.ada, FAM.son, PERS.cyril),
    }

    doc2 = {
        "@context": {"father": {"@id": "fam:father", "@type": "@id"}},
        "@id": "pers:ada",
        "daughter": "pers:britt",
        "son": "pers:cyril",
        "father": "pers:daniel",
    }
    ts2 = Triplestore("rdflib")
    ctx.to_triplestore(ts2, doc2)
    assert set(ts2.triples()) == {
        (PERS.ada, FAM.daughter, PERS.britt),
        (PERS.ada, FAM.son, PERS.cyril),
        (PERS.ada, FAM.father, PERS.daniel),
    }

    doc3 = [
        {
            "@context": {"father": {"@id": "fam:father", "@type": "@id"}},
            "@id": "pers:ada",
            "daughter": "pers:britt",
            "son": "pers:cyril",
            "father": "pers:daniel",
        },
        {
            "@id": "pers:cyril",
            "daughter": "pers:ewa",
            "son": "pers:fredrik",
        },
    ]
    ts3 = Triplestore("rdflib")
    ctx.to_triplestore(ts3, doc3)
    assert set(ts3.triples()) == {
        (PERS.ada, FAM.daughter, PERS.britt),
        (PERS.ada, FAM.son, PERS.cyril),
        (PERS.ada, FAM.father, PERS.daniel),
        (PERS.cyril, FAM.daughter, PERS.ewa),
        (PERS.cyril, FAM.son, PERS.fredrik),
    }
    ctx = get_context(context=context)
    # OWL restriction values should be interpreted as IRIs
    # when parsed into the triplestore.
    doc4 = {
        "@id": "fam:Son",
        "@type": "owl:Class",
        "subClassOf": {
            "@type": "owl:Restriction",
            "owl:onProperty": "fam:father",
            "owl:someValuesFrom": "fam:Father",
        },
    }
    ts4 = Triplestore("rdflib")
    ctx.to_triplestore(ts4, doc4)
    triples4 = set(ts4.triples())
    print(ts4.serialize())
    subclasses = list(ts4.triples(subject=FAM.Son, predicate=RDFS.subClassOf))
    assert len(subclasses) == 1

    restriction = subclasses[0][2]
    assert (restriction, RDF.type, OWL.Restriction) in triples4
    assert (restriction, OWL.onProperty, FAM.father) in triples4
    assert (restriction, OWL.someValuesFrom, FAM.Father) in triples4

    ctx = get_context(context=context)
    # Same as above, but now the value of `owl:someValuesFrom`
    # is not a valid IRI, so it should raise a NamespaceError when
    # parsed into the triplestore.
    doc5 = {
        "@id": "fam:Son",
        "@type": "owl:Class",
        "subClassOf": {
            "@type": "owl:Restriction",
            "owl:onProperty": "fam:father",
            "owl:someValuesFrom": "Father",
        },
    }

    ts5 = Triplestore("rdflib")
    with pytest.raises(NamespaceError):
        ctx.to_triplestore(ts5, doc5)


def test_base():
    """Test base property."""
    assert ctx.base is None
    ctx.base = "http://base.org/"
    assert ctx.base == "http://base.org/"


def test_processingmode():
    """Test processingMode property."""
    assert ctx.processingMode == "json-ld-1.1"
