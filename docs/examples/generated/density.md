# Density measurement profile

| Key | Value |
|---|---|
| iri | https://example.com/profiles/density |
| version | 0.1.0 |
| emmoVersion | registry |

## Prefixes

| Prefix | Namespace |
|---|---|
| kb | https://example.com/kb/ |
| dcterms | http://purl.org/dc/terms/ |
| emmo | https://w3id.org/emmo# |
| foaf | http://xmlns.com/foaf/0.1/ |

## Headers

All fields are also shown in [one table](density.html).

| header | description | mapsTo | range | conformance | unit |
|---|---|---|---|---|---|
| <a href="#header-hasparticipant"><code>hasParticipant</code></a> | A participant in a process. | <code>emmo:hasParticipant</code> |  | optional |  |
| <a href="#header-density"><code>density</code></a> | Mass per unit volume. | <code>emmo:hasProperty</code> | <code>emmo:Density</code> | optional | <code>kg/m3</code> |
| <a href="#header-std"><code>std</code></a> | Standard deviation. | <code>emmo:standardUncertainty</code> | <code>xsd:double</code> | optional |  |
| <a href="#header-creator"><code>creator</code></a> | An entity responsible for making the resource. | <code>dcterms:creator</code> | <code>foaf:Agent</code> | optional |  |
| <a href="#header-name"><code>name</code></a> | A name for some thing. | <code>foaf:name</code> | <code>xsd:string</code> | optional |  |

## Header details

<a id="header-hasparticipant"></a>

### `hasParticipant`

A participant in a process.

| Field | Value |
|---|---|
| usageNote | IRIs of the sample and the instruments of a measurement. |
| mapsTo | <code>emmo:hasParticipant</code> |
| propertyType | object (inferred) |
| conformance | optional |
| sep | <code>;</code> |

<a id="header-density"></a>

### `density`

Mass per unit volume.

| Field | Value |
|---|---|
| usageNote | Measured density in kg/m³. |
| mapsTo | <code>emmo:hasProperty</code> |
| range | <code>emmo:Density</code> |
| propertyType | object (inferred) |
| conformance | optional |
| unit | <code>kg/m3</code> |

<a id="header-std"></a>

### `std`

Standard deviation.

| Field | Value |
|---|---|
| usageNote | In the unit of the quantity it belongs to. |
| mapsTo | <code>emmo:standardUncertainty</code> |
| range | <code>xsd:double</code> |
| propertyType | data (inferred) |
| conformance | optional |

<a id="header-creator"></a>

### `creator`

An entity responsible for making the resource.

| Field | Value |
|---|---|
| mapsTo | <code>dcterms:creator</code> |
| range | <code>foaf:Agent</code> |
| propertyType | object (inferred) |
| conformance | optional |

<a id="header-name"></a>

### `name`

A name for some thing.

| Field | Value |
|---|---|
| mapsTo | <code>foaf:name</code> |
| range | <code>xsd:string</code> |
| propertyType | data (inferred) |
| conformance | optional |
