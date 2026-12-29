Documentation tables
====================
<!-- markdownlint-disable MD033 -->
The [TableDoc] class can be used to document multiple resources as rows in a [*documentation table*][t-documentation-table].
Each row describes one resource, and each column one of its properties.
The column names in the first row are the [*headers*][t-header].
A documentation table holds metadata, not the data itself.

The following table, from the [profile tutorial], documents the density measurement of a beer with a hydrometer (also available as [measurement.csv]):

| @id            | @type                    | hasParticipant         | density | density.std |
|----------------|--------------------------|------------------------|---------|-------------|
| kb:beer        | emmo:Liquid              |                        | 1052    | 5           |
| kb:hydrometer  | emmo:MeasuringInstrument |                        |         |             |
| kb:measurement | emmo:Measurement         | kb:beer; kb:hydrometer |         |             |

> [!NOTE]
> <a id="one-table-per-node"></a>To keep the example short, this table documents resources of three different types.
> Normally, it would be split into three tables, `substances`, `instruments` and `measurements`, one for each [*node label*][t-node-label] in the [structure] of the profile.
> Each table then has only the columns relevant for its type of resource.

Each header refers to one or more [*keywords*][t-keyword], which tell what the column means.
The keywords are defined in a [profile].
In the example above, the profile says that `hasParticipant` may hold several values, that `density` is given in kg/m³, and that `std` (in `density.std`) is the standard deviation.
See the [profile tutorial] for the RDF that the table produces.


### Headers
A header has the following syntax (inspired by URL options):

    name[label?key1=value1&key2=value2]

where

- `name`: a keyword, or a dotted path of keywords (see [Nested headers](#nested-headers)). (_required_)
- `label`: an optional [*bracket label*][t-bracket-label] (see [Bracket labels](#bracket-labels)).
  It may be any string that does not contain `?`, `=` or `]`.
- `key=value`: optional [*bracket options*][t-bracket-options] (see [Bracket options](#bracket-options)).
  The key should be a valid Python identifier and the value should not contain `&` or `]`.

The question mark may be left out when there is no bracket label, e.g. `keyword[sep=|]`.
Without a question mark, the brackets contain options if they contain `=`, otherwise a bracket label.
In a dotted header, each name may have a bracket label, but only the brackets at the end of the header may contain options, e.g. `density[a].std[unit=g/cm3]`.

The keywords in a header must be defined in the profile or the context, be a full IRI (e.g. `http://example.com/myproperty`) or be a CURIE with a known prefix (e.g. `dcterms:myproperty`, or `ex:prop` if `ex` is provided with the `prefixes` argument).
Otherwise it is an error (with a context, an `InvalidKeywordError` is raised).
With a profile, full IRIs and CURIEs not described in the profile produce literals.


### Bracket labels
A bracket label makes headers unique, e.g. for use with pandas:

| @id | @type[1] | @type[2] |
|-----|----------|----------|

Bracket labels also group related columns of nested resources (see [Nested headers](#nested-headers)):

| @id | @type | distribution[1].downloadURL | distribution[1].mediaType | distribution[2].accessURL |
|-----|-------|-----------------------------|---------------------------|---------------------------|


### Bracket options
Bracket options override fields of the keyword for one documentation table only.
The following options are recognised:

- **`unit`**: A unit symbol. All numbers in the column have this unit.
- **`sep`**: A separator, which allows several values in one cell instead of duplicating the column.
- **`strip`**: Whether to strip leading and trailing whitespace from the values.
- **`conformance`**: Whether the column is mandatory, recommended or optional.

All four options correspond to [fields of a keyword] in the profile.
With a JSON-LD context instead of a profile, only `sep` is applied.

Specifying a unit:

| @id          | @type       | length[unit=m]  |
|--------------|-------------|-----------------|
| ex:my_length | emmo:Length | 3.2             |

Specifying a separator:

| @id       | @type        | keyword[sep=;]     |
|-----------|--------------|--------------------|
| ex:mydata | emmo:Dataset | geology;stone;cave |

Combining a bracket label (`temsample`) and a unit:

| @id       | @type        | diameter[temsample?unit=mm] |
|-----------|--------------|-----------------------------|
| ex:mydata | emmo:Dataset | 3.0                         |


### Nested headers
A dotted header like `distribution.downloadURL` is a [*nested header*][t-nested-header], which describes a nested resource.
It refers to two keywords, `distribution` and `downloadURL`.
For example, the table

| @id | distribution.downloadURL |
| --- | ------------------------ |
| :a  | http://example.com/a.txt |
| :b  | http://example.com/b.txt |

corresponds to the following turtle representation:

```turtle
:a dcat:distribution [
    a dcat:Distribution ;
    dcat:downloadURL "http://example.com/a.txt" ] .

:b dcat:distribution [
    a dcat:Distribution ;
    dcat:downloadURL "http://example.com/b.txt" ] .
```

The following rules apply:

- The range of the parent keyword gives the type of the nested resource.
- A nested resource is a blank node unless an `@id` is given (e.g. `distribution.@id`).
- Nested headers with the same parents and the same bracket labels belong to the same node.
  For example, `density[a].std` and `density[a].@id` describe one density quantity, while `density[b].std` describes another.
  Likewise, `hasSample[temsample].diameter[unit=mm]` puts the bracket label on the sample and the unit on its diameter.
- The conformance of a nested header applies only when its parent exists (requires a profile).
- Nested headers of a header with a unit are added to its quantity node (requires a profile).
  For example, with a `std` keyword mapped to `emmo:standardUncertainty`, `density.std` gives the standard deviation of the density, in the unit of the density.
  Bracket labels connect them if there are several densities, e.g. `density[a]` and `density[a].std`.
  It is an error to fill in `density.std` without exactly one value for `density`.


### Reading and saving tables
Tables are read and written with [tablestack], which requires Python 3.11 or newer.
CSV and Excel files can be parsed with `TableDoc.parse_csv()` and `TableDoc.parse_excel()`.
To convert between a TableDoc and a tablestack `Table`, use `TableDoc.fromtable()` and `TableDoc.astable()`.
The latter makes it possible to write the table to any format supported by tablestack, e.g. `td.astable().write("datasets.xlsx")`.

The profile is given with the `profile` argument:

```python
td = TableDoc.parse_csv("measurement.csv", profile="density/")
td.save(ts)
```

The table is validated against the profile before anything is written to the triplestore.
See [Generating RDF] for how the table is converted to RDF.


Tables with a JSON-LD context
-----------------------------
The `__init__()` method of the [TableDoc] class takes a `context` argument with which a user-defined context can be provided.
The value of the `context` argument is the same as for the `@context` key of a [Python dict][Python dicts].

A JSON-LD context is more limited than a profile, since it only defines the mapping of the keywords (and whether their values are IRIs).
If only a JSON-LD context is provided, a corresponding minimal profile is created and used internally.
This profile has only prefixes and mappings, not metadata, structure or [keywords fields] apart from _mapsTo_, _inverse_, and _range_.

The example below uses a JSON-LD context to save all datasets listed in the CSV file [semdata.csv] to a triplestore.

```python
>>> from tripper import Triplestore
>>> ts = Triplestore(backend="rdflib")

>>> from tripper.datadoc import TableDoc

>>> from tripper.datadoc.context import get_context

>>> context = get_context()

>>> context.add_context(
...     {
...         "ssbd": "https://w3id.org/ssbd/",
...         "prov": "http://www.w3.org/ns/prov#",
...         "wasDerivedFrom": {
...             # should be "prov:wasDerivedFrom" in the table header
...             "@id": "prov:wasDerivedFrom",
...             "@type": "@id",
...         },
...         "ssbd:wasDerivedFrom": {
...             # should be "https://w3id.org/ssbd/wasDerivedFrom"
...             # in the table header
...             "@id": "ssbd:wasDerivedFrom",
...             "@type": "@id",
...        },
...     }
... )

>>> td = TableDoc.parse_csv(
...     "https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tests/input/semdata.csv",
...     context=context,
...     prefixes={
...         "sem": "https://w3id.org/emmo/domain/sem/0.1#",
...         "semdata": "https://he-matchmaker.eu/data/sem/",
...         "sample": "https://he-matchmaker.eu/sample/",
...         "mat": "https://he-matchmaker.eu/material/",
...         "dm": "http://onto-ns.com/meta/characterisation/0.1/SEMImage#",
...         "par": "http://sintef.no/dlite/parser#",
...         "gen": "http://sintef.no/dlite/generator#",
...     },
... )
>>> d = td.save(ts)

```

> [!NOTE]
> If you parse multiple CSV files that cross-reference each other's classes (e.g. a table of dataset types referenced as `hasInput`/`hasOutput` in a computations table), you must call `update_context()` with the first table's output before parsing the next table.
> Without this step, object properties whose values are classes defined in a previously parsed table will silently produce plain triples instead of `owl:Restriction` nodes.
> See [Multi-table workflows] below for details and a worked example.


Multi-table workflows
---------------------
This section applies to tables with a JSON-LD context.
With a profile, the `range=owl:Class` field of a keyword tells which values are classes, and the steps below are not needed.

When documenting a knowledge base from multiple CSV (or YAML) tables that cross-reference each other's classes — for example, a `classes.csv` that defines domain-specific dataset types that are referenced as `hasInput`/`hasOutput` values in a `computations.csv` — you must explicitly enrich the shared context between parses.

### Why this matters
The rules for when a relation becomes a restriction are described in [Restrictions].

Tripper determines whether an object-property value should become an `owl:Restriction` (instead of a plain triple) by checking whether the referenced IRI is a known class in the current context.
When two tables are parsed independently (even with the same `context` object), classes defined in the first table are **not** automatically visible to `infer_restriction_types()` when it processes the second table.

The consequence is **silent**: for scalar string values a `"value"` restriction is still inferred, but for **list-valued** object properties (e.g. a list of two `hasInput` classes) **no restriction type is inferred at all**, and the property ends up as a plain triple rather than an `owl:Restriction` node.

### Solution: call `update_context()` between parses

After parsing the table that defines your classes, call [`update_context()`][update_context()] with its output before parsing tables that reference those classes:


```python
from tripper.datadoc import get_context, TableDoc
from tripper.datadoc.dataset import update_context
from tripper import Triplestore

context = get_context("https://example.org/context/", theme=None)
prefixes = {"myns": "https://example.org/myns/"}

ts = Triplestore("rdflib")

# 1. Parse and store the table that defines classes
classes_doc = TableDoc.parse_csv(
    "classes.csv", context=context, prefixes=prefixes
)
classes_doc.save(ts)

# 2. Register the newly-parsed classes in the shared context
update_context(classes_doc.asdicts(), context)

# 3. Now parse tables and store that reference those classes — restrictions will be inferred correctly
resources_doc = TableDoc.parse_csv(
    "resources.csv", context=context, prefixes=prefixes
)
resources_doc.save(ts)
```

This pattern applies whenever:

- One table defines classes (rows with `@type: owl:Class` or `subClassOf`).
- Another table documents resources whose object properties point to those classes.
- You want those properties to be represented as `owl:Restriction` nodes in the output graph.

If you chain more than two tables, repeat the `update_context()` call after each parse.

### Easier solution: create one dict before populating the triplestore

Technically, it is often easier to create one big dict with all the resources from all tables, and then call [store()] once on that dict. This way, all classes are visible to `infer_restriction_types()` when it processes the whole dict.

```python
from tripper.datadoc import get_context, TableDoc
from tripper.datadoc.dataset import store

context = get_context("https://example.org/context/", theme=None)
prefixes = {"myns": "https://example.org/myns/"}

# 1. Parse the table that defines classes
classes_doc = TableDoc.parse_csv(
    "classes.csv", context=context, prefixes=prefixes
)

# 2. Parse the table that defines resources that reference those classes
resources_doc = TableDoc.parse_csv(
    "resources.csv", context=context, prefixes=prefixes
)

# 3. Create one big dict with all resources from all tables
dicts = classes_doc.asdicts() + resources_doc.asdicts()

# 4. Store the big dict in the triplestore
store(ts, dicts, context=context)
```


[fields of a keyword]: profile-reference.md#keywords
[Generating RDF]: profiles.md#generating-rdf
[measurement.csv]: ../examples/measurement.csv
[migration guide]: migration.md
[profile]: profiles.md
[profile tutorial]: ../profile-tutorial.md
[t-bracket-options]: terminology.md#bracket-options
[t-documentation-table]: terminology.md#documentation-table
[t-header]: terminology.md#header
[t-keyword]: terminology.md#keyword
[t-bracket-label]: terminology.md#bracket-label
[t-node-label]: terminology.md#node-label
[structure]: profiles.md#structure
[t-nested-header]: terminology.md#nested-header
[TableDoc]: ../api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc
[tablestack]: https://github.com/MaterialsCommons/tablestack
[get_context()]: ../api_reference/datadoc/context.md#tripper.datadoc.context.get_context
[Multi-table workflows]: #multi-table-workflows
[Python dicts]: python-dicts.md
[semdata.csv]: https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tests/input/semdata.csv
[store()]: ../api_reference/datadoc/dataset.md#tripper.datadoc.dataset.store
[update_context()]: ../api_reference/datadoc/dataset.md#tripper.datadoc.dataset.update_context
[default JSON-LD context]: https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tripper/context/0.3/context.json
[custom JSON-LD context]: custom-context.md
[Restrictions]: classdoc.md#restrictions
