Terminology
===========
This page defines the terms used in the documentation of profiles and documentation tables.

- **bracket options**: Square brackets appended to a header, written as `[label?key1=value1&key2=value2]`.
  They override fields of the keyword for one documentation table only.
- **check**: A single test of a value, e.g. against `conformance`, `pattern`, `regex`, `choices` or `maxCount`.
- **convention**: A rule for how a semantic pattern is expressed in RDF.
- **dialect**: A named set of conventions.
- **documentation table**: A table that documents data or other resources.
  Each row describes one resource and each column one of its properties.
  It holds metadata, not the data itself.
- **field**: One attribute in the description of a keyword, such as `mapsTo` or `sep`.
  It is a column in the *keywords* table.
- **header**: The label of a column in a documentation table, e.g. `keyword`, `creator.name` or `keyword[sep=|]`.
  It refers to a keyword, or to a dotted path of keywords, and may have labels and bracket options.
- **keyword**: A term used to document resources, e.g. `creator` or `density`.
  It is described by a row in the *keywords* table, which tells how it maps to RDF and what values it accepts.
- **keywords table**: The table describing the keywords of a profile, one keyword per row.
- **label**: A string in brackets after a name in a header (e.g. `1` in `@type[1]` and `a` in `creator[a].name`).
  It makes headers unique and tells which nested headers belong to the same node.
- **nested header**: A header combining multiple keywords separated by dots. See [nested headers].
- **prefixes**: Prefix-namespace pairs used in the profile.
- **profile**: A single source of truth defining what is expected when documenting resources of various types.
  It consists of *profile_metadata*, *prefixes*, *keywords* and *structure*.
- **profile_metadata**: Metadata for the profile as key-value pairs.
- **semantic pattern**: Something we want to describe that recurs across data, e.g. a quantity with value and unit.
- **structure**: Defines the types of documented resources and how they relate to each other (not implemented yet).
- **validation**: The whole process of validating a profile, or a documentation table against a profile.
  It runs all checks and reports all problems together.


[nested headers]: documenting-a-resource.md#nested-headers
