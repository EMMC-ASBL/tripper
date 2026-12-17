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
| emmo | https://w3id.org/emmo# |

## Headers

All fields are also shown in [one table](density.html).

| header | description | mapsTo | range | conformance | unit |
|---|---|---|---|---|---|
| <a href="#header-hasparticipant"><code>hasParticipant</code></a> | A participant in a process. | <code>emmo:hasParticipant</code> |  | optional |  |
| <a href="#header-density"><code>density</code></a> | Mass per unit volume. | <code>emmo:hasProperty</code> | <code>emmo:Density</code> | optional | <code>kg/m3</code> |
| <a href="#header-std"><code>std</code></a> | Standard deviation. | <code>emmo:standardUncertainty</code> | <code>xsd:double</code> | optional |  |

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
