"""A script for data documentation."""

import argparse
import io
import json
import os
from pathlib import Path

from tripper import Session, Triplestore
from tripper.datadoc import (
    Context,
    TableDoc,
    acquire,
    delete,
    load,
    save_datadoc,
    search,
    store,
)
from tripper.datadoc.errors import ValidationError
from tripper.datadoc.profile import Profile, ValidationReport


def subcommand_add(ts, args):
    """Subcommand for populating the triplestore"""
    infile = Path(args.input)
    extension = args.input_format if args.input_format else infile.suffix
    fmt = extension.lower().lstrip(".")

    profile = _load_profile(ts, args.profile) if args.profile else None

    if fmt in ("yml", "yaml"):
        if profile:
            raise ValueError("--profile is not supported for YAML input")
        save_datadoc(ts, infile)
    elif fmt in ("xlsx", "excel"):
        td = TableDoc.parse_excel(
            infile,
            type=args.type,
            keywords=args.keywords if args.keywords else None,
            context=_get_context(args) if args.context else None,
            redefine=args.redefine,
            baseiri=args.base_iri,
            profile=profile,
            node=_node_arg(args),
        )
        td.save(ts)
    elif fmt in ("csv",):
        if profile:
            context = _get_context(args) if args.context else None
        else:
            context = _get_context(args)
        kw = {}
        if args.csv_option:
            for token in args.csv_option:
                option, value = token.split("=", 1)
                kw[option] = value
        td = TableDoc.parse_csv(
            infile,
            type=args.type,
            keywords=args.keywords if args.keywords else None,
            context=context,
            redefine=args.redefine,
            baseiri=args.base_iri,
            profile=profile,
            node=_node_arg(args),
            **kw,
        )
        td.save(ts)
    else:
        raise ValueError(f"Unknown input format: {fmt}")

    if args.dump:
        ts.serialize(args.dump, format=args.format)


def _node_arg(args):
    """Return the `node` argument for TableDoc from the --node and
    --no-node options."""
    return False if getattr(args, "no_node", False) else args.node


def _get_context(args):
    """Return a context from the --theme and --context options."""
    context = Context(theme=args.theme)
    for ctx in args.context or ():
        context.add_context(ctx)
    return context


def _load_profile(ts, source):
    """Load a profile.  CURIEs are expanded with the prefixes of `ts`."""
    prefixes = {k: str(v) for k, v in ts.namespaces.items()}
    return Profile.load(source, prefixes=prefixes)


def _write(output, content):
    """Write `content` to file `output` or to standard output."""
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        mode = "wb" if isinstance(content, bytes) else "w"
        kw = {} if isinstance(content, bytes) else {"encoding": "utf-8"}
        with open(output, mode, **kw) as f:  # pylint: disable=unspecified-encoding
            f.write(content)
    else:
        print(content, end="" if content.endswith("\n") else "\n")


def subcommand_profile_validate(ts, args):
    """Subcommand for validating a profile and documentation tables.

    If the profile has a structure, the tables are checked against the
    nodes with the same labels, and the relations between the tables
    are checked.  For Excel files without `--sheet`, all sheets named
    after a node are validated.
    """
    profile = _load_profile(ts, args.profile)
    profile.validate(check_units=not args.no_units)
    print(f"Profile {args.profile}: ok")

    failed = False
    tables: dict = {}  # maps node labels to JSON-LD dicts
    for name, td in _read_tables(profile, args):
        report = ValidationReport()
        dicts = profile.table_to_dicts(
            td.headers, td.data, ts=ts, report=report, node=td.node
        )
        for issue in report.issues:
            print(f"{name}: {issue}")
        node = f" (node {td.node})" if td.node else ""
        if report.ok:
            print(f"Table {name}{node}: ok")
        else:
            failed = True
        if td.node:
            tables.setdefault(td.node, []).extend(dicts)

    if tables:
        report = ValidationReport()
        # Resources documented in the triplestore are also accepted
        known = ts if ts.has() else None
        profile.check_relations(tables, ts=known, report=report)
        for issue in report.issues:
            print(f"Relations: {issue}")
        if report.ok:
            print("Relations between the tables: ok")
        else:
            failed = True

    if failed:
        raise ValidationError("documentation tables have errors")
    return profile


def _read_tables(profile, args):
    """Yield `(name, tabledoc)` for each documentation table given to
    `datadoc profile validate`."""
    from tripper.datadoc.tabledoc import _sheetnames

    node = _node_arg(args)
    for table in args.tables or ():
        suffix = Path(table).suffix.lower()
        if suffix == ".csv":
            yield table, TableDoc.parse_csv(table, profile=profile, node=node)
            continue
        if suffix not in (".xlsx", ".xlsm"):
            raise ValueError(f"unsupported table format: {table}")
        sheet = args.sheet
        if isinstance(sheet, str) and sheet.isdigit():
            sheet = int(sheet)
        sheets = []
        if sheet is None and node is None and profile.structure:
            sheets = [
                s
                for s in _sheetnames(Path(table).read_bytes())
                if s in profile.structure.nodes
            ]
        if not sheets:
            td = TableDoc.parse_excel(
                table,
                profile=profile,
                sheet=0 if sheet is None else sheet,
                node=node,
            )
            yield table, td
        for s in sheets:
            td = TableDoc.parse_excel(table, profile=profile, sheet=s)
            yield f"{table}[{s}]", td


def subcommand_profile_doc(ts, args):
    """Subcommand for generating Markdown and HTML documentation."""
    from tripper.datadoc.generate import generate_html, generate_markdown

    profile = _load_profile(ts, args.profile)
    stem = (
        Path(args.profile).stem if Path(args.profile).exists() else "profile"
    )
    md = args.markdown or f"{stem}.md"
    htmlfile = None if args.no_html else (args.html or f"{stem}.html")
    link = None
    if htmlfile:
        link = os.path.relpath(htmlfile, Path(md).resolve().parent)
        link = Path(link).as_posix()
        _write(htmlfile, generate_html(profile))
    _write(md, generate_markdown(profile, html_link=link))


def subcommand_profile_template(ts, args):
    """Subcommand for generating Excel or CSV templates."""
    from tripper.datadoc.generate import (
        generate_csv_template,
        generate_template,
    )

    profile = _load_profile(ts, args.profile)
    if args.csv:
        if args.field or args.include_profile:
            raise ValueError(
                "--field and --include-profile cannot be used with --csv"
            )
        generate_csv_template(
            profile, args.output, headers=args.header, nodes=args.node
        )
        return
    generate_template(
        profile,
        args.output,
        headers=args.header,
        fields=args.field or ("usageNote",),
        include_profile=args.include_profile,
        nodes=args.node,
    )


def subcommand_profile_shacl(ts, args):
    """Subcommand for generating SHACL shapes."""
    from tripper.datadoc.generate import generate_shacl

    profile = _load_profile(ts, args.profile)
    shapes = generate_shacl(
        profile,
        target_classes=args.target_class,
        shared_classes=args.shared_classes,
    )
    _write(args.output, shapes.serialize(format=args.format))


def subcommand_profile_context(ts, args):
    """Subcommand for generating a JSON-LD context."""
    from tripper.datadoc.generate import generate_context

    profile = _load_profile(ts, args.profile)
    _write(args.output, generate_context(profile))


def subcommand_profile_r2rml(ts, args):
    """Subcommand for generating an R2RML mapping."""
    from tripper.datadoc.generate import generate_r2rml

    profile = _load_profile(ts, args.profile)
    columns = dict(c.split("=", 1) for c in args.column or ())
    mapping = generate_r2rml(
        profile, args.table, headers=args.header, columns=columns
    )
    _write(args.output, mapping.serialize(format=args.format))


def subcommand_profile_convert(ts, args):
    """Subcommand for converting a profile between Excel, JSON and CSV."""
    profile = _load_profile(ts, args.input)
    profile.save(args.output)


def subcommand_delete(ts, args):
    """Subcommand for removing matching entries in the triplestore."""
    criteria = {}
    regex = {}
    if args.criteria:
        for crit in args.criteria:
            if "=~" in crit:
                key, value = crit.split("=~", 1)
                regex[key] = value
            else:
                key, value = crit.split("=", 1)
                criteria[key] = value
    delete(ts, type=args.type, criteria=criteria, regex=regex)


def subcommand_find(ts, args):
    """Subcommand for finding IRIs in the triplestore."""
    criteria = {}
    regex = {}
    if args.criteria:
        for crit in args.criteria:
            if "=~" in crit:
                key, value = crit.split("=~", 1)
                regex[key] = value
            else:
                key, value = crit.split("=", 1)
                criteria[key] = value

    iris = search(ts, type=args.type, criteria=criteria, regex=regex)

    # Infer format
    if args.format:
        fmt = args.format.lower()
    elif args.output:
        fmt = Path(args.output).suffix.lower().lstrip(".")
    else:
        fmt = "iris"

    # Create output
    if fmt in ("iris", "txt"):
        s = "\n".join(iris)
    elif fmt == "json":
        s = json.dumps(
            [acquire(ts, iri) for iri in iris if not iri.startswith("_:")],
            indent=2,
        )
    elif fmt in ("turtle", "ttl"):
        ts2 = Triplestore("rdflib")
        for iri in iris:
            d = acquire(ts, iri)
            store(ts2, d)
        s = ts2.serialize()
    elif fmt == "csv":
        dicts = [acquire(ts, iri) for iri in iris]
        td = TableDoc.fromdicts(dicts)
        with io.StringIO() as f:
            td.write_csv(f, prefixes=ts.namespaces)
            s = f.getvalue()
    else:
        raise ValueError(f"Unknown format: {fmt}")

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(s + os.linesep)
    else:
        print(s)

    return s


def subcommand_fetch(ts, args):
    """Subcommand for fetching a documented dataset from a storage."""
    data = load(ts, args.iri)

    if args.output:
        with open(args.output, "wb") as f:
            f.write(data)
    else:
        print(data)

    return data


def maincommand(argv=None):
    """Main command."""

    parser = argparse.ArgumentParser(
        description=(
            "Tool for data documentation.\n\n"
            "It allows populating and searching a triplestore for existing "
            "documentation."
        ),
    )

    subparsers = parser.add_subparsers(required=True, help="Subcommands:")

    # Subcommand: add
    parser_add = subparsers.add_parser(
        "add",
        help="Populate the triplestore with data documentation.",
    )
    parser_add.set_defaults(func=subcommand_add)
    parser_add.add_argument(
        "input",
        help=(
            "Path or URL to the input the triplestore should be populated "
            "from."
        ),
    )
    parser_add.add_argument(
        "--input-format",
        "-i",
        choices=["yaml", "csv", "xlsx"],
        help=(
            "Input format. By default it is inferred from the file "
            "extension of the `input` argument."
        ),
    )
    parser_add.add_argument(
        "--profile",
        help=(
            "Path, URL or CURIE of a profile describing the headers of a "
            "CSV or Excel documentation table.  A CURIE is expanded with "
            "the prefixes given with --prefix.  For Excel input, a profile "
            "in the `profile_metadata`, `prefixes`, `keywords` and "
            "`structure` sheets of the workbook is used automatically."
        ),
    )
    group = parser_add.add_mutually_exclusive_group()
    group.add_argument(
        "--node",
        help=(
            "Label of the node in the structure of the profile that the "
            "table documents.  Defaults to the file stem (CSV) or sheet "
            "name (Excel), if it is a node label."
        ),
    )
    group.add_argument(
        "--no-node",
        action="store_true",
        help="Don't check the table against a node in the structure.",
    )
    parser_add.add_argument(
        "--csv-option",
        action="append",
        metavar="OPTION=VALUE",
        help=(
            "Options describing the CSV dialect for --input-format=csv. "
            "Common options are 'dialect', 'delimiter' and 'quotechar'. "
            "This option may be provided multiple times."
        ),
    )
    parser_add.add_argument(
        "--context",
        action="append",
        help=(
            "Path or URL to custom JSON-LD context for the input. "
            "This option may be provided multiple times."
        ),
    )
    parser_add.add_argument(
        "--theme",
        help="Initialise context from a theme (e.g. ddoc:datadoc).",
    )
    parser_add.add_argument(
        "--dump",
        "-d",
        metavar="FILENAME",
        help="File to dump the populated triplestore to.",
    )
    parser_add.add_argument(
        "--format",
        "-f",
        default="turtle",
        help='Format to use with `--dump`.  Default is "turtle".',
    )
    parser_add.add_argument(
        "--keywords",
        help="Path or URL to custom keywords file for the input.",
    )
    parser_add.add_argument(
        "--type",
        "-t",
        help="Add this type to rows.",
    )
    parser_add.add_argument(
        "--redefine",
        default="raise",
        choices=["raise", "allow", "skip"],
        help="How to handle redifinition of existing keywords.",
    )
    parser_add.add_argument(
        "--base-iri",
        help=(
            "Base IRI to resolve relative IRIs. "
            "An error will be raised if relative IRIs are "
            "encountered without this option."
        ),
    )

    # Subcommand: profile
    parser_profile = subparsers.add_parser(
        "profile",
        help=(
            "Validate a profile or generate documentation, templates, "
            "SHACL, JSON-LD context or R2RML from it."
        ),
    )
    profile_subparsers = parser_profile.add_subparsers(
        required=True, help="Profile subcommands:"
    )
    profile_help = "Path, URL or CURIE of the profile (JSON, Excel or CSV)."

    p = profile_subparsers.add_parser(
        "validate",
        help="Validate a profile and optionally documentation tables.",
    )
    p.set_defaults(func=subcommand_profile_validate)
    p.add_argument("profile", help=profile_help)
    p.add_argument(
        "tables",
        nargs="*",
        help="Documentation tables (CSV or Excel) to validate.",
    )
    p.add_argument(
        "--sheet",
        help=(
            "Name or index of the sheet with the documentation table in "
            "Excel files.  The default is all sheets named after a node "
            "in the structure of the profile, or else the first sheet "
            "that is not a profile sheet."
        ),
    )
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--node",
        help=(
            "Label of the node in the structure of the profile that the "
            "tables document.  Defaults to the file stem (CSV) or sheet "
            "name (Excel), if it is a node label."
        ),
    )
    group.add_argument(
        "--no-node",
        action="store_true",
        help="Don't check the tables against nodes in the structure.",
    )
    p.add_argument(
        "--no-units",
        action="store_true",
        help="Don't check units (avoids loading EMMO).",
    )

    p = profile_subparsers.add_parser(
        "doc", help="Generate Markdown and HTML documentation."
    )
    p.set_defaults(func=subcommand_profile_doc)
    p.add_argument("profile", help=profile_help)
    p.add_argument(
        "--markdown",
        "-m",
        metavar="FILENAME",
        help="Markdown output file.  Defaults to the profile name + '.md'.",
    )
    p.add_argument(
        "--html",
        metavar="FILENAME",
        help="HTML output file.  Defaults to the profile name + '.html'.",
    )
    p.add_argument(
        "--no-html",
        action="store_true",
        help="Don't generate the HTML page.",
    )

    p = profile_subparsers.add_parser(
        "template",
        help=(
            "Generate Excel or CSV templates for documentation tables.  "
            "With a structure, one sheet or CSV file per node."
        ),
    )
    p.set_defaults(func=subcommand_profile_template)
    p.add_argument("profile", help=profile_help)
    p.add_argument(
        "--output",
        "-o",
        required=True,
        metavar="FILENAME",
        help="Output file.  With --csv, the output directory.",
    )
    p.add_argument(
        "--csv",
        action="store_true",
        help=(
            "Generate CSV templates instead of an Excel template.  They "
            "are written to the output directory, one file per node "
            "(`<node>.csv`), or `data.csv` without a structure."
        ),
    )
    p.add_argument(
        "--header",
        action="append",
        help=(
            "Header to include as a column.  May be given multiple times.  "
            "The default is all headers in the profile, or the properties "
            "of the nodes if the profile has a structure."
        ),
    )
    p.add_argument(
        "--node",
        action="append",
        help=(
            "Label of a structure node to make a template sheet for.  May "
            "be given multiple times.  The default is all nodes that are "
            "documented in their own tables, if the profile has a "
            "structure."
        ),
    )
    p.add_argument(
        "--field",
        action="append",
        help=(
            "Field to show in the header comments.  May be given multiple "
            "times.  The default is `usageNote`."
        ),
    )
    p.add_argument(
        "--include-profile",
        action="store_true",
        help="Also include the profile sheets in the template.",
    )

    p = profile_subparsers.add_parser("shacl", help="Generate SHACL shapes.")
    p.set_defaults(func=subcommand_profile_shacl)
    p.add_argument("profile", help=profile_help)
    p.add_argument("--output", "-o", metavar="FILENAME", help="Output file.")
    p.add_argument("--format", "-f", default="turtle", help="Output format.")
    p.add_argument(
        "--target-class",
        action="append",
        help=(
            "Class of the documented resources.  May be given multiple "
            "times.  Defaults to the `default` and `choices` of `@type`."
        ),
    )
    p.add_argument(
        "--shared-classes",
        action="store_true",
        help=(
            "Require relations to shared resources in the structure to "
            "have the class of the shared node.  By default, they are "
            "only required to be IRIs."
        ),
    )

    p = profile_subparsers.add_parser(
        "context", help="Generate a JSON-LD context."
    )
    p.set_defaults(func=subcommand_profile_context)
    p.add_argument("profile", help=profile_help)
    p.add_argument("--output", "-o", metavar="FILENAME", help="Output file.")

    p = profile_subparsers.add_parser(
        "r2rml", help="Generate an R2RML mapping for a SQL table."
    )
    p.set_defaults(func=subcommand_profile_r2rml)
    p.add_argument("profile", help=profile_help)
    p.add_argument("--table", required=True, help="Name of the SQL table.")
    p.add_argument("--output", "-o", metavar="FILENAME", help="Output file.")
    p.add_argument("--format", "-f", default="turtle", help="Output format.")
    p.add_argument(
        "--header",
        action="append",
        help=(
            "Header that is a column in the table.  May be given multiple "
            "times.  The default is all headers that are not nested."
        ),
    )
    p.add_argument(
        "--column",
        action="append",
        metavar="HEADER=COLUMN",
        help="Column name for a header, if it differs from the header.",
    )

    p = profile_subparsers.add_parser(
        "convert", help="Convert a profile between Excel, JSON and CSV."
    )
    p.set_defaults(func=subcommand_profile_convert)
    p.add_argument("input", help="Input profile.")
    p.add_argument(
        "output",
        help="Output file.  The format is inferred from the extension.",
    )

    # Subcommand: delete
    parser_delete = subparsers.add_parser(
        "delete", help="Delete matching resources in the triplestore."
    )
    parser_delete.set_defaults(func=subcommand_delete)
    parser_delete.add_argument(
        "--type",
        "-t",
        help=(
            'Either a resource type (ex: "Dataset", "Distribution", ...) '
            "or the IRI of a class to limit the search to."
        ),
    )
    parser_delete.add_argument(
        "--criteria",
        "-c",
        action="append",
        metavar="IRI=VALUE",
        help=(
            "Matching criteria for resources to delete. The IRI may be "
            'written with namespace prefix, like `dcterms:title="My title"`. '
            'Writing the criteria with the "=" operator, corresponds to '
            "exact match. "
            'If the operator is written "=~", regular expression matching '
            "will be used instead. This option can be given multiple times."
        ),
    )

    # Subcommand: find
    parser_find = subparsers.add_parser(
        "find", help="Find documented resources in the triplestore."
    )
    parser_find.set_defaults(func=subcommand_find)
    parser_find.add_argument(
        "--type",
        "-t",
        help=(
            'Either a resource type (ex: "dataset", "distribution", ...) '
            "or the IRI of a class to limit the search to."
        ),
    )
    parser_find.add_argument(
        "--criteria",
        "-c",
        action="append",
        metavar="IRI=VALUE",
        help=(
            "Matching criteria for resources to find. The IRI may be written "
            'using a namespace prefix, like `dcterms:title="My title"`. '
            'Writing the criteria with the "=" operator, corresponds to '
            "exact match. "
            'If the operator is written "=~", regular expression matching '
            "will be used instead. This option can be given multiple times."
        ),
    )
    parser_find.add_argument(
        "--output",
        "-o",
        metavar="FILENAME",
        help=(
            "Write matching output to the given file. The default is to "
            "write to standard output."
        ),
    )
    parser_find.add_argument(
        "--format",
        "-f",
        default="iris",
        choices=["iris", "json", "turtle", "csv"],
        help=(
            "Output format to list the matched resources. The default is "
            "to infer from the file extension if --output is given. "
            'Otherwise it defaults to "iris".'
        ),
    )

    # Subcommand: fetch
    parser_fetch = subparsers.add_parser(
        "fetch", help="Fetch documented dataset from a storage."
    )
    parser_fetch.set_defaults(func=subcommand_fetch)
    parser_fetch.add_argument(
        "iri",
        help="IRI of dataset to fetch.",
    )
    parser_fetch.add_argument(
        "--output",
        "-o",
        metavar="FILENAME",
        help=(
            "Write the dataset to the given file. The default is to write "
            "to standard output."
        ),
    )

    # General: options
    parser.add_argument(
        "--config",
        "-c",
        help="Session configuration file.",
    )
    parser.add_argument(
        "--debug", action="store_true", help="Show Python traceback on error."
    )
    parser.add_argument(
        "--triplestore",
        "-t",
        help=(
            "Name of triplestore to connect to. The name should be defined "
            "in the session configuration file."
        ),
    )
    parser.add_argument(
        "--backend",
        "-b",
        default="rdflib",
        help=(
            'Triplestore backend to use. Defaults to "rdflib" - an '
            "in-memory rdflib triplestore, that can be pre-loaded with "
            "--parse."
        ),
    )
    parser.add_argument(
        "--base-iri",
        "-B",
        help="Base IRI of the triplestore.",
    )
    parser.add_argument(
        "--database",
        "-d",
        help="Name of database to connect to (for backends supporting it).",
    )
    parser.add_argument(
        "--package",
        help="Only needed when `backend` is a relative module.",
    )
    parser.add_argument(
        "--parse",
        "-p",
        metavar="LOCATION",
        help="Load triplestore from this location.",
    )
    parser.add_argument(
        "--parse-format",
        "-F",
        help="Used with `--parse`. Format to use when parsing triplestore.",
    )
    parser.add_argument(
        "--prefix",
        "-P",
        action="append",
        metavar="PREFIX=URL",
        help=(
            "Namespace prefix to bind to the triplestore. "
            "This option can be given multiple times."
        ),
    )

    args = parser.parse_args(argv)

    if args.triplestore:
        session = Session(config=args.config)
        ts = session.get_triplestore(args.triplestore)
    else:
        ts = Triplestore(
            backend=args.backend,
            base_iri=args.base_iri,
            database=args.database,
            package=args.package,
        )

    if args.parse:
        ts.parse(args.parse, format=args.parse_format)

    if args.prefix:
        for token in args.prefix:
            prefix, ns = token.split("=", 1)
            ts.bind(prefix, ns)

    # Call subcommand handler
    try:
        return args.func(ts, args)
    except Exception as exc:
        if args.debug:
            raise
        print(f"{exc.__class__.__name__}: {exc}")
        return exc


def main(argv=None):
    """Main function."""
    retval = maincommand(argv)
    return 1 if isinstance(retval, Exception) else 0


if __name__ == "__main__":
    main()
