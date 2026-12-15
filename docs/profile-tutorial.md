Tutorial: documenting tables with a profile
===========================================
<!-- markdownlint-disable MD007 -->

This tutorial shows step by step how to describe the headers of your documentation tables with a *profile*, and how to use the profile to check the content of the tables.
The concepts behind profiles are explained in the [user guide for profiles].

!!! note "Work in progress"

    Profiles are being implemented in phases (see [issue #606]).
    Steps 1-6 below work with the current version of tripper.
    Step 7 shows how profiles are expected to be used once the RDF generation and the command-line tools are in place.


Step 1: Start with your documentation table
-------------------------------------------
A *documentation table* documents data or other resources.
Each row describes one resource and each column one of its properties.

As an example, assume that you have documented a wooden deposit box with the following table:

| @id           | @type           | keyword          | length | creator |
|---------------|-----------------|------------------|--------|---------|
| kb:wooden_box | onto:WoodenItem | wood;deposit box | 0.25   | kb:me   |

The labels in the first row (`@id`, `@type`, `keyword`, ...) are the *headers*.
We want the table to produce the following RDF:

```turtle
kb:wooden_box a onto:WoodenItem ;
    dcat:keyword "wood"@en , "deposit box"@en ;
    emmo:hasProperty [
        a emmo:Length ;
        emmo:hasMeasurementUnit emmo:Metre ;
        emmo:dataValue "0.25"^^xsd:double
    ] ;
    dcterms:creator kb:me .
```

To get there, tripper needs to know what each header means.
This is what a profile describes.


Step 2: Describe the headers
----------------------------
Create a *headers* table with one row per header.
The columns are the *fields* of a header.
You only need to fill in the fields that you need:

| header  | description                                    | usageNote                 | mapsTo           | range       | conformance | unit | sep |
|---------|------------------------------------------------|---------------------------|------------------|-------------|-------------|------|-----|
| @id     | IRI of the documented resource.                |                           |                  |             | mandatory   |      |     |
| @type   | Class of the documented resource.              |                           |                  |             | recommended |      |     |
| keyword | A keyword or tag describing a resource.        |                           | dcat:keyword     | @en         | optional    |      | ;   |
| length  | Extent of a spatial dimension.                 | Measured length in metre. | emmo:hasProperty | emmo:Length | mandatory   | m    |     |
| creator | An entity responsible for making the resource. |                           | dcterms:creator  | foaf:Agent  | optional    |      |     |

Some things to note:

- `mapsTo` is the property that the header maps to.
- `range` says what the cell value is:
    - `@en` means an English string.
    - `foaf:Agent` means that the value is the IRI of an agent.
    - Since `length` has a `unit`, its range is the quantity class `emmo:Length`.
      The value becomes a quantity node with the numerical value and the unit.
- `sep` says that a `keyword` cell can hold several values separated by `;`.
- `@id` and `@type` are predefined.
  They only need a row to set fields like `conformance`.

All fields are described in the [user guide for profiles].


Step 3: Add prefixes and metadata
---------------------------------
The headers table uses prefixes, like `dcat:` and `emmo:`.
They are defined in a *prefixes* table:

| prefix  | namespace                          | comment                            |
|---------|------------------------------------|------------------------------------|
| kb      | https://example.com/kb/            | Our knowledge base.                |
| onto    | https://example.com/onto#          | Our domain ontology.               |
| dcat    | http://www.w3.org/ns/dcat#         |                                    |
| dcterms | http://purl.org/dc/terms/          |                                    |
| emmo    | https://w3id.org/emmo#             | Used for quantities and units.     |
| foaf    | http://xmlns.com/foaf/0.1/         |                                    |

The `comment` column is optional and is only for humans.
The prefixes `rdf`, `rdfs`, `owl` and `xsd` are always known.

Finally, an *about* table holds metadata for the profile as keyword-value pairs:

| keyword     | value                         |
|-------------|-------------------------------|
| iri         | https://example.com/profiles/wooden_box |
| title       | Wooden box profile            |
| version     | 0.1.0                         |
| emmoVersion | registry                      |

In Excel, put the three tables in sheets named `about`, `prefixes` and `headers`.
Sheets with your documentation tables may follow in the same workbook.


Step 4: Load the profile
------------------------
An Excel profile is loaded with [Profile.load()]:

```python
from tripper.datadoc import Profile

profile = Profile.load("wooden_box.xlsx")
```

`Profile.load()` also accepts a JSON file, a URL or a CURIE whose prefix you provide:

```python
profile = Profile.load(
    "pf:wooden_box.json",
    prefixes={"pf": "https://example.com/profiles/"},
)
```

Profiles loaded from a URL are cached, so they also work offline.

In this tutorial we create the profile directly in Python instead.
The headers are given as a list of dicts, one for each row of the headers table:

```python
>>> from tripper.datadoc import Profile
>>> profile = Profile(
...     about={
...         "iri": "https://example.com/profiles/wooden_box",
...         "title": "Wooden box profile",
...         "version": "0.1.0",
...     },
...     prefixes={
...         "kb": "https://example.com/kb/",
...         "onto": "https://example.com/onto#",
...         "dcat": "http://www.w3.org/ns/dcat#",
...         "dcterms": "http://purl.org/dc/terms/",
...         "emmo": "https://w3id.org/emmo#",
...         "foaf": "http://xmlns.com/foaf/0.1/",
...     },
...     headers=[
...         {"header": "@id", "conformance": "mandatory"},
...         {"header": "@type", "conformance": "recommended"},
...         {
...             "header": "keyword",
...             "mapsTo": "dcat:keyword",
...             "range": "@en",
...             "sep": ";",
...         },
...         {
...             "header": "length",
...             "mapsTo": "emmo:hasProperty",
...             "range": "emmo:Length",
...             "conformance": "mandatory",
...             "unit": "m",
...         },
...         {
...             "header": "creator",
...             "mapsTo": "dcterms:creator",
...             "range": "foaf:Agent",
...         },
...     ],
... )
>>> profile
<Profile 'Wooden box profile' with 5 headers>

```

The profile can be saved as JSON or Excel with [Profile.save()]:

```python
profile.save("wooden_box.json")
profile.save("wooden_box.xlsx")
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
...             {"header": "keyword", "range": "@en", "unit": "m"},
...             {"header": "size", "conformance": "required"},
...         ],
...     )
... except ProfileError as exc:
...     print(exc)
Invalid profile:
  - headers row 2 ('keyword'): unit 'm' given together with language tag '@en' as range
  - headers row 3 ('size'): invalid conformance 'required'. Should be one of: mandatory, recommended, optional

```

Units are not checked when the profile is created, since that requires loading the units from EMMO.
Call [Profile.validate()] to also check that the units are known and that they match the range:

```python
>>> profile.validate()

```


Step 6: Check the cells of a documentation table
------------------------------------------------
[Profile.process()] processes a cell value for a given header.
It splits the cell, expands CURIEs, runs the checks and converts the values:

```python
>>> profile.process("@id", "kb:wooden_box")
['https://example.com/kb/wooden_box']

>>> profile.process("keyword", "wood;deposit box")
[Literal('wood', lang='en'), Literal('deposit box', lang='en')]

>>> [length] = profile.process("length", "0.25")
>>> length.value
Literal('0.25', datatype='http://www.w3.org/2001/XMLSchema#double')

>>> length.unit
'https://w3id.org/emmo#Metre'

>>> length.quantity
'https://w3id.org/emmo#Length'

```

A header in the documentation table may override some fields with *bracket options*.
For example, `keyword[sep=|]` uses `|` as separator and `length[unit=mm]` gives the length in millimetre:

```python
>>> profile.process("keyword[sep=|]", "wood|deposit box")
[Literal('wood', lang='en'), Literal('deposit box', lang='en')]

>>> profile.process("length[unit=mm]", "250")[0].unit
'https://w3id.org/emmo#MilliMetre'

```

Invalid values raise a `ValidationError`.
To check a whole table, pass a [ValidationReport] instead.
It collects all problems, so that they can be reported together:

```python
>>> from tripper.datadoc.profile import ValidationReport
>>> table = [
...     {"@id": "kb:box1", "length": "0.25"},
...     {"@id": "kb:box2", "length": "large", "creator": "me"},
... ]
>>> report = ValidationReport()
>>> for row, cells in enumerate(table, start=2):
...     for header in ("@id", "@type", "length", "creator"):
...         values = profile.process(
...             header, cells.get(header), row=row, report=report
...         )
>>> print(report)
warning: row 2, header '@type': missing value for recommended header
warning: row 3, header '@type': missing value for recommended header
error: row 3, header 'length': invalid value: could not convert string to float: Literal('large', datatype='http://www.w3.org/2001/XMLSchema#double') (value: 'large')
error: row 3, header 'creator': value is neither an IRI nor a CURIE (value: 'me')

```

Headers can be made stricter with the fields `pattern`, `regex`, `choices` and `maxCount`.
For example, the following header only accepts ISO dates:

```python
>>> profile = Profile(
...     prefixes={"dcterms": "http://purl.org/dc/terms/"},
...     headers=[
...         {
...             "header": "issued",
...             "mapsTo": "dcterms:issued",
...             "range": "xsd:date",
...             "pattern": "####-##-##",
...             "maxCount": 1,
...         },
...     ],
... )
>>> profile.process("issued", "2026-12-15")
[Literal('2026-12-15', datatype='http://www.w3.org/2001/XMLSchema#date')]

```


Step 7: Generate RDF and documentation (planned)
------------------------------------------------
!!! note "Planned"

    This step shows how profiles are expected to be used in the next phases of [issue #606].
    The code below does not work yet.

The profile is passed to [TableDoc] with the `profile` argument.
For an Excel workbook with the sheets `about`, `prefixes` and `headers`, the profile is picked up automatically:

```python
from tripper import Triplestore
from tripper.datadoc import Profile, TableDoc

ts = Triplestore("rdflib")

profile = Profile.load("wooden_box.xlsx")
td = TableDoc.parse_excel("boxes.xlsx", profile=profile)
td.save(ts)
print(ts.serialize())
```

This produces the RDF shown in step 1.

The profile can also be used to generate documentation of the headers, an Excel template for new documentation tables, SHACL shapes for validation of the produced RDF, a JSON-LD context and R2RML mappings:

```console
datadoc profile validate wooden_box.xlsx boxes.xlsx
datadoc profile doc wooden_box.xlsx
datadoc profile template wooden_box.xlsx
datadoc profile shacl wooden_box.xlsx
datadoc profile convert wooden_box.xlsx wooden_box.json
```



[user guide for profiles]: datadoc/profiles.md
[issue #606]: https://github.com/EMMC-ASBL/tripper/issues/606
[Profile.load()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.load
[Profile.save()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.save
[Profile.validate()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.validate
[Profile.process()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.process
[ValidationReport]: api_reference/datadoc/profile.md#tripper.datadoc.profile.ValidationReport
[TableDoc]: api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc
