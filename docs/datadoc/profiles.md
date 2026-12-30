Profiles
========
<!-- markdownlint-disable MD007 MD033 -->

> _This page describes the concepts behind profiles. The details are given in the [profile reference]._
> _For a hands-on introduction, see the [profile tutorial] (with the command-line tool) and the [profile Python tutorial]._
> _The terms used on this page are defined in the [Terminology](terminology.md)._

A [*profile*][t-profile] is a single source of truth defining what is expected when documenting resources of various types.
It specifies the [*keywords*][t-keyword] used to document the resources, including their mapping to RDF and accepted values, and the structure of the produced RDF documentation.

Profiles enable [*validation*][t-validation], by checking that required annotations or properties are present and that values are valid for each relation.


<a id="workflow-figure"></a>
![Working with a profile](../figs/profile-workflow.svg)
_**Workflow figure**: A typical workflow, where a profile is used to (1) generate an Excel template for documentation tables, (2) validate the filled-out tables and (3) populate a knowledge graph from them with [TableDoc]._


> [!NOTE]
> **Profiles replace keywords and themes.**
> Profiles replace and deprecate the keywords module and the use of *theme* to select mappings (see [issue #606]).
> The [migration guide] shows how to move to profiles.


Profile parts
-------------
A profile has four parts:

- **[profile_metadata]**: Metadata about the profile as key-value pairs, like its IRI, title and version.
  It is typically used for catalogue entries.
  It also selects the [*dialect*][t-dialect] used when generating RDF (see [Conventions and dialects](#conventions-and-dialects)).
- **[prefixes]**: Prefix-namespace pairs used in the profile and in documentation tables, like `emmo: https://w3id.org/emmo#`.
  Options may enable *label lookup*, such that terms can be referred to by their labels, like `emmo:Density`, instead of their real IRIs.
- **[keywords]**: The keywords used to document the resources, described in the [*keywords table*][t-keywords-table] with one row per keyword.
  The columns are the [*fields*][t-field] of a keyword, which tell how it maps to RDF and which values it accepts.
  The [*headers*][t-header] of a documentation table refer to the keywords.
- **[structure]**: The types of resources that should be documented and how they relate to each other.

The first three parts are described in detail in the [profile reference].


Structure
---------
The [*structure*][t-structure] defines the different types of resources that should be documented and how they relate to each other.
It also includes [*conformance*][t-conformance], i.e. whether the relations (properties) are mandatory, recommended or optional.
So while *keywords* tell what a keyword means and which values it accepts, the *structure* tells which keywords are expected for each type of resource.

The structure is optional.
Without a structure, the conformance is given with the `conformance` field of the keywords, and all keywords may be used in all documentation tables.

> [!NOTE]
> A prototype of a graphical [structure editor] is available (see [issue #622]).
> It reads and writes structures as Mermaid diagrams, tables and JSON.
> The prototype [profile editor] edits all parts of a profile, including the structure, and checks them as you edit.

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
> These [*node labels*][t-node-label] are the names of the documentation tables that document the resources of the node.

The **nodes** in a structure graph may have the following types (see also the [colour codes]):

- **Individuals** (🟣purple boxes) of a class, e.g. `emmo:Measurement`.
  The box has the class IRI as label with data/annotation properties as bullet points below, e.g. `title` for `emmo:Substance`.
- **Classes** (🟡yellow ovals). The oval has the IRI of the parent class as label and annotation properties as bullet points below.
- **Blank nodes** (⚪gray boxes) are unnamed resources.
  They may be empty, or, like *individuals*, have the class IRI as label with data/annotation properties as bullet points below.
  In the example above, the value of `technique` is a blank node of a subclass of `chameo:CharacterisationTechnique`.

A resource may be [*shared*][t-shared-resource], which means that it is documented outside the current scope.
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

**Use of the structure**

- **Validation**: Each documentation table is checked against the node with the same node label (see [Validation](#validation)).
  Its resources get the class given by the `a` row and must have the expected properties.
  The related resources must be documented in the tables of the related nodes, or be of the expected class.
- **SHACL**: Each node label gives a node shape, and each relation a property shape with `sh:class` (and `sh:node` for blank nodes).
  Relations to shared resources only require an IRI by default, since their types may not be in the validated data.
  If several node labels have the same class (e.g. both input and output substances), they cannot all target the class with `sh:targetClass`, and must instead be targeted via their relations (`sh:targetObjectsOf`).
- **Documentation templates**: One template table per node label (blank nodes and shared resources excluded), named by the node label and with the keywords of that node as headers.
  It is an Excel sheet or a CSV file `<node label>.csv`.
  Blank nodes are included as [nested headers][nested headers] in the table of the node referring to them, e.g. `distribution.downloadURL` in the *datasets* table.
- **Documentation**: The structure is shown as a Mermaid diagram.

The table and JSON representations of the structure are described in the [profile reference](profile-reference.md#structure).


Conventions and dialects
------------------------
> [!NOTE]
> Conventions and dialects are not implemented yet (see [issue #619]).
> Today, tripper has a single built-in dialect, `emmo`, with one convention, the EMMO quantity convention.

The same knowledge can often be expressed in RDF in several ways.
A [*semantic pattern*][t-semantic-pattern] is something that recurs across data, like a quantity with a value and a unit, or a process with input and output.
A [*convention*][t-convention] is a rule for how a semantic pattern is expressed in RDF, and a *dialect* is a named list of conventions.

There are two kinds of conventions:

- **Representation conventions** decide *how* a semantic pattern is expressed.
  For example, the EMMO quantity convention writes a density as `emmo:hasProperty [a emmo:Density ; emmo:dataValue ... ; emmo:hasMeasurementUnit ...]`, while a QUDT quantity convention would use `qudt:QuantityValue` with `qudt:numericValue` and `qudt:unit`.
  A dialect has at most one representation convention per semantic pattern.
- **Supplementary conventions** add triples on top of the representation, such that the same data is *also* documented according to another vocabulary.
  For example, a PROV-O convention could add the following triples to the example in the [profile tutorial]:

    ```turtle
    kb:measurement a prov:Activity ;
        prov:used kb:beer , kb:hydrometer .
    ```

A profile selects its dialect with the `dialect` key in *profile_metadata*.
This is the only place where a profile refers to conventions.
Conventions and dialects are reusable: several profiles may use the same dialect, and several dialects may include the same convention.
Hence, data documented according to EMMO can also be made interoperable with services that expect DCAT or PROV-O, just by selecting a dialect with the corresponding conventions.

Like profiles, conventions and dialects will be referred to by a name, a file path, a URL or an IRI.


Representing a profile
----------------------
In Python, profiles are represented by [Profile] objects, with the attributes `profile_metadata`, `prefixes`, `keywords` and `structure` (a [Structure] object, or None).

Profiles can be saved to and loaded from the following formats:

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

The [Profile.load()] and [Profile.save()] methods read and write all three formats.
A profile can be converted between them with `datadoc profile convert` (see [datadoc]).


Creating a profile
------------------
A profile is typically written by hand as CSV files or as an Excel workbook, starting from the documentation tables that it should describe.
The [profile tutorial] shows how.

If you already have keywords defined in a JSON-LD context or in a keywords YAML file, see the [migration guide].


Generating RDF
--------------
A [documentation table] is converted to RDF by passing the profile to [TableDoc]:

```python
td = TableDoc.parse_excel("boxes.xlsx", profile="wooden_box.json")
td.save(ts)
```

If the workbook has a `keywords` sheet, the profile is read from the workbook and `profile` can be left out.

The conversion goes via JSON-LD:

1. The profile generates a JSON-LD context ([Profile.get_context()]) with the prefixes and one term per keyword.
   The term name is the `keyword` field.
2. Each row of the table is converted to a nested JSON-LD dict ([Profile.table_to_dicts()]).
   All cells are processed and checked as described in [Processing of cell values], and all problems in the table are reported together (see [Validation](#validation)).
3. The dicts are stored with [store()], with restrictions from [Profile.get_restrictions()].

Some details:

- **Quantities**: A keyword with a `unit` gives an anonymous instance of the quantity class (the `range`), with the numerical value and the unit.
  How the value and unit are represented depends on the EMMO version selected with `emmoVersion` in [profile_metadata].
  Dimensionless quantities get the unit `emmo:UnitOne` and, without a range, the type `emmo:ISQDimensionlessQuantity`.
  Nested headers, like `density.std`, add properties to the quantity node.
- **Labels**: Terms may be referred to by their labels, like `emmo:hasProperty` or `emmo:Length`, if their prefix has label lookup (see [prefixes]).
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


Validation
----------
Validation checks a profile, and documentation tables against a profile.
All problems are collected and reported together, such that they can be fixed in one go.

**Validating a profile**

[Profile.validate()] and `datadoc profile validate PROFILE` check that:

- the fields have valid values, e.g. `conformance`, `propertyType`, `restrictionType`, `maxCount`, language tags, `pattern`, `regex` and `iri` templates;
- the fields are consistent, e.g. that a `unit` is not combined with a datatype as `range` and that `range=owl:Class` is not used for data properties;
- the prefixes used in `mapsTo`, `range`, `unit` and in the IRIs of *profile_metadata* are defined;
- the `default` values pass the checks of their keywords;
- `emmoVersion` is valid;
- the units are known and match the `range`, and labels in `mapsTo` and `range` can be resolved.
  This may load EMMO and the ontologies of prefixes with label lookup, and can be turned off with `check_units=False` (`--no-units`).

An invalid profile raises a `ProfileError` listing all problems.

**Validating documentation tables**

A documentation table is validated when it is converted to RDF, before anything is written to the triplestore.
It can also be validated alone with `datadoc profile validate PROFILE TABLE...`.
Each cell is processed as described in [Processing of cell values].
The following problems are reported:

| Problem                                                                                         | Severity |
|-------------------------------------------------------------------------------------------------|----------|
| A header that is not described in the profile (or in a user context), or that has no `mapsTo`   | error    |
| A missing value for a mandatory keyword                                                         | error    |
| A missing value for a recommended keyword                                                       | warning  |
| A value that cannot be converted, or that violates `pattern`, `regex`, `choices` or `maxCount`  | error    |
| An unknown unit, or a label that cannot be resolved                                             | error    |
| A nested header of a quantity (e.g. `density.std`) without exactly one value for the quantity   | error    |
| A row without `@id`, or with several values for `@id`                                           | error    |

Each problem is reported with the row, the header and the value, and a hint on how to fix it where possible.
In Python, the problems are collected in a `ValidationReport` passed to [Profile.table_to_dicts()].
Without a report, errors raise a `ValidationError` and warnings are emitted as `ValidationWarning`.
On the command line, the exit status is non-zero if there are errors.

With a [structure](#structure), each documentation table is also checked against the node with the same [node label][t-node-label] as the file stem (CSV) or the sheet name (Excel).
The node may also be given explicitly, with the `node` argument of [TableDoc] and [Profile.table_to_dicts()] or `--node` on the command line.
Use `node=False` (`--no-node`) to not check a table against a node.
When a table is checked against a node,

- the conformance of the properties in the structure overrides the `conformance` field of the keywords (but not bracket options),
- keywords that the node doesn't list are optional (except `@id`), i.e. the `conformance` field of the keywords only applies to tables that are not checked against a node,
- missing values for mandatory (recommended) properties of blank nodes give errors (warnings), if the blank node has a value,
- the class of the node (and of blank nodes) is added to the `@type` of the documented resources, and
- the resources of a class node are documented as classes, i.e. `owl:Class` is added to their `@type` and the parent class of the node to their `rdfs:subClassOf`.

Headers that are not properties of the node are accepted.

The relations between the tables are checked with [Profile.check_relations()].
The resources related to another node must be documented in the table of that node (the `@id` of a row), or be of the class of the node in a given triplestore.
Relations to shared resources are not checked, since they are documented elsewhere.
`datadoc profile validate PROFILE TABLE...` checks the relations between the given tables.
For Excel files without `--sheet`, all sheets named after a node are validated, e.g. a filled-in template generated with `datadoc profile template`.


Generating artifacts
--------------------
The `tripper.datadoc.generate` subpackage generates the following from a profile.
They are also available with the `datadoc profile` command (see [datadoc]).

| Function              | Command                    | Output                                       |
|-----------------------|----------------------------|----------------------------------------------|
| [generate_markdown()] | `datadoc profile doc`      | Markdown documentation                       |
| [generate_html()]     | `datadoc profile doc`      | Standalone HTML page                         |
| [generate_template()] | `datadoc profile template` | Excel templates for documentation tables     |
| [generate_csv_template()] | `datadoc profile template --csv` | CSV templates for documentation tables |
| [generate_shacl()]    | `datadoc profile shacl`    | SHACL shapes                                 |
| [generate_context()]  | `datadoc profile context`  | JSON-LD context                              |
| [generate_r2rml()]    | `datadoc profile r2rml`    | R2RML mapping                                |

The artifacts are described in detail under [generated artifacts] in the profile reference.


Publishing profiles
-------------------
- A profile can be published in any of the formats (Excel, CSV, JSON) described under [Representing a profile].
- A published profile version should never change.
  Its IRI and version IRI are given in *profile_metadata*.
- A profile can be loaded from a file path, a URL or a CURIE.
  For a CURIE the caller must provide the prefix, since the prefixes of the profile are not known before it is loaded.
- Profiles loaded from a URL are cached, so they also work offline.


[colour codes]: profile-reference.md#colour-codes
[datadoc]: ../tools/datadoc.md
[documentation table]: documentation-tables.md
[generate_csv_template()]: ../api_reference/datadoc/generate/csv.md#tripper.datadoc.generate.csv.generate_csv_template
[generate_context()]: ../api_reference/datadoc/generate/context.md#tripper.datadoc.generate.context.generate_context
[generate_html()]: ../api_reference/datadoc/generate/html.md#tripper.datadoc.generate.html.generate_html
[generate_markdown()]: ../api_reference/datadoc/generate/markdown.md#tripper.datadoc.generate.markdown.generate_markdown
[generate_r2rml()]: ../api_reference/datadoc/generate/r2rml.md#tripper.datadoc.generate.r2rml.generate_r2rml
[generate_shacl()]: ../api_reference/datadoc/generate/shacl.md#tripper.datadoc.generate.shacl.generate_shacl
[generate_template()]: ../api_reference/datadoc/generate/excel.md#tripper.datadoc.generate.excel.generate_template
[generated artifacts]: profile-reference.md#generated-artifacts
[issue #606]: https://github.com/EMMC-ASBL/tripper/issues/606
[issue #619]: https://github.com/EMMC-ASBL/tripper/issues/619
[keywords]: profile-reference.md#keywords
[mermaid code]: measurement-example.md
[migration guide]: migration.md
[nested headers]: documentation-tables.md#nested-headers
[prefixes]: profile-reference.md#prefixes
[Processing of cell values]: profile-reference.md#processing-of-cell-values
[Profile]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile
[profile Python tutorial]: ../profile-python-tutorial.md
[profile reference]: profile-reference.md
[profile tutorial]: ../profile-tutorial.md
[Profile.check_relations()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.check_relations
[Profile.get_context()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.get_context
[Profile.get_restrictions()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.get_restrictions
[Profile.load()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.load
[Profile.save()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.save
[Profile.table_to_dicts()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.table_to_dicts
[Profile.validate()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.validate
[profile_metadata]: profile-reference.md#profile-metadata
[Representing a profile]: #representing-a-profile
[store()]: ../api_reference/datadoc/dataset.md#tripper.datadoc.dataset.store
[Structure]: ../api_reference/datadoc/structure.md#tripper.datadoc.structure.Structure
[structure editor]: ../structure-editor/index.html
[profile editor]: ../profile-editor/index.html
[issue #622]: https://github.com/EMMC-ASBL/tripper/issues/622
[t-conformance]: terminology.md#conformance
[t-convention]: terminology.md#convention
[t-dialect]: terminology.md#dialect
[t-field]: terminology.md#field
[t-header]: terminology.md#header
[t-keyword]: terminology.md#keyword
[t-keywords-table]: terminology.md#keywords-table
[t-node-label]: terminology.md#node-label
[t-profile]: terminology.md#profile
[t-semantic-pattern]: terminology.md#semantic-pattern
[t-shared-resource]: terminology.md#shared-resource
[t-structure]: terminology.md#structure
[t-validation]: terminology.md#validation
[TableDoc]: ../api_reference/datadoc/tabledoc.md#tripper.datadoc.tabledoc.TableDoc
