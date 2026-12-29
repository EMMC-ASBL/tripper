Migrating to profiles
=====================
> [!NOTE]
> Profiles replace and deprecate the keywords module, keyword YAML files and themes (see [issue #606]).
> The deprecated features will be removed in a future release.

This guide shows how to move documentation tables from a theme, a keyword YAML file or a JSON-LD context to a [*profile*][t-profile].

The meaning of the keywords can also be given by a JSON-LD context instead of a profile.
A JSON-LD context is more limited than a profile (see [Tables with a JSON-LD context]), so moving from a context is optional.
If only a JSON-LD context is provided, a corresponding minimal profile is created and used internally.
Selecting the keywords with a *theme* is deprecated.


What changes
------------

| Before                                                               | With a profile                                                                      |
|----------------------------------------------------------------------|-------------------------------------------------------------------------------------|
| A theme, e.g. `theme="ddoc:datadoc"`                                 | A profile, e.g. `profile="myprofile.xlsx"`                                          |
| Keywords in a keyword YAML file or a JSON-LD context                 | The [*keywords table*][t-keywords-table] of the profile                             |
| Prefixes in a keyword YAML file or a JSON-LD context                 | The *prefixes* table of the profile                                                 |
| `get_keywords()`, `get_context(theme=...)`                           | [Profile.load()] and [Profile.get_context()]                                        |
| `TableDoc(..., theme=..., keywords=..., context=...)`                | `TableDoc(..., profile=...)`                                                        |
| `TableDoc.parse_csv(..., context=...)`, `TableDoc.parse_excel(...)` | `TableDoc.parse_csv(..., profile=...)`, `TableDoc.parse_excel(..., profile=...)`    |
| `datadoc add --theme ...`, `--keywords ...` or `--context ...`       | `datadoc add --profile ...`                                                         |
| `update_context()` between tables ([multi-table workflows])          | Not needed, since `range=owl:Class` tells which values are classes                  |
| The [predefined keywords] page, `keywords --list-themes`             | Documentation generated with `datadoc profile doc`                                  |

A profile only describes the keywords that you use.
Hence, you don't need to convert a whole theme, only the keywords that appear as headers in your documentation tables.


Converting keyword definitions
------------------------------

### From a keyword YAML file
Each keyword under `resources.<Class>.keywords` becomes a row in the keywords table:

| Keyword YAML                                                 | Field in the keywords table                                   |
|--------------------------------------------------------------|---------------------------------------------------------------|
| the name of the keyword                                      | `keyword`                                                     |
| `iri`                                                        | `mapsTo`                                                      |
| `type: owl:ObjectProperty`, `owl:DatatypeProperty` or `owl:AnnotationProperty` | `propertyType`: "object", "data" or "annotation" |
| `range`                                                      | `range`                                                       |
| `datatype`                                                   | `range`                                                       |
| `inverse`                                                    | `inverse`                                                     |
| `unit`                                                       | `unit`                                                        |
| `conformance`                                                | `conformance`                                                 |
| `description`, `usageNote`, `default`                        | `description`, `usageNote`, `default`                         |
| `subPropertyOf`, `inverseOf`, `domain`                       | No counterpart. They belong in the ontology.                  |

The `prefixes` become rows in the *prefixes* table.

The `resources` (the types of resources and which keywords they have) will be described by the [structure], which is not implemented yet.
Until then, the documented types can be given as the `default` or `choices` of the `@type` keyword, which are also used as target classes for the generated SHACL shapes.

A theme may be based on another theme (`basedOn`).
A profile cannot extend another profile, so copy the keywords that you need.

For example, the keyword

```yaml
resources:
  Dataset:
    iri: dcat:Dataset
    keywords:
      releaseDate:
        iri: dcterms:issued
        datatype: xsd:date
        conformance: recommended
        description: Date of formal issuance of the resource.
```

becomes the row

| keyword     | mapsTo         | range    | conformance | description                              |
|-------------|----------------|----------|-------------|------------------------------------------|
| releaseDate | dcterms:issued | xsd:date | recommended | Date of formal issuance of the resource. |


### From a JSON-LD context
Each term in the context becomes a row in the keywords table:

| JSON-LD context                   | Field in the keywords table                         |
|-----------------------------------|-----------------------------------------------------|
| the term name                     | `keyword`                                           |
| `"@id"` or a plain IRI value      | `mapsTo`                                            |
| `"@type": "@id"`                  | an object property (the default without a `range`) |
| `"@type"` with a datatype         | `range`, e.g. `xsd:integer`                         |
| `"@reverse"`                      | `mapsTo` with `inverse=true`                        |
| `"@language": "en"`               | `range=@en`                                         |
| a prefix, like `"ex": "http://example.com/"` | a row in the *prefixes* table            |

For example, the terms

```json
"batchNumber": {"@id": "myonto:batchNumber", "@type": "xsd:integer"},
"fromBatch": {"@id": "myonto:fromBatch", "@type": "@id"}
```

become the rows

| keyword     | mapsTo             | range       |
|-------------|--------------------|-------------|
| batchNumber | myonto:batchNumber | xsd:integer |
| fromBatch   | myonto:fromBatch   |             |

A command that generates an initial profile from a JSON-LD context is planned.


Step by step
------------
1. **Collect the headers.**
   List the headers used in your documentation tables.
   These are the keywords that the profile must describe.
2. **Create the profile.**
   Create the *prefixes* and *keywords* tables, and optionally *profile_metadata*, as CSV files or as sheets in an Excel workbook (see the [profile tutorial]).
   Convert the keyword definitions as described above.
3. **Add what the profile can do more.**
   E.g. `unit` for quantities, `sep` for multivalued cells, checks like `pattern` and `choices`, and `range=owl:Class` for keywords whose values are classes.
4. **Validate.**
   Run `datadoc profile validate myprofile/ mytable.csv` and fix the reported problems.
5. **Replace the theme or context with the profile.**
   Use `profile=` in Python or `--profile` on the command line, as shown in [What changes](#what-changes).
6. **Compare the RDF.**
   Generate RDF with the old and the new setup and compare them.
   Check in particular the `@type`s, since a theme adds implicit types (e.g. `dcat:Dataset`), while a profile only adds the types given in the table and the ranges of nested resources.


Python dicts and YAML files
---------------------------
[Python dicts] and [YAML files] still use a JSON-LD context.
To use the keywords of a profile, generate its context with `datadoc profile context` and give it as `@context` (see [Custom JSON-LD context]).
Note that the processing of cell values of the profile, like units and checks, is not applied in this case.



[issue #606]: https://github.com/EMMC-ASBL/tripper/issues/606
[t-profile]: terminology.md#profile
[t-keywords-table]: terminology.md#keywords-table
[Profile.load()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.load
[Profile.get_context()]: ../api_reference/datadoc/profile.md#tripper.datadoc.profile.Profile.get_context
[multi-table workflows]: documentation-tables.md#multi-table-workflows
[predefined keywords]: legacy/keywords.md
[structure]: profiles.md#structure
[profile tutorial]: ../profile-tutorial.md
[Python dicts]: python-dicts.md
[YAML files]: yaml-files.md
[Custom JSON-LD context]: custom-context.md
[Tables with a JSON-LD context]: documentation-tables.md#tables-with-a-json-ld-context
