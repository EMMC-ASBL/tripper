Profile reference
=================
<!-- markdownlint-disable MD007 MD033 -->

> _This page describes the parts of a [*profile*][t-profile] in detail._
> _The concepts are explained in [Profiles]._


Profile metadata
----------------
Metadata information about a profile, typically intended for catalogue entries. Handled as key-value pairs, internally within the profile, and serialised to an RDF-graph for cataloguing.

In Python it is a dict that can be serialised to:

- **table**: An Excel/CSV table with two columns, key and value, and no header row.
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
| dialect     | Name, IRI or path of the [dialect](profiles.md#conventions-and-dialects). Not implemented yet.                           | `emmo`               |
| emmoVersion | The EMMO version the produced RDF should be valid for: "registry" (the EMMO version of the unit registry), "triplestore" (the EMMO version loaded into the triplestore) or an explicit version like "1.0.3". | "registry" |
| lookup      | Whether to look up vocabularies and ontologies, e.g. for a default `propertyType` or `description`. Not implemented yet. | false                |


Prefixes
--------
The prefixes map prefixes to namespaces. They allow writing IRIs in compact form, like `emmo:Atom` instead of `https://w3id.org/emmo#Atom`.

In Python, *prefixes* are represented as a dict mapping prefixes to namespaces.

They can also be represented as a table with the following four columns:

| Column    | Description                                                                                                                         |
|-----------|-------------------------------------------------------------------------------------------------------------------------------------|
| prefix    | The prefix, e.g. `emmo`.                                                                                                            |
| namespace | The namespace IRI, e.g. `https://w3id.org/emmo#`.                                                                                   |
| options   | Optional arguments to [tripper.Namespace], written as `key=value` pairs separated by `&`, e.g. `label_annotations=true&check=true`. |
| comment   | Optional comment, only for humans. It is not kept when the profile is converted to JSON.                                            |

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


Keywords
--------
Defines the keywords used to document the resources. When the resource is documented as a table, the keywords correspond to the column headers.

In Python, *keywords* are represented as a dict mapping keyword names to [Keyword] objects, with the [*fields*][t-field] listed in the table below as attributes.

The *keywords* can also be represented as a [*keywords table*][t-keywords-table] with one row per keyword.
The columns are the fields of a keyword.
A row does not need to specify all fields.

| Field           | Description                                                                                                                                | Default  |
|-----------------|--------------------------------------------------------------------------------------------------------------------------------------------|----------|
| keyword         | The keyword described by this row, without bracket options.                                                                                |          |
| description     | Description of the property that the keyword represents. Typically copied from the ontology or vocabulary we map to.                       |          |
| usageNote       | A note about how this keyword is intended to be used in the current context.                                                               |          |
| example         | Example value(s) for this keyword.                                                                                                         |          |
| mapsTo          | IRI of the property that this keyword maps to. Corresponds to `@id` in JSON-LD.                                                            |          |
| range           | What the cell value is (see [Range](#range)). If neither `range` nor `propertyType` is given, the value is a literal.                      |          |
| inverse         | Whether `mapsTo` refers to the inverse property. Corresponds to `@reverse` in JSON-LD.                                                     | false    |
| propertyType    | "object", "data" or "annotation". See [propertyType](#property-type).                                                                      |          |
| restrictionType | The type of restriction created when `range=owl:Class`: "some", "only", "value", a number `n` (exact cardinality), "min `n`" or "max `n`". | some     |
| conformance     | "mandatory", "recommended" or "optional". A missing value for a mandatory keyword is an error and for a recommended keyword a warning.<br>**Note**: Conformance is seldom given in a *keywords table*, but may occur in [bracket options]. | optional |
| unit            | A unit symbol (e.g. `h`, `°C`) or an IRI to an EMMO, QUDT or OM unit. `1`, `-` or `emmo:UnitOne` means dimensionless.                      |          |
| sep             | If given, the cell is multivalued and is split with this separator.                                                                        |          |
| maxCount        | Maximum number of values. Checked after splitting.                                                                                         |          |
| strip           | Whether to strip white-spaces from the cell and from each value after splitting.                                                           | true     |
| pattern         | A simple pattern that the value must match (see [Patterns](#patterns)).                                                                    |          |
| regex           | A regular expression that the value must match (with Python `re.fullmatch()`).                                                             |          |
| default         | A value used when the cell is empty or the column is missing. It must pass the checks.                                                     |          |
| choices         | Allowed values, separated with `\|`. IRIs are compared after prefix expansion.                                                             |          |
| iri             | IRI template used for R2RML mappings. It creates IRIs from values that are not IRIs, e.g. `https://orcid.org/{}`.                          |          |

The keywords `@id` and `@type` are predefined and need no row.
Add a row for them only to set fields like `conformance` or `default`.

<a id="range"></a>
**Range**

The `range` field tells what the cell value is:

- For an **object property**: the class of the referenced resource, or `owl:Class` if the cell value is a class.
  The value is an IRI.
- For a **data or annotation property**: the datatype of the literal, e.g. `xsd:double`.
  An annotation property with a range that is not a datatype (e.g. `foaf:Document` for `rdfs:seeAlso`) has IRI values.
- For a **localised string**: an @-sign followed by the language code, e.g. `@en`.
- If **`unit`** is given: the quantity class, e.g. `emmo:Length`.
  The value becomes a quantity node with the numerical value and the unit.
  The datatype of the numerical value is given by the quantity convention (`xsd:double` for EMMO).

<a id="property-type"></a>
**propertyType**

If `propertyType` is not given, it defaults to

| Keyword                                                                        | Default property type | Value   |
|--------------------------------------------------------------------------------|-----------------------|---------|
| has a `unit`, an `iri` template or `inverse=true`                              | object                | IRI     |
| `range` is a language tag, `rdfs:Literal` or a [recognised datatype]           | data                  | literal |
| `range` is something else, e.g. a class                                        | object                | IRI     |
| no `range`                                                                     | annotation            | literal |

Set `propertyType` to "data" if `range` is a datatype that is not recognised, since tripper cannot recognise it without an ontology lookup.

The defaults follow the [rules for JSON-LD contexts], where a term without `@type` is an annotation property with literal values.
Since a missing `range` is easily overlooked, a `ProfileWarning` lists the keywords with `mapsTo`, but without `range` and `propertyType`.
For an object property, give the class of the referenced resources as `range` (e.g. `emmo:Participant` for `hasParticipant`), or `propertyType=object`.

It is an error to give a `unit` together with a datatype or language tag as range, or to combine `range=owl:Class` with `propertyType=data`.


Structure
---------
The structure and its graphical representation are explained in [Profiles](profiles.md#structure).

### Table representation
The *structure* may be represented as an N-Triples-like table with four columns:

- **subject**: Label for a resource type or a blank node (prefixed with `_:`, e.g. `_:technique`).
  The labels refer to documentation tables.
- **predicate**: A keyword. `a` relates a subject to its class and `subClassOf` relates a class to its superclass.
- **object**: Label or blank node for object properties.
  Empty for data and annotation properties.
  For `a` rows, the object is a class IRI (e.g. `emmo:Measurement`) or the label of a class node (e.g. `Techniques`).
- **options**: Optional `key=value` pairs separated by `&`, as in the `options` column of the [prefixes].
  The following options are recognised:

    - *conformance*: "mandatory", "recommended" or "optional". Default: mandatory
    - *shared*: `true` if the subject is a shared resource. Given on the `a` row. Default: false

Classes must have a `subClassOf` predicate.

The [measurement example] is represented as:

| subject        | predicate    | object                           | options                 |
|----------------|--------------|----------------------------------|-------------------------|
| measurements   | a            | emmo:Measurement                 |                         |
| measurements   | date         |                                  |                         |
| measurements   | hasInput     | substances                       |                         |
| measurements   | hasOutput    | datasets                         |                         |
| measurements   | technique    | _:technique                      | conformance=recommended |
| substances     | a            | emmo:Substance                   | shared=true             |
| substances     | title        |                                  |                         |
| datasets       | a            | emmo:Dataset                     |                         |
| datasets       | title        |                                  |                         |
| datasets       | releaseDate  |                                  |                         |
| datasets       | distribution | _:distribution                   |                         |
| Techniques     | subClassOf   | chameo:CharacterisationTechnique |                         |
| Techniques     | elucidation  |                                  |                         |
| _:distribution | a            | dcat:Distribution                |                         |
| _:distribution | downloadURL  |                                  |                         |
| _:distribution | accessURL    |                                  | conformance=recommended |
| _:distribution | mediaType    |                                  |                         |
| _:technique    | a            | Techniques                       |                         |

### JSON representation
In JSON, the structure is a list of objects with the keys `subject`, `predicate` and `object`, and the options as additional keys.
The `object` key is left out for data and annotation properties.
The [measurement example] is represented as:

```json
"structure": [
  {"subject": "measurements", "predicate": "a", "object": "emmo:Measurement"},
  {"subject": "measurements", "predicate": "date"},
  {"subject": "measurements", "predicate": "hasInput", "object": "substances"},
  {"subject": "measurements", "predicate": "hasOutput", "object": "datasets"},
  {"subject": "measurements", "predicate": "technique", "object": "_:technique", "conformance": "recommended"},
  {"subject": "substances", "predicate": "a", "object": "emmo:Substance", "shared": true},
  {"subject": "substances", "predicate": "title"},
  {"subject": "datasets", "predicate": "a", "object": "emmo:Dataset"},
  {"subject": "datasets", "predicate": "title"},
  {"subject": "datasets", "predicate": "releaseDate"},
  {"subject": "datasets", "predicate": "distribution", "object": "_:distribution"},
  {"subject": "Techniques", "predicate": "subClassOf", "object": "chameo:CharacterisationTechnique"},
  {"subject": "Techniques", "predicate": "elucidation"},
  {"subject": "_:distribution", "predicate": "a", "object": "dcat:Distribution"},
  {"subject": "_:distribution", "predicate": "downloadURL"},
  {"subject": "_:distribution", "predicate": "accessURL", "conformance": "recommended"},
  {"subject": "_:distribution", "predicate": "mediaType"},
  {"subject": "_:technique", "predicate": "a", "object": "Techniques"}
]
```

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


Generated artifacts
-------------------
The following artifacts can be generated from a profile (see [Generating artifacts](profiles.md#generating-artifacts)).

### Documentation
The Markdown documentation starts with the *profile_metadata*, the prefixes and the structure (as a Mermaid diagram and a table), followed by an overview table with the most important fields (`keyword`, `description`, `mapsTo`, `range`, `conformance` and `unit`) and one section per keyword with all its fields.
An inferred `propertyType` is marked as "(inferred)".
Table cells are written with inline HTML, so the documentation renders the same on GitHub and with MkDocs.

The HTML page shows all fields of all keywords in one wide table, which is convenient for reviewing a profile.
It has no external dependencies, so the structure is shown as a table only.
The Markdown documentation links to it, if it is generated at the same time.


### Documentation templates
The templates are empty documentation tables with one column per keyword, either as an Excel workbook ([generate_template()]) or as CSV files ([generate_csv_template()], `--csv`).
If the profile has a [structure](#structure), there is one table per node label (blank nodes and shared resources excluded), with the properties of the node as columns.
Properties of blank nodes are included as nested headers, e.g. `distribution.downloadURL`.
The nodes may be selected with the `nodes` argument (`--node`).

For CSV, there is one file per node, `<node label>.csv`, with a header row only.
The file stem tells [TableDoc] and `datadoc profile validate` which node a filled-in table documents.
Without a structure, the file is `data.csv`.

For Excel, mandatory columns are highlighted in bold with a red background and recommended columns with a yellow background.
Columns with `choices` get a dropdown.
For multivalued keywords (with `sep`) other values are also accepted, since a cell may combine several choices.
Each column header has a comment with the `usageNote` of its keyword.

Use the `fields` argument (`--field` on the command line) to show other fields, and `headers` (`--header`) to select the columns.

With `include_profile=True` (`--include-profile`), the sheets `profile_metadata`, `prefixes`, `keywords` and `structure` are added, such that the filled-in template can be read with `TableDoc.parse_excel()` without giving the profile.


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
| nested header             | `sh:node` with a shape for the nested resource                                               |

Keywords with `range=owl:Class` are left out, since their values are written as OWL restrictions.

If the profile has a [structure](#structure) and no target classes are given, one node shape `<iri>#<label>Shape` is created per node label, where `<iri>` is the `iri` of the profile.
The conformance is taken from the structure, and each relation to another node gets `sh:class` with the class of that node.
Relations to shared resources only get `sh:nodeKind sh:IRI`, since shared resources are documented elsewhere and their types may not be in the validated data.
Use `shared_classes=True` (`--shared-classes`) to require the class of the shared node as well.
Blank nodes with properties get a node shape that is referred to with `sh:node`.
A node shape targets the class of its node with `sh:targetClass`, unless several node labels have the same class.
It is then targeted via the relations to it, with `sh:targetObjectsOf` (or `sh:targetSubjectsOf` for keywords with `inverse`).
Shared resources get no node shapes, since they are documented elsewhere.

> [!NOTE]
> `sh:targetObjectsOf` targets all objects of a relation.
> If the same keyword relates a node to several node labels (e.g. `hasInput` to both *samples* and *instruments*), the node shapes of all of them apply to all the related resources.
> This would need SPARQL-based targets, which are not supported by SHACL Core.
> Please [create an issue] or contact the maintainers if this becomes a problem.

The documented resources of a class node are classes.
Since relations from classes with object and data properties are written as OWL restrictions, only the annotation properties of class nodes are checked.
Their node shape targets all subjects of `rdfs:subClassOf`, but only applies to subclasses (directly or indirectly) of the parent class of the node.
Missing recommended annotation properties are reported by a separate node shape `<iri>#<label>RecommendedShape` with `sh:severity sh:Warning`.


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


Appendix
--------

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


### Colour codes
Colour codes used in the graphical representation of structures.

| Resource type       | Emoji        | Dark HEX                                                               | Original HEX                                                           | Bright HEX                                                             |
|---------------------|--------------|------------------------------------------------------------------------|------------------------------------------------------------------------|------------------------------------------------------------------------|
| Class               | 🟡 `U+1F7E1` | <span class="colour-swatch" style="--swatch:#997A00"></span> `#997A00` | <span class="colour-swatch" style="--swatch:#E6B800"></span> `#E6B800` | <span class="colour-swatch" style="--swatch:#FFF2A8"></span> `#FFF2A8` |
| Individual          | 🟣 `U+1F7E3` | <span class="colour-swatch" style="--swatch:#634580"></span> `#634580` | <span class="colour-swatch" style="--swatch:#9467BD"></span> `#9467BD` | <span class="colour-swatch" style="--swatch:#E4D4F2"></span> `#E4D4F2` |
| Blank node          | ⚪ `U+26AA`  | <span class="colour-swatch" style="--swatch:#C0C0C0"></span> `#C0C0C0` | <span class="colour-swatch" style="--swatch:#F8F8F8"></span> `#F8F8F8` |                                                                        |
| Object property     | 🔵 `U+1F535` | <span class="colour-swatch" style="--swatch:#145078"></span> `#145078` | <span class="colour-swatch" style="--swatch:#1F77B4"></span> `#1F77B4` | <span class="colour-swatch" style="--swatch:#C5E3F6"></span> `#C5E3F6` |
| Data property       | 🟢 `U+1F7E2` | <span class="colour-swatch" style="--swatch:#1D6B1D"></span> `#1D6B1D` | <span class="colour-swatch" style="--swatch:#2CA02C"></span> `#2CA02C` | <span class="colour-swatch" style="--swatch:#C9EDC9"></span> `#C9EDC9` |
| Annotation property | 🟠 `U+1F7E0` | <span class="colour-swatch" style="--swatch:#A65300"></span> `#A65300` | <span class="colour-swatch" style="--swatch:#FF7F0E"></span> `#FF7F0E` | <span class="colour-swatch" style="--swatch:#FFE0BD"></span> `#FFE0BD` |
| Datatype            | 🔴 `U+1F534` | <span class="colour-swatch" style="--swatch:#701C1C"></span> `#701C1C` | <span class="colour-swatch" style="--swatch:#A52A2A"></span> `#A52A2A` | <span class="colour-swatch" style="--swatch:#F2CCCC"></span> `#F2CCCC` |


[bracket options]: documentation-tables.md#bracket-options
[Keyword]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Keyword
[measurement example]: profiles.md#measurement-example-figure
[Ontop]: https://ontop-vkg.org/
[prefixes]: #prefixes
[Profile.get_context()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.get_context
[Profile.validate()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.validate
[Profiles]: profiles.md
[t-field]: terminology.md#field
[t-keywords-table]: terminology.md#keywords-table
[t-profile]: terminology.md#profile
[tripper.Namespace]: ../api_reference/namespace.md#tripper.namespace.Namespace
[recognised datatype]: classdoc.md#recognised-datatypes
[rules for JSON-LD contexts]: classdoc.md#property-type-from-context
[create an issue]: https://github.com/EMMC-ASBL/tripper/issues
[generate_template()]: ../api_reference/datadoc/generate/excel.md#tripper.datadoc.generate.excel.generate_template
[generate_csv_template()]: ../api_reference/datadoc/generate/csv.md#tripper.datadoc.generate.csv.generate_csv_template
[TableDoc]: ../api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc
