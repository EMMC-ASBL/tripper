"""Generate Markdown documentation of a profile.

The documentation has the following parts:

- the title and the *profile_metadata* of the profile
- the prefixes
- the structure (if any) as a Mermaid diagram and a table
- an overview table with the most important fields of each keyword
- one section per keyword with all its fields

Table cells are written with inline HTML (`<code>` and character
references for `|`), so that the output renders the same with GitHub
and with MkDocs.
"""

from typing import TYPE_CHECKING

from tripper.datadoc.generate._utils import (
    ALL_FIELDS,
    OVERVIEW_FIELDS,
    anchor,
    field_text,
    html_cell,
    title,
)

if TYPE_CHECKING:  # pragma: no cover
    from typing import Optional

    from tripper.datadoc.profile import Profile


def generate_markdown(
    profile: "Profile", html_link: "Optional[str]" = None
) -> str:
    """Return Markdown documentation of `profile`.

    Arguments:
        profile: The profile to document.
        html_link: Link to the standalone HTML table generated with
            [`generate_html()`][tripper.datadoc.generate.html.generate_html].
            If given, the documentation refers to it.

    Returns:
        The documentation as a Markdown string.
    """
    lines = [f"# {title(profile)}", ""]

    metadata = {
        k: v for k, v in profile.profile_metadata.items() if k != "title"
    }
    description = metadata.pop("description", None)
    if description:
        lines += [str(description), ""]
    if metadata:
        lines += _table(
            ["Key", "Value"],
            [
                [html_cell("", k), html_cell("", v)]
                for k, v in metadata.items()
            ],
        )

    if profile.prefixes:
        lines += ["## Prefixes", ""]
        lines += _table(
            ["Prefix", "Namespace"],
            [
                [html_cell("", p), html_cell("", ns)]
                for p, ns in profile.prefixes.items()
            ],
        )

    seen: dict[str, int] = {}
    anchors = {name: anchor(name, seen) for name in profile.keywords}

    if profile.structure:
        lines += ["## Structure", ""]
        lines += [
            "```mermaid",
            profile.structure.mermaid().rstrip(),
            "```",
            "",
        ]
        lines += _table(
            ["subject", "predicate", "object", "options"],
            [
                [
                    html_cell("", st.subject),
                    (
                        f'<a href="#{anchors[st.predicate]}">'
                        f"<code>{st.predicate}</code></a>"
                        if st.predicate in anchors
                        else html_cell("", st.predicate)
                    ),
                    html_cell("", st.object),
                    html_cell("", st.options),
                ]
                for st in profile.structure.statements
            ],
        )

    lines += ["## Keywords", ""]
    if html_link:
        lines += [
            f"All fields are also shown in [one table]({html_link}).",
            "",
        ]
    rows = []
    for name, hdr in profile.keywords.items():
        d = hdr.asdict()
        d["conformance"] = hdr.conformance
        row = [f'<a href="#{anchors[name]}"><code>{name}</code></a>']
        row += [html_cell(f, d.get(f)) for f in OVERVIEW_FIELDS[1:]]
        rows.append(row)
    lines += _table(list(OVERVIEW_FIELDS), rows)

    lines += ["## Keyword details", ""]
    for name, hdr in profile.keywords.items():
        d = hdr.asdict()
        d["conformance"] = hdr.conformance
        if "propertyType" not in d and name not in ("@id", "@type"):
            d["propertyType"] = f"{hdr.get_property_type(profile)} (inferred)"
        d = {f: d[f] for f in ALL_FIELDS if f in d}
        lines += [f'<a id="{anchors[name]}"></a>', "", f"### `{name}`", ""]
        if hdr.description:
            lines += [hdr.description, ""]
        fieldrows = [
            [f, html_cell(f, v)]
            for f, v in d.items()
            if f not in ("keyword", "description") and field_text(v)
        ]
        if fieldrows:
            lines += _table(["Field", "Value"], fieldrows)

    return "\n".join(lines).rstrip() + "\n"


def _table(names: "list[str]", rows: "list[list[str]]") -> "list[str]":
    """Return the lines of a Markdown table followed by an empty line."""
    lines = [
        "| " + " | ".join(names) + " |",
        "|" + "|".join("---" for _ in names) + "|",
    ]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    lines.append("")
    return lines
