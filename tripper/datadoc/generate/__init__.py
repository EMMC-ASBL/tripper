"""Generators for documentation and other artefacts from a profile.

Each module generates one kind of output from a
[`Profile`][tripper.datadoc.profile.Profile]:

- [`markdown`][tripper.datadoc.generate.markdown]: Markdown
  documentation of the headers
- [`html`][tripper.datadoc.generate.html]: a standalone HTML page with
  all fields in one wide table
- [`excel`][tripper.datadoc.generate.excel]: an Excel template for
  documentation tables
- [`csv`][tripper.datadoc.generate.csv]: CSV templates for
  documentation tables
- [`shacl`][tripper.datadoc.generate.shacl]: SHACL shapes for validating
  the generated RDF
- [`context`][tripper.datadoc.generate.context]: a JSON-LD context for
  documentation tables
- [`r2rml`][tripper.datadoc.generate.r2rml]: R2RML mappings for
  virtualisation of SQL tables with the same columns as a documentation
  table
"""

from tripper.datadoc.generate.context import generate_context
from tripper.datadoc.generate.csv import generate_csv_template
from tripper.datadoc.generate.excel import generate_template
from tripper.datadoc.generate.html import generate_html
from tripper.datadoc.generate.markdown import generate_markdown
from tripper.datadoc.generate.r2rml import generate_r2rml
from tripper.datadoc.generate.shacl import generate_shacl

__all__ = (
    "generate_context",
    "generate_csv_template",
    "generate_html",
    "generate_markdown",
    "generate_r2rml",
    "generate_shacl",
    "generate_template",
)
