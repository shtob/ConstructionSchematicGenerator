"""
Estonian Construction Material Defaults
Based on construction document 2419_PP_EK-7-900_v02_konstruktsioonityybid

This module contains default material properties and templates for Estonian construction standards.
"""

from database_models import MaterialDefaults, DefaultMaterial, db
from flask import current_app
import json

# Default material templates based on Estonian construction types
ESTONIAN_MATERIAL_DEFAULTS = [
    # Concrete Construction Materials
    {
        'function': 'betoonplaat',
        'construction_category': 'KL,PP,VL',
        'default_density': 2400.0,
        'default_thermal_conductivity': 2.1,
        'default_thickness': 200.0,
        'default_profile_width': 'Täisplaat',
        'default_step': '1200mm',
        'default_layer_descriptions': 'Raudbetooni konstruktsioon, C30/37',
        'default_keskkonnaklass': 'XC1',
        'default_kvaliteediklass': 'C30/37',
        'default_reinforcement': 'Ø12/200 kaks suunda',
        'default_example_product': 'Betoonelement.ee tüüpplaat',
        'default_sd_value': 130.0,
        'default_fire_resistance_per_mm': 0.8,
        'default_hatch_pattern': 'ANSI31'
    },
    
    # Thermal Insulation
    {
        'function': 'soojustus',
        'construction_category': 'KL,VS,PP',
        'default_density': 20.0,
        'default_thermal_conductivity': 0.037,
        'default_thickness': 200.0,
        'default_profile_width': '600x1200mm',
        'default_step': '600mm',
        'default_layer_descriptions': 'Vahtpolüstireenplaat, flammidega',
        'default_keskkonnaklass': 'Siseruumid',
        'default_kvaliteediklass': None,
        'default_reinforcement': None,
        'default_example_product': 'EPS100',
        'default_sd_value': 0.5,
        'default_fire_resistance_per_mm': 0.05,
        'default_hatch_pattern': 'INSUL'
    },
    
    # Vapor Barrier
    {
        'function': 'aurutõkke',
        'construction_category': 'KL,VS',
        'default_density': 0.5,
        'default_thermal_conductivity': 0.5,
        'default_thickness': 0.2,
        'default_profile_width': 'Rullmaterj 1.5m',
        'default_step': '1500mm',
        'default_layer_descriptions': 'PE kile, sd≥100m',
        'default_keskkonnaklass': 'Sisekeskkond',
        'default_kvaliteediklass': None,
        'default_reinforcement': None,
        'default_example_product': 'Tyvek VapourBlock',
        'default_sd_value': 100.0,
        'default_fire_resistance_per_mm': 0.0,
        'default_hatch_pattern': 'SOLID'
    },
    
    # Roof Construction
    {
        'function': 'katusekate',
        'construction_category': 'KL',
        'default_density': 5.0,
        'default_thermal_conductivity': 0.2,
        'default_thickness': 5.0,
        'default_profile_width': 'Plekk 0.5mm',
        'default_step': '600mm',
        'default_layer_descriptions': 'Trapetsplekk, tsink-polümeeriga',
        'default_keskkonnaklass': 'Välistingimused',
        'default_kvaliteediklass': None,
        'default_reinforcement': None,
        'default_example_product': 'Ruukki T35',
        'default_sd_value': 0.1,
        'default_fire_resistance_per_mm': 0.0,
        'default_hatch_pattern': 'STEEL'
    },
    
    # Timber Frame
    {
        'function': 'puittala',
        'construction_category': 'VS,KL',
        'default_density': 500.0,
        'default_thermal_conductivity': 0.13,
        'default_thickness': 150.0,
        'default_profile_width': '50x150mm',
        'default_step': '600mm',
        'default_layer_descriptions': 'Kuuse puitmaterjal, C24',
        'default_keskkonnaklass': 'NTR 20',
        'default_kvaliteediklass': 'C24',
        'default_reinforcement': None,
        'default_example_product': 'Estonian Cell timber',
        'default_sd_value': 1.0,
        'default_fire_resistance_per_mm': 0.3,
        'default_hatch_pattern': 'WOOD'
    },
    
    # Foundation/Basement Elements
    {
        'function': 'alusmüür',
        'construction_category': 'SO',
        'default_density': 2400.0,
        'default_thermal_conductivity': 2.1,
        'default_thickness': 250.0,
        'default_profile_width': 'Monoliitvalu',
        'default_step': 'Pidev',
        'default_layer_descriptions': 'Veekindel betoon, C25/30',
        'default_keskkonnaklass': 'XC2',
        'default_kvaliteediklass': 'C25/30',
        'default_reinforcement': 'Ø16/150 kaks suunda',
        'default_example_product': 'Monoliitvalu betoon',
        'default_sd_value': 130.0,
        'default_fire_resistance_per_mm': 0.8,
        'default_hatch_pattern': 'ANSI31'
    },
    
    # Interior Wall Materials
    {
        'function': 'siseviimistlus',
        'construction_category': 'SS',
        'default_density': 850.0,
        'default_thermal_conductivity': 0.25,
        'default_thickness': 12.5,
        'default_profile_width': '1200x2600mm',
        'default_step': '600mm',
        'default_layer_descriptions': 'Kipsplaat, niiskuskindel',
        'default_keskkonnaklass': 'Siseruumid',
        'default_kvaliteediklass': 'GKBI',
        'default_reinforcement': None,
        'default_example_product': 'Knauf GKB',
        'default_sd_value': 10.0,
        'default_fire_resistance_per_mm': 0.5,
        'default_hatch_pattern': 'GYPSUM'
    },
    
    # Floor Screed
    {
        'function': 'põrandasegu',
        'construction_category': 'PP',
        'default_density': 2000.0,
        'default_thermal_conductivity': 1.4,
        'default_thickness': 70.0,
        'default_profile_width': 'Valamissegu',
        'default_step': 'Pidev',
        'default_layer_descriptions': 'Tsement-liiva segu, M150',
        'default_keskkonnaklass': 'Siseruumid',
        'default_kvaliteediklass': 'M150',
        'default_reinforcement': 'Terasvõrk Ø5/150x150',
        'default_example_product': 'Weber.floor 4350',
        'default_sd_value': 35.0,
        'default_fire_resistance_per_mm': 0.3,
    'default_hatch_pattern': 'CONCRE'
    }
]

# Enhanced default materials with Estonian construction standards
ENHANCED_DEFAULT_MATERIALS = [
    # New: Bauroc ECOTERM+ AAC block (autoclaved aerated concrete)
    # λ = 0.072 W/mK per product datasheet; density varies by product series. Use 300 kg/m³ as a sensible design value.
    {
        'name': 'Bauroc ECOTERM+',
        'material_type': 'masonry',
        'density': 300.0,
        'thermal_conductivity': 0.072,
        'fire_resistance_per_mm': 0.8,
        'hatch_pattern': 'ANSI31',
        'description': 'Autoklaavitud poorbetoon (AAC) plokk välisseintele; Bauroc ECOTERM+ seeria. λ=0.072 W/mK.',
        'function': 'masonry',
        'profile_width': '200–375mm',
        'step': 'pidev',
        'layer_descriptions': 'Bauroc ECOTERM+ AAC plokk; sobib välisseintele, kõrge soojapidavus',
        'keskkonnaklass': 'Välistingimused',
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'Bauroc ECOTERM+',
        'sd_value': 5.0,
        'co2_factor': 0.10,
        'co2_production': 70.0,
        'co2_transport': 6.0,
        'co2_installation': 2.0,
        'co2_end_of_life': 15.0,
        'recyclability': 'Medium',
        'lifespan': 75
    },
    {
        'name': 'EPS insulation board',
        'material_type': 'insulation',
        'density': 20.0,
        'thermal_conductivity': 0.037,
        'fire_resistance_per_mm': 0.05,
        'hatch_pattern': 'INSUL',
        'description': 'Vahtpolüstireenplaat soojustuseks',
        'function': 'soojustus',
        'profile_width': '600x1200mm',
        'step': '600mm',
        'layer_descriptions': 'Flammiga kinnitatud EPS plaat',
        'keskkonnaklass': 'Siseruumid',
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'EPS100 Swisspor',
        'sd_value': 0.5,
        'co2_factor': 0.08,
        'co2_production': 95.0,
        'co2_transport': 5.0,
        'co2_installation': 2.0,
        'co2_end_of_life': 15.0,
        'recyclability': 'Medium',
        'lifespan': 50
    },
    # Added for predefined construction types: mineral wool infill
    {
        'name': 'Mineral wool insulation',
        'material_type': 'insulation',
        'density': 35.0,
        'thermal_conductivity': 0.035,
        'fire_resistance_per_mm': 0.06,
        'hatch_pattern': 'INSUL',
        'description': 'Mineraalvill soojusisolatsioon',
        'function': 'soojustus',
        'profile_width': '600x1200mm',
        'step': '600mm',
        'layer_descriptions': 'Mineraalvill, tavaline soojusisolatsioon',
        'keskkonnaklass': 'Siseruumid',
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'Paroc eXtra / Isover KL',
        'sd_value': 0.5,
        'co2_factor': 0.07,
        'co2_production': 30.0,
        'co2_transport': 4.0,
        'co2_installation': 1.0,
        'co2_end_of_life': 10.0,
        'recyclability': 'High',
        'lifespan': 50
    },
    
    {
    'name': 'Kipsplaat (12.5mm)',
        'material_type': 'finish',
        'density': 850.0,
        'thermal_conductivity': 0.25,
        'fire_resistance_per_mm': 0.5,
        'hatch_pattern': 'GYPSUM',
        'description': 'Niiskuskindel kipsplaat',
        'function': 'siseviimistlus',
        'profile_width': '1200x2600mm',
        'step': '600mm',
        'layer_descriptions': 'Kipsplaat, niiskuskindel GKBI',
        'keskkonnaklass': 'Siseruumid',
        'kvaliteediklass': 'GKBI',
        'reinforcement': None,
        'example_product': 'Knauf GKB',
        'sd_value': 10.0,
        'co2_factor': 0.05,
        'co2_production': 35.0,
        'co2_transport': 3.0,
        'co2_installation': 1.0,
        'co2_end_of_life': 2.0,
        'recyclability': 'High',
        'lifespan': 30
    },
    
    {
        'name': 'Timber C24 structural',
        'material_type': 'timber',
        'density': 500.0,
        'thermal_conductivity': 0.13,
        'fire_resistance_per_mm': 0.3,
        'hatch_pattern': 'WOOD',
        'description': 'Kuuse konstruktsioonipuit',
        'function': 'puittala',
        'profile_width': '50x150mm',
        'step': '600mm',
        'layer_descriptions': 'Kuuse materjal, C24 tugevusklass',
        'keskkonnaklass': 'NTR 20',
        'kvaliteediklass': 'C24',
        'reinforcement': None,
        'example_product': 'Estonian Cell C24',
        'sd_value': 1.0,
        'co2_factor': -0.8,  # Negative due to carbon storage
        'co2_production': 20.0,
        'co2_transport': 8.0,
        'co2_installation': 3.0,
        'co2_end_of_life': -50.0,  # Carbon storage benefit
        'recyclability': 'High',
        'lifespan': 60
    },
    # Simple membrane (vapour / wind barrier) placeholders if not already present
    {
        'name': 'PE aurutõke 0.2mm',
        'material_type': 'membrane',
        'density': 950.0,
        'thermal_conductivity': 0.2,
        'fire_resistance_per_mm': 0.01,
        'hatch_pattern': 'SOLID',
        'description': 'Polüetüleen aurutõkkekile',
        'function': 'aurutõkke',
        'profile_width': 'Rull 1.5m',
        'step': 'continuous',
        'layer_descriptions': 'PE aurutõke sd≥100m',
        'keskkonnaklass': 'Sisekeskkond',
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'Tyvek VapourBlock',
        'sd_value': 100.0,
        'co2_factor': 0.05,
        'co2_production': 5.0,
        'co2_transport': 1.0,
        'co2_installation': 0.5,
        'co2_end_of_life': 2.0,
        'recyclability': 'Medium',
        'lifespan': 30
    },
    {
        'name': 'Tuulutuskile 0.2mm',
        'material_type': 'membrane',
        'density': 900.0,
        'thermal_conductivity': 0.2,
        'fire_resistance_per_mm': 0.01,
        'hatch_pattern': 'SOLID',
        'description': 'Tuulutuskile / wind barrier film',
        'function': 'aurutõkke',
        'profile_width': 'Rull 1.5m',
        'step': 'continuous',
        'layer_descriptions': 'Tuule- ja niiskustõke',
        'keskkonnaklass': 'Välistingimused',
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'Tyvek HouseWrap',
        'sd_value': 0.5,
        'co2_factor': 0.05,
        'co2_production': 5.0,
        'co2_transport': 1.0,
        'co2_installation': 0.5,
        'co2_end_of_life': 2.0,
        'recyclability': 'Medium',
        'lifespan': 30
    },
    {
        'name': 'Alusroov',
        'material_type': 'timber',
        'density': 500.0,
        'thermal_conductivity': 0.13,
        'fire_resistance_per_mm': 0.3,
        'hatch_pattern': 'WOOD',
        'description': 'Ventilatsiooniliist / battens',
        'function': 'puittala',
        'profile_width': '45x45mm',
        'step': '600mm',
        'layer_descriptions': 'Vertikaalne tuulutusroov',
        'keskkonnaklass': 'Välistingimused',
        'kvaliteediklass': 'C24',
        'reinforcement': None,
    'example_product': 'Standard battens',
        'sd_value': 1.0,
        'co2_factor': -0.6,
        'co2_production': 15.0,
        'co2_transport': 5.0,
        'co2_installation': 2.0,
        'co2_end_of_life': -20.0,
        'recyclability': 'High',
        'lifespan': 40
    },
    {
        'name': 'Välislaudis 22mm',
        'material_type': 'timber',
        'density': 480.0,
        'thermal_conductivity': 0.13,
        'fire_resistance_per_mm': 0.25,
        'hatch_pattern': 'WOOD',
        'description': 'Välisvoodrilaud',
        'function': 'puittala',
        'profile_width': '22mm',
        'step': 'continuous',
        'layer_descriptions': 'Horisontaalne välislaudis',
        'keskkonnaklass': 'Välistingimused',
        'kvaliteediklass': 'C24',
        'reinforcement': None,
        'example_product': 'Hööveldatud laudis',
        'sd_value': 1.0,
        'co2_factor': -0.7,
        'co2_production': 18.0,
        'co2_transport': 6.0,
        'co2_installation': 2.0,
        'co2_end_of_life': -25.0,
        'recyclability': 'High',
        'lifespan': 50
    },
    {
        'name': 'Tuuletõkke kivivill 15mm',
        'material_type': 'insulation',
        'density': 140.0,
        'thermal_conductivity': 0.037,
        'fire_resistance_per_mm': 0.08,
        'hatch_pattern': 'HARD_INS',
        'description': 'Kõva tuuletõkke mineraalvill plaat',
        'function': 'soojustus',
        'profile_width': '600x1200mm',
        'step': '600mm',
        'layer_descriptions': 'Tuuletõkke kivivill plaat',
        'keskkonnaklass': 'Välistingimused',
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'Paroc WAS 25t / Rockwool Frontrock',
        'sd_value': 0.8,
        'co2_factor': 0.10,
        'co2_production': 35.0,
        'co2_transport': 4.0,
        'co2_installation': 1.0,
        'co2_end_of_life': 8.0,
        'recyclability': 'High',
        'lifespan': 50
    },
    {
        'name': 'Composite viimistlusplaat 4mm',
        'material_type': 'finish',
        'density': 1700.0,
        'thermal_conductivity': 0.45,
        'fire_resistance_per_mm': 0.05,
        'hatch_pattern': 'PLAST',
        'description': 'Komposiit viimistlusplaat (nt Alucobond / HPL)',
        'function': 'siseviimistlus',
        'profile_width': '4mm',
        'step': 'continuous',
        'layer_descriptions': 'Komposiit viimistlusplaat',
        'keskkonnaklass': 'Välistingimused',
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'Alucobond 4mm',
        'sd_value': 50.0,
        'co2_factor': 0.20,
        'co2_production': 55.0,
        'co2_transport': 5.0,
        'co2_installation': 2.0,
        'co2_end_of_life': 10.0,
        'recyclability': 'Medium',
        'lifespan': 40
    }
]


def initialize_estonian_material_system():
    """Initialize the Estonian material defaults system"""
    try:
        # Create tables if they don't exist
        db.create_all()
        
        # Clear existing material defaults
        MaterialDefaults.query.delete()
        
        # Add material default templates
        for template_data in ESTONIAN_MATERIAL_DEFAULTS:
            template = MaterialDefaults(**template_data)
            db.session.add(template)
        
        # Add enhanced default materials
        for material_data in ENHANCED_DEFAULT_MATERIALS:
            # Check if material already exists
            existing = DefaultMaterial.query.filter_by(name=material_data['name']).first()
            if not existing:
                material = DefaultMaterial(**material_data)
                db.session.add(material)
        
        db.session.commit()
        print(f"✓ Initialized {len(ESTONIAN_MATERIAL_DEFAULTS)} material templates")
        print(f"✓ Added {len(ENHANCED_DEFAULT_MATERIALS)} enhanced default materials")

        # Ensure existing 'Mineral wool insulation' default uses λ=0.035 W/mK (WLG 035)
        try:
            mw = DefaultMaterial.query.filter_by(name='Mineral wool insulation').first()
            if mw and abs(float(mw.thermal_conductivity) - 0.035) > 1e-6:
                mw.thermal_conductivity = 0.035
                db.session.commit()
                print('✓ Updated Mineral wool insulation λ to 0.035 W/mK')
        except Exception as _mw_err:
            print(f"Warning: could not update Mineral wool insulation λ: {_mw_err}")

        # Seed a default construction example (predefined construction type) if not present
        try:
            from database_models import ConstructionExample
            existing_example = ConstructionExample.query.filter_by(name='VS-01', is_default=True).first()
            # Only seed if not present; never overwrite existing (admin may have customized)
            if not existing_example:
                # Updated predefined construction per new specification
                # 1-2: Double gypsum layers (12.5mm each)
                # 3: Plain mineral wool layer (no frame)
                # 4: 245mm mineral wool with 45x245 timber members @ 600 c/c (assembly)
                # 5: 15mm hard wind barrier mineral wool
                # 6: 22mm air cavity with 22x70 timber members @ 400 c/c (assembly)
                # 7: Second 22mm air cavity layer with perpendicular members (modeled as assembly with same parameters)
                # 8: 4mm composite finish plate
                layers = [
                    { 'position': 1, 'thickness': 12.5, 'material_name': 'Kipsplaat (12.5mm)' },
                    { 'position': 2, 'thickness': 12.5, 'material_name': 'Kipsplaat (12.5mm)' },
                    { 'position': 3, 'thickness': 50.0, 'material_name': 'Mineral wool insulation' },
                    { 'position': 4, 'thickness': 245.0, 'material_name': 'Mineral wool insulation', 'assembly': {
                        'member_material_name': 'Timber C24 structural',
                        'member_width': 45.0,
                        'spacing': 600.0,
                        'infill_material_name': 'Mineral wool insulation'
                    } },
                    { 'position': 5, 'thickness': 15.0, 'material_name': 'Tuuletõkke kivivill 15mm' },
                    { 'position': 6, 'thickness': 22.0, 'material_name': 'air cavity', 'assembly': {
                        'member_material_name': 'Alusroov',
                        'member_width': 22.0,
                        'spacing': 400.0,
                        'infill_material_name': 'air cavity'
                    } },
                    { 'position': 7, 'thickness': 22.0, 'material_name': 'air cavity', 'assembly': {
                        'member_material_name': 'Alusroov',
                        'member_width': 22.0,
                        'spacing': 400.0,
                        'infill_material_name': 'air cavity'
                    } },
                    { 'position': 8, 'thickness': 4.0, 'material_name': 'Composite viimistlusplaat 4mm' }
                ]

                example = ConstructionExample(
                    name='VS-01',
                    description='Standard Timber Frame Wall',
                    element_name='wall',
                    is_default=True,
                    layers_json=json.dumps(layers)
                )
                db.session.add(example)
                db.session.commit()
                print('✓ Seeded default construction example: Standard Timber Frame Wall')
            # Add simple concrete + insulation wall example
            # Replace VS-02 with mapped timber frame + composite cladding wall per provided spec
            vs02_name = 'VS-02'
            existing_vs02 = ConstructionExample.query.filter_by(name=vs02_name, is_default=True).first()
            # Do not overwrite admin-customized VS-02; only create if missing
            if not existing_vs02:
                vs02_layers = [
                { 'position': 1, 'thickness': 12.5, 'material_name': 'Kipsplaat (12.5mm)', 'description': 'Viimistlus – vt. SA osast' },
                { 'position': 2, 'thickness': 12.5, 'material_name': 'Kipsplaat (12.5mm)', 'description': 'Kipsplaadid – 2×12,5 mm' },
                { 'position': 3, 'thickness': 70.0, 'material_name': 'Mineral wool insulation', 'description': 'Metallkarkass 66 mm – mineraalvill 70 mm (nt. Isover Acoustic), tihedus min. 15 kg/m³' },
                { 'position': 4, 'thickness': 0.0, 'material_name': 'PE aurutõke 0.2mm', 'description': 'Aurutõke' },
                { 'position': 5, 'thickness': 195.0, 'material_name': 'Mineral wool insulation', 'description': 'Puitkarkass – h = 195 mm, 45×195 mm, s = 600 mm; karkassi vahel mineraalvillast soojustusplaadid 200 mm; vähemalt 1 vahepruss terve kandva elemendi/korruse kõrguses', 'assembly': {
                    'member_material_name': 'Timber C24 structural',
                    'infill_material_name': 'Mineral wool insulation',
                    'member_width': 45.0,
                    'spacing': 600.0,
                    'rotate90': False
                } },
                { 'position': 6, 'thickness': 45.0, 'material_name': 'Mineral wool insulation', 'description': 'Puitroov 45×45 mm – horisontaalne puitroov 45×45 mm, samm 400 mm; roovi vahel mineraalvillast soojustusplaadid 50 mm', 'assembly': {
                    'member_material_name': 'Alusroov',
                    'infill_material_name': 'Mineral wool insulation',
                    'member_width': 45.0,
                    'spacing': 400.0,
                    'rotate90': False
                } },
                { 'position': 7, 'thickness': 0.0, 'material_name': 'windproof membrane', 'description': 'Tuuletõke – tuuletõkke kipsplaat või tuuletõkkekangas' },
                { 'position': 8, 'thickness': 28.0, 'material_name': 'air cavity', 'description': 'Tuulutusroov/-vahe – 28 mm; vertikaalne roov 28×70 mm, põhikarkassi sammuga', 'assembly': {
                    'member_material_name': 'Alusroov',
                    'member_width': 28.0,
                    'spacing': 600.0,
                    'infill_material_name': 'air cavity',
                    'rotate90': False
                } },
                { 'position': 9, 'thickness': 28.0, 'material_name': 'air cavity', 'description': 'Alusroov – horisontaalne roov 28×70 mm, samm vastavalt komposiitplaadi tootja juhistele', 'assembly': {
                    'member_material_name': 'Alusroov',
                    'member_width': 28.0,
                    'spacing': 300.0,
                    'infill_material_name': 'air cavity',
                    'rotate90': True
                } },
                { 'position': 10, 'thickness': 4.0, 'material_name': 'Composite viimistlusplaat 4mm', 'description': 'Komposiitplaat – 4 mm komposiitplaat Larson FR, vt. AR osast' }
                ]
                vs02_example = ConstructionExample(
                    name=vs02_name,
                    description='Välissein – puitkarkass komposiitplaadiga',
                    element_name='wall',
                    is_default=True,
                    layers_json=json.dumps(vs02_layers)
                )
                db.session.add(vs02_example)
                db.session.commit()
                print(f'✓ Seeded default construction example: {vs02_name} (timber frame + composite cladding)')

            # Seed VS-04 (3-layer sandwich wall) with required materials if missing
            try:
                from database_models import DefaultMaterial
                # Materials payload
                seed_materials = [
                    {
                        'name': 'RB-sisekiht C30/37 (sw-paneel)',
                        'material_type': 'concrete',
                        'density': 2400.0,
                        'thermal_conductivity': 1.80,
                        'fire_resistance_per_mm': 1.0,
                        'hatch_pattern': 'ANSI31',
                        'description': '3-kihilise sw-paneeli raudbetoonist sisekiht; MUO-A (sise), keskkonnaklass XC1; armeering #8-150 B500B kahes kihis; c_nom 35 mm.',
                        'kvaliteediklass': 'C30/37',
                        'keskkonnaklass': 'XC1',
                        'reinforcement': '#8-150 B500B, 2 kihis',
                        'layer_descriptions': 'Sisekihi sisepind MUO-A / BÜ4/2010; v/t ≤ 0,55; tsemendisisaldus ≥ 280 kg/m³; ehitusniiskus enne viimistlust eemaldunud (SisetöödeRYL 2013).',
                        'recyclability': 'Medium',
                        'lifespan': 100
                    },
                    {
                        'name': 'PIR soojustusplaat FF-PIR',
                        'material_type': 'insulation',
                        'density': 32.0,
                        'thermal_conductivity': 0.022,
                        'fire_resistance_per_mm': 0.0,
                        'hatch_pattern': 'INSUL',
                        'description': 'PIR soojustusplaat (Finnfoam FF-PIR); diagonaalsidemed Peikko PD.',
                        'example_product': 'Finnfoam FF-PIR',
                        'layer_descriptions': 'λD = 0,022 W/mK (EN 12667); veeimavus lühiajaline ≤ 1 kg/m² (EVS-EN ISO 29767); nimisurvetugevus 10% deformeerumisel 100 kN/m² (EN 826).',
                        'recyclability': 'High',
                        'lifespan': 60
                    },
                    {
                        'name': 'RB-väliskiht C30/37 (vormipinnaga)',
                        'material_type': 'concrete',
                        'density': 2400.0,
                        'thermal_conductivity': 1.80,
                        'fire_resistance_per_mm': 1.0,
                        'hatch_pattern': 'ANSI31',
                        'description': '3-kihilise sw-paneeli raudbetoonist väliskiht; vormipinnaga hall betoon; MUO-A (välispind).',
                        'kvaliteediklass': 'C30/37',
                        'keskkonnaklass': 'XC4+XF1+KK1',
                        'reinforcement': '#6-150 B500B',
                        'layer_descriptions': 'Väliskihi välispind MUO-A / BÜ4/2010; v/t ≤ 0,50; tsemendisisaldus ≥ 300 kg/m³; c_nom 35 mm; ehitusniiskus enne tiheda katte paigaldamist eemaldunud (SisetöödeRYL 2013).',
                        'recyclability': 'Medium',
                        'lifespan': 100
                    }
                ]
                created_mats = 0
                for m in seed_materials:
                    exists = DefaultMaterial.query.filter_by(name=m['name']).first()
                    if not exists:
                        dm = DefaultMaterial(
                            name=m['name'],
                            material_type=m['material_type'],
                            density=m.get('density', 0.0),
                            thermal_conductivity=m.get('thermal_conductivity', 0.2),
                            fire_resistance_per_mm=m.get('fire_resistance_per_mm', 0.0),
                            hatch_pattern=m.get('hatch_pattern', 'ANSI31'),
                            description=m.get('description', ''),
                            kvaliteediklass=m.get('kvaliteediklass'),
                            keskkonnaklass=m.get('keskkonnaklass'),
                            reinforcement=m.get('reinforcement'),
                            example_product=m.get('example_product'),
                            sd_value=m.get('sd_value'),
                            co2_factor=m.get('co2_factor', 0.0),
                            co2_production=m.get('co2_production', 0.0),
                            co2_transport=m.get('co2_transport', 0.0),
                            co2_installation=m.get('co2_installation', 0.0),
                            co2_end_of_life=m.get('co2_end_of_life', 0.0),
                            recyclability=m.get('recyclability', 'Medium'),
                            lifespan=m.get('lifespan', 50)
                        )
                        db.session.add(dm)
                        created_mats += 1
                if created_mats:
                    db.session.commit()
                    print(f'✓ Seeded {created_mats} default material(s) for VS-04')

                # Construction VS-04
                vs04 = ConstructionExample.query.filter_by(name='VS-04', is_default=True).first()
                if not vs04:
                    vs04_layers = [
                        {
                            'position': 1,
                            'material_name': 'RB-sisekiht C30/37 (sw-paneel)',
                            'thickness': 180.0,
                            'description': '3-kihilise sw-paneeli rb-sisekiht,\n- paksus 180 mm\n- armeeringuks kahes kihis võrk #8-150 B500B;\n- kvaliteediklass: sisekihi sisepind MUO-A / vastavalt BÜ4/2010\n- keskkonnaklass XC1 \n- nõuded betoonile: tugevusklass C30/37, töödeldavus max S3, vesi-tsementsuhe max 0,55  \n  tsemendisisaldus min 280 kg/m³, kaitsekiht c/nom= 35mm\n- betooni ehitusniiskus enne tiheda seinakatte paigaldamist küllaldaselt eemaldunud / vastavalt SisetöödeRYL 2013'
                        },
                        {
                            'position': 2,
                            'material_name': 'PIR soojustusplaat FF-PIR',
                            'thickness': 140.0,
                            'description': '140 mm PIR soojustusplaat (Finnfoam FF-PIR + diagonaalsidemed Peikko PD)\n- soojuserijuhtivustegur: l/d = 0,022 W/mK (EN 12667)\n- veeimavus lühiajaline ≤1 kg/m² (EVS-EN ISO 29767)\n- koormustaluvus: lühiajaline nimisurvetugevus 10%-sel deformatsioonil 100 kN/m2 (EN 826)'
                        },
                        {
                            'position': 3,
                            'material_name': 'RB-väliskiht C30/37 (vormipinnaga)',
                            'thickness': 80.0,
                            'description': '3-kihilise sw-paneeli rb-väliskiht -vormipinnaga hall betoon (vt. täpsemalt projekti arhitektuurne osa), \n- paksus 80 mm\n- sarrusvõrk #6-150 B500B\n- kvaliteediklass: väliskihi välispind MUO-A / vastavalt BÜ4/2010\n- keskkonnaklass XC4+XF1+KK1\n- nõuded betoonile: tugevusklass C30/37, töödeldavus max S3, vesi-tsementsuhe max 0,50  \n  tsemendisisaldus min 300 kg/m³, kaitsekiht c/nom= 35mm\n- betooni ehitusniiskus enne tiheda seinakatte paigaldamist küllaldaselt eemaldunud / vastavalt SisetöödeRYL 2013'
                        }
                    ]
                    vs04 = ConstructionExample(
                        name='VS-04',
                        description='3-kihiline sw-paneel: sisekiht (kandev) + PIR + väliskiht',
                        element_name='wall',
                        is_default=True,
                        layers_json=json.dumps(vs04_layers)
                    )
                    db.session.add(vs04)
                    db.session.commit()
                    print('✓ Seeded default construction example: VS-04 (3-kihiline sw-paneel)')
            except Exception as vs04_err:
                print(f"Warning: failed to seed VS-04 and its materials: {vs04_err}")
        except Exception as ce_err:
            print(f"Warning: failed to seed default construction example: {ce_err}")
        return True
        
    except Exception as e:
        db.session.rollback()
        print(f"Error initializing Estonian material system: {e}")
        return False


# Simple material templates for frontend auto-population
MATERIAL_TEMPLATES = {
    'concrete': {
        'name': 'Concrete Template',
        'material_type': 'concrete',
        'density': 2400,
        'thermal_conductivity': 1.7,
        'co2_factor': 0.12,
        'profile_width': '200mm',
        'step': 'solid',
        'keskkonnaklass': 'XC1',
        'kvaliteediklass': 'C30/37',
        'reinforcement': 'A500B ⌀12 c/c 150/150',
        'example_product': 'Standard concrete mix C30/37',
        'sd_value': None,
        'layer_descriptions': 'Reinforced concrete structural element',
    'fire_resistance_per_mm': 0.5,
    'hatch_pattern': 'CONCRE'
    },
    'insulation': {
        'name': 'Insulation Template',
        'material_type': 'insulation',
        'density': 35,
        'thermal_conductivity': 0.035,
        'co2_factor': 0.02,
        'profile_width': '100mm',
        'step': None,
        'keskkonnaklass': None,
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'Paroc eXtra or equivalent',
        'sd_value': 0.05,
        'layer_descriptions': 'Thermal insulation board',
        'fire_resistance_per_mm': 0.1
    },
    'steel': {
        'name': 'Steel Template',
        'material_type': 'steel',
        'density': 7850,
        'thermal_conductivity': 50.0,
        'co2_factor': 1.8,
        'profile_width': 'HEA160',
        'step': 'c/c 1200',
        'keskkonnaklass': 'C4',
        'kvaliteediklass': 'S355',
        'reinforcement': None,
        'example_product': 'S355 structural steel',
        'sd_value': None,
        'layer_descriptions': 'Structural steel frame',
        'fire_resistance_per_mm': 0.02
    },
    'vapour_barrier': {
        'name': 'Vapour Barrier Template',
        'material_type': 'membrane',
        'density': 950,
        'thermal_conductivity': 0.2,
        'co2_factor': 0.05,
        'profile_width': '0.2mm',
        'step': 'continuous',
        'keskkonnaklass': None,
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'PE vapour barrier 0.2mm',
        'sd_value': 50.0,
        'layer_descriptions': 'Vapour control membrane',
        'fire_resistance_per_mm': 0.01
    },
    'timber': {
        'name': 'Timber Template',
        'material_type': 'timber',
        'density': 500,
        'thermal_conductivity': 0.13,
        'co2_factor': -0.8,
        'profile_width': '45x195',
        'step': 'c/c 600',
        'keskkonnaklass': None,
        'kvaliteediklass': 'C24',
        'reinforcement': None,
        'example_product': 'Structural timber C24',
        'sd_value': None,
        'layer_descriptions': 'Structural timber frame',
        'fire_resistance_per_mm': 0.8
    },
    'waterproofing': {
        'name': 'Waterproofing Template',
        'material_type': 'membrane',
        'density': 1200,
        'thermal_conductivity': 0.2,
        'co2_factor': 0.08,
        'profile_width': '3mm',
        'step': 'continuous',
        'keskkonnaklass': None,
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'Modified bitumen membrane 3mm',
        'sd_value': 1000.0,
        'layer_descriptions': 'Waterproof membrane',
        'fire_resistance_per_mm': 0.05
    },
    'masonry': {
        'name': 'Masonry Template',
        'material_type': 'masonry',
        'density': 1800,
        'thermal_conductivity': 0.8,
        'co2_factor': 0.15,
        'profile_width': '190mm',
        'step': 'continuous',
        'keskkonnaklass': 'XC1',
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'Clay brick masonry 190mm',
        'sd_value': None,
        'layer_descriptions': 'Structural masonry wall',
        'fire_resistance_per_mm': 1.2
    },
    'finishing': {
        'name': 'Finishing Template',
        'material_type': 'finishing',
        'density': 1400,
        'thermal_conductivity': 0.7,
        'co2_factor': 0.03,
        'profile_width': '15mm',
        'step': 'continuous',
        'keskkonnaklass': None,
        'kvaliteediklass': None,
        'reinforcement': None,
        'example_product': 'Gypsum plaster 15mm',
        'sd_value': None,
        'layer_descriptions': 'Interior finish layer',
        'fire_resistance_per_mm': 0.3
    }
}

def get_material_defaults_by_function(function):
    """Get default values for a specific material function"""
    # First try database lookup
    defaults = MaterialDefaults.query.filter_by(function=function).first()
    if defaults:
        return defaults.to_dict()
    
    # Fallback to simple templates
    return MATERIAL_TEMPLATES.get(function)


def get_available_functions():
    """Get all available material functions"""
    functions = db.session.query(MaterialDefaults.function).all()
    return [f[0] for f in functions]


def get_functions_by_category(category):
    """Get material functions filtered by construction category"""
    functions = MaterialDefaults.query.filter(
        MaterialDefaults.construction_category.contains(category)
    ).all()
    return [f.to_dict() for f in functions]