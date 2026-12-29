"""Generate an Excel template for documentation tables.

The template is an empty documentation table with:

- one column per header
- dropdowns for headers with `choices`
- cell comments on the headers, by default from `usageNote`
- highlighted mandatory (and recommended) headers
"""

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
) -> "Any":
    """Generate an Excel template for documentation tables.

    Arguments:
        profile: The profile.
        path: If given, the template is saved to this file.
        headers: The headers to include as columns, in order.  They may
            have bracket options, e.g. `keyword[sep=|]`.  The default is
            all headers in the profile.  `@id` is always included as the
            first column.
        fields: The fields shown in the cell comments of the headers.
            With a single field, the comment is its value.  Otherwise
            each field is written as `field: value` on its own line.
        include_profile: Whether to also add the `profile_metadata`,
            `prefixes` and `keywords` sheets of the profile, such that
            the template can be read with `TableDoc.parse_excel()`
            without giving the profile.
        sheet: Name of the sheet with the documentation table.
        rows: Number of rows that the dropdowns apply to.

    Returns:
        The template as an openpyxl workbook.
    """
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    unknown = set(fields) - set(ALL_FIELDS)
    if unknown:
        raise ValueError(f"unknown fields: {', '.join(sorted(unknown))}")

    names = list(headers) if headers else list(profile.keywords)
    if "@id" not in [n.split("[", 1)[0] for n in names]:
        names.insert(0, "@id")

    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.freeze_panes = "A2"
    choices_ws = None

    for col, name in enumerate(names, start=1):
        hdr = profile.get_keyword(name)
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
            choices = [str(c) for c in hdr.choices]
            inline = ",".join(choices)
            if len(inline) <= 255 and not any(
                "," in c or '"' in c for c in choices
            ):
                formula = f'"{inline}"'
            else:
                if choices_ws is None:
                    choices_ws = wb.create_sheet(CHOICES_SHEET)
                    choices_ws.sheet_state = "hidden"
                ccol = choices_ws.max_column + (
                    1 if choices_ws.cell(1, 1).value is not None else 0
                )
                cletter = get_column_letter(ccol)
                choices_ws.cell(row=1, column=ccol, value=name)
                for i, c in enumerate(choices, start=2):
                    choices_ws.cell(row=i, column=ccol, value=c)
                formula = (
                    f"{CHOICES_SHEET}!${cletter}$2:"
                    f"${cletter}${len(choices) + 1}"
                )
            # Multivalued cells may combine several choices
            dv = DataValidation(
                type="list",
                formula1=formula,
                allow_blank=True,
                showErrorMessage=not hdr.sep,
            )
            ws.add_data_validation(dv)
            dv.add(f"{letter}2:{letter}{rows + 1}")

    if include_profile:
        profile.write_sheets(wb)
        if choices_ws is not None:  # keep the choices sheet last
            offset = len(wb.sheetnames) - 1 - wb.index(choices_ws)
            wb.move_sheet(choices_ws, offset=offset)

    if path is not None:
        wb.save(Path(path))
    return wb


def _comment(d: dict, fields: "Sequence[str]") -> str:
    """Return the cell comment for a header with fields `d`."""
    values = [(f, field_text(d.get(f))) for f in fields]
    values = [(f, v) for f, v in values if v]
    if len(fields) == 1:
        return values[0][1] if values else ""
    return "\n".join(f"{f}: {v}" for f, v in values)
