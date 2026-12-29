"""Test the tripper.units module."""

import pytest

pytest.importorskip("pint")
pytest.importorskip("rdflib")

# EMMO namespace with labels looked up in the version of EMMO used for units
from tripper.units import EMMO  # noqa: E402


def test_get_unit_triplestore():
    """Test get_unit_triplestore()."""
    from tripper import units

    ts = units.units.get_unit_triplestore()
    assert ts.has(EMMO.Atom)


def test_base_unit_expression():
    """Test base_unit_expression()."""
    from tripper.units.units import Dimension, base_unit_expression

    assert base_unit_expression(Dimension(1, 0, 0, 0, 0, 0, 0)) == "Second"
    assert base_unit_expression(Dimension(2, 0, 0, 0, 0, 0, 0)) == "Second**2"
    assert (
        base_unit_expression(Dimension(-2, 0, 1, 0, 0, 0, 0))
        == "Second**-2 * Kilogram"
    )


def test_load_emmo_quantity():
    """Test load_emmo_quantity()."""
    from tripper import OWL, RDF, RDFS, Literal, Triplestore
    from tripper.literal import SIQuantityDatatype
    from tripper.units.units import (
        SI_QUANTITY_VALUE,
        UnitError,
        load_emmo_quantity,
    )

    ts = Triplestore(backend="rdflib")
    EX = ts.bind("ex", "http://example.com/")
    ts.add_triples(
        [
            (EX.Width, RDF.type, OWL.Class),
            (EX.Width, RDFS.subClassOf, EMMO.Length),
            (EX.Width, RDFS.subClassOf, "_:r"),
            ("_:r", RDF.type, OWL.Restriction),
            ("_:r", OWL.onProperty, EMMO.numberValue),
            ("_:r", OWL.hasValue, Literal(2.0)),
            (EX.Width, RDFS.subClassOf, "_:r2"),
            ("_:r2", RDF.type, OWL.Restriction),
            ("_:r2", OWL.onProperty, EMMO.hasMeasurementUnit),
            ("_:r2", OWL.hasValue, EMMO.MilliMetre),
            (EX.width, RDF.type, EMMO.Length),
            (EX.width, EMMO.numberValue, Literal(3.0)),
            (EX.width, EMMO.hasMeasurementUnit, EMMO.CentiMetre),
            (EX.BodyEnergy, RDF.type, OWL.Class),
            (EX.BodyEnergy, RDFS.subClassOf, EMMO.Energy),
            (EX.BodyEnergy, RDFS.subClassOf, "_:r3"),
            ("_:r3", RDF.type, OWL.Restriction),
            ("_:r3", OWL.onProperty, EMMO.hasNumericalPart),
            ("_:r3", OWL.hasValue, "_:v"),
            ("_:v", RDF.type, EMMO.Numerical),
            ("_:v", EMMO.numberValue, Literal(1.1)),
            (EX.BodyEnergy, RDFS.subClassOf, "_:r4"),
            ("_:r4", RDF.type, OWL.Restriction),
            ("_:r4", OWL.onProperty, EMMO.hasReferencePart),
            ("_:r4", OWL.hasValue, EMMO.MilliJoule),
            (EX.body_energy, RDF.type, EX.BodyEnergy),
            (EX.body_energy, EMMO.hasNumericalPart, EX.val),
            (EX.val, RDF.type, EMMO.Numerical),
            (EX.val, EMMO.numberValue, Literal(2.2)),
            (EX.body_energy, EMMO.hasReferencePart, EMMO.Joule),
            # Flat structure with emmo:dataValue
            (EX.Height, RDF.type, OWL.Class),
            (EX.Height, RDFS.subClassOf, EMMO.Length),
            (EX.Height, RDFS.subClassOf, "_:r5"),
            ("_:r5", RDF.type, OWL.Restriction),
            ("_:r5", OWL.onProperty, EMMO.dataValue),
            ("_:r5", OWL.hasValue, Literal(4.0)),
            (EX.Height, RDFS.subClassOf, "_:r6"),
            ("_:r6", RDF.type, OWL.Restriction),
            ("_:r6", OWL.onProperty, EMMO.hasMeasurementUnit),
            ("_:r6", OWL.hasValue, EMMO.Metre),
            (EX.sample, EX.height, "_:height"),
            ("_:height", RDF.type, EMMO.Length),
            ("_:height", EMMO.dataValue, Literal(5.0)),
            ("_:height", EMMO.hasMeasurementUnit, EMMO.Metre),
            (EX.nounit, RDF.type, EMMO.Length),
            (EX.nounit, EMMO.dataValue, Literal(6.0)),
            # Deprecated representation used by EMMO 1.0.3 and earlier
            (EX.depth, RDF.type, EMMO.Length),
            (
                EX.depth,
                SI_QUANTITY_VALUE,
                Literal("7 mm", datatype=SIQuantityDatatype),
            ),
        ]
    )
    assert load_emmo_quantity(ts, EX.Width) == (2, EMMO.MilliMetre)
    assert load_emmo_quantity(ts, EX.width) == (3, EMMO.CentiMetre)
    assert load_emmo_quantity(ts, EX.BodyEnergy) == (1.1, EMMO.MilliJoule)
    assert load_emmo_quantity(ts, EX.body_energy) == (2.2, EMMO.Joule)
    assert load_emmo_quantity(ts, EX.Height) == (4, EMMO.Metre)

    # Blank node
    height = ts.value(EX.sample, EX.height)
    assert load_emmo_quantity(ts, height) == (5, EMMO.Metre)

    with pytest.raises(UnitError, match="cannot find value and unit"):
        load_emmo_quantity(ts, EX.nounit)

    # With emmo:hasSIQuantityValue, the unit is returned as a symbol
    with pytest.deprecated_call():
        assert load_emmo_quantity(ts, EX.depth) == (7, "mm")


def test_units():
    """Test the Units class."""

    from pathlib import Path

    from tripper.units.units import Dimension, Units

    units = Units()

    # Test _emmo_units_iris()
    iris = units._emmo_unit_iris()
    assert len(iris) > 100
    assert EMMO.Ampere in iris
    assert EMMO.MilliMetre not in iris
    iris2 = units._emmo_unit_iris(include_prefixed=True)
    assert len(iris2) > len(iris)
    assert EMMO.MilliMetre in iris2

    # Test _emmo_quantity_iris()
    qiris = units._emmo_quantity_iris()
    assert len(qiris) > 100
    assert EMMO.Energy in qiris

    qiris2 = units._emmo_quantity_iris(constants=True)
    assert len(qiris2) > 10
    assert EMMO.PlanckConstant in qiris2

    # Test _get_unit_symbols()
    assert "Pa" in units._get_unit_symbols(EMMO.Pascal)
    assert "V" in units._get_unit_symbols(EMMO.Volt)
    assert "m²" in units._get_unit_symbols(EMMO.SquareMetre)

    # Test _get_unit_dimension_string()
    assert (
        units._get_unit_dimension_string(EMMO.UnitOne)
        == "T0 L0 M0 I0 Θ0 N0 J0"
    )
    assert (
        units._get_unit_dimension_string(EMMO.Joule)
        == "T-2 L+2 M+1 I0 Θ0 N0 J0"
    )
    assert (
        units._get_unit_dimension_string(EMMO.BecquerelPerCubicMetre)
        == "T-1 L-3 M0 I0 Θ0 N0 J0"
    )

    # Test _get_quantity_dimension_string()
    assert (
        units._get_quantity_dimension_string(EMMO.Length)
        == "T0 L+1 M0 I0 Θ0 N0 J0"
    )
    assert (
        units._get_quantity_dimension_string(EMMO.Energy)
        == "T-2 L+2 M+1 I0 Θ0 N0 J0"
    )
    assert (
        units._get_quantity_dimension_string(EMMO.FineStructureConstant)
        == "T0 L0 M0 I0 Θ0 N0 J0"
    )

    # Test _parse_dimension_string()
    assert units._parse_dimension_string(
        "T-2 L+2 M+1 I0 Θ0 N0 J0"
    ) == Dimension(-2, 2, 1, 0, 0, 0, 0)
    assert units._parse_dimension_string(
        "T0 L+1 M+1 I0 H-1 N+1 J0"
    ) == Dimension(0, 1, 1, 0, -1, 1, 0)

    # Test _parse_unitname()
    assert units._parse_unitname("Second") == (1, {"Second": 1})
    assert units._parse_unitname("GramPerSquareSecond") == (
        1,
        {"Second": -2, "Gram": 1},
    )
    assert units._parse_unitname("MolePerSquareMilliMetre") == (
        1e6,
        {"Metre": -2, "Mole": 1},
    )
    assert units._parse_unitname("PascalPerMilliLitre") == (
        1e3,
        {"Pascal": 1, "Litre": -1},
    )

    # Test _parse_units()
    # Skip, since it is slow and already used to initiate the units object.

    # Test _parse_quantities()
    # Skip, since it is slow and already used to initiate the units object.

    # Test get_unit()
    unit = units.get_unit(name="Ampere")
    assert unit.name == "Ampere"
    assert unit.aliases == []
    assert unit.symbols == ["A"]
    assert unit.dimension == Dimension(T=0, L=0, M=0, I=1, H=0, N=0, J=0)
    assert unit.emmoIRI == EMMO.Ampere
    assert unit.qudtIRI == "http://qudt.org/vocab/unit/A"
    assert unit.omIRI is None
    assert unit.ucumCodes == ["A"]
    assert unit.unitCode == "AMP"
    assert unit.multiplier == 1.0  # implicit for SI coherent units
    assert unit.offset is None
    assert unit.coherent is True
    assert unit.siAccepted is False

    unit = units.get_unit(symbol="Pa")
    assert unit.name == "Pascal"
    assert unit.symbols == ["Pa"]
    assert unit.dimension == Dimension(T=-2, L=-1, M=1, I=0, H=0, N=0, J=0)
    assert unit.emmoIRI == EMMO.Pascal
    assert unit.qudtIRI == "http://qudt.org/vocab/unit/PA"
    assert unit.ucumCodes == ["Pa"]
    assert unit.unitCode == "PAL"

    unit = units.get_unit(iri=EMMO.Day)
    assert unit.name == "Day"
    assert unit.symbols == ["d"]
    assert unit.dimension == Dimension(T=1, L=0, M=0, I=0, H=0, N=0, J=0)
    assert unit.emmoIRI == EMMO.Day
    assert unit.qudtIRI == "http://qudt.org/vocab/unit/DAY"
    assert unit.ucumCodes == ["d"]
    assert unit.unitCode == "DAY"
    assert unit.multiplier == 86400.0
    assert unit.offset == 0.0

    unit = units.get_unit(iri="http://qudt.org/vocab/unit/L")
    assert unit.name == "Litre"
    assert unit.symbols == ["L"]
    assert unit.dimension == Dimension(T=0, L=3, M=0, I=0, H=0, N=0, J=0)
    assert unit.emmoIRI == EMMO.Litre
    assert unit.qudtIRI == "http://qudt.org/vocab/unit/L"
    assert unit.ucumCodes == ["L", "l"]
    assert unit.unitCode == "B51"
    assert unit.multiplier == 0.001
    assert unit.offset == 0.0

    unit = units.get_unit(iri=EMMO.Day)
    assert unit.name == "Day"
    assert unit.symbols == ["d"]
    assert unit.dimension == Dimension(T=1, L=0, M=0, I=0, H=0, N=0, J=0)
    assert unit.emmoIRI == EMMO.Day
    assert unit.qudtIRI == "http://qudt.org/vocab/unit/DAY"
    assert unit.ucumCodes == ["d"]
    assert unit.unitCode == "DAY"
    assert unit.multiplier == 86400.0
    assert unit.offset == 0.0

    unit = units.get_unit(unitCode="HUR")
    assert unit.name == "Hour"
    assert unit.symbols == ["h"]
    assert unit.dimension == Dimension(T=1, L=0, M=0, I=0, H=0, N=0, J=0)
    assert unit.multiplier == 3600.0
    assert unit.offset == 0.0

    # Test write_pint_units()
    testdir = Path(__file__).resolve().parent.parent
    outdir = testdir / "output"
    units.write_pint_units(outdir / "units-emmo.txt")


def test_unit_registry():
    """Test tripper.units.UnitRegistry."""

    from tripper import RDF, RDFS, Triplestore
    from tripper.units import UnitRegistry, get_ureg
    from tripper.units.units import (
        DATA_VALUE,
        HAS_NUMERICAL_PART,
        HAS_REFERENCE_PART,
        SI_QUANTITY_VALUE,
        Dimension,
        MissingUnitError,
        NoDefaultUnitRegistryError,
        UnitError,
    )
    from tripper.utils import en

    ureg = UnitRegistry()

    # Test atteibute access
    u = ureg.Metre
    assert ureg("Metre").u == u
    assert str(u) == "Metre"
    assert u.name == "Metre"
    assert u.emmoIRI == "https://w3id.org/emmo#Metre"
    assert u.qudtIRI == "http://qudt.org/vocab/unit/M"
    assert u.info.name == "Metre"
    assert u.info.aliases == ["Meter"]

    # Test Quantity()
    q = ureg.Quantity("3 h")  # Hour exists in the ontology
    assert q.u.emmoIRI == "https://w3id.org/emmo#Hour"
    assert q.u.qudtIRI == "http://qudt.org/vocab/unit/HR"
    assert q.dimension == q.u.info.dimension
    assert q.to_ontology_units() == 3 * ureg.Hour

    q = ureg.Quantity("3 kh")  # KiloHour does NOT exists in the ontology
    with pytest.raises(MissingUnitError):
        q.u.info
    assert q.dimension == Dimension(1, 0, 0, 0, 0, 0, 0)
    q2 = q.to_ontology_units()
    assert q2 == 3000 * ureg.Hour
    assert q2.u.info  # info is now available

    q = ureg.Quantity("2 hJ")
    assert q.dimension == Dimension(-2, 2, 1, 0, 0, 0, 0)
    assert q.u == ureg.HectoJoule
    assert q.to_ontology_units() == 200 * ureg.Joule

    q.ito_ontology_units()
    assert q.u == ureg.Joule

    # Test get_unit()
    q = ureg.get_unit("Metre")
    assert str(q) == "Metre"

    q = ureg.get_unit("Meter")  # alias
    assert str(q) == "Metre"

    q = ureg.get_unit("meter")  # case insensitive alias
    assert str(q) == "Metre"

    q = ureg.get_unit(iri="http://qudt.org/vocab/unit/PA")
    assert str(q) == "Pascal"

    q = ureg.get_unit("http://qudt.org/vocab/unit/PA")  # implicit IRI lookup
    assert str(q) == "Pascal"

    # Test get_unit_info()
    info = ureg.get_unit_info(unitCode="DAY")
    assert info.name == "Day"
    assert info.emmoIRI == "https://w3id.org/emmo#Day"

    # Test save_quantity()
    ts = Triplestore(backend="rdflib")
    NS = ts.bind("", "http://example.com/test#")
    ts.bind("emmo", "https://w3id.org/emmo#")

    ureg.save_quantity(
        ts,
        ureg.Quantity(1.1, "Pa"),
        NS.ExperimentPressure,
        type=EMMO.Pressure,
        tbox=True,
        annotations={RDFS.label: en("ExperimentPressure")},
    )

    ureg.save_quantity(
        ts,
        ureg.Quantity(2.2, "°C"),
        NS.ExperimentTemperature,
        type=EMMO.ThermodynamicTemperature,
        tbox=True,
        nested=True,
        annotations={RDFS.label: en("ExperimentTemperature")},
    )

    ureg.save_quantity(
        ts,
        ureg.Quantity(3.3, "J"),
        NS.ExperimentEnergy,
        type=EMMO.Energy,
        tbox=False,
        annotations={RDFS.label: en("ExperimentEnergy")},
    )

    ureg.save_quantity(
        ts,
        ureg.Quantity(4.4, "km/h"),
        NS.ExperimentSpeed,
        type=EMMO.Speed,
        tbox=False,
        nested=True,
        annotations={RDFS.label: en("ExperimentSpeed")},
    )

    # Without explicit type
    ureg.save_quantity(ts, ureg.Quantity(5.5, "kg"), NS.SampleMass)

    assert ts.has(NS.ExperimentEnergy, DATA_VALUE)
    assert ts.has(NS.ExperimentSpeed, HAS_NUMERICAL_PART)
    assert ts.has(NS.SampleMass, RDF.type, EMMO.Mass)

    # Test load_quantity()
    pressure = ureg.load_quantity(ts, NS.ExperimentPressure)
    assert abs((pressure - ureg.Quantity(1.1, "Pa")).m) < 1e-7

    temp = ureg.load_quantity(ts, NS.ExperimentTemperature)
    assert abs((temp - ureg.Quantity(2.2, "°C")).m) < 1e-7

    energy = ureg.load_quantity(ts, NS.ExperimentEnergy)
    assert abs((energy - ureg.Quantity(3.3, "J")).m) < 1e-7

    speed = ureg.load_quantity(ts, NS.ExperimentSpeed)
    assert abs((speed - ureg.Quantity(4.4, "km/h")).m) < 1e-7

    mass = ureg.load_quantity(ts, NS.SampleMass)
    assert mass == ureg.Quantity(5.5, "kg")

    # Test another version of EMMO.  Before EMMO 1.0.4, units were classes
    # and quantities are by default saved with the nested structure.
    ureg_old = UnitRegistry(emmo_version="1.0.0")
    assert ureg_old._get_tripper_units().units_are_individuals is False
    assert str(ureg_old.get_unit(symbol="Pa")) == "Pascal"
    ts_old = Triplestore(backend="rdflib")
    ureg_old.save_quantity(
        ts_old, ureg_old.Quantity(1.1, "Pa"), NS.Pressure, type=EMMO.Pressure
    )
    assert ts_old.has(NS.Pressure, HAS_NUMERICAL_PART)
    assert ts_old.has(NS.Pressure, HAS_REFERENCE_PART, EMMO.Pascal)

    # Deprecated emmo:SIQuantityDatatype
    with pytest.deprecated_call():
        ureg_old.save_quantity(
            ts_old,
            ureg_old.Quantity(2.2, "Pa"),
            NS.Pressure2,
            type=EMMO.Pressure,
            si_datatype=True,
        )
    assert ts_old.has(NS.Pressure2, SI_QUANTITY_VALUE)
    with pytest.deprecated_call():
        pressure = ureg_old.load_quantity(ts_old, NS.Pressure2)
    assert pressure == ureg_old.Quantity(2.2, "Pa")

    # emmo:SIQuantityDatatype was removed in EMMO 1.0.4
    with (
        pytest.raises(UnitError, match="SIQuantityDatatype is not supported"),
        pytest.deprecated_call(),
    ):
        ureg.save_quantity(
            ts, ureg.Quantity(1.1, "Pa"), NS.Pressure, si_datatype=True
        )
    pressure = ureg_old.load_quantity(ts_old, NS.Pressure)
    assert pressure == ureg_old.Quantity(1.1, "Pa")

    # Test set_as_default()
    # Since pytest lacks proper test separation, we have to manually
    # reset the module variable holding the default ureg
    import tripper.units.units

    tripper.units.units._unit_reg = None

    with pytest.raises(NoDefaultUnitRegistryError):
        get_ureg(nocreate=True)

    ureg.set_as_default()
    assert get_ureg(nocreate=True) == ureg
    assert get_ureg(nocreate=False) == ureg


def test_get_quantity():
    """Test ureg.get_quantity() method."""
    from tripper.units import get_ureg
    from tripper.units.units import MissingQuantityError

    ureg = get_ureg()
    assert ureg.get_quantity("MagneticPolarisation") == 1 * ureg.Tesla
    assert ureg.get_quantity("Energy", value=2.5) == 2.5 * ureg.Joule
    q = ureg.get_quantity("Energy", value=1e-19)
    assert q.u == ureg.eV
    assert abs(q.m - 1 / 1.602) < 1e-4
    assert ureg.get_quantity(iri=EMMO.Energy) == 1 * ureg.Joule
    assert ureg.get_quantity(iso80000Ref="5-20-1") == 1 * ureg.Joule  # Energy
    assert ureg.get_quantity(
        iri="https://doi.org/10.1351/goldbook.A00051"
    ) == ureg("1 m/s²")  # Acceleration

    with pytest.raises(MissingQuantityError):
        ureg.get_quantity("non-existing-quantity-name")

    with pytest.raises(MissingQuantityError):
        ureg.get_quantity(iri="non-existing-quantity-iri")

    with pytest.raises(MissingQuantityError):
        ureg.get_quantity(iso80000Ref="non-existing-quantity-ref")

    with pytest.raises(ValueError):
        ureg.get_quantity()


@pytest.mark.skip(
    reason="makes testing slow, since cache needs to be recreated afterwards"
)
def test_clear_cache():
    """Test clear_cache() method."""
    from tripper.units import get_ureg

    ureg = get_ureg()
    ureg.clear_cache()


def test_emmo_version():
    """Test get_emmo_version() and resolve_emmo_version()."""
    from tripper import OWL, RDF, Triplestore
    from tripper.units import get_ureg
    from tripper.units.units import (
        UnitError,
        get_emmo_version,
        resolve_emmo_version,
    )

    ts = Triplestore(backend="rdflib")
    with pytest.raises(UnitError, match="does not contain EMMO"):
        get_emmo_version(ts)
    with pytest.raises(UnitError, match="does not contain EMMO"):
        resolve_emmo_version("triplestore", ts=ts)
    with pytest.raises(ValueError):
        resolve_emmo_version("triplestore")

    emmo = "https://w3id.org/emmo"
    ts.add_triples(
        [
            (emmo, RDF.type, OWL.Ontology),
            (emmo, OWL.versionIRI, f"{emmo}/1.0.3"),
            (f"{emmo}/models", RDF.type, OWL.Ontology),
            (f"{emmo}/models", OWL.versionIRI, f"{emmo}/1.0.3/models"),
            (f"{emmo}/domain/x", OWL.versionIRI, f"{emmo}/domain/x/2.0.0"),
        ]
    )
    assert get_emmo_version(ts) == "1.0.3"
    assert resolve_emmo_version("triplestore", ts=ts) == "1.0.3"

    ureg = get_ureg()
    assert (
        resolve_emmo_version("registry")
        == ureg._get_tripper_units().emmo_version
    )
    assert resolve_emmo_version("1.0.0") == "1.0.0"
    with pytest.raises(ValueError):
        resolve_emmo_version("latest")


def test_emmo_quantity_type():
    """Test emmo_quantity_type()."""
    import pint

    from tripper.units import get_ureg
    from tripper.units.units import PHYSICAL_QUANTITY, emmo_quantity_type

    ureg = get_ureg()
    assert emmo_quantity_type(ureg.Quantity("2 m")) == EMMO.Length
    assert emmo_quantity_type(ureg.Quantity("2 Pa")) == EMMO.Pressure
    assert emmo_quantity_type(ureg.Quantity("2 J")) == EMMO.Energy
    assert emmo_quantity_type(ureg.Quantity("2 km/h")) == EMMO.Speed
    assert emmo_quantity_type(pint.Quantity("2 kg")) == EMMO.Mass

    # Several quantities with no obvious choice
    assert emmo_quantity_type(ureg.Quantity(2, "Kelvin")) == PHYSICAL_QUANTITY


def test_as_tripper_quantity():
    """Test as_tripper_quantity() and to_ontology_units()."""
    import pint

    from tripper.units import get_ureg
    from tripper.units.units import as_tripper_quantity

    ureg = get_ureg()
    q = ureg.Quantity("3 m")
    assert as_tripper_quantity(q) is q

    q = as_tripper_quantity(pint.Quantity("4 km/h")).to_ontology_units()
    assert q.u == ureg.MetrePerSecond
    assert abs(q.m - 4 / 3.6) < 1e-12

    q = as_tripper_quantity(pint.Quantity(300, "kelvin")).to_ontology_units()
    assert q == ureg.Quantity(300, "Kelvin")

    q = as_tripper_quantity(pint.Quantity(20, "degC")).to_ontology_units()
    assert q.u == ureg.Kelvin
    assert abs(q.m - 293.15) < 1e-12

    # "K" is the symbol of both Kelvin and Kayser
    q = ureg.Quantity(300, "Kelvin").to_ontology_units()
    assert q.u == ureg.Kelvin


def test_emmo_quantity_triples():
    """Test emmo_quantity_triples() and emmo_quantity_jsonld()."""
    from tripper import OWL, RDF, RDFS, Literal
    from tripper.units import get_ureg
    from tripper.units.units import (
        DATA_VALUE,
        HAS_MEASUREMENT_UNIT,
        HAS_NUMERICAL_PART,
        HAS_REFERENCE_PART,
        NUMBER_VALUE,
        NUMERICAL,
        emmo_quantity_jsonld,
        emmo_quantity_triples,
    )

    ureg = get_ureg()
    q = ureg.Quantity(2.5, "Pa")
    iri = "http://example.com/p"

    # Flat structure (default for EMMO 1.0.4 and later)
    triples = emmo_quantity_triples(q, iri)
    assert triples == [
        (iri, RDF.type, EMMO.Pressure),
        (iri, DATA_VALUE, Literal(2.5)),
        (iri, HAS_MEASUREMENT_UNIT, EMMO.Pascal),
    ]

    # Nested structure
    triples = emmo_quantity_triples(q, iri, nested=True)
    v = triples[1][2]
    assert triples == [
        (iri, RDF.type, EMMO.Pressure),
        (iri, HAS_NUMERICAL_PART, v),
        (v, RDF.type, NUMERICAL),
        (v, NUMBER_VALUE, Literal(2.5)),
        (iri, HAS_MEASUREMENT_UNIT, EMMO.Pascal),
    ]

    # EMMO 1.0.3 and earlier: nested structure and units are classes
    triples = emmo_quantity_triples(
        q, iri, type=EMMO.Stress, emmo_version="1.0.3"
    )
    assert triples[0] == (iri, RDF.type, EMMO.Stress)
    assert triples[1][1] == HAS_NUMERICAL_PART
    assert triples[-1] == (iri, HAS_REFERENCE_PART, EMMO.Pascal)

    # Tbox
    triples = emmo_quantity_triples(q, iri, tbox=True)
    assert (iri, RDF.type, OWL.Class) in triples
    assert (iri, RDFS.subClassOf, EMMO.Pressure) in triples
    restrictions = {s: o for s, p, o in triples if p == OWL.onProperty}
    values = {s: o for s, p, o in triples if p == OWL.hasValue}
    assert {restrictions[r]: values[r] for r in restrictions} == {
        DATA_VALUE: Literal(2.5),
        HAS_MEASUREMENT_UNIT: EMMO.Pascal,
    }

    # JSON-LD
    assert emmo_quantity_jsonld(q) == {
        "@type": EMMO.Pressure,
        DATA_VALUE: 2.5,
        HAS_MEASUREMENT_UNIT: {"@id": EMMO.Pascal},
    }
    assert emmo_quantity_jsonld(q, emmo_version="1.0.3") == {
        "@type": EMMO.Pressure,
        HAS_NUMERICAL_PART: {"@type": NUMERICAL, NUMBER_VALUE: 2.5},
        HAS_REFERENCE_PART: {"@id": EMMO.Pascal},
    }


def test_add_quantity_triples():
    """Test adding pint quantities as objects to a triplestore."""
    import pint

    from tripper import OWL, RDF, Triplestore
    from tripper.units import get_ureg
    from tripper.units.units import (
        DATA_VALUE,
        HAS_NUMERICAL_PART,
        UnitError,
    )

    ureg = get_ureg()
    ts = Triplestore(backend="rdflib")
    EX = ts.bind("ex", "http://example.com/")
    ts.add((EX.sample, EX.length, ureg.Quantity("23 m")))
    ts.add_triples(
        [
            (EX.sample, EX.label, "sample"),
            (EX.sample, EX.speed, pint.Quantity("36 km/h")),
        ]
    )

    length = ts.value(EX.sample, EX.length)
    assert length.startswith("_:")
    assert ts.has(length, RDF.type, EMMO.Length)
    assert ts.has(length, DATA_VALUE)
    assert ureg.load_quantity(ts, length) == ureg.Quantity("23 m")

    speed = ts.value(EX.sample, EX.speed)
    assert ts.has(speed, RDF.type, EMMO.Speed)
    assert ureg.load_quantity(ts, speed) == ureg.Quantity("10 m/s")
    assert ts.value(EX.sample, EX.label) == "sample"

    # Use EMMO version of the triplestore
    with pytest.raises(UnitError, match="does not contain EMMO"):
        ts.add((EX.sample, EX.mass, ureg.Quantity("2 kg")), "triplestore")
    assert not ts.has(EX.sample, EX.mass)

    emmo = "https://w3id.org/emmo"
    ts.add_triples(
        [
            (emmo, RDF.type, OWL.Ontology),
            (emmo, OWL.versionIRI, f"{emmo}/1.0.3"),
        ]
    )
    ts.add((EX.sample, EX.mass, ureg.Quantity("2 kg")), "triplestore")
    mass = ts.value(EX.sample, EX.mass)
    assert ts.has(mass, HAS_NUMERICAL_PART)
    assert ureg.load_quantity(ts, mass) == ureg.Quantity("2 kg")


def test_unitless_quantity():
    """Test quantities without unit."""
    from tripper import Triplestore
    from tripper.units import get_ureg
    from tripper.units.units import (
        DATA_VALUE,
        HAS_MEASUREMENT_UNIT,
        HAS_REFERENCE_PART,
        UNIT_ONE,
        emmo_quantity_jsonld,
        emmo_quantity_type,
    )

    ureg = get_ureg()
    q = ureg.Quantity(2.0, "dimensionless")

    # Not converted to an arbitrary dimensionless unit, like Bel
    assert q.to_ontology_units() == q
    assert str(q.to_ontology_units().u) == "dimensionless"
    assert str(ureg.Quantity(2, "m/m").to_ontology_units().u) == (
        "dimensionless"
    )
    # Dimensionless units are kept
    assert str(ureg.Quantity(2, "rad").to_ontology_units().u) == "Radian"

    isq_dimensionless = str(
        ureg._get_tripper_units().ns.ISQDimensionlessQuantity
    )
    assert emmo_quantity_type(q) == isq_dimensionless
    assert emmo_quantity_jsonld(q) == {
        "@type": isq_dimensionless,
        DATA_VALUE: 2.0,
        HAS_MEASUREMENT_UNIT: {"@id": UNIT_ONE},
    }
    assert emmo_quantity_jsonld(q, emmo_version="1.0.3")[
        HAS_REFERENCE_PART
    ] == {"@id": UNIT_ONE}

    # Roundtrip
    ts = Triplestore("rdflib")
    ureg.save_quantity(ts, q, iri="http://example.com/q")
    q2 = ureg.load_quantity(ts, "http://example.com/q")
    assert q2 == q
    assert str(q2.u) == "dimensionless"


def test_get_unit_prefixed_iri():
    """Test UnitRegistry.get_unit() with IRIs of prefixed units."""
    from tripper.units import get_ureg
    from tripper.units.units import UNIT_ONE, MissingUnitError

    ureg = get_ureg()
    assert str(ureg.get_unit(iri=EMMO.MilliMetre)) == "MilliMetre"
    assert str(ureg.get_unit(iri=EMMO.KiloMetre)) == "KiloMetre"
    assert str(ureg.get_unit(iri=EMMO.Metre)) == "Metre"
    assert str(ureg.get_unit(iri=UNIT_ONE)) == "dimensionless"
    assert ureg.Quantity(3, ureg.get_unit(iri=EMMO.MilliMetre)).to(
        "m"
    ).m == pytest.approx(0.003)

    for iri in (
        "https://w3id.org/emmo#NoSuchUnit",
        "https://w3id.org/emmo#EMMO_00000000_0000_0000_0000_000000000000",
        "http://qudt.org/vocab/unit/NoSuchUnit",
    ):
        with pytest.raises(MissingUnitError):
            ureg.get_unit(iri=iri)
    with pytest.raises(MissingUnitError):
        ureg.get_unit(symbol="NoSuchUnit")
