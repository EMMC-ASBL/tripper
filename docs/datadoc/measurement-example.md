Measurement example
===================
Mermaid code for the [measurement example](profiles.md#measurement-example-figure):

```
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
