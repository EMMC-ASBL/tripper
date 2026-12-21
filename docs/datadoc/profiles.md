Profiles
========
<!-- markdownlint-disable MD007 MD033 -->

A *profile* is a single source of truth defining what is expected when documenting resources of various types. It specifies the keywords used to document the resources, including mapping to RDF, the structure of the produced RDF documentation and accepted values.

Profiles enable validation, by checking that required annotations or properties are present and that values are valid for each relation.

A profile has four parts:

- **[profile_metadata]**: Profile metadata as key-value pairs.
- **[prefixes]**: Prefixes used in the specification of *keywords* and the *structure*. Given as prefix-namespace pairs, with optional *options* for e.g. label lookup.
- **[keywords]**: Defines the keywords used to document the resources. Typically represented as a table where each row defines a keyword.
- **[structure]**: Defines the different types of resources that should be documented and how they relate to each other. Typically represented graphically or as a table.

A profile can be represented in Python as a [Profile] object, in JSON or in tabular form with one table for each part (see [Storing a profile](#storing-a-profile)).

Several types of output can be generated from a profile, including:

- documentation of the keywords
- an empty Excel template for new documentation tables
- SHACL shapes for validation of the produced RDF
- a JSON-LD context with prefixes and mappings
- R2RML mappings for virtualisation of SQL databases

This page describes the concepts behind profiles.
For a hands-on introduction, see the [profile tutorial] (with the command-line tool) and the [profile Python tutorial].
The terms used on this page are defined in the [Terminology](#terminology) appendix.

> [!NOTE]
> **Profiles replace keywords and themes.**
> Profiles replace and deprecate the keywords module and the use of *theme* to select mappings (see [issue #606]).


Profile parts
-------------

### Profile metadata
Specifies metadata for a profile as key-value pairs.
It has the following representations:

- **Python**: dict
- **table**: A table with two columns, key and value, and no header row.
- **JSON**: JSON object.

The table below lists the keys that can be used in the *profile_metadata*.
Other keys are allowed, but are not interpreted by tripper.

| Key         | Description                                                                                                              | Default              |
|-------------|--------------------------------------------------------------------------------------------------------------------------|----------------------|
| iri         | IRI of the profile. May be a CURIE using the profile's prefixes. Required for published profiles.                        |                      |
| versionIri  | IRI of this version of the profile. Required for published profiles.                                                     |                      |
| title       | Title of the profile.                                                                                                    |                      |
| version     | Version number of the profile.                                                                                           |                      |
| description | Description of the profile.                                                                                              |                      |
| dialect     | Name of the dialect.                                                                                                     | the built-in dialect |
| emmoVersion | The EMMO version the produced RDF should be valid for: "registry" (the EMMO version of the unit registry), "triplestore" (the EMMO version loaded into the triplestore) or an explicit version like "1.0.3". | "registry" |
| lookup      | Whether to look up vocabularies and ontologies, e.g. for a default `propertyType` or `description`. Not implemented yet. | false                |

### Prefixes
The *prefixes* table has the columns:

| Column    | Description                                                                                                                         |
|-----------|-------------------------------------------------------------------------------------------------------------------------------------|
| prefix    | The prefix, e.g. `emmo`.                                                                                                            |
| namespace | The namespace IRI, e.g. `https://w3id.org/emmo#`.                                                                                   |
| options   | Optional arguments to [tripper.Namespace], written as `key=value` pairs separated by `&`, e.g. `label_annotations=true&check=true`. |
| comment   | Optional comment, only for humans. It is not kept when the profile is converted to JSON.                                            |

The prefixes `rdf`, `rdfs`, `owl` and `xsd` are always known.

A prefix with options becomes a [tripper.Namespace] object in `Profile.prefixes` and `Profile.get_prefixes()`, created with the given arguments.
Other prefixes are strings.
The allowed options are:

| Option            | Description                                                    |
|-------------------|----------------------------------------------------------------|
| label_annotations | `true` to look up terms by their labels (`skos:prefLabel`, `rdfs:label` and `skos:altLabel`), or the label annotations to use, separated by `\|`, e.g. `skos:prefLabel\|rdfs:label`. |
| check             | `true` to report terms that are not in the ontology as errors. |
| triplestore       | URL to load the ontology from. Defaults to the namespace IRI.  |
| format            | Format of the ontology loaded from `triplestore`.              |
| reload            | `true` to reload the ontology, even if the labels are cached.  |
| cachename         | Name of the cache file for the labels.                         |

Label lookup makes it possible to refer to terms by their labels, both in the profile and in documentation tables, e.g. `emmo:Density` instead of `emmo:EMMO_06448f64_8db6_4304_8b2c_e785dba82044`.
The labels are resolved when generating RDF and by [Profile.validate()], which loads the ontology.
Creating a profile and expanding prefixes never load ontologies.

Without options for the `emmo` prefix, EMMO labels are still resolved, using the EMMO ontology that the units are loaded from (see `emmoVersion` in [Profile metadata](#profile-metadata)).

In JSON, a prefix with options is written as an object with the namespace IRI and the options:

```json
"prefixes": {
  "kb": "https://example.com/kb/",
  "emmo": {
    "namespace": "https://w3id.org/emmo#",
    "label_annotations": true,
    "check": true
  }
}
```

### Keywords
The *keywords* table has one row per keyword.
The columns are the *fields* of a keyword.
A row does not need to specify all fields.

| Field           | Description                                                                                                                                | Default  |
|-----------------|--------------------------------------------------------------------------------------------------------------------------------------------|----------|
| keyword         | The keyword described by this row, without bracket options.                                                                                |          |
| description     | Description of the property that the keyword represents. Typically copied from the ontology or vocabulary we map to.                       |          |
| usageNote       | A note about how this keyword is intended to be used in the current context.                                                               |          |
| example         | Example value(s) for this keyword.                                                                                                         |          |
| mapsTo          | IRI of the property that this keyword maps to. Corresponds to `@id` in JSON-LD.                                                            |          |
| range           | What the cell value is (see [Range and property type](#range-and-property-type)). If not given, the value is an IRI.                       |          |
| inverse         | Whether `mapsTo` refers to the inverse property. Corresponds to `@reverse` in JSON-LD.                                                     | false    |
| propertyType    | "object", "data" or "annotation". See [Range and property type](#range-and-property-type).                                                 |          |
| restrictionType | The type of restriction created when `range=owl:Class`: "some", "only", "value", a number `n` (exact cardinality), "min `n`" or "max `n`". | some     |
| conformance     | "mandatory", "recommended" or "optional". A missing value for a mandatory keyword is an error and for a recommended keyword a warning.     | optional |
| unit            | A unit symbol (e.g. `h`, `°C`) or an IRI to an EMMO, QUDT or OM unit. `1`, `-` or `emmo:UnitOne` means dimensionless.                      |          |
| sep             | If given, the cell is multivalued and is split with this separator.                                                                        |          |
| maxCount        | Maximum number of values. Checked after splitting.                                                                                         |          |
| strip           | Whether to strip white-spaces from the cell and from each value after splitting.                                                           | true     |
| pattern         | A simple pattern that the value must match (see [Patterns](#patterns)).                                                                    |          |
| regex           | A regular expression that the value must match (with Python `re.fullmatch()`).                                                             |          |
| default         | A value used when the cell is empty or the column is missing. It must pass the checks.                                                     |          |
| choices         | Allowed values, separated with `\|`. IRIs are compared after prefix expansion.                                                             |          |
| iri             | IRI template applied to values that are not IRIs, e.g. `https://orcid.org/{}`.                                                             |          |

The keywords `@id` and `@type` are predefined and need no row.
Add a row for them only to set fields like `conformance` or `default`.

A dotted path in the `keyword` field is reserved for *path-qualified keywords*, e.g. a `creator.name` row that overrides the `name` row for creators (see [Nested headers](#nested-headers)).
The most specific match wins.

#### Range and property type
The `range` field tells what the cell value is:

- For an **object property**: the class of the referenced resource, or `owl:Class` if the cell value is a class.
  The value is an IRI.
- For a **data or annotation property**: the datatype of the literal, e.g. `xsd:double`.
- For a **localised string**: an @-sign followed by the language code, e.g. `@en`.
- If **`unit`** is given: the quantity class, e.g. `emmo:Length`.
  The value becomes a quantity node with the numerical value and the unit.
  The datatype of the numerical value is given by the quantity convention (`xsd:double` for EMMO).

If `propertyType` is not given, it defaults to "data" if `range` is a language tag, a datatype in the XSD namespace, `rdfs:Literal` or one of `rdf:langString`, `rdf:HTML`, `rdf:JSON` and `rdf:XMLLiteral`.
Otherwise it is "object".
Set `propertyType` to "data" if `range` is another datatype (e.g. `geo:wktLiteral`), since tripper cannot recognise it without an ontology lookup.
Annotation properties must always be marked explicitly.

It is an error to give a `unit` together with a datatype or language tag as range, or to combine `range=owl:Class` with `propertyType=data`.

### Structure
The *structure* defines the different types of resources that should be documented and how they relate to each other, including the conformance of their relations and properties.

> [!NOTE]
> The structure is not implemented yet (see [issue #621]).
> Until then, the conformance is given with the `conformance` field of the keywords.


Storing a profile
-----------------
A profile can be stored in three ways:

- **Excel**: A workbook with the sheets `profile_metadata`, `prefixes` and `keywords`.
  Only the `keywords` sheet is required.
  Other sheets in the workbook (e.g. documentation tables) are ignored by the profile.
- **CSV**: A directory with the files `profile_metadata.csv`, `prefixes.csv` and `keywords.csv`.
  Only `keywords.csv` is required.
  Other CSV files in the directory (e.g. documentation tables) are ignored by the profile.
  CSV files are easy to review in pull requests and are rendered as tables on GitHub.
  See [docs/examples/density/](../examples/density/keywords.csv) for an example.
- **JSON**: A single JSON document with the keys `profile_metadata`, `prefixes` and `keywords`.
  This is the format used for publishing profiles (see [Publishing profiles](#publishing-profiles)).

The [Profile.load()] and [Profile.save()] methods read and write all three formats.
A profile can be converted between them with `datadoc profile convert` (see [datadoc]).


Documentation table
-------------------
A *documentation table* documents data or other resources.
Each row describes one resource, and each column one of its properties.
The labels in the first row are the *headers*.

The following table, from the [profile tutorial], documents the density measurement of a beer with a hydrometer (also available as [measurement.csv]):

| @id            | @type                    | hasParticipant         | density | density.std | creator.name |
|----------------|--------------------------|------------------------|---------|-------------|--------------|
| kb:beer        | emmo:Liquid              |                        | 1052    | 5           | Carlsberg    |
| kb:hydrometer  | emmo:MeasuringInstrument |                        |         |             | Acme Inc     |
| kb:measurement | emmo:Measurement         | kb:beer; kb:hydrometer |         |             |              |

Each header refers to one or more keywords in the profile, which tell what the header means.
Here the profile says, for example, that `hasParticipant` may hold several values, that `density` is given in kg/m³, and that `std` (in `density.std`) is the standard deviation.
See the tutorial for the RDF that the table produces.

A header consists of a keyword or a dotted path of keywords, optionally with labels and bracket options.
The keywords in a header must be described in the profile, be a full IRI or be a CURIE with a known prefix.
The last two produce literals.

### Bracket options and labels
Bracket options are written as `[label?key1=value1&key2=value2]` at the end of the header.
Both the label and the options are optional.
The question mark may be left out when there is no label, e.g. `keyword[sep=|]`.
Without a question mark, the brackets contain options if they contain `=`, otherwise a label.

Bracket options override fields of the keyword for one documentation table only.
Only `unit`, `sep`, `strip` and `conformance` may be given as bracket options.

A label may be any string that does not contain `?`, `=` or `]`.
It makes headers unique, e.g. `@type[1]` and `@type[2]`.
In a dotted header, each name may have a label, e.g. `creator[a].name`.
Only the brackets at the end of the header may contain options, e.g. `creator[a].name[sep=;]`.

### Nested headers
A dotted header like `distribution.downloadURL` describes a nested resource.
It refers to two keywords in the profile, `distribution` and `downloadURL`.

- The range of the parent keyword gives the type of the nested resource.
- A nested resource is a blank node unless an `@id` is given (e.g. `distribution.@id`).
- Nested headers with the same parents and the same labels belong to the same node.
  For example, `creator[a].name` and `creator[a].@id` describe one creator, while `creator[b].name` describes another.
- The conformance of a nested header applies only when its parent exists.
- Nested headers of a header with a unit are added to its quantity node.
  For example, with a `std` keyword mapped to `emmo:standardUncertainty`, `density.std` gives the standard deviation of the density, in the unit of the density.
  Labels connect them if there are several densities, e.g. `density[a]` and `density[a].std`.
  It is an error to fill in `density.std` without exactly one value for `density`.

A path-qualified keyword (like `creator.name`) takes precedence over the keyword with the last name of the path (like `name`).


Processing of cell values
-------------------------
The fields of a keyword are applied in the following order:

1. For the whole cell: `strip` → `default` (if the cell is empty or the column is missing) → conformance check.
2. The cell is split with `sep`.
   For each value: `strip` → CURIE expansion → IRI template → checks (`pattern`, `regex`, `choices`) → type conversion → unit/quantity construction.
   CURIE expansion and the IRI template only apply to values that are IRIs.
3. The number of values is checked against `maxCount`.

IRI values can be written as full IRIs or as CURIEs.
Without an `iri` template, it is an error if a CURIE has an undefined prefix.
With an `iri` template, values that already are IRIs, or CURIEs with a known prefix, are kept as they are.
Hence, a column with the template `https://orcid.org/{}` may contain both `0000-0002-1825-0097` and `https://orcid.org/0000-0002-1825-0097`.

Boolean fields only accept "true" or "false" (not case sensitive).


Generating RDF
--------------
A documentation table is converted to RDF by passing the profile to [TableDoc]:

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
  How the value and unit are represented depends on the EMMO version selected with `emmoVersion` in *profile_metadata*.
  Dimensionless quantities get the unit `emmo:UnitOne` and, without a range, the type `emmo:ISQDimensionlessQuantity`.
  Nested headers, like `density.std`, add properties to the quantity node.
- **Labels**: Terms may be referred to by their labels, like `emmo:hasProperty` or `emmo:Length`, if their prefix has label lookup (see [Prefixes](#prefixes)).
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


Generating documentation and other artefacts
--------------------------------------------
The `tripper.datadoc.generate` subpackage generates the following from a profile.
They are also available with the `datadoc profile` command (see [datadoc]).

| Function              | Command                    | Output                                  |
|-----------------------|----------------------------|-----------------------------------------|
| [generate_markdown()] | `datadoc profile doc`      | Markdown documentation                  |
| [generate_html()]     | `datadoc profile doc`      | Standalone HTML page                    |
| [generate_template()] | `datadoc profile template` | Excel template for documentation tables |
| [generate_shacl()]    | `datadoc profile shacl`    | SHACL shapes                            |
| [generate_context()]  | `datadoc profile context`  | JSON-LD context                         |
| [generate_r2rml()]    | `datadoc profile r2rml`    | R2RML mapping                           |

### Documentation
The Markdown documentation starts with the *profile_metadata* and the prefixes, followed by an overview table with the most important fields (`keyword`, `description`, `mapsTo`, `range`, `conformance` and `unit`) and one section per keyword with all its fields.
An inferred `propertyType` is marked as "(inferred)".
Table cells are written with inline HTML, so the documentation renders the same on GitHub and with MkDocs.

The HTML page shows all fields of all keywords in one wide table, which is convenient for reviewing a profile.
The Markdown documentation links to it, if it is generated at the same time.

### Excel template
The template is an empty documentation table with one column per keyword.
Mandatory columns are highlighted in bold with a red background and recommended columns with a yellow background.
Columns with `choices` get a dropdown.
For multivalued keywords (with `sep`) other values are also accepted, since a cell may combine several choices.
Each column header has a comment with the `usageNote` of its keyword.
Use the `fields` argument (`--field` on the command line) to show other fields, and `headers` (`--header`) to select the columns.

With `include_profile=True` (`--include-profile`), the sheets `profile_metadata`, `prefixes` and `keywords` are added, such that the filled-in template can be read with `TableDoc.parse_excel()` without giving the profile.

### SHACL
The shapes validate the RDF produced from documentation tables.
The documented resources are targeted with `sh:targetClass`.
The target classes are by default the `default` and `choices` of the `@type` keyword, and may be given explicitly (`--target-class`).
The fields are mapped as follows:

| Field                     | SHACL                                                                                        |
|---------------------------|----------------------------------------------------------------------------------------------|
| `mapsTo`                  | `sh:path`, or `[sh:inversePath ...]` with `inverse`                                          |
| `conformance=mandatory`   | `sh:minCount 1`                                                                              |
| `conformance=recommended` | `sh:minCount 1` in a separate shape with `sh:severity sh:Warning`                            |
| `maxCount`                | `sh:maxCount`                                                                                |
| `pattern`, `regex`        | `sh:pattern`                                                                                 |
| `choices`                 | `sh:in`                                                                                      |
| `range`                   | `sh:datatype` for datatypes, `sh:languageIn` for language tags and `sh:class` for quantities |
| path-qualified keywords   | `sh:node` with a shape for the nested resource                                               |

Keywords with `range=owl:Class` are left out, since their values are written as OWL restrictions.

### JSON-LD context
The context is the one used for generating RDF (see [Profile.get_context()]).
It is generated from the profile when needed and should not be published alongside the profile, since the profile is the single source of truth.

### R2RML
The R2RML mapping maps a SQL table with one column per header to the same RDF as a documentation table with the same content.
This allows virtualisation of a database, e.g. with [Ontop].
The subject is taken from the `@id` column, using the `iri` template of the `@id` keyword if it is given.
Quantities give blank nodes whose labels include the value, so that no node is created for empty values.
Values are not expanded, so IRIs must be stored as full IRIs (or as values for an `iri` template), not as CURIEs.

Multivalued keywords (with `sep`), nested headers, keywords with `inverse` and keywords with `range=owl:Class` are not supported.
They are listed in a `ProfileWarning` and in an `rdfs:comment` on the triples map.


Publishing profiles
-------------------
- Profiles are authored in Excel or CSV and published as a single JSON document.
- A published profile version should never change.
  Its IRI and version IRI are given in *profile_metadata*.
- A profile can be loaded from a file path, a URL or a CURIE.
  For a CURIE the caller must provide the prefix, since the prefixes of the profile are not known before it is loaded.
- Profiles loaded from a URL are cached, so they also work offline.


Appendix
--------
### Terminology
- **profile**: A single source of truth defining what is expected when documenting resources of various types.
  It consists of *profile_metadata*, *prefixes*, *keywords* and *structure*.
- **profile_metadata**: Metadata for the profile as key-value pairs.
- **prefixes**: Prefix-namespace pairs used in the profile.
- **keyword**: A term used to document resources, e.g. `creator` or `density`.
  It is described by a row in the *keywords* table, which tells how it maps to RDF and what values it accepts.
- **keywords**: The table describing the keywords of a profile, one keyword per row.
- **field**: One attribute in the description of a keyword, such as `mapsTo` or `sep`.
  It is a column in the *keywords* table.
- **structure**: Defines the types of documented resources and how they relate to each other (not implemented yet).
- **documentation table**: A table that documents data or other resources.
  Each row describes one resource and each column one of its properties.
  It holds metadata, not the data itself.
- **header**: The label of a column in a documentation table, e.g. `keyword`, `creator.name` or `keyword[sep=|]`.
  It refers to a keyword, or to a dotted path of keywords, and may have labels and bracket options.
- **bracket options**: Square brackets appended to a header, written as `[label?key1=value1&key2=value2]`.
  They override fields of the keyword for one documentation table only.
- **label**: A string in brackets after a name in a header (e.g. `1` in `@type[1]` and `a` in `creator[a].name`).
  It makes headers unique and tells which nested headers belong to the same node.
- **semantic pattern**: Something we want to describe that recurs across data, e.g. a quantity with value and unit.
- **convention**: A rule for how a semantic pattern is expressed in RDF.
- **dialect**: A named set of conventions.
- **check**: A single test of a value, e.g. against `conformance`, `pattern`, `regex`, `choices` or `maxCount`.
- **validation**: The whole process of validating a profile, or a documentation table against a profile.
  It runs all checks and reports all problems together.

### Patterns
A pattern is a simple alternative to a regular expression.
The whole value must match.
The following characters are special:

| Character | Matches                                                                                                         |
|-----------|-----------------------------------------------------------------------------------------------------------------|
| `#`       | one digit (0-9)                                                                                                 |
| `@`       | one letter (a-z, A-Z)                                                                                           |
| `?`       | any single character                                                                                            |
| `*`       | any sequence of characters, including none                                                                      |
| `[...]`   | one character in the set, e.g. `[0-9X]`. `a-z` gives a range and `[!...]` matches one character not in the set. |
| `(...)`   | a group, typically to give alternatives for part of a pattern. Groups may be nested.                            |
| `\|`      | separates alternatives. Inside parentheses it applies to the group, otherwise to the whole value.               |

All other characters match themselves.
Put a backslash in front of a special character to match it literally (e.g. `\#` or `\(`).
Matching is case-sensitive.
If both `pattern` and `regex` are given, the value must match both.

| Value type        | pattern         |
|-------------------|-----------------|
| Email             | `*\@*.*`        |
| ISO date          | `####-##-##`    |
| DOI               | `10.*/*`        |
| CSV or Excel file | `*.(csv\|xlsx)` |
| Optional sign     | `(+\|-\|)##`    |




[profile_metadata]: #profile-metadata
[prefixes]: #prefixes
[keywords]: #keywords
[structure]: #structure
[Profile]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile
[profile tutorial]: ../profile-tutorial.md
[measurement.csv]: ../examples/measurement.csv
[profile Python tutorial]: ../profile-python-tutorial.md
[TableDoc]: ../api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc
[store()]: ../api_reference/datadoc/dataset.md#tripper.datadoc.dataset.store
[tripper.Namespace]: ../api_reference/namespace.md#tripper.namespace.Namespace
[Profile.load()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.load
[Profile.save()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.save
[Profile.validate()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.validate
[Profile.get_context()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.get_context
[Profile.get_restrictions()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.get_restrictions
[Profile.table_to_dicts()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.table_to_dicts
[issue #606]: https://github.com/EMMC-ASBL/tripper/issues/606
[issue #621]: https://github.com/EMMC-ASBL/tripper/issues/621
[datadoc]: ../tools/datadoc.md
[Ontop]: https://ontop-vkg.org/
[generate_markdown()]: ../api_reference/datadoc/generate/markdown.md#tripper.datadoc.generate.markdown.generate_markdown
[generate_html()]: ../api_reference/datadoc/generate/html.md#tripper.datadoc.generate.html.generate_html
[generate_template()]: ../api_reference/datadoc/generate/excel.md#tripper.datadoc.generate.excel.generate_template
[generate_shacl()]: ../api_reference/datadoc/generate/shacl.md#tripper.datadoc.generate.shacl.generate_shacl
[generate_context()]: ../api_reference/datadoc/generate/context.md#tripper.datadoc.generate.context.generate_context
[generate_r2rml()]: ../api_reference/datadoc/generate/r2rml.md#tripper.datadoc.generate.r2rml.generate_r2rml
