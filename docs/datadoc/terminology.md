Terminology
===========
<!-- markdownlint-disable MD033 -->
This page defines the terms used in the documentation of profiles and documentation tables.

- <a id="blank-node"></a>**blank node**: An unnamed resource.
  In a structure, it is written as `_:` followed by a name, e.g. `_:distribution`.
- <a id="bracket-label"></a>**bracket label**: A string in square brackets after a name in a header (e.g. `1` in `@type[1]` and `a` in `creator[a].name`).
  It makes headers unique and tells which nested headers belong to the same node.
  Not to be confused with a *node label*.
  See [bracket labels].
- <a id="bracket-options"></a>**bracket options**: Key-value pairs in square brackets appended to a header, written as `[label?key1=value1&key2=value2]`, where `label` is an optional *bracket label*.
  They override fields of the keyword for one documentation table only.
- <a id="check"></a>**check**: A single test of a value, e.g. against `conformance`, `pattern`, `regex`, `choices` or `maxCount`.
- <a id="conformance"></a>**conformance**: Whether a keyword is mandatory, recommended or optional.
  A missing value for a mandatory keyword is an error and for a recommended keyword a warning.
- <a id="convention"></a>**convention**: A rule for how a semantic pattern is expressed in RDF.
- <a id="dialect"></a>**dialect**: A named list of conventions.
- <a id="documentation-table"></a>**documentation table**: A table that documents data or other resources.
  Each row describes one resource and each column one of its properties.
  It holds metadata, not the data itself.
  See [documentation tables].
- <a id="documentation-template"></a>**documentation template**: An empty documentation table generated from a profile, to be filled in.
- <a id="field"></a>**field**: One attribute in the description of a keyword, such as `mapsTo` or `sep`.
  It is a column in the *keywords table*.
- <a id="header"></a>**header**: The name of a column in a documentation table, e.g. `title`, `creator.name` or `title[sep=|]`.
  It refers to a keyword, or to a dotted path of keywords, and may have bracket labels and bracket options.
- <a id="keyword"></a>**keyword**: A term used to document resources, e.g. `creator` or `density`.
  It is described by a row in the *keywords table*, which tells how it maps to RDF and what values it accepts.
- <a id="keywords-table"></a>**keywords table**: The table describing the keywords of a profile, one keyword per row.
- <a id="nested-header"></a>**nested header**: A header combining several keywords separated by dots, e.g. `distribution.downloadURL`.
  See [nested headers].
- <a id="node-label"></a>**node label**: The name of a node in the structure, e.g. `measurements`.
  It is also the name of the documentation table that documents the resources of the node.
- <a id="prefixes"></a>**prefixes**: Prefix-namespace pairs used in the profile.
- <a id="profile"></a>**profile**: A single source of truth defining what is expected when documenting resources of various types.
  It consists of *profile_metadata*, *prefixes*, *keywords* and *structure*.
- <a id="profile-metadata"></a>**profile_metadata**: Metadata for the profile as key-value pairs.
- <a id="semantic-pattern"></a>**semantic pattern**: Something we want to describe that recurs across data, e.g. a quantity with value and unit.
- <a id="shared-resource"></a>**shared resource**: A resource in the structure that is documented outside the current scope, like a standard or an instrument.
  It is referred to, but not documented again.
- <a id="structure"></a>**structure**: Defines the types of documented resources and how they relate to each other (not implemented yet).
- <a id="validation"></a>**validation**: The whole process of validating a profile, or a documentation table against a profile.
  It runs all checks and reports all problems together.



[bracket labels]: documentation-tables.md#bracket-labels
[nested headers]: documentation-tables.md#nested-headers
[documentation tables]: documentation-tables.md#documentation-tables
