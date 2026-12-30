"""Generate CSV templates for documentation tables.

A CSV template is an empty documentation table with only a header row.
Unlike the [Excel template][tripper.datadoc.generate.excel], it cannot
show conformance, choices or usage notes.

If the profile has a structure, there is one CSV file per node label,
named after the node label.  `TableDoc` and `datadoc profile validate`
use the file stem to find the node of a CSV table.
"""

import csv
import io
from pathlib import Path
from typing import TYPE_CHECKING

from tripper.datadoc.generate._utils import template_tables

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Sequence
    from typing import Optional, Union

    from tripper.datadoc.profile import Profile


def generate_csv_template(
    profile: "Profile",
    directory: "Optional[Union[str, Path]]" = None,
    headers: "Optional[Sequence[str]]" = None,
    nodes: "Optional[Sequence[str]]" = None,
    name: str = "data",
    delimiter: str = ",",
) -> "dict[str, str]":
    """Generate CSV templates for documentation tables.

    If the profile has a structure, there is one template per node label
    (blank nodes and shared resources excluded), with the properties of
    the node as headers.  Blank nodes are included as nested headers,
    e.g. `distribution.downloadURL`.  See
    https://emmc-asbl.github.io/tripper/latest/datadoc/profiles/#structure

    Arguments:
        profile: The profile.
        directory: If given, each template is saved to the file
            `<name>.csv` in this directory, which is created if needed.
        headers: The headers to include as columns, in order.  They may
            have bracket options, e.g. `keyword[sep=|]`.  The default is
            all headers in the profile, or the properties of the nodes if
            the profile has a structure.  `@id` is always included as the
            first column.  Cannot be combined with `nodes`.
        nodes: Labels of the structure nodes to make templates for.  The
            default is all nodes that are documented in their own
            tables (see `Structure.template_nodes()`), if the profile
            has a structure and `headers` is not given.
        name: Name of the template if there are no nodes.
        delimiter: The CSV delimiter.

    Returns:
        Dict mapping the template names (node labels) to their CSV text.
    """
    result = {}
    for label, conformances in template_tables(profile, headers, nodes, name):
        f = io.StringIO()
        csv.writer(f, delimiter=delimiter, lineterminator="\n").writerow(
            conformances
        )
        result[label] = f.getvalue()

    if directory is not None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        for label, text in result.items():
            (directory / f"{label}.csv").write_text(text, encoding="utf-8")
    return result
