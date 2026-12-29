Customisation (legacy)
======================
> [!WARNING]
> **Deprecated:** This page describes themes and the keywords module.
> They are replaced by profiles, see the [migration guide].
> Documentation tables with a JSON-LD context are not deprecated, see [Tables with a JSON-LD context].


Themes in `get_context()`
-------------------------
The [get_context()] function can initialise the context from one or more
keyword themes.

- Use `theme="mytheme"` (or a list of themes) to include keywords from the
  selected theme(s).
- Use `theme=None` to disable automatic theme loading (useful when you only
  want a custom context).

```python
from tripper.datadoc import get_context

# Default behaviour: loads the default theme ("ddoc:datadoc")
ctx_default = get_context()

# Explicitly load one theme
ctx_theme = get_context(theme="ddoc:datadoc")

# Disable theme loading and only use the provided context
ctx_custom = get_context("https://example.org/context/", theme=None)
```

To list installed themes in your environment, run:

```console
keywords --list-themes
```


Creating a context with keywords from an ontology
-------------------------------------------------
Creating a context with keywords manually can be strenuous and is prone to human mistakes.
It is therefore advisable to only use one source of truth, namely the ontology.

The context can be generated from a triplestore with the ontology with the Keywords class:

```python
from tripper import Triplestore
from tripper.datadoc import get_keywords

ts = Triplestore("rdflib")

ts.parse(
    "https://raw.githubusercontent.com/EMMC-ASBL/tripper/refs/heads/master/tests/ontologies/family.ttl",
    format="turtle",
)

kw = get_keywords()  # create an Keywords instance populated with the default keywords (ddoc:datadoc)
# Before loading the keywords file it is required that all namespaces have a prefix.
# The family namespace does not have prefix by defualt and it must be added:
kw.add_prefix("fam", "http://onto-ns.com/ontologies/examples/family#")

# We can now load the ontology into the keywords
kw.load_rdf(
    ts, redefine="skip"
)  # keywords that are already defined are skipped
# or
kw.load_rdf(
    ts, redefine="allow"
)  # keywords that are already defined are redefined
```


Note that there are a few considerations when generating a context from an ontology:

First of all, labels that are the same as predefined keywords must be handled with care.
The default behaviour is that if this is attempted, an error is raised (`redefine = raise`).
This choice have been made to ensure that redefining predefined keywords is a conscious decision.
In order to redefine an existing keyword, the argument `redefine` of the `load_rdf()` method must be set to `allow`.
A warning will be emitted for each keyword that is redefined.
In order to generate keywords from an ontology without redefining existing keywords, the `redefine` argument can be set to `skip`, in which case existing keywords are left unchanged and a warning is emitted for each new keyword that is skipped to the advantage of the existing keyword.


[get_context()]: ../../api_reference/datadoc/context.md#tripper.datadoc.context.get_context
[migration guide]: ../migration.md
[Tables with a JSON-LD context]: ../documentation-tables.md#tables-with-a-json-ld-context
