"""Test the structure of profiles."""

import json
import re
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("pyld")  # needed by tripper.datadoc

from dataset_paths import indir, rootdir

from tripper.datadoc.errors import (
    ProfileError,
    ProfileWarning,
    ValidationError,
)
from tripper.datadoc.profile import Profile, ValidationReport
from tripper.datadoc.structure import Statement, Structure

PROFILE = indir / "profiles" / "measurement.json"
DOCS = rootdir / "docs" / "datadoc"
EMMO = "https://w3id.org/emmo#"
DCAT = "http://www.w3.org/ns/dcat#"
KB = "http://example.com/kb/"


def load_profile():
    """Return the measurement profile, without unit resolution."""
    return Profile.load(PROFILE, units=False)


#: Keywords added to the measurement profile by `profile_with()`
EXTRA_KEYWORDS = [
    {
        "keyword": "comment",
        "mapsTo": "rdfs:comment",
        "propertyType": "annotation",
    },
    {"keyword": "related", "propertyType": "object"},  # no mapsTo
    {"keyword": "label", "propertyType": "annotation"},  # no mapsTo
    {
        "keyword": "seeAlso",
        "mapsTo": "rdfs:seeAlso",
        "propertyType": "annotation",
    },
    {
        "keyword": "inputOf",
        "mapsTo": "emmo:EMMO_36e69413_8c59_4799_946c_10b05d266e22",
        "inverse": True,
    },
]


def profile_with(statements, keywords=()):
    """Return the keywords and prefixes of the measurement profile with
    the given structure statements and additional keywords."""
    d = json.loads(PROFILE.read_text(encoding="utf-8"))
    d["keywords"].extend(keywords)
    d["structure"] = statements
    return Profile.from_dict(d, units=False)


def structure_errors(statements):
    """Return the error message for a profile with the given structure
    statements."""
    with pytest.raises(ProfileError) as excinfo:
        profile_with(statements)
    return str(excinfo.value)


def doc_block(path, pattern):
    """Return the first group of `pattern` in documentation file `path`."""
    text = (DOCS / path).read_text(encoding="utf-8")
    return re.search(pattern, text, re.S).group(1)


# ----------------------------------------------------------------------
# Representations
# ----------------------------------------------------------------------
def test_json_matches_docs():
    """The JSON representation is the one in the profile reference."""
    profile = load_profile()
    documented = doc_block(
        "profile-reference.md", r'```json\n"structure": (\[.*?\])\n```'
    )
    assert profile.structure.asdicts() == json.loads(documented)


def test_table_matches_docs():
    """The table representation is the one in the profile reference."""
    profile = load_profile()
    documented = doc_block(
        "profile-reference.md",
        r"is represented as:\n\n(\| subject .*?)\n\n",
    )
    rows = [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in documented.splitlines()
        if not line.startswith("|--")
    ]
    assert profile.structure.table() == rows


def test_mermaid_matches_docs():
    """The Mermaid diagram is the one in the profile documentation."""
    profile = load_profile()
    documented = doc_block(
        "profiles.md",
        r'<a id="measurement-example-figure"></a>\n```mermaid\n(.*?)```',
    )
    assert profile.structure.mermaid() == documented


def test_mermaid_optional():
    """Optional properties are only shown on request, with a final `?`."""
    structure = Structure(
        [
            {"subject": "a1", "predicate": "a", "object": "ex:A"},
            {"subject": "a1", "predicate": "p", "conformance": "optional"},
            {
                "subject": "a1",
                "predicate": "q",
                "object": "_:b",
                "options": "conformance=optional",
            },
        ]
    )
    # Hidden by default
    mermaid = structure.mermaid(config=False)
    assert mermaid.startswith("flowchart LR\n  a1[ex:A]\n  _:b[ ]\n")
    assert "-." not in mermaid

    # Shown with a final `?`
    mermaid = structure.mermaid(optional=True, config=False)
    assert "  a1[ex:A<br>- p?]\n" in mermaid
    assert "  a1 -.q?.-> _:b\n" in mermaid


def test_statement_options():
    """Options are parsed from and written to the options column."""
    st = Structure(
        [
            {
                "subject": "s",
                "predicate": "a",
                "object": "ex:S",
                "options": "shared=TRUE",
            }
        ]
    ).statements[0]
    assert st == Statement("s", "a", "ex:S", shared=True)
    assert st.options == "shared=true"
    assert st.asdict() == {
        "subject": "s",
        "predicate": "a",
        "object": "ex:S",
        "shared": True,
    }


def test_parse_errors():
    """Statements that cannot be parsed are reported together."""
    with pytest.raises(ProfileError) as excinfo:
        Structure(
            [
                {"subject": "s", "predicate": "p", "options": "level=high"},
                {"subject": "s", "predicate": "p", "conformance": "maybe"},
                {"predicate": "p", "colour": "red"},
            ]
        )
    msg = str(excinfo.value)
    assert "structure row 2: unknown option 'level'" in msg
    assert "structure row 3: invalid conformance 'maybe'" in msg
    assert "structure row 4: unknown keys: colour" in msg
    assert "structure row 4: missing subject" in msg


# ----------------------------------------------------------------------
# Saving and loading
# ----------------------------------------------------------------------
def test_save_load_json():
    """The structure survives a round trip through JSON."""
    profile = load_profile()
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "profile.json"
        profile.save(path)
        loaded = Profile.load(path, units=False)
    assert loaded.structure.statements == profile.structure.statements


def test_save_load_csv():
    """The structure is saved to and loaded from `structure.csv`."""
    profile = load_profile()
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "profile"
        profile.save(path, format="csv")
        assert (
            (path / "structure.csv")
            .read_text()
            .startswith(
                "subject,predicate,object,options\n"
                "measurements,a,emmo:Measurement,\n"
            )
        )
        loaded = Profile.load(path, format="csv", units=False)
    assert loaded.structure.statements == profile.structure.statements


def test_save_load_excel():
    """The structure is saved to and loaded from the `structure` sheet."""
    profile = load_profile()
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "profile.xlsx"
        profile.save(path)
        loaded = Profile.load(path, units=False)
    assert loaded.structure.statements == profile.structure.statements


def test_no_structure():
    """A profile without structure has no structure sheet or key."""
    profile = Profile(
        [{"keyword": "title", "mapsTo": "ex:title", "range": "@en"}],
        prefixes={"ex": "http://example.com/"},
    )
    assert profile.structure is None
    assert "structure" not in profile.asdict()
    assert "structure" not in profile.tables()


# ----------------------------------------------------------------------
# Queries
# ----------------------------------------------------------------------
def test_nodes():
    """Nodes, their kinds and the nodes with their own tables."""
    structure = load_profile().structure
    kinds = {label: node.kind for label, node in structure.nodes.items()}
    assert kinds == {
        "measurements": "individual",
        "substances": "individual",
        "datasets": "individual",
        "Techniques": "class",
        "_:technique": "bnode",
        "_:distribution": "bnode",
    }
    assert structure.nodes["substances"].shared
    assert structure.template_nodes() == [
        "measurements",
        "datasets",
        "Techniques",
    ]

    # Classes of class nodes are resolved to their parents
    assert structure.class_iri("datasets") == "emmo:Dataset"
    assert structure.class_iri("_:technique") == (
        "chameo:CharacterisationTechnique"
    )


def test_headers():
    """Template headers include the properties of blank nodes."""
    structure = load_profile().structure
    assert structure.headers("datasets") == {
        "title": "mandatory",
        "releaseDate": "mandatory",
        "distribution.downloadURL": "mandatory",
        "distribution.accessURL": "recommended",
        "distribution.mediaType": "mandatory",
    }
    # An empty blank node is an ordinary header
    assert structure.headers("measurements") == {
        "date": "mandatory",
        "hasInput": "mandatory",
        "hasOutput": "mandatory",
        "technique": "recommended",
    }


# ----------------------------------------------------------------------
# Validation of the structure
# ----------------------------------------------------------------------
def test_check_node_type():
    """Non-blank nodes need an `a` or a `subClassOf` statement."""
    msg = structure_errors(
        [
            {"subject": "datasets", "predicate": "title"},
            {"subject": "x", "predicate": "a", "object": "ex:X"},
            {"subject": "x", "predicate": "subClassOf", "object": "ex:Y"},
        ]
    )
    assert "node 'datasets' has no `a` or `subClassOf` statement" in msg
    assert "node 'x' has more than one `a` or `subClassOf`" in msg


def test_check_classes():
    """Objects of `a` must be class IRIs or class nodes."""
    msg = structure_errors(
        [
            {"subject": "datasets", "predicate": "a", "object": "Datasets"},
            {"subject": "x", "predicate": "a", "object": "datasets"},
            {"subject": "y", "predicate": "a", "object": "foo:Y"},
        ]
    )
    assert "row 2: 'Datasets' is neither a class IRI nor the label" in msg
    assert (
        "row 3: the object of `a` must be a class IRI or the label of a "
        "class node, not individual node 'datasets'" in msg
    )
    assert "row 4: unknown prefix 'foo' in 'foo:Y'" in msg


def test_check_predicates():
    """Predicates must be keywords, and only object properties may have
    objects."""
    msg = structure_errors(
        [
            {
                "subject": "datasets",
                "predicate": "a",
                "object": "emmo:Dataset",
            },
            {"subject": "datasets", "predicate": "colour"},
            {"subject": "datasets", "predicate": "title", "object": "_:t"},
            {"subject": "datasets", "predicate": "hasInput", "object": "x"},
            {"subject": "datasets", "predicate": "hasOutput", "object": "a b"},
        ]
    )
    assert "row 3: unknown keyword 'colour'" in msg
    assert "row 4: 'title' is a data property and cannot have an object" in msg
    assert "row 5: unknown node 'x'" in msg
    assert "row 6: the object 'a b' is not a node label or a blank node" in msg


def test_check_options():
    """`shared` is only allowed on `a` statements of non-blank nodes."""
    msg = structure_errors(
        [
            {
                "subject": "datasets",
                "predicate": "a",
                "object": "emmo:Dataset",
            },
            {"subject": "datasets", "predicate": "title", "shared": True},
            {
                "subject": "_:b",
                "predicate": "a",
                "object": "ex:B",
                "shared": True,
            },
            {
                "subject": "x",
                "predicate": "a",
                "object": "ex:X",
                "conformance": "recommended",
            },
        ]
    )
    assert "row 3: `shared` is only allowed on `a` statements" in msg
    assert "row 4: a blank node cannot be shared" in msg
    assert "row 5: `conformance` is not allowed on `a` statements" in msg


def test_check_cycles():
    """Cycles of blank nodes are not allowed, since they would give
    infinitely nested headers."""
    msg = structure_errors(
        [
            {
                "subject": "datasets",
                "predicate": "a",
                "object": "emmo:Dataset",
            },
            {"subject": "datasets", "predicate": "hasInput", "object": "_:a"},
            {"subject": "_:a", "predicate": "hasInput", "object": "_:b"},
            {"subject": "_:b", "predicate": "hasOutput", "object": "_:a"},
        ]
    )
    assert "cycle of blank nodes: _:a -> _:b -> _:a" in msg
    assert "_:b -> _:a -> _:b" not in msg  # reported once


def test_check_duplicates():
    """Duplicated statements are errors."""
    msg = structure_errors(
        [
            {
                "subject": "datasets",
                "predicate": "a",
                "object": "emmo:Dataset",
            },
            {"subject": "datasets", "predicate": "title"},
            {"subject": "datasets", "predicate": "title"},
        ]
    )
    assert "row 4: duplicated statement" in msg


# ----------------------------------------------------------------------
# Validation of documentation tables
# ----------------------------------------------------------------------
def test_table_conformance():
    """The conformance of the structure applies to the table."""
    profile = load_profile()
    report = ValidationReport()
    dicts = profile.table_to_dicts(
        ["@id", "title", "releaseDate", "distribution.downloadURL"],
        [
            ["kb:d1", "D1", "2020-01-01", "http://example.com/d1.csv"],
            ["kb:d2", "", "2020-01-01", ""],
        ],
        report=report,
        node="datasets",
    )
    messages = [str(issue) for issue in report.issues]
    assert messages == [
        "warning: row 2, header 'distribution.accessURL': missing value for "
        "recommended property of node 'datasets'",
        "error: row 2, header 'distribution.mediaType': missing value for "
        "mandatory property of node 'datasets'",
        "error: row 3, header 'title': missing value for mandatory header",
        "error: row 3, header 'distribution': missing value for mandatory "
        "property of node 'datasets'",
    ]

    # The classes of the node and of the blank node are added.  EMMO
    # labels are not resolved without units
    assert dicts[0]["@type"] == f"{EMMO}Dataset"
    assert dicts[0]["distribution"] == {
        "downloadURL": "http://example.com/d1.csv",
        "@type": f"{DCAT}Distribution",
    }


def test_table_bracket_options():
    """Bracket options win over the conformance of the structure."""
    profile = load_profile()
    report = ValidationReport()
    profile.table_to_dicts(
        ["@id", "title[conformance=optional]", "releaseDate", "distribution"],
        [["kb:d1", "", "2020-01-01", "kb:dist"]],
        report=report,
        node="datasets",
    )
    assert report.ok
    assert not report.issues


def test_table_extra_header():
    """Headers that are not properties of the node are accepted."""
    profile = load_profile()
    report = ValidationReport()
    profile.table_to_dicts(
        ["@id", "date", "hasInput", "hasOutput", "technique", "title"],
        [["kb:m1", "2020-01-01", "kb:s1", "kb:d1", "kb:t1", "M1"]],
        report=report,
        node="measurements",
    )
    assert not report.issues


def test_table_unknown_node():
    """Checking against an unknown node or a blank node is an error."""
    profile = load_profile()
    with pytest.raises(ValueError, match="no node 'samples'"):
        profile.table_to_dicts(["@id"], [["kb:x"]], node="samples")
    with pytest.raises(ValueError, match="is a blank node"):
        profile.table_to_dicts(["@id"], [["kb:x"]], node="_:distribution")


def test_tabledoc_node_from_file_name():
    """The node is inferred from the file stem of a CSV file."""
    pytest.importorskip("tablestack")
    from tripper.datadoc import TableDoc

    profile = load_profile()
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "datasets.csv"
        path.write_text("@id,title\nkb:d1,D1\n", encoding="utf-8")
        td = TableDoc.parse_csv(path, profile=profile)
        other = TableDoc.parse_csv(path, profile=profile, node="measurements")
    assert td.node == "datasets"
    assert other.node == "measurements"


# ----------------------------------------------------------------------
# Generated artifacts
# ----------------------------------------------------------------------
def test_template_per_node():
    """The template has one sheet per node, with the node's properties."""
    from tripper.datadoc.generate import generate_template

    wb = generate_template(load_profile(), include_profile=True)
    assert wb.sheetnames == [
        "measurements",
        "datasets",
        "Techniques",
        "profile_metadata",
        "prefixes",
        "keywords",
        "structure",
    ]
    ws = wb["datasets"]
    cells = {c.value: c for c in ws[1]}
    assert list(cells) == [
        "@id",
        "title",
        "releaseDate",
        "distribution.downloadURL",
        "distribution.accessURL",
        "distribution.mediaType",
    ]

    # Highlighted according to the conformance in the structure
    assert cells["title"].fill.fgColor.rgb.endswith("F4B6B6")
    assert cells["distribution.accessURL"].fill.fgColor.rgb.endswith("FFE699")


def test_template_selected_nodes():
    """Templates for selected nodes."""
    from tripper.datadoc.generate import generate_template

    profile = load_profile()
    wb = generate_template(profile, nodes=["Techniques"])
    assert wb.sheetnames == ["Techniques"]

    # Without nodes, the headers of the profile are used
    wb = generate_template(profile, headers=["title"])
    assert wb.sheetnames == ["data"]

    with pytest.raises(ValueError, match="is a blank node"):
        generate_template(profile, nodes=["_:distribution"])


def test_generate_csv_template():
    """One CSV template per node, named after the node label."""
    from tripper.datadoc.generate import generate_csv_template

    profile = load_profile()
    with tempfile.TemporaryDirectory() as tmpdir:
        templates = generate_csv_template(profile, Path(tmpdir) / "templates")
        files = sorted(p.name for p in (Path(tmpdir) / "templates").iterdir())

    # One file per node that is documented in its own table
    assert list(templates) == ["measurements", "datasets", "Techniques"]
    assert files == ["Techniques.csv", "datasets.csv", "measurements.csv"]

    # The headers are the properties of the node
    assert templates["datasets"] == (
        "@id,title,releaseDate,distribution.downloadURL,"
        "distribution.accessURL,distribution.mediaType\n"
    )

    # Selected nodes
    templates = generate_csv_template(profile, nodes=["Techniques"])
    assert list(templates) == ["Techniques"]


def test_shacl_per_node():
    """Each documented node label gives a node shape."""
    pytest.importorskip("rdflib")
    import rdflib

    from tripper.datadoc.generate import generate_shacl

    sh = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    base = "https://w3id.org/emmo/domain/test/measurement#"
    ttl = generate_shacl(load_profile()).serialize(format="turtle")
    g = rdflib.Graph().parse(data=ttl, format="turtle")
    shapes = set(g.subjects(rdflib.RDF.type, sh.NodeShape))
    named = {str(s) for s in shapes if isinstance(s, rdflib.URIRef)}
    assert named == {
        f"{base}measurementsShape",
        f"{base}datasetsShape",
        f"{base}TechniquesShape",
    }
    datasets = rdflib.URIRef(f"{base}datasetsShape")
    assert g.value(datasets, sh.targetClass) == rdflib.URIRef(f"{EMMO}Dataset")

    # The distribution has a class and a node shape
    prop = next(
        p
        for p in g.objects(datasets, sh.property)
        if str(g.value(p, sh.name)) == "distribution"
    )
    assert g.value(prop, sh["class"]) == rdflib.URIRef(f"{DCAT}Distribution")
    assert (g.value(prop, sh.node), rdflib.RDF.type, sh.NodeShape) in g


def test_shacl_shared_class():
    """Node labels with the same class are targeted via their relations."""
    pytest.importorskip("rdflib")
    from tripper.datadoc.generate import generate_shacl

    profile = profile_with(
        [
            {
                "subject": "measurements",
                "predicate": "a",
                "object": "emmo:Measurement",
            },
            {
                "subject": "measurements",
                "predicate": "hasInput",
                "object": "inputs",
            },
            {
                "subject": "measurements",
                "predicate": "hasOutput",
                "object": "outputs",
            },
            {
                "subject": "inputs",
                "predicate": "a",
                "object": "emmo:Substance",
            },
            {
                "subject": "outputs",
                "predicate": "a",
                "object": "emmo:Substance",
            },
        ]
    )
    ttl = generate_shacl(profile).serialize(format="turtle")
    assert (
        "sh:targetObjectsOf emmo:EMMO_36e69413_8c59_4799_946c_10b05d266e22"
        in ttl
    )
    assert (
        "sh:targetObjectsOf emmo:EMMO_c4bace1d_4db0_4cd3_87e9_18122bae2840"
        in ttl
    )
    assert "sh:targetClass emmo:Substance" not in ttl


def test_markdown_structure():
    """The Markdown documentation shows the structure as a diagram and a
    table."""
    from tripper.datadoc.generate import generate_html, generate_markdown

    profile = load_profile()
    md = generate_markdown(profile)
    assert "## Structure\n\n```mermaid\n---\n" in md
    assert "  datasets --distribution--> _:distribution\n" in md
    assert (
        '| datasets | <a href="#keyword-title"><code>title</code></a> |  |  |'
        in md
    )

    # The standalone HTML page has no Mermaid diagram, only the table
    html = generate_html(profile)
    assert "<h2>Structure</h2>" in html
    assert "mermaid" not in html


def test_cli_validate_node():
    """`datadoc profile validate` checks a table against the node with
    the same label as the file stem."""
    pytest.importorskip("tablestack")
    pytest.importorskip("rdflib")
    from tripper.datadoc.clitool import main

    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "datasets.csv"
        path.write_text(
            "@id,title,releaseDate,distribution.downloadURL,"
            "distribution.mediaType\n"
            "kb:d1,D1,2020-01-01,http://example.com/d1.csv,text/csv\n",
            encoding="utf-8",
        )
        args = ["profile", "validate", "--no-units", str(PROFILE), str(path)]
        assert main(args) == 0
        # Checked against another node, the table has errors
        assert main(args + ["--node", "measurements"]) == 1


def test_structure_basics():
    """Representation, length and lookup of nodes."""
    structure = Structure.from_rows(
        [
            ["subject", "predicate", "object", "options"],
            ["datasets", "a", "emmo:Dataset", ""],
            [None, None, None, None],  # empty rows are skipped
            ["datasets", "title", "", ""],
        ]
    )
    assert repr(structure) == "<Structure with 1 nodes and 2 statements>"
    assert len(structure) == 2
    assert structure.node("datasets").type == "emmo:Dataset"
    with pytest.raises(KeyError, match="no node 'samples'"):
        structure.node("samples")


def test_more_parse_errors():
    """Statements that are not dicts, invalid options and values."""
    with pytest.raises(ProfileError) as excinfo:
        Structure(
            [
                "datasets a emmo:Dataset",
                {"subject": "s", "predicate": "p", "options": "shared"},
                {
                    "subject": "s",
                    "predicate": "a",
                    "object": "ex:S",
                    "shared": "true",
                    "options": "shared=true",
                },
                {"subject": "s"},
                {"subject": "t", "predicate": "a", "shared": "maybe"},
            ]
        )
    msg = str(excinfo.value)
    assert (
        "structure row 2: expected a dict, got 'datasets a emmo:Dataset'"
        in msg
    )
    assert (
        "structure row 3: invalid option 'shared'.  Expected key=value" in msg
    )
    assert "structure row 4: option 'shared' given twice" in msg
    assert "structure row 5: missing predicate" in msg
    assert "structure row 6: `shared`: " in msg


def test_check_statements():
    """Invalid labels, missing objects and predicates that cannot be
    used."""
    msg = structure_errors(
        [
            {"subject": "1x", "predicate": "a", "object": "ex:X"},
            {"subject": "datasets", "predicate": "a"},
            {"subject": "_:b", "predicate": "subClassOf", "object": "ex:B"},
            {"subject": "_:b", "predicate": "@type"},
            {
                "subject": "Techniques",
                "predicate": "subClassOf",
                "object": "ex:T",
            },
            {
                "subject": "Techniques",
                "predicate": "elucidation",
                "object": "_:b",
            },
        ]
    )
    assert "row 2: invalid node label '1x'" in msg
    assert "row 3: missing object of `a`" in msg
    assert "row 4: a blank node cannot be a class" in msg
    assert "row 5: '@type' cannot be used as predicate.  Use `a`" in msg
    assert (
        "row 7: 'elucidation' is an annotation property and cannot have an "
        "object"
    ) in msg


def test_mermaid_quoting():
    """Labels with special characters are quoted in Mermaid."""
    structure = Structure(
        [{"subject": "a1", "predicate": "a", "object": 'ex:A("B")'}]
    )
    assert '  a1["ex:A(#quot;B#quot;)"]\n' in structure.mermaid(config=False)


# ----------------------------------------------------------------------
# Structure argument of Profile
# ----------------------------------------------------------------------
def test_profile_structure_argument():
    """The structure may be given as a Structure object."""
    structure = Structure(
        [{"subject": "datasets", "predicate": "a", "object": "emmo:Dataset"}]
    )
    d = json.loads(PROFILE.read_text(encoding="utf-8"))
    profile = Profile(
        d["keywords"], d["prefixes"], structure=structure, units=False
    )
    assert profile.structure is structure

    # A string is not a list of statements
    with pytest.raises(ProfileError, match="expected a list of statements"):
        Profile(d["keywords"], d["prefixes"], structure="x", units=False)


# ----------------------------------------------------------------------
# Class nodes and node selection
# ----------------------------------------------------------------------
def test_table_class_node():
    """Rows of a class node are classes with the parent class of the node
    as superclass."""
    profile = load_profile()
    report = ValidationReport()
    dicts = profile.table_to_dicts(
        ["@id", "@type[sep=;]", "elucidation"],
        [
            ["kb:XRD", "", "X-ray diffraction."],
            ["kb:SEM", "kb:Microscopy;owl:Class", "Scanning microscopy."],
            ["kb:TEM", "kb:Microscopy", "Transmission microscopy."],
            ["kb:AFM", "kb:Microscopy;kb:Probe", "Atomic force microscopy."],
        ],
        report=report,
        node="Techniques",
    )
    assert report.ok
    owl_class = "http://www.w3.org/2002/07/owl#Class"
    parent = (
        "https://w3id.org/emmo/domain/characterisation-methodology/"
        "chameo#CharacterisationTechnique"
    )
    subclassof = "http://www.w3.org/2000/01/rdf-schema#subClassOf"
    assert dicts[0] == {
        "@id": f"{KB}XRD",
        "elucidation": "X-ray diffraction.",
        "@type": owl_class,
        subclassof: {"@id": parent},
    }
    # Existing types are kept
    assert dicts[1]["@type"] == [f"{KB}Microscopy", owl_class]
    assert dicts[2]["@type"] == [f"{KB}Microscopy", owl_class]
    assert dicts[3]["@type"] == [f"{KB}Microscopy", f"{KB}Probe", owl_class]


def test_table_node_without_structure():
    """A node cannot be given if the profile has no structure."""
    profile = Profile(
        [{"keyword": "title", "mapsTo": "ex:title", "range": "@en"}],
        prefixes={"ex": "http://example.com/"},
    )
    with pytest.raises(ValueError, match="the profile has no structure"):
        profile.table_to_dicts(["@id"], [["ex:x"]], node="datasets")
    with pytest.raises(ValueError, match="the profile has no structure"):
        profile.check_relations({"datasets": []})


def test_tabledoc_no_node():
    """node=False turns off the inference of the node."""
    pytest.importorskip("tablestack")
    from tripper.datadoc import TableDoc

    profile = load_profile()
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "datasets.csv"
        path.write_text("@id,title\nkb:d1,D1\n", encoding="utf-8")
        td = TableDoc.parse_csv(path, profile=profile, node=False)
    assert td.node is None


# ----------------------------------------------------------------------
# Relations between tables
# ----------------------------------------------------------------------
def measurement_tables(outputs="kb:d1"):
    """Return the JSON-LD dicts of a measurements and a datasets table.
    The warnings for missing recommended values are ignored."""
    profile = load_profile()
    report = ValidationReport()
    measurements = profile.table_to_dicts(
        ["@id", "date", "hasInput", "hasOutput"],
        [["kb:m1", "2020-01-01", "kb:s1", outputs]],
        node="measurements",
        report=report,
    )
    datasets = profile.table_to_dicts(
        [
            "@id",
            "title",
            "releaseDate",
            "distribution.downloadURL",
            "distribution.mediaType",
        ],
        [["kb:d1", "D1", "2020-01-01", "http://example.com/d1", "text/csv"]],
        node="datasets",
        report=report,
    )
    assert report.ok
    return {"measurements": measurements, "datasets": datasets}


def test_relations_documented():
    """Related resources documented in the related tables are accepted.
    Relations to shared resources (substances) are not checked."""
    profile = load_profile()
    report = ValidationReport()
    profile.check_relations(measurement_tables(), report=report)
    assert not report.issues


def test_relations_not_documented():
    """Related resources that are not documented are errors."""
    profile = load_profile()
    tables = measurement_tables(outputs="kb:d1;kb:d2")
    report = ValidationReport()
    profile.check_relations(tables, report=report)
    assert [str(issue) for issue in report.issues] == [
        "error: header 'hasOutput': in table 'measurements': the value is "
        "not documented in the table of node 'datasets' (value: "
        f"'{KB}d2')"
    ]
    # Without a report, the errors are raised
    with pytest.raises(ValidationError, match="not documented"):
        profile.check_relations(tables)


def test_relations_triplestore():
    """Resources of the expected class in the triplestore are accepted."""
    pytest.importorskip("rdflib")
    from tripper import RDF, Triplestore

    profile = load_profile()
    ts = Triplestore("rdflib")
    ts.add_triples([(f"{KB}d2", RDF.type, f"{EMMO}Dataset")])
    tables = measurement_tables(outputs="kb:d2;kb:d3")
    report = ValidationReport()
    profile.check_relations(tables, ts=ts, report=report)
    assert [issue.value for issue in report.issues] == [f"{KB}d3"]
    assert "not of the expected class in the triplestore" in str(
        report.issues[0]
    )

    # Without the datasets table, only the triplestore is used
    del tables["datasets"]
    report = ValidationReport()
    profile.check_relations(tables, ts=ts, report=report)
    assert [issue.value for issue in report.issues] == [f"{KB}d3"]

    # Without the datasets table and triplestore, nothing is checked
    report = ValidationReport()
    profile.check_relations(tables, report=report)
    assert not report.issues


def test_relations_same_keyword():
    """A resource related with a keyword used for several nodes may be
    documented in any of their tables.  Relations through blank nodes
    are also checked."""
    profile = profile_with(
        [
            {
                "subject": "measurements",
                "predicate": "a",
                "object": "emmo:Measurement",
            },
            {
                "subject": "measurements",
                "predicate": "hasInput",
                "object": "samples",
            },
            {
                "subject": "measurements",
                "predicate": "hasInput",
                "object": "instruments",
            },
            {
                "subject": "measurements",
                "predicate": "hasOutput",
                "object": "_:out",
            },
            {"subject": "_:out", "predicate": "hasInput", "object": "samples"},
            {"subject": "samples", "predicate": "a", "object": "emmo:Sample"},
            {
                "subject": "instruments",
                "predicate": "a",
                "object": "emmo:Instrument",
            },
        ]
    )
    tables = {
        "measurements": [
            {
                "@id": f"{KB}m1",
                "hasInput": [f"{KB}s1", f"{KB}i1", f"{KB}x"],
                "hasOutput": {"hasInput": {"@id": f"{KB}y"}},
            }
        ],
        "samples": [{"@id": f"{KB}s1"}],
        "instruments": [{"@id": f"{KB}i1"}],
    }
    report = ValidationReport()
    profile.check_relations(tables, report=report)
    messages = [str(issue) for issue in report.issues]
    assert messages == [
        "error: header 'hasInput': in table 'measurements': the value is "
        "not documented in the table of node 'samples' or 'instruments' "
        f"(value: '{KB}x')",
        "error: header 'hasInput': in table 'measurements': the value is "
        f"not documented in the table of node 'samples' (value: '{KB}y')",
    ]


def test_relations_unknown_node():
    """Tables must be given for node labels."""
    profile = load_profile()
    with pytest.raises(ValueError, match="no node 'samples'"):
        profile.check_relations({"samples": []})


# ----------------------------------------------------------------------
# More generated artifacts
# ----------------------------------------------------------------------
def test_template_errors():
    """Invalid combinations of arguments for templates."""
    from tripper.datadoc.generate import generate_template

    profile = load_profile()
    with pytest.raises(ValueError, match="cannot both be given"):
        generate_template(profile, headers=["title"], nodes=["datasets"])
    profile = Profile(
        [{"keyword": "title", "mapsTo": "ex:title", "range": "@en"}],
        prefixes={"ex": "http://example.com/"},
    )
    with pytest.raises(ValueError, match="the profile has no structure"):
        generate_template(profile, nodes=["datasets"])


def test_template_shared_choices_sheet():
    """Several headers with long choices share the hidden choices sheet."""
    from tripper.datadoc.generate import generate_template

    choices = [f"value number {i}" for i in range(30)]
    profile = Profile(
        [
            {
                "keyword": "a",
                "mapsTo": "ex:a",
                "range": "xsd:string",
                "choices": choices,
            },
            {
                "keyword": "b",
                "mapsTo": "ex:b",
                "range": "xsd:string",
                "choices": choices,
            },
        ],
        prefixes={"ex": "http://example.com/"},
    )
    wb = generate_template(profile)
    assert [c.value for c in wb["choices"][1]] == ["a", "b"]


def test_shacl_class_node():
    """Class nodes get node shapes for their annotation properties."""
    pyshacl = pytest.importorskip("pyshacl")
    import rdflib

    from tripper.datadoc.generate import generate_shacl

    profile = profile_with(
        [
            {
                "subject": "Techniques",
                "predicate": "subClassOf",
                "object": "chameo:CharacterisationTechnique",
            },
            {"subject": "Techniques", "predicate": "elucidation"},
            {
                "subject": "Techniques",
                "predicate": "comment",
                "conformance": "recommended",
            },
            {
                "subject": "Techniques",
                "predicate": "seeAlso",
                "conformance": "optional",
            },
            # Data properties of classes are restrictions, and not checked
            {"subject": "Techniques", "predicate": "date"},
            # Without mapsTo, nothing can be checked
            {"subject": "Techniques", "predicate": "label"},
        ],
        keywords=EXTRA_KEYWORDS,
    )
    shapes = generate_shacl(profile).serialize(format="turtle")
    chameo = "https://w3id.org/emmo/domain/characterisation-methodology/"
    data = f"""
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix chameo: <{chameo}chameo#> .
    @prefix emmo: <https://w3id.org/emmo#> .
    @prefix kb: <http://example.com/kb/> .
    kb:XRD rdfs:subClassOf chameo:CharacterisationTechnique ;
        emmo:EMMO_967080e5_2f42_4eb2_a3a9_c58143e835f9 "X-ray diffraction" ;
        rdfs:comment "A technique." .
    kb:Microscopy rdfs:subClassOf chameo:CharacterisationTechnique ;
        emmo:EMMO_967080e5_2f42_4eb2_a3a9_c58143e835f9 "Microscopy" .
    kb:SEM rdfs:subClassOf kb:Microscopy .
    kb:Other rdfs:subClassOf kb:Thing .
    """
    _, results, _ = pyshacl.validate(
        rdflib.Graph().parse(data=data, format="turtle"),
        shacl_graph=rdflib.Graph().parse(data=shapes, format="turtle"),
    )
    sh = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    found = {
        (
            str(results.value(r, sh.focusNode)),
            str(results.value(r, sh.resultSeverity)),
        )
        for r in results.subjects(rdflib.RDF.type, sh.ValidationResult)
    }
    # kb:SEM (indirect subclass) misses the mandatory elucidation, and
    # kb:Microscopy and kb:SEM miss the recommended comment
    assert found == {
        (f"{KB}SEM", str(sh.Violation)),
        (f"{KB}SEM", str(sh.Warning)),
        (f"{KB}Microscopy", str(sh.Warning)),
    }


def test_shacl_same_keyword():
    """A keyword used for several nodes gives qualified value shapes."""
    pytest.importorskip("rdflib")
    from tripper.datadoc.generate import generate_shacl

    profile = profile_with(
        [
            {
                "subject": "measurements",
                "predicate": "a",
                "object": "emmo:Measurement",
            },
            {
                "subject": "measurements",
                "predicate": "hasInput",
                "object": "samples",
            },
            {
                "subject": "measurements",
                "predicate": "hasInput",
                "object": "instruments",
                "conformance": "recommended",
            },
            {
                "subject": "measurements",
                "predicate": "hasInput",
                "object": "others",
                "conformance": "optional",
            },
            {
                "subject": "measurements",
                "predicate": "technique",
                "object": "Techniques",
            },
            {"subject": "samples", "predicate": "a", "object": "emmo:Sample"},
            {
                "subject": "instruments",
                "predicate": "a",
                "object": "emmo:Instrument",
            },
            {
                "subject": "others",
                "predicate": "a",
                "object": "emmo:Instrument",
            },
            {
                "subject": "Techniques",
                "predicate": "subClassOf",
                "object": "chameo:CharacterisationTechnique",
            },
            # An inverse keyword gives an inverse path
            {
                "subject": "samples",
                "predicate": "inputOf",
                "object": "measurements",
            },
            {"subject": "samples", "predicate": "inputOf", "object": "others"},
        ],
        keywords=EXTRA_KEYWORDS,
    )
    ttl = generate_shacl(profile).serialize(format="turtle")
    assert ttl.count("sh:qualifiedValueShape") == 4  # not for optional
    assert ttl.count("sh:qualifiedMinCount 1") == 4
    assert "missing value of 'hasInput' referring to 'instruments'" in ttl
    assert "sh:inversePath" in ttl


def test_shacl_no_target():
    """Node shapes without a possible target give warnings."""
    pytest.importorskip("rdflib")
    from tripper.datadoc.generate import generate_shacl

    profile = profile_with(
        [
            {
                "subject": "inputs",
                "predicate": "a",
                "object": "emmo:Substance",
            },
            {
                "subject": "outputs",
                "predicate": "a",
                "object": "emmo:Substance",
            },
            {"subject": "outputs", "predicate": "related", "object": "inputs"},
        ],
        keywords=EXTRA_KEYWORDS,
    )
    with pytest.warns(ProfileWarning) as record:
        generate_shacl(profile)
    # The relation to inputs cannot be a target, since `related` has no
    # mapsTo
    messages = sorted(str(w.message) for w in record)
    assert len(messages) == 2
    assert "node 'inputs' has no target" in messages[0]
    assert "node 'outputs' has no target" in messages[1]


# ----------------------------------------------------------------------
# More command line
# ----------------------------------------------------------------------
MEASUREMENTS_CSV = (
    "@id,date,hasInput,hasOutput\nkb:m1,2020-01-01,kb:s1,kb:d1;kb:d2\n"
)
DATASETS_CSV = (
    "@id,title,releaseDate,distribution.downloadURL,distribution.mediaType\n"
    "kb:d1,D1,2020-01-01,http://example.com/d1.csv,text/csv\n"
)


def test_cli_relations(capsys):
    """`datadoc profile validate` checks the relations between tables."""
    pytest.importorskip("tablestack")
    pytest.importorskip("rdflib")
    from tripper.datadoc.clitool import main

    with tempfile.TemporaryDirectory() as tmpdir:
        measurements = Path(tmpdir) / "measurements.csv"
        datasets = Path(tmpdir) / "datasets.csv"
        measurements.write_text(MEASUREMENTS_CSV, encoding="utf-8")
        datasets.write_text(DATASETS_CSV, encoding="utf-8")
        # Options before the positional arguments, since Python 3.11
        # cannot parse positional arguments with nargs="*" after options
        args = ["profile", "validate", "--no-units"]
        tables = [str(PROFILE), str(measurements), str(datasets)]
        assert main(args + tables) == 1
        out = capsys.readouterr().out
        assert "Relations: error: header 'hasOutput'" in out

        # Without nodes, the relations are not checked
        assert main(args + ["--no-node"] + tables) == 0
        assert "Relations" not in capsys.readouterr().out


def test_cli_excel_sheets(capsys):
    """All sheets named after nodes are validated by default."""
    pytest.importorskip("tablestack")
    pytest.importorskip("rdflib")
    from tripper.datadoc.clitool import main
    from tripper.datadoc.generate import generate_template

    wb = generate_template(load_profile(), nodes=["measurements", "datasets"])
    wb["measurements"].append(["kb:m1", "2020-01-01", "kb:s1", "kb:d1", ""])
    wb["datasets"].append(
        ["kb:d1", "D1", "2020-01-01", "http://example.com/d1", "", "text/csv"]
    )
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "tables.xlsx"
        wb.save(path)
        assert (
            main(
                ["profile", "validate", "--no-units", str(PROFILE), str(path)]
            )
            == 0
        )
    out = capsys.readouterr().out
    assert f"Table {path}[measurements] (node measurements): ok" in out
    assert f"Table {path}[datasets] (node datasets): ok" in out
    assert "Relations between the tables: ok" in out


def test_check_class_cycles():
    """Cycles of class nodes are not allowed, since they have no parent
    class."""
    msg = structure_errors(
        [
            {"subject": "As", "predicate": "subClassOf", "object": "Bs"},
            {"subject": "Bs", "predicate": "subClassOf", "object": "As"},
        ]
    )
    assert "class node 'As' is part of a cycle of class nodes" in msg
    assert "class node 'Bs' is part of a cycle of class nodes" in msg


def test_table_unlisted_keyword():
    """Keywords that the node doesn't list are optional for its table,
    while the keyword conformance applies to tables without a node."""
    d = json.loads(PROFILE.read_text(encoding="utf-8"))
    for keyword in d["keywords"]:
        if keyword["keyword"] == "title":
            keyword["conformance"] = "mandatory"
    profile = Profile.from_dict(d, units=False)
    headers = ["@id", "date", "hasInput", "hasOutput", "technique"]
    rows = [["kb:m1", "2020-01-01", "kb:s1", "kb:d1", "kb:t1"]]

    # `title` is not a property of measurements
    report = ValidationReport()
    profile.table_to_dicts(headers, rows, report=report, node="measurements")
    assert not report.issues

    # Without a node, `title` is mandatory
    report = ValidationReport()
    profile.table_to_dicts(headers, rows, report=report)
    assert [str(issue) for issue in report.issues] == [
        "error: row 2, header 'title': missing value for mandatory header"
    ]


def test_shacl_shared_classes():
    """Relations to shared resources only require IRIs, unless
    `shared_classes` is true."""
    pytest.importorskip("rdflib")
    import rdflib

    from tripper.datadoc.generate import generate_shacl

    sh = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    base = "https://w3id.org/emmo/domain/test/measurement#"

    def has_input_shape(shared_classes):
        """Return the graph and the property shape of `hasInput`."""
        ttl = generate_shacl(
            load_profile(), shared_classes=shared_classes
        ).serialize(format="turtle")
        g = rdflib.Graph().parse(data=ttl, format="turtle")
        shape = rdflib.URIRef(f"{base}measurementsShape")
        prop = next(
            p
            for p in g.objects(shape, sh.property)
            if str(g.value(p, sh.name)) == "hasInput"
        )
        return g, prop

    # Only one sh:nodeKind, since a shape may have at most one
    g, prop = has_input_shape(shared_classes=False)
    assert list(g.objects(prop, sh.nodeKind)) == [sh.IRI]
    assert g.value(prop, sh["class"]) is None

    g, prop = has_input_shape(shared_classes=True)
    assert g.value(prop, sh["class"]) == rdflib.URIRef(f"{EMMO}Substance")
