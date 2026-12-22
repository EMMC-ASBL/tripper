# Wooden box profile

Example profile from issue #606.

| Key | Value |
|---|---|
| iri | ex:wooden_box |
| versionIri | ex:wooden_box/0.2.0 |
| version | 0.2.0 |
| emmoVersion | registry |

## Prefixes

| Prefix | Namespace |
|---|---|
| ex | https://example.com/profiles/ |
| kb | https://example.com/kb/ |
| onto | https://example.com/onto# |
| dcat | http://www.w3.org/ns/dcat# |
| dcterms | http://purl.org/dc/terms/ |
| emmo | https://w3id.org/emmo# |
| foaf | http://xmlns.com/foaf/0.1/ |
| skos | http://www.w3.org/2004/02/skos/core# |
| avail | http://data.europa.eu/r5r/availability/ |

## Keywords

All fields are also shown in [one table](wooden_box.html).

| keyword | description | mapsTo | range | conformance | unit |
|---|---|---|---|---|---|
| <a href="#keyword-at-id"><code>@id</code></a> | IRI of the documented resource. |  |  | mandatory |  |
| <a href="#keyword-at-type"><code>@type</code></a> | Class of the documented resource. |  |  | recommended |  |
| <a href="#keyword-keyword"><code>keyword</code></a> | A keyword or tag describing a resource. | <code>dcat:keyword</code> | <code>@en</code> | optional |  |
| <a href="#keyword-length"><code>length</code></a> | Extent of a spatial dimension. | <code>emmo:hasProperty</code> | <code>emmo:Length</code> | mandatory | <code>m</code> |
| <a href="#keyword-creator"><code>creator</code></a> | An entity responsible for making the resource. | <code>dcterms:creator</code> | <code>foaf:Agent</code> | optional |  |
| <a href="#keyword-name"><code>name</code></a> |  | <code>foaf:name</code> | <code>xsd:string</code> | optional |  |
| <a href="#keyword-creator-name"><code>creator.name</code></a> |  | <code>foaf:name</code> | <code>xsd:string</code> | mandatory |  |
| <a href="#keyword-orcid"><code>orcid</code></a> |  | <code>dcterms:identifier</code> |  | optional |  |
| <a href="#keyword-availability"><code>availability</code></a> |  | <code>dcat:availability</code> | <code>skos:Concept</code> | optional |  |

## Keyword details

<a id="keyword-at-id"></a>

### `@id`

IRI of the documented resource.

| Field | Value |
|---|---|
| conformance | mandatory |

<a id="keyword-at-type"></a>

### `@type`

Class of the documented resource.

| Field | Value |
|---|---|
| conformance | recommended |

<a id="keyword-keyword"></a>

### `keyword`

A keyword or tag describing a resource.

| Field | Value |
|---|---|
| mapsTo | <code>dcat:keyword</code> |
| range | <code>@en</code> |
| propertyType | data (inferred) |
| conformance | optional |
| sep | <code>;</code> |

<a id="keyword-length"></a>

### `length`

Extent of a spatial dimension.

| Field | Value |
|---|---|
| usageNote | Measured length in metre. |
| mapsTo | <code>emmo:hasProperty</code> |
| range | <code>emmo:Length</code> |
| propertyType | object (inferred) |
| conformance | mandatory |
| unit | <code>m</code> |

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

| Field | Value |
|---|---|
| mapsTo | <code>foaf:name</code> |
| range | <code>xsd:string</code> |
| propertyType | data (inferred) |
| conformance | optional |

<a id="keyword-creator-name"></a>

### `creator.name`

| Field | Value |
|---|---|
| mapsTo | <code>foaf:name</code> |
| range | <code>xsd:string</code> |
| propertyType | data (inferred) |
| conformance | mandatory |

<a id="keyword-orcid"></a>

### `orcid`

| Field | Value |
|---|---|
| mapsTo | <code>dcterms:identifier</code> |
| propertyType | object (inferred) |
| conformance | optional |
| pattern | <code>https://orcid.org/####-####-####-###[0-9X]</code> |
| iri | <code>https://orcid.org/{}</code> |

<a id="keyword-availability"></a>

### `availability`

| Field | Value |
|---|---|
| mapsTo | <code>dcat:availability</code> |
| range | <code>skos:Concept</code> |
| propertyType | object (inferred) |
| conformance | optional |
| maxCount | 1 |
| default | <code>avail:STABLE</code> |
| choices | <code>avail:STABLE</code>, <code>avail:EXPERIMENTAL</code> |
