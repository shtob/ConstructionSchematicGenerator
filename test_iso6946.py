import math

from material_database import Material
from construction_models import MaterialLayer, RepetitiveAssembly, MaterialConstruction


def approx(a, b, tol=1e-3):
    return abs(a - b) <= tol


def test_homogeneous_wall_simple():
    # 200mm insulation, lambda=0.04 W/mK, wall orientation (Rsi=0.13, Rse=0.04)
    insul = Material(
        name="Mineral wool",
        material_type="insulation",
        density=30.0,
        thermal_conductivity=0.04,
        fire_resistance_per_mm=0.0,
        hatch_pattern="",
        co2_factor=0.0,
        description="",
        co2_production=0.0,
        co2_transport=0.0,
        co2_installation=0.0,
        co2_end_of_life=0.0,
        recyclability="",
        lifespan=50,
    )
    layer = MaterialLayer(material=insul, thickness=200.0, position=1)
    constr = MaterialConstruction(name="homog", layers=[layer], element_type="wall")
    # R_layer = 0.2/0.04 = 5.0; R_total = 5.0 + 0.13 + 0.04 = 5.17 ⇒ U ≈ 0.1934
    U = constr.thermal_transmittance
    assert approx(U, 1.0 / 5.17, 1e-4)


def test_stud_wall_lower_upper_limits():
    # 195mm studs @ 600mm, width 45mm, member lambda 0.12, infill lambda 0.037, wall
    wood = Material(
        name="C24 wood",
        material_type="wood",
        density=450.0,
        thermal_conductivity=0.12,
        fire_resistance_per_mm=0.0,
        hatch_pattern="",
        co2_factor=0.0,
        description="",
        co2_production=0.0,
        co2_transport=0.0,
        co2_installation=0.0,
        co2_end_of_life=0.0,
        recyclability="",
        lifespan=50,
    )
    wool = Material(
        name="MW 037",
        material_type="insulation",
        density=30.0,
        thermal_conductivity=0.037,
        fire_resistance_per_mm=0.0,
        hatch_pattern="",
        co2_factor=0.0,
        description="",
        co2_production=0.0,
        co2_transport=0.0,
        co2_installation=0.0,
        co2_end_of_life=0.0,
        recyclability="",
        lifespan=50,
    )
    assy = RepetitiveAssembly(member_material=wood, member_width=45.0, spacing=600.0, infill_material=wool)
    layer = MaterialLayer(material=wool, thickness=195.0, position=1, assembly=assy)
    constr = MaterialConstruction(name="stud wall", layers=[layer], element_type="wall")
    # We don't assert exact R_lower/R_upper internals; ensure U is reasonable (~0.2–0.3 for this thickness)
    U = constr.thermal_transmittance
    assert 0.20 <= U <= 0.30


def test_ventilated_cavity_exclusion():
    # Air layer (ventilated) + exterior cladding (ignored), then insulation
    air = Material(
        name="Air cavity",
        material_type="air",
        density=1.2,
        thermal_conductivity=0.025,
        fire_resistance_per_mm=0.0,
        hatch_pattern="",
        co2_factor=0.0,
        description="",
        co2_production=0.0,
        co2_transport=0.0,
        co2_installation=0.0,
        co2_end_of_life=0.0,
        recyclability="",
        lifespan=50,
    )
    cladding = Material(
        name="Cladding",
        material_type="finish",
        density=1200.0,
        thermal_conductivity=0.2,
        fire_resistance_per_mm=0.0,
        hatch_pattern="",
        co2_factor=0.0,
        description="",
        co2_production=0.0,
        co2_transport=0.0,
        co2_installation=0.0,
        co2_end_of_life=0.0,
        recyclability="",
        lifespan=30,
    )
    wool = Material(
        name="MW 040",
        material_type="insulation",
        density=30.0,
        thermal_conductivity=0.04,
        fire_resistance_per_mm=0.0,
        hatch_pattern="",
        co2_factor=0.0,
        description="",
        co2_production=0.0,
        co2_transport=0.0,
        co2_installation=0.0,
        co2_end_of_life=0.0,
        recyclability="",
        lifespan=50,
    )
    # Ordering: interior -> exterior; air at pos 2, cladding at pos 3 should be ignored
    layer1 = MaterialLayer(material=wool, thickness=100.0, position=1)
    layer2 = MaterialLayer(material=air, thickness=25.0, position=2, ventilated=True)
    layer3 = MaterialLayer(material=cladding, thickness=10.0, position=3)
    constr = MaterialConstruction(name="vent cavity", layers=[layer1, layer2, layer3], element_type="wall")
    U = constr.thermal_transmittance
    # Compare to case without air and cladding entirely: expect similar to only 100mm wool
    constr2 = MaterialConstruction(name="ref", layers=[layer1], element_type="wall")
    U2 = constr2.thermal_transmittance
    assert approx(U, U2, 5e-3)


def test_fasteners_term():
    insul = Material(
        name="Mineral wool",
        material_type="insulation",
        density=30.0,
        thermal_conductivity=0.04,
        fire_resistance_per_mm=0.0,
        hatch_pattern="",
        co2_factor=0.0,
        description="",
        co2_production=0.0,
        co2_transport=0.0,
        co2_installation=0.0,
        co2_end_of_life=0.0,
        recyclability="",
        lifespan=50,
    )
    layer = MaterialLayer(material=insul, thickness=200.0, position=1)
    base = MaterialConstruction(name="base", layers=[layer], element_type="wall")
    U_base = base.thermal_transmittance

    with_fast = MaterialConstruction(
        name="with fasteners",
        layers=[layer],
        element_type="wall",
        fasteners_per_m2=4.0,
        fastener_chi_W_per_K=0.002,
    )
    U_fast = with_fast.thermal_transmittance
    # Delta should be n*chi
    assert approx(U_fast - U_base, 4.0 * 0.002, 1e-6)
