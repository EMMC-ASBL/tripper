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

## Keywords

All fields are also shown in [one table](density.html).

| keyword | description | mapsTo | range | conformance | unit |
|---|---|---|---|---|---|
| <a href="#keyword-hasparticipant"><code>hasParticipant</code></a> | A participant in a process. | <code>emmo:hasParticipant</code> | <code>emmo:Participant</code> | optional |  |
| <a href="#keyword-density"><code>density</code></a> | Mass per unit volume. | <code>emmo:hasProperty</code> | <code>emmo:Density</code> | optional | <code>kg/m3</code> |
| <a href="#keyword-std"><code>std</code></a> | Standard deviation. | <code>emmo:standardUncertainty</code> | <code>xsd:double</code> | optional |  |

## Keyword details

<a id="keyword-hasparticipant"></a>

### `hasParticipant`

A participant in a process.

| Field | Value |
|---|---|
| usageNote | IRIs of the sample and the instruments of a measurement. |
| mapsTo | <code>emmo:hasParticipant</code> |
| range | <code>emmo:Participant</code> |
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
