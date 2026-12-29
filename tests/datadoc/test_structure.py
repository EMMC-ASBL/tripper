"""Test the structure of profiles."""

import json
import re
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("pyld")  # needed by tripper.datadoc

from dataset_paths import indir, rootdir

from tripper.datadoc.errors import ProfileError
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


def profile_with(statements):
    """Return the keywords and prefixes of the measurement profile with
    the given structure statements."""
    d = json.loads(PROFILE.read_text(encoding="utf-8"))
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


def test_table_unexpected_header():
    """Headers that are not properties of the node give warnings."""
    profile = load_profile()
    report = ValidationReport()
    profile.table_to_dicts(
        ["@id", "date", "hasInput", "hasOutput", "technique", "title"],
        [["kb:m1", "2020-01-01", "kb:s1", "kb:d1", "kb:t1", "M1"]],
        report=report,
        node="measurements",
    )
    assert [str(issue) for issue in report.issues] == [
        "warning: header 'title': header is not a property of node "
        "'measurements'"
    ]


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
    assert named == {f"{base}measurementsShape", f"{base}datasetsShape"}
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
