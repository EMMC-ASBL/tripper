<!-- markdownlint-disable MD007 -->

Profile tutorial - documenting a measurement
============================================

![Measuring the density of a beer with a hydrometer](figs/beer-density.svg)

This tutorial shows step by step how to describe the headers of your documentation tables with a *profile*, and how to use the profile to check the tables, generate RDF from them and generate documentation, Excel and CSV templates, SHACL shapes, JSON-LD contexts and R2RML mappings.
The concepts behind profiles are explained in the [user guide for profiles].

> [!NOTE]
> **Profiles replace keywords and themes.**
> Profiles will replace the keywords module and the selection of mappings with *theme*, which will be deprecated (see [issue #606]).


Step 1: Start with your documentation table
-------------------------------------------
A *documentation table* documents data or other resources.
Each row describes one resource and each column one of its properties.

As an example, assume that you have measured the density of a beer with a hydrometer, and documented the measurement with the following table (also available as the CSV file [measurement.csv]):

| @id            | @type                    | hasParticipant         | density | creator.name |
|----------------|--------------------------|------------------------|---------|--------------|
| kb:beer        | emmo:Liquid              |                        | 1052    | Carlsberg    |
| kb:hydrometer  | emmo:MeasuringInstrument |                        |         | Acme Inc     |
| kb:measurement | emmo:Measurement         | kb:beer; kb:hydrometer |         |              |

The labels in the first row (`@id`, `@type`, `hasParticipant`, ...) are the *headers*.
We want the table to produce the following RDF:

```turtle
kb:beer a emmo:Liquid ;
    emmo:hasProperty [
        a emmo:Density ;
        emmo:hasMeasurementUnit emmo:KilogramPerCubicMetre ;
        emmo:dataValue "1052"^^xsd:double
    ] ;
    dcterms:creator [
        a foaf:Agent ;
        foaf:name "Carlsberg"
    ] .

kb:hydrometer a emmo:MeasuringInstrument ;
    dcterms:creator [
        a foaf:Agent ;
        foaf:name "Acme Inc"
    ] .

kb:measurement a emmo:Measurement ;
    emmo:hasParticipant kb:beer , kb:hydrometer .
```

The example shows some key concepts:

- The `hasParticipant` cell of the measurement holds two values, which are split.
- The two measurement participants (beer and hydrometer) are documented on their own rows.
- The density is in units of kg/m³ (see [headers table]).
- The dotted header `creator.name` documents a property of a nested resource, here the name of the creators of the beer and the hydrometer.
- For convenience, EMMO terms may be written with their label, e.g. `emmo:hasProperty` instead of `emmo:EMMO_e1097637_70d2_4895_973f_2396f04fa204`.

To get there, tripper needs to know what each header means.
This is what a profile describes.


Step 2: Describe the headers
----------------------------
Create a *headers* table with one row per header.
The columns are the *fields* of a header.
You only need to fill in the fields that you need:

| header         | description                                    | mapsTo              | range        | unit  | sep |
|----------------|------------------------------------------------|---------------------|--------------|-------|-----|
| hasParticipant | A participant in a process.                    | emmo:hasParticipant |              |       | ;   |
| density        | Mass per unit volume.                          | emmo:hasProperty    | emmo:Density | kg/m3 |     |
| creator        | An entity responsible for making the resource. | dcterms:creator     | foaf:Agent   |       |     |
| name           | A name for some thing.                         | foaf:name           | xsd:string   |       |     |

Some things to note:

- `@id` and `@type` are predefined and need no row.
  Add a row for them only to set fields like `conformance` or `default`.
- `mapsTo` is the RDF property that the header maps to.
- `range` says what the cell value is:
    - Without a range, the value is an IRI, like `kb:beer`.
    - `foaf:Agent` means that the value is an agent.
      For the nested header `creator.name`, it is the type of the nested resource.
    - `xsd:string` means a string literal.
    - `emmo:Density` means that the value is a density (which is a physical quantity).
- The `unit` specifies that the density value is in units of kg/m³.
  Without it, the documentation table would need two columns with dotted headers, `hasProperty[1].dataValue` and `hasProperty[1].hasMeasurementUnit`, and headers describing `hasProperty`, `dataValue` and `hasMeasurementUnit`.
- `sep` says that a `hasParticipant` cell can hold several values separated by `;`.
- `creator` and `name` are described separately.
  The dotted header `creator.name` combines them, and `name` can be reused in other nested headers.

All fields are described in the [fields of a header] table in the user guide for profiles.


Step 3: Add prefixes and metadata
---------------------------------
The prefixes used in the documentation and headers tables, like `dcterms:` and `emmo:`
must be defined in a *prefixes* table:

| prefix  | namespace                  | options                           | comment                        |
|---------|----------------------------|-----------------------------------|--------------------------------|
| kb      | https://example.com/kb/    |                                   | Our knowledge base.            |
| dcterms | http://purl.org/dc/terms/  |                                   |                                |
| emmo    | https://w3id.org/emmo#     | label_annotations=true&check=true | Used for quantities and units. |
| foaf    | http://xmlns.com/foaf/0.1/ |                                   |                                |

The prefixes `rdf`, `rdfs`, `owl` and `xsd` are always known.

The `options` column is optional.
It is used to e.g. enable *label lookup* such that terms can be written with their labels, like `emmo:Density`.
The options are arguments to [tripper.Namespace], written as `key=value` pairs separated by `&`.

The `comment` column is optional and is only for humans.

Finally, an *about* table holds metadata for the profile as keyword-value pairs:

| keyword     | value                                |
|-------------|--------------------------------------|
| iri         | https://example.com/profiles/density |
| title       | Density measurement profile          |
| version     | 0.1.0                                |
| emmoVersion | registry                             |

The three tables can be stored in two ways:

- **Excel**: Put the tables in sheets named `about`, `prefixes` and `headers`.
  Sheets with your documentation tables may follow in the same workbook.
- **CSV**: Put the tables in the files `about.csv`, `prefixes.csv` and `headers.csv` in a directory.
  CSV files are easy to review in pull requests and are rendered as tables on GitHub.
  The profile of this tutorial is available in the [docs/examples/density/] directory.


Step 4: Load the profile
------------------------
A profile is loaded with [Profile.load()]:

```python
from tripper.datadoc import Profile

profile = Profile.load("density.xlsx")  # Excel
profile = Profile.load("density")  # directory with CSV files
```

`Profile.load()` also accepts a JSON file, a URL or a CURIE whose prefix you provide:

```python
profile = Profile.load(
    "pf:density.json",
    prefixes={"pf": "https://example.com/profiles/"},
)
```

Profiles loaded from a URL are cached, so they also work offline.

In this tutorial we create the profile directly in Python instead.
A prefix with options is given as a dict with the namespace IRI and the options.
The headers are given as a list of dicts, one for each row of the headers table:

```python
>>> from tripper.datadoc import Profile
>>> profile = Profile(
...     about={
...         "iri": "https://example.com/profiles/density",
...         "title": "Density measurement profile",
...         "version": "0.1.0",
...     },
...     prefixes={
...         "kb": "https://example.com/kb/",
...         "dcterms": "http://purl.org/dc/terms/",
...         "emmo": {
...             "iri": "https://w3id.org/emmo#",
...             "label_annotations": True,
...             "check": True,
...         },
...         "foaf": "http://xmlns.com/foaf/0.1/",
...     },
...     headers=[
...         {
...             "header": "hasParticipant",
...             "mapsTo": "emmo:hasParticipant",
...             "sep": ";",
...         },
...         {
...             "header": "density",
...             "mapsTo": "emmo:hasProperty",
...             "range": "emmo:Density",
...             "unit": "kg/m3",
...         },
...         {
...             "header": "creator",
...             "mapsTo": "dcterms:creator",
...             "range": "foaf:Agent",
...         },
...         {
...             "header": "name",
...             "mapsTo": "foaf:name",
...             "range": "xsd:string",
...         },
...     ],
... )
>>> profile
<Profile 'Density measurement profile' with 4 headers>

```

The profile can be saved as JSON, Excel or CSV with [Profile.save()]:

```python
profile.save("density.json")
profile.save("density.xlsx")
profile.save("density", format="csv")  # directory with CSV files
```


Step 5: Validate the profile
----------------------------
A profile is checked when it is created.
All problems are reported together, with the row in the headers table where they occur:

```python
>>> from tripper.datadoc.errors import ProfileError
>>> try:
...     Profile(
...         headers=[
...             {"header": "name", "range": "@en", "unit": "m"},
...             {"header": "temperature", "conformance": "required"},
...         ],
...     )
... except ProfileError as exc:
...     print(exc)
Invalid profile:
  - headers row 2 ('name'): unit 'm' given together with language tag '@en' as range
  - headers row 3 ('temperature'): invalid conformance 'required'. Should be one of: mandatory, recommended, optional

```

Units are not checked when the profile is created, since that requires loading the units from EMMO.
Call [Profile.validate()] to also check that the units are known, that they match the range and that EMMO labels can be resolved:

```python
>>> profile.validate()

```


Step 6: Check the cells of a documentation table
------------------------------------------------
[Profile.process()] processes a cell value for a given header.
It splits the cell, expands CURIEs, runs the checks and converts the values:

```python
>>> profile.process("@id", "kb:beer")
['https://example.com/kb/beer']

>>> profile.process("hasParticipant", "kb:beer; kb:hydrometer")
['https://example.com/kb/beer', 'https://example.com/kb/hydrometer']

>>> [density] = profile.process("density", "1052")
>>> density.value
Literal('1052.0', datatype='http://www.w3.org/2001/XMLSchema#double')

>>> density.unit
'https://w3id.org/emmo#KilogramPerCubicMetre'

>>> density.quantity
'https://w3id.org/emmo#EMMO_06448f64_8db6_4304_8b2c_e785dba82044'

```

Note that the quantity class `emmo:Density` is resolved to its real IRI in EMMO.
This is done for all EMMO terms referred to by their labels.

A header in the documentation table may override some fields with *bracket options*.
For example, `hasParticipant[sep=|]` uses `|` as separator and `density[unit=g/cm3]` gives the density in gram per cubic centimetre:

```python
>>> profile.process("hasParticipant[sep=|]", "kb:beer|kb:hydrometer")
['https://example.com/kb/beer', 'https://example.com/kb/hydrometer']

>>> profile.process("density[unit=g/cm3]", "1.052")[0].unit
'https://w3id.org/emmo#GramPerCubicCentiMetre'

```

Invalid values raise a `ValidationError`.
To check a whole table, pass a [ValidationReport] instead.
It collects all problems, so that they can be reported together:

```python
>>> from tripper.datadoc.profile import ValidationReport
>>> table = [
...     {"@id": "kb:beer", "density": "1052"},
...     {"@id": "kb:measurement", "density": "heavy", "hasParticipant": "beer"},
... ]
>>> report = ValidationReport()
>>> for row, cells in enumerate(table, start=2):
...     for header in ("@id", "density", "hasParticipant"):
...         values = profile.process(
...             header, cells.get(header), row=row, report=report
...         )
>>> print(report)
error: row 3, header 'density': invalid value: could not convert string to float: Literal('heavy', datatype='http://www.w3.org/2001/XMLSchema#double') (value: 'heavy')
error: row 3, header 'hasParticipant': value is neither an IRI nor a CURIE (value: 'beer')

```

Headers can be made stricter with the fields `conformance`, `pattern`, `regex`, `choices` and `maxCount`.
For example, the following header requires an ISO date:

```python
>>> dates = Profile(
...     prefixes={"dcterms": "http://purl.org/dc/terms/"},
...     headers=[
...         {
...             "header": "issued",
...             "mapsTo": "dcterms:issued",
...             "range": "xsd:date",
...             "conformance": "mandatory",
...             "pattern": "####-##-##",
...             "maxCount": 1,
...         },
...     ],
... )
>>> dates.process("issued", "2026-12-15")
[Literal('2026-12-15', datatype='http://www.w3.org/2001/XMLSchema#date')]

```


Step 7: Generate RDF
--------------------
Pass the profile to [TableDoc] with the `profile` argument.
The headers and rows of the table are given as lists:

```python
>>> from tripper import Triplestore
>>> from tripper.datadoc import TableDoc
>>> td = TableDoc(
...     headers=["@id", "@type", "hasParticipant", "density", "creator.name"],
...     data=[
...         ["kb:beer", "emmo:Liquid", "", "1052", "Carlsberg"],
...         ["kb:hydrometer", "emmo:MeasuringInstrument", "", "", "Acme Inc"],
...         ["kb:measurement", "emmo:Measurement", "kb:beer; kb:hydrometer", "", ""],
...     ],
...     profile=profile,
... )
>>> ts = Triplestore("rdflib")
>>> doc = td.save(ts)

```

The triplestore now contains the RDF shown in step 1:

```python
>>> KB = ts.namespaces["kb"]
>>> EMMO = ts.namespaces["emmo"]
>>> sorted(ts.objects(KB.measurement, EMMO.hasParticipant))
['https://example.com/kb/beer', 'https://example.com/kb/hydrometer']

>>> quantity = ts.value(KB.beer, EMMO.hasProperty)
>>> ts.value(quantity, EMMO.hasMeasurementUnit)
'https://w3id.org/emmo#KilogramPerCubicMetre'

```

Since the `emmo` prefix has label lookup (see step 3), `ts.namespaces["emmo"]` is the namespace object of the profile, and `EMMO.hasParticipant` gives the real IRI of `emmo:hasParticipant`.

The table is validated against the profile before anything is written to the triplestore.
All problems are reported together in a `ValidationError`.

In practice, the documentation table is often a CSV file or an Excel sheet.
Give the profile with the `profile` argument:

```python
td = TableDoc.parse_csv("measurement.csv", profile="density")
td.save(ts)
```

If an Excel workbook has the sheets `about`, `prefixes` and `headers`, the profile is picked up automatically, and the first other sheet is read as the documentation table:

```python
td = TableDoc.parse_excel("measurement.xlsx")
td.save(ts)
```

Some things to note about the generated RDF:

- The quantity node for `density` follows the EMMO version given by `emmoVersion` in *about*.
  With `emmoVersion` set to "triplestore", the version of EMMO loaded into the triplestore is used.
- Labels tell which nested headers belong to the same resource, e.g. `creator.name[a]` and `creator.@id[a]`.
- A header with `range=owl:Class` relates the resource to a class with an OWL restriction (see `restrictionType`), unless it is an annotation property.


Step 8: Use the command-line tool
---------------------------------
The [datadoc] command-line tool has a `profile` subcommand for working with profiles.

Validate a profile and, optionally, documentation tables against it:

```console
$ datadoc profile validate density measurement.csv
Profile density: ok
Table measurement.csv: ok
```

All problems in the tables are listed, and the exit status is non-zero if there are errors.

Populate a triplestore from a documentation table and dump the result to a turtle file:

```console
$ datadoc add --profile density measurement.csv --dump measurement.ttl
```

For an Excel workbook with the sheets `about`, `prefixes` and `headers`, `--profile` can be left out.


Step 9: Generate documentation and other artefacts
--------------------------------------------------
A profile is a single source of truth from which several things can be generated:

```console
$ datadoc profile doc density                         # density.md and density.html
$ datadoc profile template density -o measurement.xlsx
$ datadoc profile shacl density -o shapes.ttl
$ datadoc profile context density -o context.json
$ datadoc profile r2rml density --table=measurement -o mapping.ttl
$ datadoc profile convert density density.xlsx
```

- `doc` generates Markdown documentation of the headers, with an overview table and one section for each header, and a standalone HTML page with all fields in one wide table.
- `template` generates an empty documentation table in Excel, with dropdowns for headers with `choices`, comments with the `usageNote` of each header and highlighted mandatory headers.
  This is where the users see the documentation, while they fill in data.
- `shacl` generates SHACL shapes for validating the produced RDF.
- `context` generates a JSON-LD context for documentation tables.
- `r2rml` generates an R2RML mapping for a SQL table with the same columns as a documentation table, e.g. for virtualisation with Ontop.
- `convert` converts a profile between Excel, JSON and CSV.
  Profiles are typically authored in Excel or CSV and published as JSON.

The same functionality is available in Python, from the `tripper.datadoc.generate` subpackage:

```python
>>> from tripper.datadoc.generate import generate_markdown
>>> print(generate_markdown(profile).splitlines()[0])
# Density measurement profile

```

See the [user guide for profiles] for details about what is generated.



[user guide for profiles]: datadoc/profiles.md
[issue #606]: https://github.com/EMMC-ASBL/tripper/issues/606
[measurement.csv]: examples/measurement.csv
[density profile]: examples/density/headers.csv
[docs/examples/density/]: https://github.com/EMMC-ASBL/tripper/tree/master/docs/examples/density
[Profile.load()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.load
[Profile.save()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.save
[Profile.validate()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.validate
[Profile.process()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.process
[ValidationReport]: api_reference/datadoc/profile.md#tripper.datadoc.profile.ValidationReport
[tripper.Namespace]: api_reference/namespace.md#tripper.namespace.Namespace
[TableDoc]: api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc
[datadoc]: tools/datadoc.md
[headers table]: #step-2-describe-the-headers
[fields of a header]: ../datadoc/profiles/#fields-of-a-header
