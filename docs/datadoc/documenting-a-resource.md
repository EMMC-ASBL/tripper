Documenting a resource
======================
Tripper offers several ways to document resources, like datasets, samples, instruments and people.
All of them produce RDF that is stored in a triplestore.
They differ in who writes the documentation, how many resources are documented and how the meaning of the [*keywords*][t-keyword] is defined.


Which approach should I use?
----------------------------

| Approach                 | Use it when                                                                                                                                                                                       | Keywords defined by                                          |
|--------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------|
| [Documentation tables]   | You document many similar resources, like samples, measurements or datasets, in Excel or CSV, possibly by people who don't know RDF. The tables are validated and templates can be generated. | a [profile] (or, with limitations, a [JSON-LD context][Tables with a JSON-LD context]) |
| [Single-resource dicts]  | You document one resource at a time from a Python program, e.g. a script that registers the output of a simulation.                                                                              | the [default JSON-LD context] or a [custom JSON-LD context]  |
| [Multi-resource dicts]   | You document several related resources from a Python program in one go, with shared prefixes and context.                                                                                       | the [default JSON-LD context] or a [custom JSON-LD context]  |
| [YAML files]             | You keep the documentation of a few resources of different types, e.g. a project with its instruments and datasets, in a version-controlled text file.                                          | the [default JSON-LD context] or a [custom JSON-LD context]  |

For most users, documentation tables with a profile is the recommended approach.
Start with the [profile tutorial].


> [!WARNING]
> **Deprecated:** Selecting the keywords with a *theme* is deprecated.
> Use a profile instead, see the [migration guide].


Existing and abstract resources
-------------------------------
All approaches above can document both existing and abstract resources.

- **Existing resources** are things that exist, or have existed, like a specific sample, a measurement that has been performed or a dataset that has been produced.
  They are documented as individuals, identified by their IRI (`@id`) and with their class as `@type`.
  This is the common case.
- **Abstract resources** are things that do not exist (yet), like a general description of a task in a workflow or a type of dataset.
  They are documented as classes (`@type: owl:Class`), such that actual executions of the task can be documented as individuals of the class.
  See [Documenting abstract resources].

In a profile, a keyword whose values are classes has `range=owl:Class` (see the [profile reference]), and a class is shown as a yellow oval in the [structure].


[t-keyword]: terminology.md#keyword
[Documentation tables]: documentation-tables.md
[Single-resource dicts]: python-dicts.md#single-resource-dict
[Multi-resource dicts]: python-dicts.md#multi-resource-dict
[YAML files]: yaml-files.md
[Documenting abstract resources]: classdoc.md
[Tables with a JSON-LD context]: documentation-tables.md#tables-with-a-json-ld-context
[profile reference]: profile-reference.md#keywords
[structure]: profiles.md#structure
[profile]: profiles.md
[profile tutorial]: ../profile-tutorial.md
[default JSON-LD context]: https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tripper/context/0.3/context.json
[custom JSON-LD context]: custom-context.md
[migration guide]: migration.md
