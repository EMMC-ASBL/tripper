<!-- markdownlint-disable MD007 -->

Profile tutorial — documenting a measurement
============================================

![Measuring the density of a beer with a hydrometer](figs/beer-density.svg)

This tutorial shows step by step how to describe the keywords used in your documentation tables with a [*profile*][t-profile], and how to use the profile with the [datadoc] command-line tool to check the tables, generate RDF from them and generate documentation, Excel templates, SHACL shapes, JSON-LD contexts and R2RML mappings.
The concepts behind profiles are explained in the [user guide for profiles].
The [profile Python tutorial] shows how to do the same from Python.

> [!NOTE]
> **Profiles replace keywords and themes.**
> Profiles replace and deprecate the keywords module and the use of *theme* to select mappings (see [issue #606]).


Step 1: Start with your documentation table
-------------------------------------------
A [*documentation table*][t-documentation-table] documents data or other resources.
Each row describes one resource and each column one of its properties.

As an example, assume that you have measured the density of a beer with a hydrometer, and documented the measurement with the following table (also available as the CSV file [measurement.csv]):

| @id            | @type                    | hasParticipant         | density | density.std |
|----------------|--------------------------|------------------------|---------|-------------|
| kb:beer        | emmo:Liquid              |                        | 1052    | 5           |
| kb:hydrometer  | emmo:MeasuringInstrument |                        |         |             |
| kb:measurement | emmo:Measurement         | kb:beer; kb:hydrometer |         |             |

To keep the example short, this table documents a substance, an instrument and a measurement together.
Normally, it would be split into one table per type of resource (see [this note][one table per node]).

The column names in the first row (`@id`, `@type`, `hasParticipant`, ...) are the [*headers*][t-header].
We want the table to produce the following RDF:

```turtle
kb:beer a emmo:Liquid ;
    emmo:hasProperty [
        a emmo:Density ;
        emmo:dataValue "1052"^^xsd:double ;
        emmo:standardUncertainty "5"^^xsd:double ;
        emmo:hasMeasurementUnit emmo:KilogramPerCubicMetre
    ] .

kb:hydrometer a emmo:MeasuringInstrument .

kb:measurement a emmo:Measurement ;
    emmo:hasParticipant kb:beer , kb:hydrometer .
```

The example shows some key concepts:

- The `hasParticipant` cell of the measurement holds two values, which are split.
- The two measurement participants (beer and hydrometer) are documented on their own rows.
- The density is in units of kg/m³ (see the [keywords table]).
- The dotted header `density.std` gives the standard deviation of the density.
  It is added to the same node as the density value, and is given in the same unit as the density.
- For convenience, EMMO terms may be written with their label, e.g. `emmo:hasProperty` instead of `emmo:EMMO_e1097637_70d2_4895_973f_2396f04fa204`.

To get there, tripper needs to know what each header means.
This is what a profile describes.
Each header refers to a [*keyword*][t-keyword] in the profile.
A header may also be a dotted path of keywords, like `density.std`, and have bracket options, like `density[unit=g/cm3]`.


Step 2: Describe the keywords
-----------------------------
Create a [*keywords table*][t-keywords-table] with one row per keyword.
The columns are the [*fields*][t-field] of a keyword.
You only need to fill in the fields that you need:

| keyword        | description                 | mapsTo                   | range        | propertyType | unit  | sep |
|----------------|-----------------------------|--------------------------|--------------|--------------|-------|-----|
| hasParticipant | A participant in a process. | emmo:hasParticipant      |              | object       |       | ;   |
| density        | Mass per unit volume.       | emmo:hasProperty         | emmo:Density |              | kg/m3 |     |
| std            | Standard deviation.         | emmo:standardUncertainty | xsd:double   |              |       |     |

Some things to note:

- `@id` and `@type` are predefined and need no row.
  Add a row for them only to set fields like `conformance` or `default`.
- `mapsTo` is the RDF property that the keyword maps to.
- `range` says what the cell value is:
    - `xsd:double` means a floating point literal.
    - `emmo:Density` means that the value is a density (which is a physical quantity).
- `propertyType=object` says that the value of `hasParticipant` is an IRI, like `kb:beer`.
  It is needed since `hasParticipant` has no range.
  A keyword without `range` and `propertyType` is taken as an annotation property with a literal value (a warning reminds you of this).
- The `unit` specifies that the density value is in units of kg/m³.
  Without it, the documentation table would need two columns with dotted headers, `hasProperty[1].dataValue` and `hasProperty[1].hasMeasurementUnit`, and keywords describing `hasProperty`, `dataValue` and `hasMeasurementUnit`.
- `std` has no unit, since it can be used for any quantity, like `density.std` or `temperature.std`.
  Its value is in the unit of the quantity it belongs to.
- `sep` says that a `hasParticipant` cell can hold several values separated by `;`.

All fields are described in the [fields of a keyword] table in the user guide for profiles.


Step 3: Add prefixes and metadata
---------------------------------
The prefixes used in the documentation and keywords tables, like `kb:` and `emmo:`
must be defined in a [*prefixes*][t-prefixes] table:

| prefix | namespace               | options                           | comment                        |
|--------|-------------------------|-----------------------------------|--------------------------------|
| kb     | https://example.com/kb/ |                                   | Our knowledge base.            |
| emmo   | https://w3id.org/emmo#  | label_annotations=true&check=true | Used for quantities and units. |

The prefixes `rdf`, `rdfs`, `owl` and `xsd` are always known.

The `options` column is optional.
It is used to e.g. enable *label lookup* such that terms can be written with their labels, like `emmo:Density`.
The options are arguments to [tripper.Namespace], written as `key=value` pairs separated by `&`.

The `comment` column is optional and is only for humans.

Finally, a [*profile_metadata*][t-profile-metadata] table holds metadata for the profile as key-value pairs.
It has no header row, just one key and one value in each row:

|             |                                      |
|-------------|--------------------------------------|
| iri         | https://example.com/profiles/density |
| title       | Density measurement profile          |
| version     | 0.1.0                                |
| emmoVersion | registry                             |

A full list and explanation of the known keys can be found in the [profile metadata] section of the user guide.

The three tables can be stored in two ways:

- **Excel**: Put the tables in sheets named `profile_metadata`, `prefixes` and `keywords`.
  Sheets with your documentation tables may follow in the same workbook.
- **CSV**: Put the tables in the files `profile_metadata.csv`, `prefixes.csv` and `keywords.csv` in a directory.
  CSV files are easy to review in pull requests and are rendered as tables on GitHub.
  The profile of this tutorial is available in the [docs/examples/density/] directory.

> [!NOTE]
> **Documentation tables can be stored together with the profile.**
> An Excel workbook with a profile may have additional sheets with one or more documentation tables.
> Likewise, the directory with the CSV files of a profile may contain additional CSV files with documentation tables.
> The profile only reads the sheets or files `profile_metadata`, `prefixes` and `keywords`, and ignores the rest.


Step 4: Validate the profile and the documentation table
--------------------------------------------------------
The [datadoc] command-line tool has a `profile` subcommand for working with profiles.
In the following, we assume that the profile is stored as CSV files in the directory `density/` and the documentation table in the file `measurement.csv`, as in [docs/examples/].

Validate the profile and, optionally, documentation tables against it:

```console
$ datadoc profile validate density/ measurement.csv
Profile density/: ok
Table measurement.csv: ok
```

The profile is checked first, including that the units are known, that they match the range and that labels like `emmo:Density` can be resolved.
Then each documentation table is checked against the profile.
All problems are listed, and the exit status is non-zero if there are errors.
For example, a table with a misspelled density, an unknown EMMO class and a participant without a prefix gives:

```console
$ datadoc profile validate density/ errors.csv
Profile density/: ok
errors.csv: error: row 2, header 'density': invalid value: could not convert string to float: Literal('heavy', datatype='http://www.w3.org/2001/XMLSchema#double') (value: 'heavy')
errors.csv: error: row 3, header '@type': unknown EMMO term (value: 'emmo:Hydrometer')
errors.csv: error: row 4, header 'hasParticipant': value is neither an IRI nor a CURIE (value: 'beer')
ValidationError: documentation tables have errors
```

Terms are looked up in a local cache of the ontology.
If a term was added to EMMO after the cache was created, the error message tells which cache file to remove.


Step 5: Generate RDF
--------------------
Populate a triplestore from a documentation table and dump the result to a turtle file:

```console
$ datadoc add --profile density/ measurement.csv --dump measurement.ttl
```

The generated file [measurement.ttl] now contains the RDF shown in step 1, with EMMO terms written with their real IRIs, e.g. `emmo:EMMO_ae2d1a96_bfa1_409a_a7d2_03d69e8a125a` for `emmo:hasParticipant`.
The table is validated against the profile before anything is added to the triplestore.

For an Excel workbook with the sheets `profile_metadata`, `prefixes` and `keywords`, `--profile` can be left out.
Use the `--backend` and `--triplestore` options of [datadoc] to add the RDF to a persistent triplestore instead of an in-memory store.

Some things to note about the generated RDF:

- The quantity node for `density` follows the EMMO version given by `emmoVersion` in *profile_metadata*.
  With `emmoVersion` set to "triplestore", the version of EMMO loaded into the triplestore is used.
- Bracket labels tell which nested headers belong to the same resource, e.g. `density[a]` and `density[a].std`.
- A keyword with `range=owl:Class` relates the resource to a class with an OWL restriction (see `restrictionType`), unless it is an annotation property.


Step 6: Generate documentation and other artefacts
--------------------------------------------------
A profile is a single source of truth from which several things can be generated:

```console
$ datadoc profile doc density/                        # density.md and density.html
$ datadoc profile template density/ -o measurement.xlsx
$ datadoc profile shacl density/ -o shapes.ttl
$ datadoc profile context density/ -o context.json
$ datadoc profile r2rml density/ --table=measurement -o mapping.ttl
$ datadoc profile convert density/ density.xlsx
$ datadoc profile convert density/ density.json
```

The generated files are available in [docs/examples/generated/]:

- `doc` generates Markdown documentation of the keywords ([density.md]), with an overview table and one section for each keyword, and a standalone HTML page with all fields in one wide table ([density.html]).
- `template` generates an empty documentation table in Excel ([measurement.xlsx]), with dropdowns for keywords with `choices`, comments with the `usageNote` of each keyword and highlighted mandatory keywords.
  This is where the users see the documentation, while they fill in data.
- `shacl` generates SHACL shapes for validating the produced RDF ([shapes.ttl]).
- `context` generates a JSON-LD context for documentation tables ([context.json]).
- `r2rml` generates an R2RML mapping for a SQL table with the same columns as a documentation table, e.g. for virtualisation with Ontop ([mapping.ttl]).
- `convert` converts a profile between Excel, JSON and CSV ([density.xlsx], [density.json]).
  Profiles are typically authored in Excel or CSV and published as JSON.

See the [user guide for profiles] for details about what is generated.



[user guide for profiles]: datadoc/profiles.md
[issue #606]: https://github.com/EMMC-ASBL/tripper/issues/606
[measurement.csv]: examples/measurement.csv
[docs/examples/density/]: https://github.com/EMMC-ASBL/tripper/tree/master/docs/examples/density
[tripper.Namespace]: api_reference/namespace.md#tripper.namespace.Namespace
[datadoc]: tools/datadoc.md
[keywords table]: #step-2-describe-the-keywords
[fields of a keyword]: datadoc/profile-reference.md#keywords
[profile metadata]: datadoc/profile-reference.md#profile-metadata
[profile Python tutorial]: profile-python-tutorial.md
[docs/examples/]: https://github.com/EMMC-ASBL/tripper/tree/master/docs/examples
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
[t-profile]: datadoc/terminology.md#profile
[t-documentation-table]: datadoc/terminology.md#documentation-table
[t-header]: datadoc/terminology.md#header
[t-keyword]: datadoc/terminology.md#keyword
[t-keywords-table]: datadoc/terminology.md#keywords-table
[t-field]: datadoc/terminology.md#field
[t-prefixes]: datadoc/terminology.md#prefixes
[t-profile-metadata]: datadoc/terminology.md#profile-metadata
[one table per node]: datadoc/documentation-tables.md#one-table-per-node
