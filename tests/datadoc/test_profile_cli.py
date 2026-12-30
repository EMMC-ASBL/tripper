"""Test the `datadoc profile` subcommands and `datadoc add --profile`."""

import json
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("yaml")
pytest.importorskip("rdflib")
pytest.importorskip("pyld")
pytest.importorskip("pint")

import rdflib
from dataset_paths import indir

from tripper.datadoc.clitool import main, maincommand
from tripper.datadoc.errors import ProfileWarning, ValidationError
from tripper.datadoc.profile import Profile

PROFILE = str(indir / "profiles" / "wooden_box.json")
TABLE = (
    "@id,@type,keyword,length,creator.name\n"
    "kb:wooden_box,onto:WoodenItem,wood;deposit box,0.25,Me\n"
)


@pytest.fixture
def table(tmp_path):
    """A valid documentation table."""
    path = tmp_path / "table.csv"
    path.write_text(TABLE, encoding="utf-8")
    return path


def test_validate(table, tmp_path, capsys):
    """Validate a profile and documentation tables."""
    maincommand(["--debug", "profile", "validate", "--no-units", PROFILE])
    assert "ok" in capsys.readouterr().out

    maincommand(["--debug", "profile", "validate", PROFILE, str(table)])
    out = capsys.readouterr().out
    assert f"Table {table}: ok" in out

    bad = tmp_path / "bad.csv"
    bad.write_text(TABLE + "kb:box2,onto:WoodenItem,,,\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="documentation tables"):
        maincommand(["--debug", "profile", "validate", PROFILE, str(bad)])
    out = capsys.readouterr().out
    assert "row 3, header 'length': missing value for mandatory header" in out
    assert main(["profile", "validate", PROFILE, str(bad)]) == 1


def test_doc(tmp_path):
    """Generate Markdown and HTML documentation."""
    md = tmp_path / "docs" / "profile.md"
    html = tmp_path / "docs" / "html" / "profile.html"
    maincommand(
        [
            "--debug",
            "profile",
            "doc",
            PROFILE,
            f"--markdown={md}",
            f"--html={html}",
        ]
    )
    assert "[one table](html/profile.html)" in md.read_text(encoding="utf-8")
    assert html.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")

    md2 = tmp_path / "only.md"
    maincommand(
        ["--debug", "profile", "doc", PROFILE, f"-m={md2}", "--no-html"]
    )
    assert "one table" not in md2.read_text(encoding="utf-8")


def test_doc_default_names(tmp_path, monkeypatch):
    """The output files are named after the profile by default."""
    monkeypatch.chdir(tmp_path)
    maincommand(["--debug", "profile", "doc", PROFILE])
    assert (tmp_path / "wooden_box.md").exists()
    assert (tmp_path / "wooden_box.html").exists()


def test_template(tmp_path):
    """Generate an Excel template."""
    from openpyxl import load_workbook

    path = tmp_path / "template.xlsx"
    maincommand(
        [
            "--debug",
            "profile",
            "template",
            PROFILE,
            f"-o={path}",
            "--header=length",
            "--header=keyword",
            "--field=description",
            "--include-profile",
        ]
    )
    wb = load_workbook(path)
    assert wb.sheetnames == [
        "data",
        "profile_metadata",
        "prefixes",
        "keywords",
    ]
    assert [c.value for c in wb["data"][1]] == ["@id", "length", "keyword"]
    assert wb["data"]["B1"].comment.text == "Extent of a spatial dimension."


def test_template_csv():
    """Generate CSV templates."""
    with tempfile.TemporaryDirectory() as tmpdir:
        maincommand(
            ["profile", "template", PROFILE, f"-o={tmpdir}", "--csv"]
            + ["--header=length", "--header=keyword"]
        )
        text = (Path(tmpdir) / "data.csv").read_text(encoding="utf-8")
    assert text == "@id,length,keyword\n"

    # Options that only apply to Excel
    with pytest.raises(ValueError, match="cannot be used with --csv"):
        maincommand(
            ["--debug", "profile", "template", PROFILE, "-o=x", "--csv"]
            + ["--include-profile"]
        )


def test_context(tmp_path, capsys):
    """Generate a JSON-LD context."""
    maincommand(["--debug", "profile", "context", PROFILE])
    ctx = json.loads(capsys.readouterr().out)
    assert ctx["@context"]["keyword"]["@language"] == "en"

    path = tmp_path / "context.json"
    maincommand(["--debug", "profile", "context", PROFILE, f"-o={path}"])
    assert json.loads(path.read_text(encoding="utf-8")) == ctx


def test_shacl(tmp_path):
    """Generate SHACL shapes."""
    path = tmp_path / "shapes.ttl"
    maincommand(
        [
            "--debug",
            "profile",
            "shacl",
            PROFILE,
            f"-o={path}",
            "--target-class=onto:WoodenItem",
        ]
    )
    g = rdflib.Graph().parse(path)
    sh = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    assert set(g.objects(None, sh.targetClass)) == {
        rdflib.URIRef("https://example.com/onto#WoodenItem")
    }


def test_r2rml(capsys):
    """Generate an R2RML mapping."""
    with pytest.warns(ProfileWarning, match="unsupported headers"):
        maincommand(
            [
                "--debug",
                "profile",
                "r2rml",
                PROFILE,
                "--table=boxes",
                "--column=@id=id",
                "--header=@id",
                "--header=orcid",
                "--header=keyword",
            ]
        )
    g = rdflib.Graph().parse(data=capsys.readouterr().out, format="turtle")
    rr = rdflib.Namespace("http://www.w3.org/ns/r2rml#")
    assert set(g.objects(None, rr.column)) == {rdflib.Literal("id")}
    assert set(g.objects(None, rr.template)) == {
        rdflib.Literal("https://orcid.org/{orcid}")
    }


def test_convert(tmp_path):
    """Convert a profile between JSON and Excel."""
    xlsx = tmp_path / "profile.xlsx"
    json_file = tmp_path / "profile.json"
    maincommand(["--debug", "profile", "convert", PROFILE, str(xlsx)])
    maincommand(["--debug", "profile", "convert", str(xlsx), str(json_file)])
    assert (
        Profile.load(json_file).asdict()
        == Profile.load(PROFILE, units=False).asdict()
    )


def test_profile_curie(tmp_path):
    """A profile may be given as a CURIE with a prefix from --prefix."""
    path = tmp_path / "context.json"
    maincommand(
        [
            "--debug",
            f"--prefix=p={indir}/profiles/",
            "profile",
            "context",
            "p:wooden_box.json",
            f"-o={path}",
        ]
    )
    assert path.exists()


def test_add_csv(table, tmp_path):
    """`datadoc add --profile` with a CSV file."""
    dump = tmp_path / "dump.ttl"
    maincommand(
        ["--debug", "add", "--profile", PROFILE, str(table), f"--dump={dump}"]
    )
    g = rdflib.Graph().parse(dump)
    box = rdflib.URIRef("https://example.com/kb/wooden_box")
    keywords = set(
        g.objects(box, rdflib.URIRef("http://www.w3.org/ns/dcat#keyword"))
    )
    assert keywords == {
        rdflib.Literal("wood", lang="en"),
        rdflib.Literal("deposit box", lang="en"),
    }


def test_add_excel(tmp_path):
    """`datadoc add` with an Excel file with the profile sheets."""
    pytest.importorskip("tablestack")
    from tripper.datadoc.generate import generate_template

    profile = Profile.load(PROFILE, units=False)
    wb = generate_template(
        profile,
        headers=["@id", "@type", "length"],
        include_profile=True,
    )
    wb["data"].append(["kb:box", "onto:WoodenItem", 0.5])
    path = tmp_path / "boxes.xlsx"
    wb.save(path)

    dump = tmp_path / "dump.ttl"
    maincommand(["--debug", "add", str(path), f"--dump={dump}"])
    g = rdflib.Graph().parse(dump)
    box = rdflib.URIRef("https://example.com/kb/box")
    assert (
        box,
        rdflib.RDF.type,
        rdflib.URIRef("https://example.com/onto#WoodenItem"),
    ) in g


def test_validate_excel_table():
    """Validate an Excel documentation table and reject other formats."""
    import tempfile
    from pathlib import Path

    from openpyxl import Workbook

    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "table.xlsx"
        wb = Workbook()
        wb.active.title = "boxes"
        for line in TABLE.splitlines():
            wb.active.append(line.split(","))
        wb.save(path)

        # The sheet may be given by index
        assert main(["profile", "validate", PROFILE, str(path)]) == 0
        args = ["profile", "validate", "--sheet=0", PROFILE, str(path)]
        assert main(args) == 0

        # Other table formats are not supported
        other = Path(tmpdir) / "table.txt"
        other.write_text(TABLE, encoding="utf-8")
        with pytest.raises(ValueError, match="unsupported table format"):
            maincommand(
                ["--debug", "profile", "validate", PROFILE, str(other)]
            )
