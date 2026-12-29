Python dicts
============
In the [tripper.datadoc] sub-package, resources are internally documented as [JSON-LD] documents, represented as Python dicts.
The API hides the complexities of JSON-LD behind simple interfaces.

The API supports two Python dict representations, one for documenting a single resource and one for documenting multiple resources.


Single-resource dict
--------------------
Below is a simple example of how to document a SEM image dataset as a Python dict:

```python
>>> dataset = {
...     "@id": "kb:image1",
...     "@type": "sem:SEMImage",
...     "creator": {
...         "name": "Sigurd Wenner",
...     },
...     "description": "Back-scattered SEM image of cement, polished with 1 um diamond compound.",
...     "distribution": {
...         "downloadURL": "https://github.com/EMMC-ASBL/tripper/raw/refs/heads/master/tests/input/77600-23-001_5kV_400x_m001.tif",
...         "mediaType": "https://www.iana.org/assignments/media-types/image/tiff"
...     }
... }

```

The keywords are defined in the [default JSON-LD context] and documented under [Predefined keywords].
To use your own keywords, see [Custom JSON-LD context].

This example uses two namespace prefixes not included in the [predefined prefixes].
We therefore have to define them explicitly

```python
>>> prefixes = {
...     "sem": "https://w3id.org/emmo/domain/sem/0.1#",
...     "kb": "http://example.com/kb/"
... }

```

!!! Warning

    Prefixes and keywords shares the same namespace and must therefore be distinct.

    This is a concequence of JSON-LD and cannot be changed by Tripper.
    A good rule of thumb is to write keywords out as full words and use short abberiviations (about 2-5 characters) for prefixes.


!!! note "Side note"

    This dict is actually a [JSON-LD] document with an implicit context.
    You can use [told()] to create a valid JSON-LD document from it.
    In addition to add a `@context` field, this function also adds some implicit `@type` declarations.

    ```python
    >>> import json
    >>> from tripper.datadoc import told
    >>> d = told(dataset, prefixes=prefixes)
    >>> print(json.dumps(d, indent=4))  # doctest: +SKIP
    ```

    ```json
    {
        "@context": "https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tripper/context/0.3/context.json",
        "@id": "http://example.com/kb/image1",
        "@type": "https://w3id.org/emmo/domain/sem/0.1#SEMImage",
        "creator": {
            "@type": [
                "http://xmlns.com/foaf/0.1/Agent",
                "https://w3id.org/emmo#EMMO_2480b72b_db8d_460f_9a5f_c2912f979046"
            ],
            "name": "Sigurd Wenner"
        },
        "description": "Back-scattered SEM image of cement, polished with 1 um diamond compound.",
        "distribution": {
            "@type": "http://www.w3.org/ns/dcat#Distribution",
            "downloadURL": "https://github.com/EMMC-ASBL/tripper/raw/refs/heads/master/tests/input/77600-23-001_5kV_400x_m001.tif",
            "mediaType": "https://www.iana.org/assignments/media-types/image/tiff"
        }
    }
    ```

You can use [store()] to save this documentation to a triplestore, with the prefixes defined above:

```python
>>> from tripper import Triplestore
>>> from tripper.datadoc import store
>>> ts = Triplestore(backend="rdflib")
>>> d = store(ts, dataset, prefixes=prefixes)

```

The returned `AttrDict` instance is an updated copy of `dataset` (casted to a dict subclass with attribute access).
It correspond to a valid JSON-LD document and is the same as returned by [told()].

You can use `ts.serialize()` to list the content of the triplestore (defaults to turtle):

```python
>>> print(ts.serialize())  # doctest: +SKIP
```

```turtle
@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix emmo: <https://w3id.org/emmo#> .
@prefix foaf: <http://xmlns.com/foaf/0.1/> .
@prefix kb: <http://example.com/kb/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix sem: <https://w3id.org/emmo/domain/sem/0.1#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

kb:image1 a sem:SEMImage ;
    dcterms:creator [ a foaf:Agent,
                emmo:EMMO_2480b72b_db8d_460f_9a5f_c2912f979046 ;
            foaf:name "Sigurd Wenner"^^xsd:string ] ;
    dcterms:description "Back-scattered SEM image of cement, polished with 1 um diamond compound."^^rdf:langString ;
    dcat:distribution [ a dcat:Distribution ;
            dcat:downloadURL "https://github.com/EMMC-ASBL/tripper/raw/refs/heads/master/tests/input/77600-23-001_5kV_400x_m001.tif"^^xsd:anyURI ;
            dcat:mediaType <https://www.iana.org/assignments/media-types/image/tiff> ] .

```

Note that the image implicitly has been declared to be an individual of the classes `dcat:Dataset` and `emmo:Dataset`.
This is because the `type` argument of [store()] defaults to "dataset".


Multi-resource dict
-------------------
It is also possible to document multiple resources as a Python dict.

!!! note

    Unlike the single-resource dict representation, the multi-resource dict representation is not valid (possible incomplete) JSON-LD.

The root of this dict representation accepts the following keywords:

- **domain**: **Deprecated:** Optional name of one of more domains to load keywords for.
  Defaults to "default".
- **keywordfile**: **Deprecated:** Optional YAML file with keyword definitions to parse.
  May also be an URI in which case it will be accessed via HTTP GET.
- **@context**: Optional user-defined context to be appended to the documentation of all resources.
- **base**: Base IRI against which to resolve relative IRIs.
- **prefixes**: A dict mapping namespace prefixes to their corresponding URLs.
- **<CLASS\>**: Class name followed by a list of valid [single-resource](#single-resource-dict) dicts for the specified class.
  The class name must be defined by the **domain**, in a **keywordfile** or in a custom **@context**.
  The "[default](legacy/keywords.md)" **domain** already include many common classes, like *[Resource]*, *[Dataset]*, *[Distribution]*, *[DataService]*, *[Agent]*...

See [YAML files] for how to save a multi-resource dict as YAML.


[Agent]: legacy/keywords.md#properties-on-agent
[Custom JSON-LD context]: custom-context.md
[DataService]: legacy/keywords.md#properties-on-dataservice
[Dataset]: legacy/keywords.md#properties-on-dataset
[default JSON-LD context]: https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tripper/context/0.3/context.json
[Distribution]: legacy/keywords.md#properties-on-distribution
[JSON-LD]: https://www.w3.org/TR/json-ld/
[Predefined keywords]: legacy/keywords.md
[predefined prefixes]: legacy/prefixes.md
[Resource]: legacy/keywords.md#properties-on-resource
[store()]: ../api_reference/datadoc/dataset.md#tripper.datadoc.dataset.store
[told()]: ../api_reference/datadoc/dataset.md#tripper.datadoc.dataset.told
[tripper.datadoc]: introduction.md
[YAML files]: yaml-files.md
