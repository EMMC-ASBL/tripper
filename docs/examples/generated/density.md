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

## Keywords

All fields are also shown in [one table](density.html).

| keyword | description | mapsTo | range | conformance | unit |
|---|---|---|---|---|---|
| <a href="#keyword-hasparticipant"><code>hasParticipant</code></a> | A participant in a process. | <code>emmo:hasParticipant</code> |  | optional |  |
| <a href="#keyword-density"><code>density</code></a> | Mass per unit volume. | <code>emmo:hasProperty</code> | <code>emmo:Density</code> | optional | <code>kg/m3</code> |
| <a href="#keyword-std"><code>std</code></a> | Standard deviation. | <code>emmo:standardUncertainty</code> | <code>xsd:double</code> | optional |  |
| <a href="#keyword-creator"><code>creator</code></a> | An entity responsible for making the resource. | <code>dcterms:creator</code> | <code>foaf:Agent</code> | optional |  |
| <a href="#keyword-name"><code>name</code></a> | A name for some thing. | <code>foaf:name</code> | <code>xsd:string</code> | optional |  |

## Keyword details

<a id="keyword-hasparticipant"></a>

### `hasParticipant`

A participant in a process.

| Field | Value |
|---|---|
| usageNote | IRIs of the sample and the instruments of a measurement. |
| mapsTo | <code>emmo:hasParticipant</code> |
| propertyType | object (inferred) |
| conformance | optional |
| sep | <code>;</code> |

<a id="keyword-density"></a>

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

<a id="keyword-std"></a>

### `std`

Standard deviation.

| Field | Value |
|---|---|
| usageNote | In the unit of the quantity it belongs to. |
| mapsTo | <code>emmo:standardUncertainty</code> |
| range | <code>xsd:double</code> |
| propertyType | data (inferred) |
| conformance | optional |

<a id="keyword-creator"></a>

### `creator`

An entity responsible for making the resource.

| Field | Value |
|---|---|
| mapsTo | <code>dcterms:creator</code> |
| range | <code>foaf:Agent</code> |
| propertyType | object (inferred) |
| conformance | optional |

<a id="keyword-name"></a>

### `name`

A name for some thing.

| Field | Value |
|---|---|
| mapsTo | <code>foaf:name</code> |
| range | <code>xsd:string</code> |
| propertyType | data (inferred) |
| conformance | optional |
