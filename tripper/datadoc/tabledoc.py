"""Basic interface for tabular documentation of datasets.

Reading and writing tables is delegated to [tablestack].

References:
[tablestack]: https://github.com/MaterialsCommons/tablestack
"""

import csv
import io
import re
import warnings
from pathlib import Path
from typing import TYPE_CHECKING

from tripper import Namespace, Triplestore
from tripper.datadoc.context import get_context
from tripper.datadoc.dataset import infer_restriction_types, store, told
from tripper.datadoc.errors import InvalidKeywordError
from tripper.datadoc.keywords import Keywords, get_keywords
from tripper.datadoc.profile import PROFILE_SHEETS, Profile
from tripper.datadoc.utils import addnested, stripnested
from tripper.literal import Literal
from tripper.utils import AttrDict

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Iterable, Sequence
    from types import ModuleType
    from typing import Any, BinaryIO, Optional, Protocol, TextIO, Union

    from tablestack import Table

    from tripper.datadoc.context import ContextType
    from tripper.datadoc.keywords import KeywordsType

    class Writer(Protocol):
        """Prototype for a class with a write() method."""

        def write(self, data: str) -> None: ...


class TableDoc:
    """Representation of tabular documentation of datasets.

    Arguments:
        headers: Sequence of column header labels.  Nested data can
            be represented by dot-separated label strings (e.g.
            "distribution.downloadURL")
        data: Sequence of rows of data. Each row documents an entry.
        type: Type of data to save (applies to all rows).  Should
            either be one of the pre-defined names: "dataset",
            "distribution", "accessService", "parser" and "generator"
            or an IRI to a class in an ontology.
        theme: Name of one of more themes to load keywords for.
        keywords: Keywords object with additional keywords definitions.
            If not provided, only default keywords are considered.
        context: Additional user-defined context that should be
            returned on top of the default context.  It may be a
            string with an URL to the user-defined context, a dict
            with the user-defined context or a sequence of strings and
            dicts.
        prefixes: Dict with prefixes in addition to those included in the
            JSON-LD context.  Should map namespace prefixes to IRIs.
        strip: Whether to strip leading and trailing whitespaces from cells.
        strict: Whether to raise an `InvalidKeywordError` exception if `d`
            contains an unknown key.
        redefine: Determine how to handle redefinition of existing
            keywords.  Should be one of the following strings:
              - "allow": Allow redefining a keyword. Emits a
                `RedefineKeywordWarning`.
              - "skip": Don't redefine existing keyword. Emits a
                `RedefineKeywordWarning`.
              - "raise": Raise an RedefineError (default).
        baseiri: If given, it will be used as a base iri to
            resolve relative IRIs. (I.e. Not valid URLs).
        profile: A profile describing the headers.  May be a `Profile`
            object, or a file path, URL or CURIE to load the profile
            from (see `Profile.load()`).  If given, the default keywords
            are not loaded and `context` is only used for headers that
            are not described in the profile.  The profile takes
            precedence over `context`.
        node: Label of the node in the structure of the profile that the
            table documents.  The table is then checked against this
            node (see `Profile.table_to_dicts()`).  When the table is
            read from a file, the default is the file stem (CSV) or the
            sheet name (Excel), if this is a node label.
    """

    def __init__(
        self,
        headers: "Sequence[str]",
        data: "Sequence[Sequence[str]]",
        type: "Optional[str]" = None,
        theme: "Optional[Union[str, Sequence[str]]]" = None,
        keywords: "Optional[KeywordsType]" = None,
        context: "Optional[ContextType]" = None,
        prefixes: "Optional[dict]" = None,
        strip: bool = True,
        strict: bool = False,
        redefine: str = "raise",
        baseiri: "Optional[str]" = None,
        profile: "Optional[Union[Profile, str, Path]]" = None,
        node: "Optional[str]" = None,
    ) -> None:
        if profile is not None and not isinstance(profile, Profile):
            profile = Profile.load(profile, prefixes=prefixes)
        if (
            theme is None
            and keywords is None
            and context is None
            and profile is None
        ):
            theme = "ddoc:datadoc"

        self.headers = list(headers)
        self.data = [list(row) for row in data]
        self.type = type
        self.theme = theme
        self.profile = profile
        self.node = node
        if profile is not None and keywords is None and theme is None:
            self.keywords = Keywords(theme=None)
        else:
            self.keywords = get_keywords(
                keywords=keywords,
                theme=theme,
                strict=strict,
                redefine=redefine,
            )
        self.context = get_context(
            context=context,
            keywords=self.keywords,
            default_theme=None,
            prefixes=prefixes,
        )
        if profile is not None:
            self.context.add_context(profile.get_context())
        self.strip = strip
        self.baseiri = baseiri

    def save(self, ts: Triplestore, unknown_key: str = "raise") -> dict:
        """Save tabular datadocumentation to triplestore.

        Args:
            ts: Triplestore to populate with individuals from the table.
            unknown_key: How to handle unknown keywords and relations.
                    Possible values are:
                    - "raise": Raise a `ValidateError` if an unknown keyword is
                        encountered (default).
                    - "warn": Drop unknown keywords and emit an
                        `UnknownKeywordWarning`.
                    - "ignore": Drop unknown keywords silently.
                Returns a dict with the JSON-LD written to the triplestore.
        """
        self.context.add_context(
            {prefix: str(ns) for prefix, ns in ts.namespaces.items()}
        )

        for prefix, ns in self.context.get_prefixes().items():
            ts.bind(prefix, ns)

        # Keep the namespace objects of the profile (e.g. with label
        # lookup), such that `ts.namespaces["emmo"].hasParticipant` gives
        # the real IRI.  Triplestore.bind() would create a new plain
        # Namespace object
        if self.profile is not None:
            for prefix, ns in self.profile.prefixes.items():
                if isinstance(ns, Namespace):
                    ts.namespaces[prefix] = ns

        dicts = self.asdicts(ts=ts)
        restrictions = None
        if self.profile is not None:
            # Use the restriction types of the profile, and infer the
            # restriction types for other properties
            restrictions = infer_restriction_types(dicts, self.context)
            profile_restrictions = self.profile.get_restrictions().get("*")
            if profile_restrictions:
                for d in restrictions.values():
                    for prop in d:
                        if prop in profile_restrictions:
                            d[prop] = profile_restrictions[prop]
                restrictions["*"] = profile_restrictions

        # Without a profile, keep the default theme of store()
        kwargs: dict[str, Any] = (
            {"theme": self.theme} if self.profile is not None else {}
        )
        return store(
            ts,
            dicts,
            type=self.type,
            keywords=self.keywords,
            context=self.context,
            baseiri=self.baseiri,
            unknown_key=unknown_key,
            restrictions=restrictions,
            **kwargs,
        )

    def asdicts(self, ts: "Optional[Triplestore]" = None) -> "list[dict]":
        """Return the table as a list of dicts.

        Arguments:
            ts: The triplestore that the documentation will be stored
                to.  Only used with a profile with `emmoVersion` set to
                "triplestore".

        Raises:
            ValidationError: If a profile is given and the table doesn't
                validate against it.  All errors are listed.
        """
        if self.profile is not None:
            results = self.profile.table_to_dicts(
                self.headers,
                self.data,
                context=self.context,
                ts=ts,
                node=self.node,
            )
            ld = told(
                results,
                type=self.type,
                theme=self.theme,
                keywords=self.keywords,
                prefixes=self.context.get_prefixes(),
                context=self.context,
            )
            return ld["@graph"]

        # Parse column headers. Follow the syntax defined in
        # https://emmc-asbl.github.io/tripper/latest/datadoc/documentation-tables/
        columns = [
            Column(head, context=self.context, strip=self.strip)
            for head in self.headers
        ]
        results = []
        for row in self.data:
            d = AttrDict()
            for i, col in enumerate(columns):
                strip = self.strip and isinstance(row[i], str)
                cell = row[i].strip() if strip else row[i]
                col.add(d, cell)
            results.append(stripnested(d))

        ld = told(
            results,
            type=self.type,
            theme=self.theme,
            prefixes=self.context.get_prefixes(),
            context=self.context,
        )
        dicts = ld["@graph"]
        return dicts

    @staticmethod
    def fromdicts(
        dicts: "Sequence[dict]",
        type: "Optional[str]" = None,
        keywords: "Optional[KeywordsType]" = None,
        context: "Optional[ContextType]" = None,
        prefixes: "Optional[dict]" = None,
        strip: bool = True,
    ) -> "TableDoc":
        """Create new TableDoc instance from a sequence of dicts.

        Arguments:
            dicts: Sequence of single-resource dicts.
            type: Type of data to save (applies to all rows).  Should
                either be one of the pre-defined names: "Dataset",
                "Distribution", "AccessService", "Parser" and
                "Generator" or an IRI to a class in an ontology.
            keywords: Keywords object with additional keywords definitions.
                If not provided, only default keywords are considered.
            context: Additional user-defined context that should be
                returned on top of the default context.  It may be a
                string with an URL to the user-defined context, a dict
                with the user-defined context or a sequence of strings
                and dicts.
            prefixes: Dict with prefixes in addition to those included
                in the JSON-LD context.  Should map namespace prefixes
                to IRIs.
            strip: Whether to strip leading and trailing whitespaces
                from cells.

        Returns:
            New TableDoc instance.

        """
        # Store the headers as keys in a dict to keep ordering
        headdict = {"@id": True}

        def addheaddict(d, prefix=""):
            """Add keys in `d` to headdict.

            Nested dicts will result in dot-separated keys.
            """
            for k, v in d.items():
                if k == "@context":
                    pass
                elif isinstance(v, dict):
                    d = v.copy()
                    d.pop("@type", None)
                    addheaddict(d, k + ".")
                else:
                    headdict[prefix + k] = True

        def tolist(v, mult, pad=None):
            """Return `v` as a list of length `mult` with given padding."""
            if isinstance(v, list):
                return v + [pad] * (mult - len(v))
            return [v] + [pad] * (mult - 1)

        # Assign the headdict
        for d in dicts:
            addheaddict(d)

        headers = list(headdict)

        # Calculate multiplicity of each header label
        mult = [1] * len(headers)
        for dct in dicts:
            for i, head in enumerate(headers):
                if head in dct and isinstance(dct[head], list):
                    mult[i] = max(mult[i], len(dct[head]))

        # Assign table data. Multiplicity and nested dicts are accounted for
        data = []
        for dct in dicts:
            row = []
            for head, m in zip(headers, mult):
                if head in dct:
                    row.extend(tolist(dct[head], m))
                else:
                    d = dct
                    for key in head.split("."):
                        d = d.get(key, {})
                    row.extend(tolist(d if d != {} else None, m))
            data.append(row)

        # New multiplied header
        newheaders = []
        for head, m in zip(headers, mult):
            newheaders.extend(tolist(head, m, head))

        return TableDoc(
            headers=newheaders,
            data=data,
            type=type,
            keywords=keywords,
            context=context,
            prefixes=prefixes,
            strip=strip,
        )

    @staticmethod
    def fromtable(
        table: "Table",
        type: "Optional[str]" = None,
        keywords: "Optional[KeywordsType]" = None,
        context: "Optional[ContextType]" = None,
        prefixes: "Optional[dict]" = None,
        strip: bool = True,
        strict: bool = False,
        redefine: str = "raise",
        baseiri: "Optional[str]" = None,
        profile: "Optional[Union[Profile, str, Path]]" = None,
        node: "Optional[Union[str, bool]]" = None,
    ) -> "TableDoc":
        """Create new TableDoc instance from a tablestack Table.

        Arguments:
            table: A [tablestack] Table instance.  Its headers should follow
                the syntax described in [Documenting as table].
            type: Type of data to save (applies to all rows).
            keywords: Keywords object with additional keywords definitions.
            context: Additional user-defined context.
            prefixes: Dict with prefixes in addition to those included in the
                JSON-LD context.
            strip: Whether to strip leading and trailing whitespaces from
                cells.
            strict: Whether to raise an `InvalidKeywordError` exception if
                the table contains an unknown keyword.
            redefine: How to handle redefinition of existing keywords.
                See the `redefine` argument of TableDoc.
            baseiri: If given, it will be used as a base iri to
                resolve relative IRIs.
            profile: A profile describing the headers.  See the
                `profile` argument of TableDoc.
            node: Label of the structure node that the table documents.
                Defaults to the name of `table`, if it is a node label in
                the structure of the profile.  Use False to not check the
                table against a node.

        Returns:
            New TableDoc instance.

        References:
        [tablestack]: https://github.com/MaterialsCommons/tablestack
        [Documenting as table]: https://emmc-asbl.github.io/tripper/latest/datadoc/documentation-tables/
        """
        td = TableDoc(
            headers=table.headers,
            data=table.rows,
            type=type,
            keywords=keywords,
            context=context,
            prefixes=prefixes,
            strip=strip,
            strict=strict,
            redefine=redefine,
            baseiri=baseiri,
            profile=profile,
            node=node if isinstance(node, str) else None,
        )
        structure = td.profile.structure if td.profile else None
        if (
            node is None
            and structure is not None
            and table.name in structure.nodes
            and not structure.nodes[table.name].is_bnode
        ):
            td.node = table.name
        return td

    def astable(
        self, prefixes: "Optional[dict]" = None, name: "Optional[str]" = None
    ) -> "Table":
        """Return the table as a tablestack Table.

        The returned Table can be written to any format supported by
        [tablestack], e.g. `td.astable().write("table.xlsx")`.

        Arguments:
            prefixes: Prefixes used to compact the headers.
            name: Name of the returned table (e.g. the Excel sheet name).

        Returns:
            A [tablestack] Table instance.

        References:
        [tablestack]: https://github.com/MaterialsCommons/tablestack
        """
        Table = _import_tablestack().Table

        # TODO: use self.context and compact to shortnames
        headers = list(self.headers)
        if prefixes:
            for i, h in enumerate(headers):
                for prefix, ns in prefixes.items():
                    if h.startswith(str(ns)):
                        headers[i] = f"{prefix}:{h[len(str(ns)) :]}"
                        break

        return Table(name=name, headers=headers, rows=self.data)

    @staticmethod
    def parse_csv(
        csvfile: "Union[Path, str, TextIO, BinaryIO, Iterable[str]]",
        type: "Optional[str]" = None,
        keywords: "Optional[KeywordsType]" = None,
        context: "Optional[ContextType]" = None,
        prefixes: "Optional[dict]" = None,
        encoding: str = "utf-8",
        dialect: "Optional[Union[csv.Dialect, str]]" = None,
        strict: bool = False,
        redefine: str = "raise",
        baseiri: "Optional[str]" = None,
        profile: "Optional[Union[Profile, str, Path]]" = None,
        node: "Optional[Union[str, bool]]" = None,
        **kwargs,
    ) -> "TableDoc":
        """Parse a CSV file.

        Arguments:
            csvfile: Name or URL of CSV file to parse, a text or binary
                stream or an iterable of lines.
            type: Type of data to save (applies to all rows).  Should
                either be one of the pre-defined names: "Dataset",
                "Distribution", "AccessService", "Parser" and "Generator"
                or an IRI to a class in an ontology.
            keywords: Keywords object with additional keywords definitions.
                If not provided, only default keywords are considered.
            context: Additional user-defined context that should be
                returned on top of the default context.  It may be a
                string with an URL to the user-defined context, a dict
                with the user-defined context or a sequence of strings
                and dicts.
            prefixes: Dict with prefixes in addition to those included in the
                JSON-LD context.  Should map namespace prefixes to IRIs.
            encoding: The encoding of the csv file.  Note that Excel may
                encode as "ISO-8859" (which was commonly used in the 1990th).
            dialect: A subclass of csv.Dialect, or the name of the dialect,
                specifying how the `csvfile` is formatted.  For more details,
                see [Dialects and Formatting Parameters].  If neither
                `dialect` nor `kwargs` are given, the dialect is detected
                from the beginning of the file.
            strict: Whether to raise an `InvalidKeywordError` exception if `d`
                contains an unknown key.
            redefine: Determine how to handle redefinition of existing
                keywords.  Should be one of the following strings:
                  - "allow": Allow redefining a keyword. Emits a
                    `RedefineKeywordWarning`.
                  - "skip": Don't redefine existing keyword. Emits a
                    `RedefineKeywordWarning`.
                  - "raise": Raise an RedefineError (default).
            baseiri: If given, it will be used as a base iri to
                resolve relative IRIs. (I.e. Not valid URLs).
            profile: A profile describing the headers.  See the
                `profile` argument of TableDoc.
            node: Label of the structure node that the table documents.
                Defaults to the file stem, if it is a node label in the
                structure of the profile.  Use False to not check the
                table against a node.
            kwargs: Additional keyword arguments overriding individual
                formatting parameters.  For more details, see
                [Dialects and Formatting Parameters].

        Returns:
            New TableDoc instance.

        Note:
            For situations in which multiple resources are involved,
            see [multi-table workflows]:
            https://emmc-asbl.github.io/tripper/latest/datadoc/documentation-tables/#multi-table-workflows

        References:
        [Dialects and Formatting Parameters]: https://docs.python.org/3/library/csv.html#dialects-and-formatting-parameters
        """
        Table = _import_tablestack().Table

        if dialect is not None:
            kwargs["dialect"] = dialect
        table = Table.read(
            csvfile,
            format="csv",
            # Only sniff the dialect if no formatting parameters are given
            sniff_dialect=not kwargs,
            infer_types=False,
            encoding=encoding,
            **kwargs,
        )

        return TableDoc.fromtable(
            table,
            type=type,
            keywords=keywords,
            context=context,
            prefixes=prefixes,
            strict=strict,
            redefine=redefine,
            baseiri=baseiri,
            profile=profile,
            node=node,
        )

    def write_csv(
        self,
        csvfile: "Union[Path, str, Writer]",
        encoding: str = "utf-8",
        dialect: "Union[csv.Dialect, str]" = "excel",
        prefixes: "Optional[dict]" = None,
        **kwargs,
    ) -> None:
        """Write the table to a CSV file.

        Arguments:
            csvfile: File-like object or name of CSV file to write.
            encoding: The encoding of the csv file.
            dialect: A subclass of csv.Dialect, or the name of the dialect,
                specifying how the `csvfile` is formatted.  For more details,
                see [Dialects and Formatting Parameters].
            prefixes: Prefixes used to compact the headers.
            kwargs: Additional keyword arguments overriding individual
                formatting parameters.  For more details, see
                [Dialects and Formatting Parameters].

        References:
        [Dialects and Formatting Parameters]: https://docs.python.org/3/library/csv.html#dialects-and-formatting-parameters
        """
        table = self.astable(prefixes=prefixes)
        if isinstance(csvfile, (str, Path)):
            table.write(
                csvfile,
                format="csv",
                encoding=encoding,
                dialect=dialect,
                **kwargs,
            )
        else:
            csvfile.write(table.write(format="csv", dialect=dialect, **kwargs))

    @staticmethod
    def parse_excel(
        excelfile: "Union[Path, str, BinaryIO]",
        sheet: "Union[str, int]" = 0,
        cellrange: "Optional[str]" = None,
        type: "Optional[str]" = None,
        keywords: "Optional[KeywordsType]" = None,
        context: "Optional[ContextType]" = None,
        prefixes: "Optional[dict]" = None,
        strip: bool = True,
        strict: bool = False,
        redefine: str = "raise",
        baseiri: "Optional[str]" = None,
        profile: "Optional[Union[Profile, str, Path]]" = None,
        node: "Optional[Union[str, bool]]" = None,
    ) -> "TableDoc":
        """Parse an Excel file.

        If `profile` is not given and the workbook has a `keywords`
        sheet, the profile is read from the `profile_metadata`,
        `prefixes`, `keywords` and `structure` sheets of the workbook.
        The default `sheet` is then the first sheet that is not one of these.

        Arguments:
            excelfile: Name or URL of Excel file to parse, or a binary
                stream.
            sheet: Sheet name or number to load.
            cellrange: Cell range to load. Examples: "A1:C4", "A:C", "1:4".
                The first row of the range is used as headers.  The default
                is to read until the first empty row.  In both cases,
                reading stops at the first empty header.
            type: Type of data to save (applies to all rows).  Should
                either be one of the pre-defined names: "Dataset",
                "Distribution", "AccessService", "Parser" and "Generator"
                or an IRI to a class in an ontology.
            keywords: Keywords object with additional keywords definitions.
                If not provided, only default keywords are considered.
            context: Dict with user-defined JSON-LD context.
            prefixes: Dict with prefixes in addition to those included in the
                JSON-LD context.  Should map namespace prefixes to IRIs.
            strip: Whether to strip leading and trailing whitespaces from
                cells.
            strict: Whether to raise an `InvalidKeywordError` exception if `d`
                contains an unknown key.
            redefine: Determine how to handle redefinition of existing
                keywords.  Should be one of the following strings:
                  - "allow": Allow redefining a keyword. Emits a
                    `RedefineKeywordWarning`.
                  - "skip": Don't redefine existing keyword. Emits a
                    `RedefineKeywordWarning`.
                  - "raise": Raise an RedefineError (default).
            baseiri: If given, it will be used as a base iri to
                resolve relative IRIs. (I.e. Not valid URLs).
            profile: A profile describing the headers.  See the
                `profile` argument of TableDoc.
            node: Label of the structure node that the table documents.
                Defaults to the sheet name, if it is a node label in the
                structure of the profile.  Use False to not check the
                table against a node.

        Returns:
            New TableDoc instance.

        """
        Table = _import_tablestack().Table

        # Look for profile sheets in the workbook
        if isinstance(excelfile, (str, Path)) and re.match(
            r"^[a-z][a-z0-9+.-]*://", str(excelfile), re.I
        ):
            pass  # don't look for profile sheets in remote files
        else:
            if isinstance(excelfile, (str, Path)):
                data = Path(excelfile).read_bytes()
            else:
                data = excelfile.read()
            excelfile = io.BytesIO(data)
            sheetnames = _sheetnames(data)
            if profile is None and "keywords" in sheetnames:
                profile = Profile.from_excel(data)
            if sheet == 0 and any(s in PROFILE_SHEETS for s in sheetnames):
                others = [s for s in sheetnames if s not in PROFILE_SHEETS]
                if not others:
                    raise ValueError(
                        "the workbook has no sheet with a documentation table"
                    )
                sheet = others[0]

        table = Table.read(
            excelfile,
            format="xlsx",
            sheet=sheet,
            infer_types=False,
            cellrange=cellrange,
            # Without a cell range, the table ends at the first empty row
            stop_at_empty_row=cellrange is None,
            stop_at_empty_header=True,
        )

        return TableDoc.fromtable(
            table,
            type=type,
            keywords=keywords,
            context=context,
            prefixes=prefixes,
            strip=strip,
            strict=strict,
            redefine=redefine,
            baseiri=baseiri,
            profile=profile,
            node=node,
        )

    def unique_headers(self):
        """Return the headers with brackets appended to duplicated labels
        to make them unique.

        For example, the headers

            ["@id", "@type", "@type", "part.name", "part.name"]

        "distribution.downloadURL",

        would be renamed to

            ["@id", "@type[1]", "@type[2]", "part[1].name", "part[2].name"]

        """
        new = []
        seen = {}
        for h in self.headers:
            if self.headers.count(h) == 1:
                new.append(h)
            else:
                head, tail = h.split(".", 1) if "." in h else (h, None)
                n = seen[head] + 1 if head in seen else 1
                seen[head] = n
                new.append(f"{head}[{n}].{tail}" if tail else f"{head}[{n}]")
        return new


def _sheetnames(data: bytes) -> "list[str]":
    """Return the sheet names of an Excel workbook with content `data`."""
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), read_only=True)
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


def _import_tablestack() -> "ModuleType":
    """Import and return the tablestack module.

    It is imported lazily, since it requires Python 3.11 or newer.
    """
    try:
        import tablestack
    except ImportError as exc:
        raise ImportError(
            "Reading and writing tables requires tablestack (and Python "
            "3.11 or newer).  Install it with `pip install tablestack`."
        ) from exc
    return tablestack


def csvsniff(sample: str) -> "type[csv.Dialect]":
    """Custom csv sniffer.

    Analyse csv sample and returns a csv.Dialect subclass.

    Deprecated:
        Use `tablestack.readers.csv_reader.csvsniff()` instead.
    """
    warnings.warn(
        "tripper.datadoc.tabledoc.csvsniff() is deprecated.  Use "
        "tablestack.readers.csv_reader.csvsniff() instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    _import_tablestack()
    from tablestack.readers.csv_reader import csvsniff as _csvsniff

    return _csvsniff(sample)


class Column:
    """Help class representing a column."""

    def __init__(self, header, context=None, strip=True):
        """Initialise a column opject.

        Arguments:
            header: Column header. For the allowed syntax of the header label
                `header`, see https://emmc-asbl.github.io/tripper/latest/datadoc/documentation-tables/
            context: Optional context. Used for deriving datatype.
            strip: Whether to strip white spaces from `header`.

        """
        if strip:
            header = header.strip()

        # Check IRIs starting with uri scheme, case insensitive
        IRI_CHECK = re.compile(r"^[a-z][a-z0-9+.-]*://", re.I)
        if IRI_CHECK.match(header):
            fields = [(header, "", "")]
        else:
            fields = re.findall(r"([^.\[]+)(\[([^\]]*)\])?", header)

        label = fields[0][2].split("?", 1)[0]
        spec = fields[-1][2].split("?", 1)
        opts = spec[1] if len(spec) == 2 else ""

        # Special rule. If `label` contains an equal sign (=), it is treated
        # to be the first part of `opts`.
        # This allows the user to omit the ?-sign if there is no label, e.g.
        # writing "length[unit=m]" instead of "length[?unit=m]"
        if "=" in label:
            label, opts = "", f"{label}&{opts}" if opts else label

        options = {}
        if opts:
            for opt in opts.split("&"):
                k, v = opt.split("=", 1)
                options[k] = v

        datatype = None
        leafname = fields[-1][0]
        # If the header is a full IRI, prefer using the existing shortname
        # defined in the context when adding values to the dict. This makes
        # sure coercion rules (e.g. @type: @id) apply without creating new
        # context entries. Do NOT auto-register unknown short keywords.
        IRI_CHECK = re.compile(r"^[a-z][a-z0-9+.-]*://", re.I)
        is_full_iri = bool(IRI_CHECK.match(header))
        is_prefixed = (":" in leafname) and not is_full_iri

        if context and not leafname.startswith("@"):
            df = context.getdef(leafname, strict=False)

            # A header unknown to the context is an error, unless it is a
            # real IRI: either a full IRI or a prefixed name whose prefix
            # is known to the context.
            if not df and not (
                is_full_iri
                or (
                    is_prefixed
                    and leafname.split(":", 1)[0] in context.get_prefixes()
                )
            ):
                raise InvalidKeywordError(
                    f"Unknown keyword/IRI in header: '{leafname}'"
                )
            if df and "@type" in df and df["@type"] != "@id":
                datatype = df["@type"]

            # If header is a full IRI or a prefixed name, and the context
            # defines it, ensure the exact header string is present in the
            # JSON-LD context as a synonym (so coercion like @type:@id
            # applies). Do NOT create entries for undefined terms.
            if (
                (is_full_iri or is_prefixed)
                and df
                and leafname not in context.get_context_dict()
            ):
                entry = {"@id": df["@id"]}
                if "@type" in df:
                    entry["@type"] = df["@type"]
                elif "@language" in df:
                    entry["@language"] = df["@language"]
                context.add_context({leafname: entry})

        self.header = header
        self.context = context
        self.strip = strip
        self.names = [f[0] for f in fields]
        self.label = label
        self.options = options
        self.datatype = datatype

    def add(self, d, cell):
        """Add cell value to dict `d`."""
        if not cell:
            return
        if "sep" in self.options:
            vals = cell.split(self.options["sep"])
        else:
            vals = [cell]

        for v in vals:
            val = (
                Literal(v, datatype=self.datatype).value
                if self.datatype
                else v
            )
            # if "unit" in self.options:
            #    val = {
            #        "value": val,
            #        "unit": self.unit,
            #    }
            addnested(d, self.header, val)
