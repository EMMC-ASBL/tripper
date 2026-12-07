"""Test the TableDoc class."""

import pytest

pytest.importorskip("pyld")
pytest.importorskip("tablestack")


def test_asdicts():
    """Test the asdicts() method."""

    pytest.importorskip("rdflib")

    from tripper import IANA, Triplestore
    from tripper.datadoc import TableDoc

    td = TableDoc(
        headers=[
            "@id",
            "@type",
            "@type",
            "inSeries",
            "distribution[1].downloadURL",
            "distribution[1].mediaType",
            "distribution[2].downloadURL",
        ],
        data=[
            (
                "ds:s1",
                "onto:T1",
                "onto:T2",
                None,
                "file:///d0.txt",
                IANA["text/plain"],
                "file:///data/",
            ),
            ("ds:d1", "onto:T1", None, "ds:s1", "file:///d1.txt", None, None),
            ("ds:d2", "onto:T2", None, "ds:s1", "file:///d2.txt", None, None),
        ],
        prefixes={
            "onto": "http://example.com/onto#",
            "ds": "http://example.com/datasets#",
        },
        # Replace the "ds" prefix above with this, once the "context" keyword
        # argument is fully implemented.
        # context={
        #    "ds": "http:/example.com/datasets#",
        # },
    )

    s1, d1, d2 = td.asdicts()

    assert s1["@id"] == "ds:s1"
    assert set(s1["@type"]) == {
        "onto:T1",
        "onto:T2",
    }
    assert "inSeries" not in s1
    assert s1["distribution"] == [
        {
            "@type": ["dcat:Distribution", "dcat:Resource"],
            "downloadURL": "file:///d0.txt",
            "mediaType": IANA["text/plain"],
        },
        {
            "@type": ["dcat:Distribution", "dcat:Resource"],
            "downloadURL": "file:///data/",
        },
    ]

    assert d1["@id"] == "ds:d1"
    assert d1["@type"] == "onto:T1"
    assert d1["inSeries"] == "ds:s1"
    assert d1["distribution"] == {
        "@type": ["dcat:Distribution", "dcat:Resource"],
        "downloadURL": "file:///d1.txt",
    }

    assert d2["@id"] == "ds:d2"
    assert d2["@type"] == "onto:T2"
    assert d2["inSeries"] == "ds:s1"
    assert d2["distribution"] == {
        "@type": ["dcat:Distribution", "dcat:Resource"],
        "downloadURL": "file:///d2.txt",
    }

    ts = Triplestore(backend="rdflib")
    td.save(ts)
    print(ts.serialize())


def test_fromdicts():
    """Test the fromdicts() method."""

    pytest.importorskip("rdflib")

    from tripper import Namespace
    from tripper.datadoc import TableDoc

    EX = Namespace("http://example.com/ex#")
    dicts = [
        {"@id": EX.data1, "label": "data1"},
        {
            "@id": EX.data2,
            "distribution": {"downloadURL": "http://example.com/data2"},
        },
    ]
    td = TableDoc.fromdicts(dicts)

    assert td.headers == ["@id", "label", "distribution.downloadURL"]
    assert td.data == [
        [EX.data1, "data1", None],
        [EX.data2, None, "http://example.com/data2"],
    ]


def test_datetime_column():
    """Test that xsd:dateTime cells are stored in the triplestore."""
    pytest.importorskip("rdflib")

    from tripper import DCTERMS, XSD, Literal, Namespace, Triplestore
    from tripper.datadoc import TableDoc

    EX = Namespace("http://example.com/ex#")
    td = TableDoc(
        headers=["@id", "@type", "releaseDate"],
        data=[(EX.a, "dcat:Dataset", "2025-08-18T00:00:00")],
    )
    assert td.asdicts()[0]["releaseDate"] == "2025-08-18T00:00:00"

    ts = Triplestore("rdflib")
    td.save(ts)
    assert ts.has(
        EX.a,
        DCTERMS.issued,
        Literal("2025-08-18T00:00:00", datatype=XSD.dateTime),
    )


def test_csv():
    """Test parsing a csv file."""
    pytest.importorskip("tablestack")
    import io

    from dataset_paths import indir, outdir

    pytest.importorskip("rdflib")

    from tripper import OWL, Namespace, Triplestore
    from tripper.datadoc import TableDoc, acquire
    from tripper.datadoc.context import get_context
    from tripper.literal import Literal

    exp_ontology = Triplestore(backend="rdflib")
    exp_ontology.add(
        (
            "https://w3id.org/emmo/exp/EXP_12345",
            "http://www.w3.org/2004/02/skos/core#prefLabel",
            Literal("ScanningElectronMicroscopyMeasurement"),
        )
    )
    exp_ontology.add(
        (
            "https://w3id.org/emmo/exp/EXP_12345",
            "http://www.w3.org/2004/02/skos/core#altLabel",
            Literal("SEMMeasurement"),
        )
    )
    EXP = Namespace(
        "https://w3id.org/emmo/exp/",
        label_annotations=True,
        triplestore=exp_ontology,
        reload=False,
    )

    context = get_context(theme="ddoc:datadoc")
    context.add_context(
        {
            "ssbd": "https://w3id.org/ssbd/",
            "prov": "http://www.w3.org/ns/prov#",
            "exp": "https://w3id.org/emmo/exp/",
            "owl": "http://www.w3.org/2002/07/owl#",
            "wasDerivedFrom": {
                # should be "prov:wasDerivedFrom" in the table header
                "@id": "prov:wasDerivedFrom",
                "@type": "@id",
            },
            "ssbd:wasDerivedFrom": {
                # should be "https://w3id.org/ssbd/wasDerivedFrom"
                # in the table header
                "@id": "ssbd:wasDerivedFrom",
                "@type": "@id",
            },
            "SEMMeasurement": {
                "@id": "exp:EXP_12345",
                "@type": "owl:Class",
            },
        }
    )

    # Read csv file
    td = TableDoc.parse_csv(
        indir / "semdata.csv",
        context=context,
        prefixes={
            "sem": "https://w3id.com/emmo/domain/sem/0.1#",
            "semdata": "https://he-matchmaker.eu/data/sem/",
            "sample": "https://he-matchmaker.eu/sample/",
            "mat": "https://he-matchmaker.eu/material/",
            "dm": "http://onto-ns.com/meta/characterisation/0.1/SEMImage#",
            "par": "http://sintef.no/dlite/parser#",
            "gen": "http://sintef.no/dlite/generator#",
            "prov": "http://www.w3.org/ns/prov#",
            "dcterms": "http://purl.org/dc/terms/",
            "exp": EXP,
        },
    )

    tddict = td.asdicts()
    img = tddict[0]

    assert img["@id"] == (
        "semdata:SEM_cement_batch2/77600-23-001/77600-23-001_5kV_400x_m001"
    )
    assert (
        img["prov:wasDerivedFrom"] == "semdata:SEM_cement_batch2/77600-23-001"
    )
    assert img["distribution"]["downloadURL"] == (
        "https://github.com/EMMC-ASBL/tripper/raw/refs/heads/master/"
        "tests/input/77600-23-001_5kV_400x_m001.tif"
    )

    assert EXP.ScanningElectronMicroscopyMeasurement == (
        "https://w3id.org/emmo/exp/EXP_12345"
    )
    assert EXP.SEMMeasurement == "https://w3id.org/emmo/exp/EXP_12345"

    # Write the table to a new csv file
    td.write_csv(outdir / "semdata.csv")

    # Write table to string
    with io.StringIO() as f:
        td.write_csv(f)
        s = f.getvalue()

    # Re-read the csv file from the string
    with io.StringIO(s) as f:
        td2 = TableDoc.parse_csv(
            f,
            delimiter=",",
            context=context,
            prefixes={
                "sem": "https://w3id.com/emmo/domain/sem/0.1#",
                "semdata": "https://he-matchmaker.eu/data/sem/",
                "sample": "https://he-matchmaker.eu/sample/",
                "mat": "https://he-matchmaker.eu/material/",
                "dm": "http://onto-ns.com/meta/characterisation/0.1/SEMImage#",
                "par": "http://sintef.no/dlite/parser#",
                "gen": "http://sintef.no/dlite/generator#",
                "exp": EXP,
            },
        )
    assert td2.headers == td.headers
    assert td2.data == td.data

    # Print serialised KB
    ts = Triplestore(backend="rdflib")
    td.save(ts)
    ts.serialize(outdir / "semdata.ttl")
    print(ts.serialize())

    # Test that prefixes are included in the serialisation
    content = (outdir / "semdata.ttl").read_text()
    assert "sem:SEMImageSeries" in content
    expected_restriction = {
        OWL.onProperty: "https://w3id.org/emmo#EMMO_2bb50428_568d_46e8_b8bf_59a4c5656461",
        "@type": OWL.Restriction,
        OWL.someValuesFrom: EXP.EXP_12345,
    }
    sources = (
        "semdata:SEM_cement_batch2/77600-23-001/77600-23-001_5kV_400x_m001",
        "semdata:SEM_cement_batch2/77600-23-001",
        "semdata:SEM_cement_batch2",
    )
    for source in sources:
        info = acquire(ts, source)
        restrictions = [
            entry
            for entry in info["@type"]
            if isinstance(entry, dict)
            and entry.get("@type") == OWL.Restriction
        ]
        assert len(restrictions) == 1
        assert {
            key: restrictions[0][key] for key in expected_restriction
        } == expected_restriction

    sample = acquire(ts, "sample:SEM_cement_batch2/77600-23-001")
    assert not [
        entry
        for entry in sample["@type"]
        if isinstance(entry, dict) and entry.get("@type") == OWL.Restriction
    ]
    assert (
        "https://he-matchmaker.eu/sample/SEM_cement_batch2/77600-23-001",
        "https://w3id.org/emmo#EMMO_2bb50428_568d_46e8_b8bf_59a4c5656461",
        EXP.preparation_process_1234,
    ) in set(ts.triples())

    assert (
        "ssbd:wasDerivedFrom "
        "<https://he-matchmaker.eu/data/sem/SEM_cement_batch2/77600-23-001>"
        in content
    )
    assert (
        "prov:wasDerivedFrom "
        "<https://he-matchmaker.eu/data/sem/SEM_cement_batch2/77600-23-001>"
        in content
    )


def test_csv_duplicated_columns():
    """Test CSV with duplicated columns."""
    pytest.importorskip("tablestack")
    pytest.importorskip("rdflib")

    from dataset_paths import indir, outdir

    from tripper import Namespace
    from tripper.datadoc import TableDoc

    PM = Namespace("https://www.ntnu.edu/physmet/data#")
    prefixes = {"pm": str(PM)}

    td = TableDoc.parse_csv(
        indir / "tem.csv",
        prefixes=prefixes,
    )

    img1, img2, img3 = td.asdicts()

    assert set(img1["@type"]) == {
        "pm:BrightFieldImage",
        "pm:TEMImage",
    }

    td2 = TableDoc.fromdicts([img2, img3], prefixes=prefixes)
    assert td2.headers == [
        "@id",
        "@type",  # TEMImage
        "@type",  # BrightFieldEmage
        "description",
        "distribution.downloadURL",
    ]
    td2.write_csv(outdir / "tem.csv", prefixes=prefixes)


def test_parse_excel():
    """Test parse_excel() method."""
    pytest.importorskip("tablestack")
    pytest.importorskip("openpyxl")

    from dataset_paths import indir

    from tripper import Namespace
    from tripper.datadoc import TableDoc

    PM = Namespace("https://www.ntnu.edu/physmet/data#")
    td = TableDoc.parse_excel(
        excelfile=indir / "tem.xlsx",
        sheet="tem",
        prefixes={"pm": PM},
    )
    d1, d2, d3 = td.asdicts()
    assert d1["@id"] == "pm:TEM_BF_lowmag"
    assert set(d1["@type"]) == {"pm:BrightFieldImage", "pm:TEMImage"}
    assert d1["description"].startswith("Low-magnification TEM ")
    assert d1["distribution"] == {
        "@type": ["dcat:Distribution", "dcat:Resource"],
        "downloadURL": "https://folk.ntnu.no/friisj/temdata/BF_100-at-m5-and-2_001.dm3",
        "format": "dm3",
    }
    assert d2["@id"] == "pm:TEM_BF"
    assert d3["@id"] == "pm:TEM_HAADF"

    # Cell ranges
    td = TableDoc.parse_excel(indir / "tem.xlsx", cellrange="A1:C3")
    assert td.headers == ["@id", "@type[?sep=,]", "description"]
    assert [row[0] for row in td.data] == ["pm:TEM_BF_lowmag", "pm:TEM_BF"]

    td = TableDoc.parse_excel(indir / "tem.xlsx", cellrange="A:B")
    assert td.headers == ["@id", "@type[?sep=,]"]
    assert len(td.data) == 3

    # Full rows, empty columns to the right of the table are skipped
    td = TableDoc.parse_excel(indir / "tem.xlsx", cellrange="1:2")
    assert td.headers[0] == "@id"
    assert td.headers[-1] == "distribution[1].format"
    assert [row[0] for row in td.data] == ["pm:TEM_BF_lowmag"]

    # Parse from a binary stream
    with open(indir / "tem.xlsx", "rb") as f:
        td = TableDoc.parse_excel(f)
    assert len(td.data) == 3


def test_unique_header():
    """Test unique_header() method."""
    from tripper.datadoc import TableDoc

    headers = [
        "@id",
        "@type",
        "@type",
        "inSeries",
        "distribution.downloadURL",
        "distribution.downloadURL",
    ]
    unique_headers = [
        "@id",
        "@type[1]",
        "@type[2]",
        "inSeries",
        "distribution[1].downloadURL",
        "distribution[2].downloadURL",
    ]
    td = TableDoc(headers=headers, data=[])
    assert td.unique_headers() == unique_headers

    td.headers = unique_headers
    assert td.unique_headers() == unique_headers


def test_csvsniff():
    """Test csvsniff()."""
    pytest.importorskip("yaml")
    pytest.importorskip("tablestack")
    from tripper.datadoc.tabledoc import csvsniff

    lines = [
        "A,B,C,D",
        "a,'b,bb','c1;c2;c3;c4',d",
    ]

    # Deprecated, delegates to tablestack
    with pytest.warns(DeprecationWarning):
        dialect = csvsniff("\r\n".join(lines))
    assert dialect.delimiter == ","
    assert dialect.lineterminator == "\r\n"
    assert dialect.quotechar == "'"

    with pytest.warns(DeprecationWarning):
        dialect = csvsniff("\n".join(lines))
    assert dialect.delimiter == ","
    assert dialect.lineterminator == "\n"
    assert dialect.quotechar == "'"


def test_csv_keywords():
    """Test load CSV with custom keywords file."""
    pytest.importorskip("tablestack")
    from dataset_paths import indir

    pytest.importorskip("rdflib")

    from tripper.datadoc import TableDoc

    td = TableDoc.parse_csv(
        indir / "batchdata.csv",
        type="dcat:Dataset",
        keywords=indir / "custom_keywords.yaml",
    )
    batch1 = td.asdicts()[0]
    assert batch1["@type"] == [
        "dcat:Dataset",
        # "dcat:Resource",
        # "emmo:EMMO_194e367c_9783_4bf5_96d0_9ad597d48d9a",
        "myonto:Batch",
    ]
    assert batch1["batchNumber"] == 1


def test_column():
    """Test Column class."""
    from tripper import XSD
    from tripper.datadoc import get_context
    from tripper.datadoc.tabledoc import Column

    col1 = Column("title")
    assert col1.header == "title"
    assert col1.label == ""
    assert not col1.options

    col2 = Column(" title ")
    assert col2.header == "title"

    col3 = Column(" title ", strip=False)
    assert col3.header == " title "

    col4 = Column("distribution[0].accessURL[?sep=,]")
    assert col4.header == "distribution[0].accessURL[?sep=,]"
    assert col4.label == "0"
    assert col4.options == {"sep": ","}

    col5 = Column("profile[?sep=,&unit=m]")
    assert col5.names[0] == "profile"
    assert col5.label == ""
    assert col5.options == {"sep": ",", "unit": "m"}
    assert col5.datatype is None

    col6 = Column("length[unit=m]")
    assert col6.names == ["length"]
    assert col6.label == ""
    assert col6.options == {"unit": "m"}

    col7 = Column("creationDate", context=get_context())
    assert col7.header == "creationDate"
    assert col7.datatype == XSD.dateTime


def test_column_sep():
    """Test the column separation."""

    from tripper.datadoc import TableDoc

    td = TableDoc(
        headers=["@id", "@type[?sep=,]", "dcterms:title"],
        data=[("kb:s1", "kb:T1,kb:T2", "A title, with a comma")],
        prefixes={"kb": "http://example.com/kb#"},
    )
    (s1,) = td.asdicts()
    assert s1["@id"] == "kb:s1"
    assert s1["@type"] == ["kb:T1", "kb:T2"]
    assert s1["dcterms:title"] == "A title, with a comma"


def test_unknown_header():
    """Test that unknown non-IRI headers raise InvalidKeywordError."""

    from tripper.datadoc import TableDoc
    from tripper.datadoc.errors import InvalidKeywordError

    # Plain name not defined in context
    td = TableDoc(headers=["@id", "unknown"], data=[("id1", "value1")])
    with pytest.raises(InvalidKeywordError, match="Unknown keyword/IRI"):
        td.asdicts()

    # Prefixed name with a prefix that is unknown to the context
    td = TableDoc(
        headers=["@id", "unknown:property"], data=[("id1", "value1")]
    )
    with pytest.raises(InvalidKeywordError, match="Unknown keyword/IRI"):
        td.asdicts()


def test_extra_header_iri():
    """Test that headers that are real IRIs are accepted even if they are
    not defined in the context."""

    from tripper.datadoc import TableDoc

    # Full IRI
    td = TableDoc(
        headers=["@id", "http://example.com/unknown"],
        data=[("id1", "value1")],
    )
    (d,) = td.asdicts()
    assert d["http://example.com/unknown"] == "value1"

    # Prefixed name with a prefix known to the context
    td = TableDoc(
        headers=["@id", "dcterms:unknownproperty"], data=[("id1", "value1")]
    )
    (d,) = td.asdicts()
    assert d["dcterms:unknownproperty"] == "value1"

    # Prefixed name with a user-provided prefix
    td = TableDoc(
        headers=["@id", "ex:prop"],
        data=[("id1", "value1")],
        prefixes={"ex": "http://example.com/"},
    )
    (d,) = td.asdicts()
    assert d["ex:prop"] == "value1"


def test_unknown_header_csv(tmp_path):
    """Test that parsing a csv file with an unknown header raises."""
    pytest.importorskip("tablestack")

    from tripper.datadoc import TableDoc
    from tripper.datadoc.errors import InvalidKeywordError

    csvfile = tmp_path / "unknown.csv"
    csvfile.write_text("@id,unknown\nid1,value1\n")
    with pytest.raises(InvalidKeywordError, match="Unknown keyword/IRI"):
        TableDoc.parse_csv(csvfile).asdicts()


def test_fromtable():
    """Test fromtable() method."""
    tablestack = pytest.importorskip("tablestack")

    from tripper.datadoc import TableDoc

    table = tablestack.Table(
        name="datasets",
        headers=["@id", "title"],
        rows=[["ex:d1", "First"], ["ex:d2", "Second"]],
    )
    td = TableDoc.fromtable(table, prefixes={"ex": "http://example.com/"})
    assert td.headers == ["@id", "title"]
    assert td.data == [["ex:d1", "First"], ["ex:d2", "Second"]]


def test_astable():
    """Test astable() method."""
    pytest.importorskip("tablestack")

    from tripper.datadoc import TableDoc

    td = TableDoc(
        headers=["@id", "http://purl.org/dc/terms/title"],
        data=[["ex:d1", "First"]],
    )

    # Headers are kept as is without prefixes
    table = td.astable(name="datasets")
    assert table.name == "datasets"
    assert table.headers == ["@id", "http://purl.org/dc/terms/title"]
    assert table.rows == [["ex:d1", "First"]]

    # Headers are compacted with prefixes
    table = td.astable(prefixes={"dcterms": "http://purl.org/dc/terms/"})
    assert table.headers == ["@id", "dcterms:title"]


def test_parse_csv_sources():
    """Test parse_csv() from a file URL, streams and a list of lines."""
    import io

    pytest.importorskip("tablestack")
    pytest.importorskip("rdflib")
    from dataset_paths import indir

    from tripper.datadoc import TableDoc

    csvfile = indir / "tem.csv"
    content = csvfile.read_text()
    expected = TableDoc.parse_csv(csvfile)

    # All sources give the same headers and data as the file
    sources = [
        csvfile.as_uri(),
        io.StringIO(content),
        io.BytesIO(content.encode()),
        content.splitlines(),
    ]
    for source in sources:
        td = TableDoc.parse_csv(source)
        assert td.headers == expected.headers
        assert td.data == expected.data
