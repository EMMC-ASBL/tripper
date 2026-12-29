Data documentation
==================
<!-- markdownlint-disable MD007 -->


Introduction
------------
The [tripper.datadoc] sub-package documents data and other resources, like datasets, instruments, samples and people, as RDF in a triplestore.
All resources are uniquely identified by their IRI.

The documentation is consistent with the [DCAT vocabulary], and can at the same time be extended with additional semantic meaning provided by other ontologies, like [EMMO].
It is also easy to relate the datasets to other types of resources, like people, instruments and samples.

The [tripper.datadoc] sub-package supports all four levels of data documentation:

- **Cataloguing**: Storing and accessing documentation of resources based on their IRI and data properties.
  (Addressed FAIR aspects: *findability* and *accessibility*).
- **Structural documentation**: The structure of a dataset, e.g. provided via [DLite] data models.
  (Addressed FAIR aspects: *interoperability*).
- **Contextual documentation**: Relations between resources, i.e. *linked data*. Enables contextual search.
  (Addressed FAIR aspects: *findability* and *reusability*).
- **Semantic documentation**: Describe what the resource *is* using ontologies. In combination with structural documentation, maps the properties of a data model to ontological concepts.
  (Addressed FAIR aspects: *findability*, *interoperability* and *reusability*).

What to document about each type of resource, and how the resources relate to each other, is described by a [*profile*][t-profile].
The figure below shows the [*structure*][t-structure] of a profile for a measurement workflow.
A sample is the input to a workflow session with one or more measurements.
Each measurement outputs a dataset, which is part of the results of the session and is available via a distribution.

```mermaid
---
config:
  theme: base
  themeCSS: ".indv .nodeLabel, .indv .nodeLabel p {color: #ffffff !important;}"
  themeVariables:
    edgeLabelBackground: white
  darkMode: false
---
flowchart TB
  projects[foaf:Project<br>- title]
  contacts[foaf:Person<br>- name<br>- email]
  sessions[emmo:Workflow<br>- date<br>- description*]
  samples[emmo:Sample<br>- title<br>- location*<br>- description*]
  _:composition[emmo:Composition]
  measurements[emmo:Measurement<br>- date]
  _:technique[ ]
  Techniques([chameo:CharacterisationTechnique<br>- elucidation])
  instruments[emmo:MeasuringInstrument<br>- title]
  researchers[foaf:Person<br>- name]
  results[dcat:Dataset<br>- title<br>- releaseDate<br>- description*]
  datasets[dcat:Dataset<br>- title<br>- releaseDate]
  _:distribution[dcat:Distribution<br>- downloadURL<br>- mediaType*]
  organisations[foaf:Organization<br>- name]
  licenses[dcterms:LicenseDocument]

  sessions --wasAssociatedWith--> projects
  projects --contactPoint--> contacts
  sessions --hasInput--> samples
  sessions --hasOutput--> results
  samples -.hasComposition.-> _:composition
  measurements --isTaskOf--> sessions
  measurements --hasInput--> samples
  measurements --technique--> _:technique
  _:technique --a--> Techniques
  measurements --hasOperator--> researchers
  measurements -.hasInterpreter.-> instruments
  measurements --hasOutput--> datasets
  datasets --isDatumOf--> results
  datasets --distribution--> _:distribution
  datasets --creator--> researchers
  datasets -.rightsHolder.-> organisations
  datasets --license--> licenses

classDef cls fill:#E6B800,stroke:#997a00
classDef indv fill:#9467bd,stroke:#6f3e6b,color:#ffffff
classDef bnode fill:#f8f8f8,stroke:#c0c0c0
classDef sharedIndv fill:#E4D4F2,stroke:#9467bd

class Techniques cls
class sessions,samples,measurements,results,datasets indv
class _:composition,_:technique,_:distribution bnode
class projects,contacts,instruments,researchers,organisations,licenses sharedIndv
```
_**Measurement workflow**: The structure of a profile for documenting a measurement workflow (inspired by [PhysMetDoc])._
_Dark purple boxes are resources documented in [documentation tables], pale purple boxes are [*shared resources*][t-shared-resource] documented elsewhere, gray boxes are [*blank nodes*][t-blank-node] and the yellow oval is a class._
_Dotted arrows and properties marked with `*` are recommended, the others are mandatory._
_See [Structure] for details._


Where to start
--------------
- **New users**: Follow the [profile tutorial], which documents a measurement with a [*documentation table*][t-documentation-table] and a [*profile*][t-profile].
- **Choosing an approach**: [Documenting a resource] compares documentation tables, Python dicts and YAML files, and tells when to use which.
- **Concepts**: [Profiles] explains what a profile is and how it is used, and the [Terminology] defines the terms.
- **Existing users of keywords and themes**: The [migration guide] shows how to move to profiles.



[tripper.datadoc]: ../api_reference/datadoc/dataset.md
[DCAT vocabulary]: https://www.w3.org/TR/vocab-dcat-3/
[EMMO]: https://github.com/emmo-repo/EMMO
[DLite]: https://github.com/SINTEF/dlite
[profile tutorial]: ../profile-tutorial.md
[documentation tables]: documentation-tables.md
[t-documentation-table]: terminology.md#documentation-table
[t-profile]: terminology.md#profile
[t-structure]: terminology.md#structure
[t-shared-resource]: terminology.md#shared-resource
[t-blank-node]: terminology.md#blank-node
[Structure]: profiles.md#structure
[PhysMetDoc]: https://github.com/SINTEF/PhysMetDoc
[Documenting a resource]: documenting-a-resource.md
[Profiles]: profiles.md
[Terminology]: terminology.md
[migration guide]: migration.md
