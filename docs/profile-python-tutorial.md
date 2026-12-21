<!-- markdownlint-disable MD007 -->

Profile Python tutorial — documenting a measurement
===================================================

This tutorial shows how the [profile tutorial] can be reproduced from Python.
It uses the same example: the density of a beer measured with a hydrometer.
Read steps 1–3 of the [profile tutorial] first, since they introduce the documentation table and the *keywords*, *prefixes* and *profile_metadata* tables of the profile.

The table below shows how the `datadoc` commands of the profile tutorial map to Python:

| Command line                      | Python                                                   |
|-----------------------------------|----------------------------------------------------------|
| `datadoc profile validate`        | [Profile.load()], [Profile.validate()] and [TableDoc]    |
| `datadoc add --profile`           | [TableDoc.parse_csv()] and [TableDoc.save()]             |
| `datadoc profile doc`             | `generate_markdown()` and `generate_html()`              |
| `datadoc profile template`        | `generate_template()`                                    |
| `datadoc profile shacl`           | `generate_shacl()`                                       |
| `datadoc profile context`         | `generate_context()`                                     |
| `datadoc profile r2rml`           | `generate_r2rml()`                                       |
| `datadoc profile convert`         | [Profile.load()] and [Profile.save()]                    |


The step numbering follows the [profile tutorial], such that each step here does the same as the step with the same number there.


Step 1-3: Load or create the profile
------------------------------------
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
The keywords are given as a list of dicts, one for each row of the keywords table:

```python
>>> from tripper.datadoc import Profile
>>> profile = Profile(
...     profile_metadata={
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
...     keywords=[
...         {
...             "keyword": "hasParticipant",
...             "mapsTo": "emmo:hasParticipant",
...             "sep": ";",
...         },
...         {
...             "keyword": "density",
...             "mapsTo": "emmo:hasProperty",
...             "range": "emmo:Density",
...             "unit": "kg/m3",
...         },
...         {
...             "keyword": "std",
...             "mapsTo": "emmo:standardUncertainty",
...             "range": "xsd:double",
...         },
...         {
...             "keyword": "creator",
...             "mapsTo": "dcterms:creator",
...             "range": "foaf:Agent",
...         },
...         {
...             "keyword": "name",
...             "mapsTo": "foaf:name",
...             "range": "xsd:string",
...         },
...     ],
... )
>>> profile
<Profile 'Density measurement profile' with 5 keywords>

```

The profile can be saved as JSON, Excel or CSV with [Profile.save()]:

```python
profile.save("density.json")
profile.save("density.xlsx")
profile.save("density", format="csv")  # directory with CSV files
```


Step 4a: Validate the profile
-----------------------------
A profile is checked when it is created.
All problems are reported together, with the row in the keywords table where they occur:

```python
>>> from tripper.datadoc.errors import ProfileError
>>> try:
...     Profile(
...         keywords=[
...             {"keyword": "name", "range": "@en", "unit": "m"},
...             {"keyword": "temperature", "conformance": "required"},
...         ],
...     )
... except ProfileError as exc:
...     print(exc)
Invalid profile:
  - keywords row 2 ('name'): unit 'm' given together with language tag '@en' as range
  - keywords row 3 ('temperature'): invalid conformance 'required'. Should be one of: mandatory, recommended, optional

```

Units are not checked when the profile is created, since that requires loading the units from EMMO.
Call [Profile.validate()] to also check that the units are known, that they match the range and that EMMO labels can be resolved:

```python
>>> profile.validate()

```


Step 4b: Check the cells of a documentation table
-------------------------------------------------
[Profile.process()] processes a cell value for a given header.
The header refers to a keyword in the profile.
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

`process()` only sees one cell, so it cannot know the standard deviation in the `density.std` column.
[Profile.process_cells()] processes several cells of a row, given as a dict mapping headers to cells.
Nested headers of a header with a unit, like `density.std`, are added to its quantity value:

```python
>>> cells = profile.process_cells({"density": "1052", "density.std": "5"})
>>> [density] = cells["density"]
>>> density.std
Literal('5.0', datatype='http://www.w3.org/2001/XMLSchema#double')

```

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

Keywords can be made stricter with the fields `conformance`, `pattern`, `regex`, `choices` and `maxCount`.
For example, the following keyword requires an ISO date:

```python
>>> dates = Profile(
...     prefixes={"dcterms": "http://purl.org/dc/terms/"},
...     keywords=[
...         {
...             "keyword": "issued",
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


Step 4c: Validate documentation tables
--------------------------------------
`datadoc profile validate` checks the profile with [Profile.validate()] and then each documentation table against it.
In Python, a documentation table is validated when it is converted to RDF.
[TableDoc.asdicts()] converts it to JSON-LD dicts without writing anything, and raises a `ValidationError` listing all problems:

```python
>>> from tripper.datadoc import TableDoc
>>> from tripper.datadoc.errors import ValidationError
>>> td = TableDoc(
...     headers=["@id", "@type", "density"],
...     data=[
...         ["kb:beer", "emmo:Liquid", "heavy"],
...         ["kb:hydrometer", "emmo:Hydrometer", ""],
...     ],
...     profile=profile,
... )
>>> try:  # doctest: +ELLIPSIS
...     td.asdicts()
... except ValidationError as exc:
...     print(exc)
error: row 2, header 'density': invalid value: could not convert string to float: Literal('heavy', datatype='http://www.w3.org/2001/XMLSchema#double') (value: 'heavy')
error: row 3, header '@type': unknown EMMO term (value: 'emmo:Hydrometer')...

```

If the labels of a namespace were loaded from a cache file, the message for an unknown term ends with a hint about removing the cache file, in case the term was added to the ontology after the cache was created.


Step 5: Generate RDF
--------------------
Pass the profile to [TableDoc] with the `profile` argument.
The headers and rows of the table are given as lists:

```python
>>> from tripper import Triplestore
>>> from tripper.datadoc import TableDoc
>>> td = TableDoc(
...     headers=[
...         "@id", "@type", "hasParticipant", "density", "density.std",
...         "creator.name",
...     ],
...     data=[
...         ["kb:beer", "emmo:Liquid", "", "1052", "5", "Carlsberg"],
...         ["kb:hydrometer", "emmo:MeasuringInstrument", "", "", "", "Acme Inc"],
...         ["kb:measurement", "emmo:Measurement", "kb:beer; kb:hydrometer", "", "", ""],
...     ],
...     profile=profile,
... )
>>> ts = Triplestore("rdflib")
>>> doc = td.save(ts)

```

The triplestore now contains the RDF shown in step 1 of the [profile tutorial]:

```python
>>> KB = ts.namespaces["kb"]
>>> EMMO = ts.namespaces["emmo"]
>>> sorted(ts.objects(KB.measurement, EMMO.hasParticipant))
['https://example.com/kb/beer', 'https://example.com/kb/hydrometer']

>>> quantity = ts.value(KB.beer, EMMO.hasProperty)
>>> ts.value(quantity, EMMO.hasMeasurementUnit)
'https://w3id.org/emmo#KilogramPerCubicMetre'

>>> ts.value(quantity, EMMO.standardUncertainty)
Literal('5.0', datatype='http://www.w3.org/2001/XMLSchema#double')

```

Since the `emmo` prefix has label lookup (see step 3 of the [profile tutorial]), `ts.namespaces["emmo"]` is the namespace object of the profile, and `EMMO.hasParticipant` gives the real IRI of `emmo:hasParticipant`.

Save the RDF to a turtle file with:

```python
ts.serialize("measurement.ttl")
```

The result is the same as with `datadoc add` in the [profile tutorial], see [measurement.ttl].

The table is validated against the profile before anything is written to the triplestore.
All problems are reported together in a `ValidationError` (see step 4c).

In practice, the documentation table is often a CSV file or an Excel sheet.
Give the profile with the `profile` argument:

```python
td = TableDoc.parse_csv("measurement.csv", profile="density/")
td.save(ts)
```

If an Excel workbook has the sheets `profile_metadata`, `prefixes` and `keywords`, the profile is picked up automatically, and the first other sheet is read as the documentation table:

```python
td = TableDoc.parse_excel("measurement.xlsx")
td.save(ts)
```

Some things to note about the generated RDF:

- The quantity node for `density` follows the EMMO version given by `emmoVersion` in *profile_metadata*.
  With `emmoVersion` set to "triplestore", the version of EMMO loaded into the triplestore is used.
- Labels tell which nested headers belong to the same resource, e.g. `creator[a].name` and `creator[a].@id`.
- A keyword with `range=owl:Class` relates the resource to a class with an OWL restriction (see `restrictionType`), unless it is an annotation property.


Step 6: Generate documentation and other artefacts
--------------------------------------------------
The `datadoc profile` subcommands for generating documentation and other artefacts correspond to functions in the `tripper.datadoc.generate` subpackage:

```python
>>> from tripper.datadoc.generate import generate_markdown
>>> print(generate_markdown(profile).splitlines()[0])
# Density measurement profile

```

The other generators are used in the same way:

<!-- Keep the aligned comments.  Don't let ruff reformat this block -->
<!-- fmt:off -->
```python
from tripper.datadoc.generate import (
    generate_context,
    generate_html,
    generate_r2rml,
    generate_shacl,
    generate_template,
)

html = generate_html(profile)  # str
generate_template(profile, "measurement.xlsx")  # Excel template
shapes = generate_shacl(profile)  # Triplestore
context = generate_context(profile)  # str with JSON
mapping = generate_r2rml(profile, "measurement")  # Triplestore

shapes.serialize("shapes.ttl")
mapping.serialize("mapping.ttl")
```
<!-- fmt:on -->

The generated files are the same as in the [profile tutorial], and are available in [docs/examples/generated/]:

- `generate_markdown()`: [density.md]
- `generate_html()`: [density.html]
- `generate_template()`: [measurement.xlsx]
- `generate_shacl()`: [shapes.ttl]
- `generate_context()`: [context.json]
- `generate_r2rml()`: [mapping.ttl]
- `Profile.save()`: [density.xlsx] and [density.json] (like `datadoc profile convert`)

See the [user guide for profiles] for details about what is generated.



[profile tutorial]: profile-tutorial.md
[user guide for profiles]: datadoc/profiles.md
[Profile.load()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.load
[Profile.save()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.save
[Profile.validate()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.validate
[Profile.process()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.process
[Profile.process_cells()]: api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.process_cells
[ValidationReport]: api_reference/datadoc/profile.md#tripper.datadoc.profile.ValidationReport
[TableDoc]: api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc
[TableDoc.parse_csv()]: api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc.parse_csv
[TableDoc.save()]: api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc.save
[TableDoc.asdicts()]: api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc.asdicts
[docs/examples/generated/]: https://github.com/EMMC-ASBL/tripper/tree/master/docs/examples/generated
[measurement.ttl]: examples/generated/measurement.ttl
[density.md]: examples/generated/density.md
[density.html]: examples/generated/density.html
[measurement.xlsx]: examples/generated/measurement.xlsx
[shapes.ttl]: examples/generated/shapes.ttl
[context.json]: examples/generated/context.json
[mapping.ttl]: examples/generated/mapping.ttl
[density.xlsx]: examples/generated/density.xlsx
[density.json]: examples/generated/density.json
