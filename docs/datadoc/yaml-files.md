YAML files
==========
A [YAML] file documents several resources of different types as a [multi-resource dict].
See [semdata.yaml] for an example.

The [save_datadoc()] function saves the resources documented in a YAML file to a triplestore.
Saving [semdata.yaml] to a triplestore can e.g. be done with

```python
>>> from tripper import Triplestore
>>> from tripper.datadoc import save_datadoc
>>> ts = Triplestore(backend="rdflib")
>>> save_datadoc(  # doctest: +ELLIPSIS, +NORMALIZE_WHITESPACE
...    ts,
...    "https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tests/input/semdata.yaml"
... )
{'@context': {...}, '@graph': [...], ...}

```

To use your own keywords in a YAML file, add a `@context` key (see [Custom JSON-LD context]).


[Custom JSON-LD context]: custom-context.md
[multi-resource dict]: python-dicts.md#multi-resource-dict
[save_datadoc()]: ../api_reference/datadoc/dataset.md#tripper.datadoc.dataset.save_datadoc
[semdata.yaml]: https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tests/input/semdata.yaml
[YAML]: https://yaml.org/
