"""Generate a standalone HTML page documenting a profile.

The page shows the *profile_metadata*, the prefixes, the structure (as
a table) and all fields of all keywords in one wide table.  It has no
external dependencies.
"""

import html
from typing import TYPE_CHECKING

from tripper.datadoc.generate._utils import (
    anchor,
    html_cell,
    title,
    used_fields,
)

if TYPE_CHECKING:  # pragma: no cover
    from tripper.datadoc.profile import Profile


_STYLE = """\
body { font-family: sans-serif; margin: 2em; color: #222; }
table { border-collapse: collapse; margin-bottom: 2em; }
th, td { border: 1px solid #ccc; padding: 0.3em 0.6em; text-align: left;
         vertical-align: top; }
th { background: #eee; position: sticky; top: 0; }
.wide { overflow-x: auto; }
.wide td { min-width: 6em; }
.wide td.description, .wide td.usageNote { min-width: 20em; }
.wide th:first-child, .wide td:first-child {
  position: sticky; left: 0; background: #f8f8f8; }
code { white-space: nowrap; }
tr.mandatory td:first-child { font-weight: bold; }
"""


def generate_html(profile: "Profile") -> str:
    """Return a standalone HTML page documenting `profile`.

    All fields that are used by any keyword are shown as columns in one
    wide table.  Each row has an id, so that a keyword can be linked to
    as `page.html#keyword-<name>`.

    Arguments:
        profile: The profile to document.

    Returns:
        The HTML page as a string.
    """
    name = html.escape(title(profile))
    out = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>{name}</title>",
        f"<style>\n{_STYLE}</style>",
        "</head>",
        "<body>",
        f"<h1>{name}</h1>",
    ]

    metadata = {
        k: v for k, v in profile.profile_metadata.items() if k != "title"
    }
    if metadata:
        out.append("<table>")
        for key, value in metadata.items():
            out.append(
                f"<tr><th>{html.escape(str(key))}</th>"
                f"<td>{html_cell('', value)}</td></tr>"
            )
        out.append("</table>")

    if profile.prefixes:
        out += ["<h2>Prefixes</h2>", "<table>"]
        out.append("<tr><th>Prefix</th><th>Namespace</th></tr>")
        for prefix, ns in profile.prefixes.items():
            out.append(
                f"<tr><td>{html_cell('', prefix)}</td>"
                f"<td>{html_cell('', ns)}</td></tr>"
            )
        out.append("</table>")

    seen: dict[str, int] = {}
    anchors = {k: anchor(k, seen) for k in profile.keywords}

    if profile.structure:
        out += ["<h2>Structure</h2>", "<table>"]
        out.append(
            "<tr><th>subject</th><th>predicate</th><th>object</th>"
            "<th>options</th></tr>"
        )
        for st in profile.structure.statements:
            predicate = html_cell("", st.predicate)
            if st.predicate in anchors:
                predicate = (
                    f'<a href="#{anchors[st.predicate]}">{predicate}</a>'
                )
            out.append(
                f"<tr><td>{html_cell('', st.subject)}</td>"
                f"<td>{predicate}</td>"
                f"<td>{html_cell('', st.object)}</td>"
                f"<td>{html_cell('', st.options)}</td></tr>"
            )
        out.append("</table>")

    names = used_fields(profile)
    out += ["<h2>Keywords</h2>", '<div class="wide">', "<table>"]
    out.append("<tr>" + "".join(f"<th>{n}</th>" for n in names) + "</tr>")
    for keyword, hdr in profile.keywords.items():
        d = hdr.asdict()
        d["conformance"] = hdr.conformance
        cells = "".join(
            f'<td class="{n}">{html_cell(n, d.get(n))}</td>' for n in names
        )
        out.append(
            f'<tr id="{anchors[keyword]}" class="{hdr.conformance}">'
            f"{cells}</tr>"
        )
    out += ["</table>", "</div>", "</body>", "</html>"]
    return "\n".join(out) + "\n"
