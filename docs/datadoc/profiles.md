Profiles
========
<!-- markdownlint-disable MD007 MD033 -->

> _This page describes the concepts behind profiles._
> _For a hands-on introduction, see the [profile tutorial] (with the command-line tool) and the [profile Python tutorial]._
> _The terms used on this page are defined in the [Terminology](terminology.md)._

A *profile* is a single source of truth defining what is expected when documenting resources of various types. It specifies the keywords used to document the resources, including mapping to RDF, the structure of the produced RDF documentation and accepted values.

Profiles enable validation, by checking that required annotations or properties are present and that values are valid for each relation.


<a id="workflow-figure"></a>
![Working with a profile](../figs/profile-workflow.svg)
_**Workflow figure**: A typical workflow, where a profile is used to (1) generate an Excel template for documentation tables, (2) validate the filled-out tables and (3) populate a knowledge graph from them with [TableDoc]._


> [!NOTE]
> **Profiles replace keywords and themes.**
> Profiles replace and deprecate the keywords module and the use of *theme* to select mappings (see [issue #606]).


Profile parts
-------------
A profile has four parts:

- **[profile_metadata]**: Profile metadata as key-value pairs.
- **[prefixes]**: Prefixes used in the specification of *keywords* and the *structure*. Given as prefix-namespace pairs, with optional *options* for e.g. label lookup.
- **[keywords]**: Defines the keywords used to document the resources. Typically represented as a table where each row defines a keyword.
- **[structure]**: Defines the different types of resources that should be documented and how they relate to each other. Typically represented graphically or as a table.

### Profile metadata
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
| dialect     | Name of the dialect.                                                                                                     | the built-in dialect |
| emmoVersion | The EMMO version the produced RDF should be valid for: "registry" (the EMMO version of the unit registry), "triplestore" (the EMMO version loaded into the triplestore) or an explicit version like "1.0.3". | "registry" |
| lookup      | Whether to look up vocabularies and ontologies, e.g. for a default `propertyType` or `description`. Not implemented yet. | false                |

### Prefixes
The prefixes map prefixes to namespaces. They allow writing IRIs in compact form, like `emmo:Atom` instead of `https://w3id.org/emmo#Atom`.

In Python *prefixes* are represented as a dict mapping prefix strings to [tripper.Namespace] objects.

It can also be represented as a table with the following four columns:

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

### Keywords
Defines the keywords used to document the resources. When the resource is documented as a table, the keywords correspond to the column headers.

In Python, *keywords* are represented as a sequence of [Keyword] objects that have the *fields* listed in the table below as attributes.

The *keywords* can also be represented as a table where each row defines a keyword.
Such a table has one row per keyword.
The columns are the *fields* of a keyword.
A row does not need to specify all fields.

| Field           | Description                                                                                                                                | Default  |
|-----------------|--------------------------------------------------------------------------------------------------------------------------------------------|----------|
| keyword         | The keyword described by this row, without bracket options.                                                                                |          |
| description     | Description of the property that the keyword represents. Typically copied from the ontology or vocabulary we map to.                       |          |
| usageNote       | A note about how this keyword is intended to be used in the current context.                                                               |          |
| example         | Example value(s) for this keyword.                                                                                                         |          |
| mapsTo          | IRI of the property that this keyword maps to. Corresponds to `@id` in JSON-LD.                                                            |          |
| range           | What the cell value is (see [Range](#range)). If not given, the value is an IRI.                                                           |          |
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
- For a **localised string**: an @-sign followed by the language code, e.g. `@en`.
- If **`unit`** is given: the quantity class, e.g. `emmo:Length`.
  The value becomes a quantity node with the numerical value and the unit.
  The datatype of the numerical value is given by the quantity convention (`xsd:double` for EMMO).

<a id="property-type"></a>
**propertyType**

If `propertyType` is not given, it defaults to "data" if `range` is a language tag, a datatype in the XSD namespace, `rdfs:Literal` or one of `rdf:langString`, `rdf:HTML`, `rdf:JSON` and `rdf:XMLLiteral`.
Otherwise it is "object".
Set `propertyType` to "data" if `range` is another datatype (e.g. `geo:wktLiteral`), since tripper cannot recognise it without an ontology lookup.
Annotation properties must always be marked explicitly.

It is an error to give a `unit` together with a datatype or language tag as range, or to combine `range=owl:Class` with `propertyType=data`.


### Structure
The *structure* defines the different types of resources that should be documented and how they relate to each other.
It also includes *conformance*, i.e. whether the relations (properties) are mandatory, recommended or optional.
So while *keywords* tell what a keyword means and which values it accepts, the *structure* tells which keywords are expected for each type of resource.

> [!NOTE]
> The structure is not implemented yet (see [issue #621]).
> Until then, the conformance is given with the `conformance` field of the keywords.
>
> A graphical [structure editor] is planned.
> It reads and writes structures as Mermaid diagrams, tables and JSON.

The structure may be represented as a graph with different types of resources as nodes and the relations as directed edges.

<a id="measurement-example-figure"></a>
```mermaid
---
config:
  theme: base
  themeCSS: ".indv .nodeLabel, .indv .nodeLabel p {color: #ffffff !important;}"
  themeVariables:
    edgeLabelBackground: white
  darkMode: false
---
flowchart LR
  measurements[emmo:Measurement<br>- date]
  substances[emmo:Substance<br>- title]
  datasets[emmo:Dataset<br>- title<br>- releaseDate]
  Techniques([chameo:CharacterisationTechnique<br>- elucidation])
  _:technique[ ]
  _:distribution[dcat:Distribution<br>- downloadURL<br>- accessURL*<br>- mediaType]

  measurements --hasInput--> substances
  measurements --hasOutput--> datasets
  measurements -.technique.-> _:technique
  datasets --distribution--> _:distribution
  _:technique --a--> Techniques

classDef cls fill:#E6B800,stroke:#997a00
classDef indv fill:#9467bd,stroke:#6f3e6b,color:#ffffff
classDef bnode fill:#f8f8f8,stroke:#c0c0c0
classDef sharedIndv fill:#E4D4F2,stroke:#9467bd

class Techniques cls
class measurements,datasets indv
class _:technique,_:distribution bnode
class substances sharedIndv
```
_**Measurement example figure**: A measurement with a substance as input and a dataset as output, where the dataset has a distribution.
The measurement is performed using a specialised characterisation technique._

> [!IMPORTANT]
> The underlying [mermaid code] for the graph labels the non-blank nodes (e.g. "measurements", "substances", "datasets" and "Techniques" in the above figure).
> These labels are the names of the documentation tables that document the resources of the node.

The **nodes** in a structure graph may have the following types:

- **Individuals** (🟣purple boxes) of a class, e.g. `emmo:Measurement`.
  The box has the class IRI as label with data/annotation properties as bullet points below, e.g. `title` for `emmo:Substance`.
- **Classes** (🟡yellow ovals). The oval has the IRI of the parent class as label and annotation properties as bullet points below.
- **Blank nodes** (⚪gray boxes) are unnamed resources.
  They may be empty, or, like *individuals*, have the class IRI as label with data/annotation properties as bullet points below.
  In the example above, the value of `technique` is a blank node of a subclass of `chameo:CharacterisationTechnique`.

A resource may be *shared*, which means that it is documented outside the current scope.
Such resources are referred to, but not documented again.
In the graph representation, this is marked by drawing the node in a paler colour (like the instances of `emmo:Substance` in the above graph).

The **edges** in a structure graph represent *object properties*.

*Conformance* may be specified for all properties, and overrides the `conformance` field of the keyword (but not bracket options).
In the graph representation the *conformance* is specified as follows:

| Conformance | Object properties               | Data/annotation properties      |
|-------------|---------------------------------|---------------------------------|
| mandatory   | solid arrow                     | written normally                |
| recommended | dotted arrow                    | with a final `*`                |
| optional    | not shown (or with a final `?`) | not shown (or with a final `?`) |


**Table representation**

The *structure* may also be represented as an N-Triples-like table with four columns:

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

The [measurement example] above is represented as:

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



**JSON representation**

In JSON, the structure is a list of objects with the keys `subject`, `predicate` and `object`, and the options as additional keys.
The `object` key is left out for data and annotation properties.
The [measurement example] above is represented as:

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

**Use of the structure**

- **Validation**: Each documentation table is checked against the node with the same label.
  Its resources must be of the class given by the `a` row (or a subclass, for class nodes), have the expected properties, and the related resources must be documented in the tables of the related nodes, or be of the expected class.
- **SHACL**: Each label gives a node shape, and each relation a property shape with `sh:class` (and `sh:node` for blank nodes).
  If several labels have the same class (e.g. both input and output substances), they cannot all target the class with `sh:targetClass`, and must instead be targeted via their relations (`sh:targetObjectsOf`).
- **Documentation templates**: One template table per label (blank nodes and shared resources excluded), named by the label and with the keywords of that node as headers.
  Blank nodes are included as [nested headers] in the table of the node referring to them, e.g. `distribution.downloadURL` in the *datasets* table.
- **Documentation**: The structure is shown as a Mermaid diagram.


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


Representing a profile
----------------------
In Python are profiles represented by [Profile] objects, with attributes for each of the four parts.

Profile can be saved to and loaded from the following formats:

- **Excel**: A workbook with the sheets `profile_metadata`, `prefixes`, `keywords` and `structure`.
  Only the `keywords` sheet is required.
  Other sheets in the workbook (e.g. documentation tables) are ignored by the profile.
- **CSV**: A directory with the files `profile_metadata.csv`, `prefixes.csv`, `keywords.csv` and `structure.csv`.
  Only `keywords.csv` is required.
  Other CSV files in the directory (e.g. documentation tables) are ignored by the profile.
  CSV files are easy to review in pull requests and are rendered as tables on GitHub.
  See [docs/examples/density/](../examples/density/keywords.csv) for an example.
- **JSON**: A single JSON document with the keys `profile_metadata`, `prefixes`, `keywords` and `structure`.
  This is the format used for publishing profiles (see [Publishing profiles](#publishing-profiles)).

The *structure* sheet, file and key are not implemented yet (see [Structure]).

The [Profile.load()] and [Profile.save()] methods read and write all three formats.
A profile can be converted between them with `datadoc profile convert` (see [datadoc]).


Creating a profile
------------------
A profile is typically authored by hand as CSV or Excel tables.

However, if you have a JSON-LD context that maps the the relevant keywords to IRIs, you can generate an initial stub for your profile with

```
datadoc profile create --format=csv context.jsonld myprofile/
```


Generating artifacts
--------------------
The `tripper.datadoc.generate` subpackage generates the following from a profile.
They are also available with the `datadoc profile` command (see [datadoc]).

| Function              | Command                    | Output                                       |
|-----------------------|----------------------------|----------------------------------------------|
| [generate_markdown()] | `datadoc profile doc`      | Markdown documentation                       |
| [generate_html()]     | `datadoc profile doc`      | Standalone HTML page                         |
| [generate_template()] | `datadoc profile template` | Excel/CSV templates for documentation tables |
| [generate_shacl()]    | `datadoc profile shacl`    | SHACL shapes                                 |
| [generate_context()]  | `datadoc profile context`  | JSON-LD context                              |
| [generate_r2rml()]    | `datadoc profile r2rml`    | R2RML mapping                                |


### Documentation
The Markdown documentation starts with the *profile_metadata* and the prefixes, followed by an overview table with the most important fields (`keyword`, `description`, `mapsTo`, `range`, `conformance` and `unit`) and one section per keyword with all its fields.
An inferred `propertyType` is marked as "(inferred)".
Table cells are written with inline HTML, so the documentation renders the same on GitHub and with MkDocs.

The HTML page shows all fields of all keywords in one wide table, which is convenient for reviewing a profile.
The Markdown documentation links to it, if it is generated at the same time.


### Documentation templates
The templates are empty documentation tables with one column per keyword.

For Excel, mandatory columns are highlighted in bold with a red background and recommended columns with a yellow background.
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
| nested header             | `sh:node` with a shape for the nested resource                                               |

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
- A profile can be published in any of the formats (Excel, CSV, JSON) described under [Representing a profile].
- A published profile version should never change.
  Its IRI and version IRI are given in *profile_metadata*.
- A profile can be loaded from a file path, a URL or a CURIE.
  For a CURIE the caller must provide the prefix, since the prefixes of the profile are not known before it is loaded.
- Profiles loaded from a URL are cached, so they also work offline.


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





[profile_metadata]: #profile-metadata
[prefixes]: #prefixes
[keywords]: #keywords
[structure]: #structure
[measurement example]: #measurement-example-figure
[Representing a profile]: #representing-a-profile
[mermaid code]: measurement-example.md
[Profile]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile
[profile tutorial]: ../profile-tutorial.md
[profile Python tutorial]: ../profile-python-tutorial.md
[bracket options]: documenting-a-resource.md#bracket-options
[Nested headers]: documenting-a-resource.md#nested-headers
[TableDoc]: ../api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc
[tripper.Namespace]: ../api_reference/namespace.md#tripper.namespace.Namespace
[Keyword]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Keyword
[Profile.load()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.load
[Profile.save()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.save
[Profile.validate()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.validate
[Profile.get_context()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.get_context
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
[structure editor]: https://github.com/EMMC-ASBL/tripper/issues/622
