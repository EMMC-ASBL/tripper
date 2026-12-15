Units and quantities
====================
The [tripper.units] subpackage provides support for using [Pint] to work with units and quantites defined in ontologies.

Currently, only [EMMO] and EMMO-based ontologies can be used as a source for units and quantities.
However, since [EMMO] includes references to the [QUDT] and [OM] ontologies, it is also possible to work with IRIs for these ontologies.

> [!NOTE]
> Currently the support for [OM] is weak.  Improvements are planned.


Unit registry
-------------
The [UnitRegistry] in [tripper.units] is a subclass of the [Pint] unit registry.
By default it is populated with units from [EMMO].

```python
>>> from tripper.units import UnitRegistry
>>> ureg = UnitRegistry()

```

The registry provides attribute and item access to units based on their [EMMO] prefLabel or symbol.

```python
>>> ureg.Pascal
<Unit('Pascal')>

>>> ureg.Pa
<Unit('Pascal')>

```

By convention, [EMMO] units are written in "CamelCase".
However, unit access also works with "snake_case":

```python
>>> ureg.pascal
<Unit('Pascal')>

>>> ureg.newton_square_metre
<Unit('NewtonSquareMetre')>

```

Item access creates a subclass of a Pint quantity representation (see [Working with quantities]):

```python
>>> ureg["Pa"]
<Quantity(1, 'Pascal')>

>>> ureg["A/m²"]
<Quantity(1.0, 'Ampere / Metre ** 2')>

```

### Extra unit registry methods
Tripper adds some extra methods to the unit registry on top of what is already provided by [Pint], including:

- [get_unit()]: Returns a Pint unit object derived from unit name, symbol, IRI (supporting [EMMO], [QUDT] and [OM]), or unit code defined in the ontology.
- [get_unit_info()]: Returns a dict with attribute access providing additional information about the unit.
- [get_quantity()]: Returns the Pint quantity (i.e. value and unit) of a quantity in the ontology.
- [load_quantity()]: Loads a quantity from a triplestore.
- [save_quantity()]: Saves a quantity to a triplestore.
- [set_as_default()]: Set the current unit registry as the default. This allows to access the registry with the [get_ureg()] method.
- [clear_cache()]: Clear caches.

Here we will only discuss [get_unit()] and [get_unit_info()] methods.
See [Accessing quantities in a triplestore] and [Setting up custom unit registry] for the rest.

For example:

```python
>>> ureg.get_unit(name="Metre")  # name
<Unit('Metre')>

>>> ureg.get_unit(symbol="H/Ω")  # EMMO symbol
<Unit('HenryPerOhm')>

>>> ureg.get_unit(symbol="H.Ohm-1")  # UCUM symbol
<Unit('HenryPerOhm')>

>>> ureg.get_unit(iri="https://w3id.org/emmo#Metre")  # EMMO IRI
<Unit('Metre')>

>>> ureg.get_unit(iri="http://qudt.org/vocab/unit/HR")  # QUDT IRI
<Unit('Hour')>

>>> ureg.get_unit(iri="http://www.ontology-of-units-of-measure.org/resource/om-2/cubicMetre")  # OM IRI
<Unit('CubicMetre')>

>>> ureg.get_unit(unitCode="HUR")
<Unit('Hour')>

```

When you have a unit, you can also ask it for its IRI using its `emmoIRI`, `qudtIRI` and `omIRI` properties:

```python
>>> ureg.CubicMetre.emmoIRI
'https://w3id.org/emmo#CubicMetre'

>>> ureg.CubicMetre.qudtIRI
'http://qudt.org/vocab/unit/M3'

>>> ureg.CubicMetre.omIRI
'http://www.ontology-of-units-of-measure.org/resource/om-2/cubicMetre'

```

Units have an [info] property providing a dict with attribute access with description of the unit provided by the ontology.
It contains the following fields:

  - **name**: Preferred label.
  - **description**: Unit description.
  - **aliases**: List of alternative labels.
  - **symbols**: List with unit symbols.
  - **dimension**: Named tuple with quantity dimension.
  - **emmoIRI**: IRI of the unit in the EMMO ontology.
  - **qudtIRI**: IRI of the unit in the QUDT ontology.
  - **omIRI**: IRI of the unit in the OM ontology.
  - **ucumCodes**: List of UCUM codes for the unit.
  - **unitCode**: UNECE common code for the unit.
  - **multiplier**: Unit multiplier.
  - **offset**: Unit offset.

This dict can also be accessed with the [get_unit()] method.

For example:

```python
>>> info = ureg.CubicMetre.info
>>> info.name
'CubicMetre'

>>> info.dimension
Dimension(T=0, L=3, M=0, I=0, H=0, N=0, J=0)

```

The same dict can also be accessed from the unit registry with the `get_unit_info()` method.

```python
>>> info = ureg.get_unit_info("CubicMetre")
>>> info.name
'CubicMetre'

```

Working with quantities
-----------------------
Physical quantities consisting of a numerical value and a unit, can be constructed in several ways.

For example by using [ureg.Quantity()] with two arguments

```python
>>> length = ureg.Quantity(6, "km")
>>> length
<Quantity(6, 'KiloMetre')>

```

or with a single string argument

```python
>>> time = ureg.Quantity("1.2 h")
>>> time
<Quantity(1.2, 'Hour')>

```

or by multiplying a numerical value with a unit

```python
>>> pressure = 101325 * ureg.Pa
>>> pressure
<Quantity(101325, 'Pascal')>

```

The magnitude and unit of a quantity can be accessed individually with the properties `m` and `u`:

```python
>>> pressure.m
101325

>>> pressure.u
<Unit('Pascal')>

```

By default, [EMMO] does not include prefixed units (with a few exceptions).
It is therefore not uncommon to have a quantity with a unit not in the ontology.
For example:

```python
>>> duration = 1.2 * ureg.kh
>>> duration
<Quantity(1.2, 'KiloHour')>

# This raises an exception since KiloHour is not in the ontology
>>> duration.u.info
Traceback (most recent call last):
...
tripper.units.units.MissingUnitError: name=KiloHour

```

You can use to [to_ontology_units()] method (or its in-place variant [ito_ontology_units()]) to rescale the quantity to a unit that exists in the ontology:

```python
>>> duration.ito_ontology_units()
>>> f"{duration:.1f}"  # avoid rounding errors
'50.0 Day'

# The unit now has a `info` property
>>> duration.u.info.qudtIRI
'http://qudt.org/vocab/unit/DAY'

```

The [get_quantity()] method allows to represent a physical quantity in the ontology as a Pint quantity. By default access is by name (prefLabel):

```python
>>> ureg.get_quantity("Energy")
<Quantity(1.0, 'Joule')>

# A value can also be provided (in units of the base SI units)
>>> ureg.get_quantity("Energy", value=2.5)
<Quantity(2.5, 'Joule')>

>>> q = ureg.get_quantity("Energy", value=1e-19)
>>> f"{q:.4~P}"
'0.6242 eV'

```

Access by "emmoIRI", "qudtIRI", "omIRI", "iupacIRI" or "iso80000Ref" is also possible:

```python
>>> from tripper import EMMO
>>> ureg.get_quantity(iri=EMMO.Acceleration)
<Quantity(1.0, 'MetrePerSquareSecond')>

>>> ureg.get_quantity(iso80000Ref="3-9.1")  # also acceleration
<Quantity(1.0, 'MetrePerSquareSecond')>

```


### Accessing quantities in a triplestore
Lets do a small calculation using the quantities constructed above:

```python
>>> mean_speed = length / time
>>> mean_speed
<Quantity(5.0, 'KiloMetre / Hour')>

```

and store our calculated `mean_speed` to a triplestore:

```python
>>> from tripper import EMMO, Triplestore
>>> ts = Triplestore(backend="rdflib")
>>> NS = ts.bind("", "http://example.com#")
>>> ureg.save_quantity(ts, mean_speed, iri=NS.MeanSpeed, type=EMMO.Speed)

```

Above we have created a new triplestore, bound empty prefix to the namespace
`http://example.com#` and saved the calculated `mean_speed` to a new individual
with IRI `http://example.com#MeanSpeed`.
The final `type` argument to [ureg.save_quantity()] states that our new individual
will be an individual of the class `emmo:Speed`.

The content of the triplestore is now

```python
>>> print(ts.serialize())
@prefix : <http://example.com#> .
@prefix emmo: <https://w3id.org/emmo#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
<BLANKLINE>
:MeanSpeed a emmo:EMMO_81369540_1b0e_471b_9bae_6801af22800e ;
    emmo:EMMO_b6292331_94af_4f00_976b_ea55960c2f1c 1.388889e+00 ;
    emmo:EMMO_bed1d005_b04e_4a90_94cf_02bc678a8569 emmo:MetrePerSecond .
<BLANKLINE>
<BLANKLINE>

```

By default [ureg.save_quantity()] saves the quantity as an individual with a value (`emmo:dataValue`) and a unit (`emmo:hasMeasurementUnit`).
The value is converted to a unit in the ontology with [to_ontology_units()].
If the `type` argument is not given, the type is the EMMO quantity class corresponding to the unit (like `emmo:Length` for metres), with `emmo:PhysicalQuantity` as fallback.
With `tbox=True`, the quantity is instead saved as a class.

The `emmo_version` argument selects the version of EMMO that the representation should be valid for.
It can be `"registry"` (the EMMO version of the unit registry, which is the default), `"triplestore"` (the EMMO version loaded into the triplestore) or an explicit version, like `"1.0.3"`.
With EMMO 1.0.3 and earlier (see [EMMO versions]), the value is by default saved with the nested structure (`emmo:hasNumericalPart` relating the quantity to an `emmo:Numerical` with an `emmo:numberValue`) and the unit with `emmo:hasReferencePart`.
The nested structure can also be selected explicitly with `nested=True`.

Loading a quantity from the triplestore can be with [ureg.load_quantity()]:


```python
>>> q = ureg.load_quantity(ts, iri=NS.MeanSpeed)
>>> q
<Quantity(1.38888889, 'MetrePerSecond')>

>>> q.to("km/h")
<Quantity(5.0, 'KiloMetre / Hour')>

```


### Quantities as objects in triples
A pint quantity used as the object of a triple is converted to a blank node representing an individual of the corresponding EMMO quantity class:

```python
>>> ts2 = Triplestore(backend="rdflib")
>>> EX = ts2.bind("ex", "http://example.com/")
>>> _ = ts2.bind("emmo", "https://w3id.org/emmo#")
>>> ts2.add((EX.experiment, EX.pressure, pressure))
>>> print(ts2.serialize())
@prefix emmo: <https://w3id.org/emmo#> .
@prefix ex: <http://example.com/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
<BLANKLINE>
ex:experiment ex:pressure [ a emmo:EMMO_50a44256_9dc5_434b_bad4_74a4d9a29989 ;
            emmo:EMMO_b6292331_94af_4f00_976b_ea55960c2f1c 101325 ;
            emmo:EMMO_bed1d005_b04e_4a90_94cf_02bc678a8569 emmo:Pascal ] .
<BLANKLINE>
<BLANKLINE>

```

The blank node is an individual of `emmo:Pressure`, with `emmo:dataValue` and `emmo:hasMeasurementUnit`.
The `emmo_version` argument of [Triplestore.add_triples()] works as for [ureg.save_quantity()].

The quantity can be loaded back with [ureg.load_quantity()]:

```python
>>> ureg.load_quantity(ts2, ts2.value(EX.experiment, EX.pressure))
<Quantity(101325.0, 'Pascal')>

```

Quantities may also be used as values in [data documentation].
If the keyword has a class as range, the blank node will be an individual of that class.

!!! note "Deprecated: quantities as literals"
    Representing quantities as literals with the `emmo:SIQuantityDatatype` datatype (e.g. `Literal(pressure)`) and the `emmo:hasSIQuantityValue` property is deprecated, since they were removed in EMMO 1.0.4.
    It still works, but emits a `DeprecationWarning`.
    This also applies to the `si_datatype` argument of [ureg.save_quantity()].


EMMO versions
-------------
By default, units are loaded from EMMO 1.1.0.
Use the `emmo_version` option to load units from another version of EMMO:

```python
>>> ureg_old = UnitRegistry(emmo_version="1.0.0")  # doctest: +SKIP

```

EMMO 1.0.4 changed units from classes to individuals and renamed some properties, like `emmo:hasNumberValue` to `emmo:numberValue`.
Tripper supports both representations.
Since the IRIs of some annotation properties also changed, use the `EMMO` namespace from [tripper.units] to look up names in the same version of EMMO as the default unit registry:

```python
>>> from tripper.units import EMMO
>>> EMMO.ucumCode
'https://w3id.org/emmo#ucumCode'

```


Setting up custom unit registry
-------------------------------
You can extend the default set of units by creating a domain or application ontology with additional custom units.
It should import EMMO to get the default units.

Use the `url` and `name` options when instantiating the unit registry

```python
>>> ureg = UnitRegistry(url="http://custom.org/myunits.ttl", name="myunits-0.3.2")  # doctest: +SKIP

```

where `url` is the URL or file path to the ontology and `name` is a, preferred versioned, name for the custom ontology used for caching.

Typically you create the unit registry when initialising your application.
After creating it, you can call the [set_as_default()] method.


```python
# Returns the previous default unit registry (or None)
>>> previous = ureg.set_as_default()

```

This will allow to retrieve the custom unit register from anywhere in your application using the [get_ureg()] function

```python
>>> from tripper.units import get_ureg
>>> ureg = get_ureg()

```


Tips & tricks
-------------
Tripper caches the ontology and [Pint] units definition file for performance reasons.
If the ontology has been updated, you may need to clear the cache.
That can either be done manually or by calling the [ureg.clear_cache()] method.

For manual deletion of the cache files, the cache directory can be found using the `ureg._tripper_cachedir` attribute.


[Working with quantities]: #working-with-quantities
[EMMO versions]: #emmo-versions
[Accessing quantities in a triplestore]: #accessing-quantities-in-a-triplestore
[Setting up custom unit registry]: #setting-up-custom-unit-registry

[tripper.units]: ../api_reference/units/units.md
[UnitRegistry]: ../api_reference/units/units.md#tripper.units.units.UnitRegistry
[get_unit()]: ../api_reference/units/units.md#tripper.units.units.UnitRegistry.get_unit
[get_unit_info()]: ../api_reference/units/units.md#tripper.units.units.UnitRegistry.get_unit_info
[get_quantity()]: ../api_reference/units/units.md#tripper.units.units.UnitRegistry.get_quantity
[load_quantity()]: ../api_reference/units/units.md#tripper.units.units.UnitRegistry.load_quantity
[save_quantity()]: ../api_reference/units/units.md#tripper.units.units.UnitRegistry.save_quantity
[clear_cache()]: ../api_reference/units/units.md#tripper.units.units.UnitRegistry.clear_cache
[set_as_default()]:
../api_reference/units/units.md#tripper.units.units.UnitRegistry.set_as_default
[to_ontology_units()]:
../api_reference/units/units.md#tripper.units.units.UnitRegistry.Quantity.to_ontology_units
[ito_ontology_units()]:
../api_reference/units/units.md#tripper.units.units.UnitRegistry.Quantity.ito_ontology_units
[ureg.Unit()]:
../api_reference/units/units.md#tripper.units.units.UnitRegistry.Unit
[ureg.Quantity()]:
../api_reference/units/units.md#tripper.units.units.UnitRegistry.Quantity
[ureg.save_quantity()]: ../api_reference/units/units.md#tripper.units.units.UnitRegistry.save_quantity
[ureg.load_quantity()]: ../api_reference/units/units.md#tripper.units.units.UnitRegistry.load_quantity
[ureg.clear_cache()]: ../api_reference/units/units.md#tripper.units.units.UnitRegistry.clear_cache

[get_ureg()]: ../api_reference/units/units.md#tripper.units.units.get_ureg

[info]:
../api_reference/units/units.md#tripper.units.units.UnitRegistry.Unit.info

[Triplestore.add_triples()]: ../api_reference/triplestore.md#tripper.triplestore.Triplestore.add_triples
[data documentation]: ../datadoc/introduction.md

[Pint]: https://pint.readthedocs.io/en/
[EMMO]: https://github.com/emmo-repo/EMMO
[QUDT]: https://qudt.org/
[OM]: https://github.com/HajoRijgersberg/OM
[UCUM]: https://ucum.org/
[UNECE]: https://docs.peppol.eu/poacc/billing/3.0/2024-Q2/codelist/UNECERec20/
