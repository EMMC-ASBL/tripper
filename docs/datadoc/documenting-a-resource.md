Documenting a resource
======================
In the [tripper.datadoc] sub-package, the documents documenting the resources internally represented as [JSON-LD] documents are stored as Python dicts.
However, the API tries to hide the complexities of JSON-LD behind simple interfaces.
To support different use cases, the sub-package provide several interfaces for data documentation, including Python dicts, YAML files and tables.
These are further described below.


Documenting as a Python dict
----------------------------
The API supports two Python dict representations, one for documenting a single resource and one for documenting multiple resources.


### Single-resource dict
Below is a simple example of how to document a SEM image dataset as a Python dict:

```python
>>> dataset = {
...     "@id": "kb:image1",
...     "@type": "sem:SEMImage",
...     "creator": {
...         "name": "Sigurd Wenner",
...     },
...     "description": "Back-scattered SEM image of cement, polished with 1 um diamond compound.",
...     "distribution": {
...         "downloadURL": "https://github.com/EMMC-ASBL/tripper/raw/refs/heads/master/tests/input/77600-23-001_5kV_400x_m001.tif",
...         "mediaType": "https://www.iana.org/assignments/media-types/image/tiff"
...     }
... }

```

The keywords are defined in the [default JSON-LD context] and documented under [Predefined keywords].

This example uses two namespace prefixes not included in the [predefined prefixes].
We therefore have to define them explicitly

```python
>>> prefixes = {
...     "sem": "https://w3id.org/emmo/domain/sem/0.1#",
...     "kb": "http://example.com/kb/"
... }

```

!!! Warning

    Prefixes and keywords shares the same namespace and must therefore be distinct.

    This is a concequence of JSON-LD and cannot be changed by Tripper.
    A good rule of thumb is to write keywords out as full words and use short abberiviations (about 2-5 characters) for prefixes.


!!! note "Side note"

    This dict is actually a [JSON-LD] document with an implicit context.
    You can use [told()] to create a valid JSON-LD document from it.
    In addition to add a `@context` field, this function also adds some implicit `@type` declarations.

    ```python
    >>> import json
    >>> from tripper.datadoc import told
    >>> d = told(dataset, prefixes=prefixes)
    >>> print(json.dumps(d, indent=4))  # doctest: +SKIP
    ```

    ```json
    {
        "@context": "https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tripper/context/0.3/context.json",
        "@id": "http://example.com/kb/image1",
        "@type": "https://w3id.org/emmo/domain/sem/0.1#SEMImage",
        "creator": {
            "@type": [
                "http://xmlns.com/foaf/0.1/Agent",
                "https://w3id.org/emmo#EMMO_2480b72b_db8d_460f_9a5f_c2912f979046"
            ],
            "name": "Sigurd Wenner"
        },
        "description": "Back-scattered SEM image of cement, polished with 1 um diamond compound.",
        "distribution": {
            "@type": "http://www.w3.org/ns/dcat#Distribution",
            "downloadURL": "https://github.com/EMMC-ASBL/tripper/raw/refs/heads/master/tests/input/77600-23-001_5kV_400x_m001.tif",
            "mediaType": "https://www.iana.org/assignments/media-types/image/tiff"
        }
    }
    ```

You can use [store()] to save this documentation to a triplestore, with the prefixes defined above:

```python
>>> from tripper import Triplestore
>>> from tripper.datadoc import store
>>> ts = Triplestore(backend="rdflib")
>>> d = store(ts, dataset, prefixes=prefixes)

```

The returned `AttrDict` instance is an updated copy of `dataset` (casted to a dict subclass with attribute access).
It correspond to a valid JSON-LD document and is the same as returned by [told()].

You can use `ts.serialize()` to list the content of the triplestore (defaults to turtle):

```python
>>> print(ts.serialize())  # doctest: +SKIP
```

```turtle
@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix emmo: <https://w3id.org/emmo#> .
@prefix foaf: <http://xmlns.com/foaf/0.1/> .
@prefix kb: <http://example.com/kb/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix sem: <https://w3id.org/emmo/domain/sem/0.1#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

kb:image1 a sem:SEMImage ;
    dcterms:creator [ a foaf:Agent,
                emmo:EMMO_2480b72b_db8d_460f_9a5f_c2912f979046 ;
            foaf:name "Sigurd Wenner"^^xsd:string ] ;
    dcterms:description "Back-scattered SEM image of cement, polished with 1 um diamond compound."^^rdf:langString ;
    dcat:distribution [ a dcat:Distribution ;
            dcat:downloadURL "https://github.com/EMMC-ASBL/tripper/raw/refs/heads/master/tests/input/77600-23-001_5kV_400x_m001.tif"^^xsd:anyURI ;
            dcat:mediaType <https://www.iana.org/assignments/media-types/image/tiff> ] .

```

Note that the image implicitly has been declared to be an individual of the classes `dcat:Dataset` and `emmo:Dataset`.
This is because the `type` argument of [store()] defaults to "dataset".


### Multi-resource dict
It is also possible to document multiple resources as a Python dict.

!!! note

    Unlike the single-resource dict representation, the multi-resource dict representation is not valid (possible incomplete) JSON-LD.

The root of this dict representation accepts the following keywords:

- **domain**: Optional name of one of more domains to load keywords for.
  Defaults to "default".
- **keywordfile**: Optional YAML file with keyword definitions to parse.
  May also be an URI in which case it will be accessed via HTTP GET.
- **@context**: Optional user-defined context to be appended to the documentation of all resources.
- **base**: Base IRI against which to resolve relative IRIs.
- **prefixes**: A dict mapping namespace prefixes to their corresponding URLs.
- **\<Class\>**: Class name followed by a list of valid [single-resource](#single-resource-dict) dicts for the specified class.
  The class name must be defined by the **domain**, in a **keywordfile** or in a custom **@context**.
  The "[default](keywords.md)" **domain** already include many common classes, like *[Resource]*, *[Dataset]*, *[Distribution]*, *[DataService]*, *[Agent]*...

See [semdata.yaml] for an example of a [YAML] representation of a multi-resource dict documentation.


Documenting as a YAML file
--------------------------
The [save_datadoc()] function allow to save a [YAML] file in [multi-resource](#multi-resource-dict) format to a triplestore.
Saving [semdata.yaml] to a triplestore can e.g. be done with

```python
>>> from tripper.datadoc import save_datadoc
>>> save_datadoc(  # doctest: +ELLIPSIS, +NORMALIZE_WHITESPACE
...    ts,
...    "https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tests/input/semdata.yaml"
... )
{'@context': {...}, '@graph': [...], ...}

```


Documenting as table
--------------------
The [TableDoc] class can be used to document multiple resources as rows in a *documentation table*.
Each row describes one resource, and each column one of its properties.
The labels in the first row are the *headers*.
A documentation table holds metadata, not the data itself.

The following table, from the [profile tutorial], documents the density measurement of a beer with a hydrometer (also available as [measurement.csv]):

| @id            | @type                    | hasParticipant         | density | density.std |
|----------------|--------------------------|------------------------|---------|-------------|
| kb:beer        | emmo:Liquid              |                        | 1052    | 5           |
| kb:hydrometer  | emmo:MeasuringInstrument |                        |         |             |
| kb:measurement | emmo:Measurement         | kb:beer; kb:hydrometer |         |             |

Each header refers to one or more *keywords*, which tell what the column means.
The keywords are defined either in a [profile] or in a JSON-LD context (the [predefined keywords] or a custom context).
In the example above, the profile says that `hasParticipant` may hold several values, that `density` is given in kg/m³, and that `std` (in `density.std`) is the standard deviation.
See the profile tutorial for the RDF that the table produces.


### Headers
A header has the following syntax (inspired by URL options):

    name[label?key1=value1&key2=value2]

where

- `name`: a keyword, or a dotted path of keywords (see [Nested headers](#nested-headers)). (_required_)
- `label`: an optional label (see [Labels](#labels)).
  It may be any string that does not contain `?`, `=` or `]`.
- `key=value`: optional *bracket options* (see [Bracket options](#bracket-options)).
  The key should be a valid Python identifier and the value should not contain `&` or `]`.

The question mark may be left out when there is no label, e.g. `keyword[sep=|]`.
Without a question mark, the brackets contain options if they contain `=`, otherwise a label.
In a dotted header, each name may have a label, but only the brackets at the end of the header may contain options, e.g. `density[a].std[unit=g/cm3]`.

The keywords in a header must be defined in the profile or the context, be a full IRI (e.g. `http://example.com/myproperty`) or be a CURIE with a known prefix (e.g. `dcterms:myproperty`, or `ex:prop` if `ex` is provided with the `prefixes` argument).
Otherwise it is an error (with a context, an `InvalidKeywordError` is raised).
With a profile, full IRIs and CURIEs not described in the profile produce literals.


### Labels
A label makes headers unique, e.g. for use with pandas:

| @id | @type[1] | @type[2] |
|-----|----------|----------|

Labels also group related columns of nested resources (see [Nested headers](#nested-headers)):

| @id | @type | distribution[1].downloadURL | distribution[1].mediaType | distribution[2].accessURL |
|-----|-------|-----------------------------|---------------------------|---------------------------|


### Bracket options
Bracket options override fields of the keyword for one documentation table only.
The following options are recognised:

- **`unit`**: A unit symbol. All numbers in the column have this unit.
- **`sep`**: A separator, which allows several values in one cell instead of duplicating the column.
- **`strip`**: Whether to strip leading and trailing whitespace from the values.
- **`conformance`**: Whether the column is mandatory, recommended or optional.

With a profile, all four options are supported (see the [fields of a keyword]).
With a JSON-LD context, only `sep` is currently applied.

Specifying a unit:

| @id          | @type       | length[unit=m]  |
|--------------|-------------|-----------------|
| ex:my_length | emmo:Length | 3.2             |

Specifying a separator:

| @id       | @type        | keyword[sep=;]     |
|-----------|--------------|--------------------|
| ex:mydata | emmo:Dataset | geology;stone;cave |

Combining a label (`temsample`) and a unit:

| @id       | @type        | diameter[temsample?unit=mm] |
|-----------|--------------|-----------------------------|
| ex:mydata | emmo:Dataset | 3.0                         |


### Nested headers
A dotted header like `distribution.downloadURL` describes a nested resource.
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
- Nested headers with the same parents and the same labels belong to the same node.
  For example, `density[a].std` and `density[a].@id` describe one density quantity, while `density[b].std` describes another.
  Likewise, `hasSample[temsample].diameter[unit=mm]` puts the label on the sample and the unit on its diameter.
- The conformance of a nested header applies only when its parent exists (requires a profile).
- Nested headers of a header with a unit are added to its quantity node (requires a profile).
  For example, with a `std` keyword mapped to `emmo:standardUncertainty`, `density.std` gives the standard deviation of the density, in the unit of the density.
  Labels connect them if there are several densities, e.g. `density[a]` and `density[a].std`.
  It is an error to fill in `density.std` without exactly one value for `density`.


### Reading and saving tables
Tables are read and written with [tablestack], which requires Python 3.11 or newer.
CSV and Excel files can be parsed with `TableDoc.parse_csv()` and `TableDoc.parse_excel()`.
To convert between a TableDoc and a tablestack `Table`, use `TableDoc.fromtable()` and `TableDoc.astable()`.
The latter makes it possible to write the table to any format supported by tablestack, e.g. `td.astable().write("datasets.xlsx")`.

With a profile, pass it with the `profile` argument (see [Generating RDF]).
The example below instead uses a JSON-LD context to save all datasets listed in the CSV file [semdata.csv] to a triplestore.

```python
>>> from tripper.datadoc import TableDoc

>>> from tripper.datadoc.context import get_context

>>> context = get_context(theme="ddoc:datadoc")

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

> **Note**: If you parse multiple CSV files that cross-reference each other's classes (e.g. a table of dataset types referenced as `hasInput`/`hasOutput` in a computations table), you must call `update_context()` with the first table's output before parsing the next table.
> Without this step, object properties whose values are classes defined in a previously parsed table will silently produce plain triples instead of `owl:Restriction` nodes.
> See [Multi-table workflows] for details and a worked example.


Generating RDF
--------------
A [documentation table][Documenting as table] is converted to RDF by passing the profile to [TableDoc]:

```python
td = TableDoc.parse_excel("boxes.xlsx", profile="wooden_box.json")
td.save(ts)
```

If the workbook has the sheets `profile_metadata`, `prefixes` and `keywords`, the profile is read from them and `profile` can be left out.

The conversion goes via JSON-LD:

1. The profile generates a JSON-LD context ([Profile.get_context()]) with the prefixes and one term per keyword.
   The term name is the `keyword` field.
2. Each row of the table is converted to a nested JSON-LD dict ([Profile.table_to_dicts()]).
   All cells are processed and checked as described above, and all problems in the table are reported together.
3. The dicts are stored with [store()], with restrictions from [Profile.get_restrictions()].

Some details:

- **Quantities**: A keyword with a `unit` gives an anonymous instance of the quantity class (the `range`), with the numerical value and the unit.
  How the value and unit are represented depends on the EMMO version selected with `emmoVersion` in [profile_metadata].
  Dimensionless quantities get the unit `emmo:UnitOne` and, without a range, the type `emmo:ISQDimensionlessQuantity`.
  Nested headers, like `density.std`, add properties to the quantity node.
- **Labels**: Terms may be referred to by their labels, like `emmo:hasProperty` or `emmo:Length`, if their prefix has label lookup (see [Prefixes]).
  EMMO labels are always resolved.
  They are resolved to their real IRIs (e.g. `emmo:EMMO_e1097637_70d2_4895_973f_2396f04fa204`), both in the profile fields and in the cell values.
  [Profile.validate()] reports labels in the profile that cannot be resolved, and labels in cell values that cannot be resolved are reported as errors when the table is validated.
- **Nested resources**: The range of the parent keyword gives the type of a nested resource.
  A nested resource is only created if at least one of its cells is filled.
- **Inverse properties**: With `inverse=true`, the cell value is the subject and the documented resource is the object.
- **Classes as values**: For object properties with `range=owl:Class`, the resource is related to the class with an OWL restriction of type `restrictionType`.
  For annotation properties, the class is referred to directly.
- **Conformance** is checked per resource, so a mandatory keyword is satisfied if any of its columns (e.g. `length` and `length[unit=mm]`) has a value.
  Keywords in the profile that are missing in the table are checked as well, and their `default` is used.
- **User context**: A JSON-LD context may be given with the `context` argument of TableDoc.
  Headers that are not described in the profile are then accepted if they are defined in the context.
  The profile takes precedence over the context.



[tripper.datadoc]: https://emmc-asbl.github.io/tripper/latest/datadoc/introduction
[DCAT vocabulary]: https://www.w3.org/TR/vocab-dcat-3/
[DLite]: https://github.com/SINTEF/dlite
[YAML]: https://yaml.org/
[JSON-LD documents]: https://json-ld.org/
[JSON-LD]: https://www.w3.org/TR/json-ld/
[default JSON-LD context]: https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tripper/context/0.2/context.json
[predefined prefixes]: prefixes.md
[predefined keywords]: keywords.md
[dcat:Dataset]: https://www.w3.org/TR/vocab-dcat-3/#Class:Dataset
[dcat:Distribution]: https://www.w3.org/TR/vocab-dcat-3/#Class:Distribution
[dcat:AccessService]: https://www.w3.org/TR/vocab-dcat-3/#Class:AccessService
[emmo:Dataset]: https://w3id.org/emmo#EMMO_194e367c_9783_4bf5_96d0_9ad597d48d9a
[oteio:Generator]: https://w3id.org/emmo/domain/oteio/Generator
[oteio:Parser]: https://w3id.org/emmo/domain/oteio/Parser
[store()]: ../api_reference/datadoc/dataset.md/#tripper.datadoc.dataset.store
[told()]: ../api_reference/datadoc/dataset.md/#tripper.datadoc.dataset.told
[save_datadoc()]:
../api_reference/datadoc/dataset.md/#tripper.datadoc.dataset.save_datadoc
[TableDoc]: ../api_reference/datadoc/tabledoc.md/#tripper.datadoc.tabledoc.TableDoc
[profile]: profiles.md
[profile tutorial]: ../profile-tutorial.md
[measurement.csv]: ../examples/measurement.csv
[fields of a keyword]: profiles.md#keywords
[Generating RDF]: #generating-rdf
[tablestack]: https://github.com/MaterialsCommons/tablestack
[Multi-table workflows]: customisation.md#multi-table-workflows
[Documenting as table]: documenting-a-resource.md#documenting-as-table
[profile_metadata]: profiles.md#profile-metadata
[prefixes]: profiles.md#prefixes
[semdata.yaml]: https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tests/input/semdata.yaml
[semdata.csv]: https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tests/input/semdata.csv

[Resource]: https://emmc-asbl.github.io/tripper/latest/datadoc/keywords/#properties-on-resource
[DataSet]: https://emmc-asbl.github.io/tripper/latest/datadoc/keywords/#properties-on-dataset
[Distribution]: https://emmc-asbl.github.io/tripper/latest/datadoc/keywords/#properties-on-distribution
[DataService]: https://emmc-asbl.github.io/tripper/latest/datadoc/keywords/#properties-on-dataservice
[Agent]: https://emmc-asbl.github.io/tripper/latest/datadoc/keywords/#properties-on-agent
