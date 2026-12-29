"""Generate an Excel template for documentation tables.

The template is an empty documentation table with:

- one column per header
- dropdowns for headers with `choices`
- cell comments on the headers, by default from `usageNote`
- highlighted mandatory (and recommended) headers

If the profile has a structure, there is one sheet per node label.
"""

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from tripper.datadoc.generate._utils import ALL_FIELDS, field_text

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Sequence
    from typing import Any, Optional, Union

    from tripper.datadoc.profile import Profile


#: Fill colour of mandatory headers
MANDATORY_COLOR = "F4B6B6"

#: Fill colour of recommended headers
RECOMMENDED_COLOR = "FFE699"

#: Name of the hidden sheet with long lists of choices
CHOICES_SHEET = "choices"


def generate_template(
    profile: "Profile",
    path: "Optional[Union[str, Path]]" = None,
    headers: "Optional[Sequence[str]]" = None,
    fields: "Sequence[str]" = ("usageNote",),
    include_profile: bool = False,
    sheet: str = "data",
    rows: int = 1000,
    nodes: "Optional[Sequence[str]]" = None,
) -> "Any":
    """Generate an Excel template for documentation tables.

    If the profile has a structure, the template has one sheet per
    node label (blank nodes and shared resources excluded), named by the
    node label and with the properties of the node as headers.  Blank
    nodes are included as nested headers, e.g. `distribution.downloadURL`.
    The headers are highlighted according to the conformance in the
    structure.  See
    https://emmc-asbl.github.io/tripper/latest/datadoc/profiles/#structure

    Arguments:
        profile: The profile.
        path: If given, the template is saved to this file.
        headers: The headers to include as columns, in order.  They may
            have bracket options, e.g. `keyword[sep=|]`.  The default is
            all headers in the profile, or the properties of the nodes if
            the profile has a structure.  `@id` is always included as the
            first column.  Cannot be combined with `nodes`.
        fields: The fields shown in the cell comments of the headers.
            With a single field, the comment is its value.  Otherwise
            each field is written as `field: value` on its own line.
        include_profile: Whether to also add the `profile_metadata`,
            `prefixes`, `keywords` and `structure` sheets of the
            profile, such that the template can be read with
            `TableDoc.parse_excel()` without giving the profile.
        sheet: Name of the sheet with the documentation table.  Not
            used for templates of structure nodes.
        rows: Number of rows that the dropdowns apply to.
        nodes: Labels of the structure nodes to make sheets for.  The
            default is all nodes that are documented in their own
            tables (see `Structure.template_nodes()`), if the profile
            has a structure and `headers` is not given.

    Returns:
        The template as an openpyxl workbook.
    """
    from openpyxl import Workbook

    unknown = set(fields) - set(ALL_FIELDS)
    if unknown:
        raise ValueError(f"unknown fields: {', '.join(sorted(unknown))}")

    structure = profile.structure
    if nodes is not None and headers is not None:
        raise ValueError("`headers` and `nodes` cannot both be given")
    if nodes is not None and structure is None:
        raise ValueError("`nodes` given, but the profile has no structure")
    if nodes is None and headers is None and structure is not None:
        nodes = structure.template_nodes()

    if nodes:
        assert structure is not None  # noqa: S101
        sheets = []
        for label in nodes:
            node = structure.node(label)
            if node.is_bnode:
                raise ValueError(
                    f"node '{label}' is a blank node.  Blank nodes are "
                    "included as nested headers in the tables of the "
                    "nodes referring to them"
                )
            sheets.append((label, structure.headers(label)))
    else:
        names = list(headers) if headers else list(profile.keywords)
        sheets = [(sheet, dict.fromkeys(names, ""))]

    wb = Workbook()
    wb.remove(wb.active)
    choices: dict[str, str] = {}  # maps headers to dropdown formulas
    for title, conformances in sheets:
        _add_sheet(wb, title, profile, conformances, fields, rows, choices)

    choices_ws = wb[CHOICES_SHEET] if CHOICES_SHEET in wb.sheetnames else None
    if include_profile:
        profile.write_sheets(wb)
        if choices_ws is not None:  # keep the choices sheet last
            offset = len(wb.sheetnames) - 1 - wb.index(choices_ws)
            wb.move_sheet(choices_ws, offset=offset)

    if path is not None:
        wb.save(Path(path))
    return wb


def _add_sheet(
    wb: "Any",
    title: str,
    profile: "Profile",
    conformances: "dict[str, str]",
    fields: "Sequence[str]",
    rows: int,
    choices: "dict[str, str]",
) -> None:
    """Add a sheet with a documentation table template to `wb`.

    Arguments:
        wb: The openpyxl workbook.
        title: Name of the sheet.
        profile: The profile.
        conformances: Dict mapping the headers to their conformance.  An
            empty string means the conformance of the keyword.
        fields: The fields shown in the cell comments of the headers.
        rows: Number of rows that the dropdowns apply to.
        choices: Dict mapping headers to dropdown formulas for choices
            in the hidden choices sheet.  Updated by this function.
    """
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    names = list(conformances)
    if "@id" not in [n.split("[", 1)[0] for n in names]:
        names.insert(0, "@id")

    ws = wb.create_sheet(title)
    ws.freeze_panes = "A2"

    for col, name in enumerate(names, start=1):
        hdr = profile.get_keyword(name)
        if conformances.get(name):
            hdr = replace(hdr, conformance=conformances[name])
        letter = get_column_letter(col)
        cell = ws.cell(row=1, column=col, value=name)
        ws.column_dimensions[letter].width = max(12, len(name) + 4)

        color = {
            "mandatory": MANDATORY_COLOR,
            "recommended": RECOMMENDED_COLOR,
        }.get(hdr.conformance)
        cell.font = Font(bold=hdr.conformance == "mandatory")
        if color:
            cell.fill = PatternFill("solid", start_color=color)

        text = _comment(
            hdr.asdict() | {"conformance": hdr.conformance}, fields
        )
        if text:
            comment = Comment(text, "tripper")
            comment.width = 300
            comment.height = 20 + 15 * (len(text) // 40 + text.count("\n"))
            cell.comment = comment

        if hdr.choices:
            if name not in choices:
                choices[name] = _choices_formula(wb, name, hdr.choices)
            # Multivalued cells may combine several choices
            dv = DataValidation(
                type="list",
                formula1=choices[name],
                allow_blank=True,
                showErrorMessage=not hdr.sep,
            )
            ws.add_data_validation(dv)
            dv.add(f"{letter}2:{letter}{rows + 1}")


def _choices_formula(wb: "Any", name: str, values: "Sequence[Any]") -> str:
    """Return a dropdown formula for header `name` with the given choices.

    Long lists of choices are added to the hidden choices sheet.
    """
    from openpyxl.utils import get_column_letter

    choices = [str(c) for c in values]
    inline = ",".join(choices)
    if len(inline) <= 255 and not any("," in c or '"' in c for c in choices):
        return f'"{inline}"'
    if CHOICES_SHEET in wb.sheetnames:
        choices_ws = wb[CHOICES_SHEET]
    else:
        choices_ws = wb.create_sheet(CHOICES_SHEET)
        choices_ws.sheet_state = "hidden"
    ccol = choices_ws.max_column + (
        1 if choices_ws.cell(1, 1).value is not None else 0
    )
    cletter = get_column_letter(ccol)
    choices_ws.cell(row=1, column=ccol, value=name)
    for i, c in enumerate(choices, start=2):
        choices_ws.cell(row=i, column=ccol, value=c)
    return f"{CHOICES_SHEET}!${cletter}$2:${cletter}${len(choices) + 1}"


def _comment(d: dict, fields: "Sequence[str]") -> str:
    """Return the cell comment for a header with fields `d`."""
    values = [(f, field_text(d.get(f))) for f in fields]
    values = [(f, v) for f, v in values if v]
    if len(fields) == 1:
        return values[0][1] if values else ""
    return "\n".join(f"{f}: {v}" for f, v in values)
