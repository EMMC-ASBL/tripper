Documenting abstract resources
==============================
Resources that do not exist are called *abstract resources*.
A typical example of an abstract resource is a procedure that has not been performed (yet), like a general description of a task in a workflow.

It is highly desirable to document such a resource as a class (i.e. in the TBox).
It is consistent with the physicalistic/nominalistic approach taken by major ontological frameworks for applied sciences and makes it easy to document actual executions of such a workflow task as an individual of this class.


Restrictions
------------
A relation from a class to another resource can't be stored as an ordinary triple, since a class is not an individual.
Tripper therefore stores such a relation as an [OWL restriction] on the class.
For example, assuming that `isParticipatedBy` is mapped to `ex:isParticipatedBy` in the context, the relation from `ex:MySimulation` to the class `ex:MyModel` above becomes

```turtle
ex:MySimulation rdfs:subClassOf [
    a owl:Restriction ;
    owl:onProperty ex:isParticipatedBy ;
    owl:someValuesFrom ex:MyModel ] .
```

which says that every individual of `ex:MySimulation` is participated by some individual of `ex:MyModel`.

### Restriction types
The following restriction types are supported:

| Restriction type | OWL representation                               | Meaning                                                         |
|------------------|--------------------------------------------------|-----------------------------------------------------------------|
| `some`           | `owl:someValuesFrom`                             | At least one value is an individual of the class (existential). |
| `only`           | `owl:allValuesFrom`                              | All values are individuals of the class (universal).            |
| `exactly <N>`    | `owl:qualifiedCardinality` with `owl:onClass`    | Exactly *N* values are individuals of the class.                |
| `min <N>`        | `owl:minQualifiedCardinality` with `owl:onClass` | At least *N* values are individuals of the class.               |
| `max <N>`        | `owl:maxQualifiedCardinality` with `owl:onClass` | At most *N* values are individuals of the class.                |
| `value`          | `owl:hasValue`                                   | The value is the given individual.                              |

where `<N>` is a non-negative integer.

### How the restriction type is chosen
Without a profile, [store()] chooses the restriction types with [infer_restriction_types()].
The rules depend on whether the documented resource is a class (it has `@type: owl:Class` or a `subClassOf` key) or an individual:

| Documented resource | Property type       | Value of the property | Result                        |
|---------------------|---------------------|-----------------------|-------------------------------|
| any                 | annotation property | any                   | ordinary triple               |
| any                 | object property     | class                 | restriction (default: `some`) |
| class               | object property     | individual            | `value` restriction           |
| class               | data property       | literal               | `value` restriction           |
| anything else       |                     |                       | ordinary triple               |

<a id="property-type-from-context"></a>
The property type is decided from the definition of the keyword in the JSON-LD context:

| Definition in the JSON-LD context | Property type       | Example                                                           |
|-----------------------------------|---------------------|-------------------------------------------------------------------|
| no `@type`, or a `@language`      | annotation property | `"title": {"@id": "dcterms:title", "@language": "en"}`            |
| `"@type": "@id"`                  | object property     | `"hasPart": {"@id": "emmo:hasPart", "@type": "@id"}`              |
| a datatype as `@type`             | data property       | `"temperature": {"@id": "ex:temperature", "@type": "xsd:double"}` |

The rules apply to each element of a list value.
A string value of an object property is taken as an IRI, and a string value of a data property as a literal, even if it looks like an IRI.
For a data property with `"@type": "@json"`, the whole value is one JSON literal.
A property that is not defined in the context only gives a restriction if its value is a class.

The properties `subClassOf`, `range` and `domain`, and keywords starting with `@`, never give restrictions.
Object properties with literal values or data properties with non-literal values will result in an error.

A value is recognised as a class if it is documented in place (as a dict with `@type: owl:Class` or `subClassOf`), or if it is a class known to the context.
Classes documented at the top level of the source passed to [store()] are added to the context before the restriction types are inferred.
Classes documented in other sources, like a previously parsed table, are not known unless they are added with [update_context()] (see [Multi-table workflows]).
If a class is not known, it is silently treated as an individual, i.e. a relation from a class gives a `value` restriction and a relation from an individual gives an ordinary triple.

<a id="recognised-datatypes"></a>
The following IRIs are recognised as datatypes:

- any IRI in the `xsd` namespace
- `rdf:JSON`, `rdf:HTML`
- `rdf:langString`, `rdf:dirLangString`, `rdf:XMLLiteral`, `rdf:PlainLiteral` (superseded by `xsd:string` and `rdf:langString`)
- `owl:real`, `owl:rational`
- `time:generalYear`, `time:generalMonth`, `time:generalDay`
- `geo:wktLiteral`, `geo:gmlLiteral`

### Choosing the restriction types explicitly
To use other restriction types than the inferred ones, pass a `restrictions` dict to [store()].
It maps class IRIs to dicts that map property IRIs to restriction types.
The key `"*"` applies to all classes.
For example, to require exactly one input dataset and one output dataset in the example above:

```python
store(
    ts,
    source,
    restrictions={
        "ex:MySimulation": {
            "isParticipatedBy": "some",
            "hasInput": "exactly 1",
            "hasOutput": "exactly 1",
        },
    },
)
```

The `restrictions` dict replaces the inferred restriction types for the whole source.
Relations that are not listed become ordinary triples.

> [!NOTE]
> A `restrictionType` key inside the documentation of a value is not supported.
> It is reported as an unknown keyword.

### With a profile
With a profile, the restriction types are not inferred.
A keyword with `range=owl:Class` relates a resource to a class with a restriction of the type given by its `restrictionType` field (default `some`).
See the [profile reference].


Example
-------
> [!WARNING]
> **Outdated:** This example is old and will be updated.
> It uses the keywords of the deprecated keywords module.
> With a profile, a keyword whose values are classes is described with `range=owl:Class` and `restrictionType` (see the [profile reference]), and the planned [structure] will describe classes as class nodes.

```python
{
    "@id": "ex:MySimulation",
    "@type": "owl:Class",
    "subClassOf": "PhysicsBasedSimulation",
    "prefLabel": "MySimulation",
    "elucidation": "A simulation using my physics-based materials models.",
    "isParticipatedBy": {
        "@id": "ex:MyModel",
        "@type": "owl:Class",  # gives an existential (some) restriction
    },
    "command": "mymodel infile.txt -o outfile.txt",  # Command to execute the model
    "workdir": ".",  # Relative path to working directory
    "environment": {
        "VAR1": "val1",
        "VAR2": "val2",
    },  # Environment variables (JSON-encoded)
    "install_command": "pip install git+ssh://git@github.com:MyProj/myrepo.git@master",
    "hasInput": [
        {
            "@id": "ex:MyInputDataset",
            "@type": "owl:Class",
            "subClassOf": ["dcat:Dataset", "emmo:Dataset"],
            "prefLabel": "MyInputDataset.",
            "elucidation": "My input dataset.",
            "distribution": {
                "accessURL": "file:./infile.txt",
                "accessService": {
                    "conformsTo": "https://github.com/SINTEF/dlite/",
                    "generator": "ex:inputplugin",  # for generating input
                },
            },
        }
    ],
    "hasOutput": [
        {
            "@id": "ex:MyOutputDataset",
            "@type": "owl:Class",
            "subClassOf": ["dcat:Dataset", "emmo:Dataset"],
            "prefLabel": "MyOutputDataset.",
            "elucidation": "My output dataset.",
            "distribution": {
                "accessURL": "file:./outfile.txt",
                "accessService": {
                    "conformsTo": "https://github.com/SINTEF/dlite/",
                    "parser": "ex:outputplugin",  # for parsing output
                    "generator": "ex:outputplugin",  # for storing output to external storage
                },
            },
        }
    ],
}
```

The relations of `ex:MySimulation` to `ex:MyModel`, `ex:MyInputDataset` and `ex:MyOutputDataset` become OWL restrictions, as described below.



[profile reference]: profile-reference.md#keywords
[structure]: profiles.md#structure
[OWL restriction]: https://www.w3.org/TR/owl2-syntax/#Class_Expressions
[store()]: ../api_reference/datadoc/dataset.md#tripper.datadoc.dataset.store
[infer_restriction_types()]: ../api_reference/datadoc/dataset.md#tripper.datadoc.dataset.infer_restriction_types
[update_context()]: ../api_reference/datadoc/dataset.md#tripper.datadoc.dataset.update_context
[Multi-table workflows]: documentation-tables.md#multi-table-workflows
