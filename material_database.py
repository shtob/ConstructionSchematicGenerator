"""
Material Database
Contains properties for construction materials including Estonian standards
"""

from dataclasses import dataclass
from typing import Dict, List, Optional
import json

@dataclass
class Material:
        """Represents a construction material with all its properties"""
        name: str
        material_type: str  # concrete, insulation, steel, etc.
        density: float  # kg/m³
        thermal_conductivity: float  # W/mK
        fire_resistance_per_mm: float  # minutes per mm thickness (0 for non-fire-resistant materials)
        hatch_pattern: str  # DXF hatch pattern name
        co2_factor: float = 0.0  # kg CO₂ equivalent per kg of material (total lifecycle)
        description: str = ""
        # Detailed lifecycle CO2 breakdown
        co2_production: float = 0.0  # A1-A3: Raw material extraction, transport, manufacturing
        co2_transport: float = 0.0   # A4: Transport to building site
        co2_installation: float = 0.0  # A5: Installation process
        co2_end_of_life: float = 0.0   # C1-C4: Deconstruction, transport, waste processing, disposal
        recyclability: str = "Low"     # Recyclability rating: Low, Medium, High
        lifespan: int = 50            # Expected lifespan in years
        # Optional: detailed stage fields (prefer when present)
        a1a3_gwp_tot: Optional[float] = None  # GWPTOT A1-A3 (kgCO2e/kg)
        a1a3_gwp_fossil: Optional[float] = None
        a1a3_gwp_biogenic: Optional[float] = None
        a1a3_gwp_luluc: Optional[float] = None
        ef_c3: Optional[float] = None  # EF C3 (kgCO2e/kg)
        ef_c4: Optional[float] = None  # EF C4 (kgCO2e/kg)

        def __post_init__(self):
                """Validate material properties"""
                if self.density <= 0:
                        raise ValueError(f"Density must be positive for {self.name}")
                if self.thermal_conductivity < 0:
                        raise ValueError(f"Thermal conductivity cannot be negative for {self.name}")
                # Prefer stage-specific fields if provided; keep backwards-compatible totals
                try:
                        if isinstance(self.a1a3_gwp_tot, (int, float)):
                                self.co2_production = float(self.a1a3_gwp_tot)
                        eol_parts = []
                        if isinstance(self.ef_c3, (int, float)):
                                eol_parts.append(float(self.ef_c3))
                        if isinstance(self.ef_c4, (int, float)):
                                eol_parts.append(float(self.ef_c4))
                        if eol_parts:
                                self.co2_end_of_life = sum(eol_parts)
                        self.co2_factor = (
                                float(self.co2_production)
                                + float(self.co2_transport)
                                + float(self.co2_installation)
                                + float(self.co2_end_of_life)
                        )
                except Exception:
                        # Do not fail construction if enrichment fails
                        pass


class MaterialDatabase:
    """Database of construction materials with Estonian standards"""
    
    def __init__(self):
        """Initialize with predefined materials"""
        self.materials: Dict[str, Material] = {}
        self._load_default_materials()
    
    def _load_default_materials(self):
        """Load default Estonian construction materials"""
        
        # Concrete materials with detailed CO2 lifecycle data
        # Fire resistance per mm: concrete typically provides 0.6-1.2 minutes per mm
        concrete_materials = [
            # C25/30 variants
            Material("C25/30 armeerimata", "concrete", 2350, 1.80, 0.9, "ANSI31", 0.12,
                    "C25/30 concrete, 0% reinforcement", 0.106, 0.015, 0.003, 0.002, "Medium", 80,
                    a1a3_gwp_tot=0.106),
            Material("C25/30 armeeritud 1%", "concrete", 0.99*2350 + 0.01*7850, 2.00, 0.9, "ANSI31", 0.12,
                    "C25/30 concrete, 1% reinforcement", 0.106, 0.015, 0.003, 0.002, "Medium", 80,
                    a1a3_gwp_tot=0.106),
            Material("C25/30 armeeritud 2%", "concrete", 0.98*2350 + 0.02*7850, 2.30, 0.9, "ANSI31", 0.12,
                    "C25/30 concrete, 2% reinforcement", 0.106, 0.015, 0.003, 0.002, "Medium", 80,
                    a1a3_gwp_tot=0.106),
            # C30/37 variants
            Material("C30/37 armeerimata", "concrete", 2400, 1.80, 1.0, "ANSI31", 0.13,
                    "C30/37 concrete, 0% reinforcement", 0.11, 0.015, 0.003, 0.002, "Medium", 80),
            Material("C30/37 armeeritud 1%", "concrete", 0.99*2400 + 0.01*7850, 2.00, 1.0, "ANSI31", 0.13,
                    "C30/37 concrete, 1% reinforcement", 0.11, 0.015, 0.003, 0.002, "Medium", 80),
            Material("C30/37 armeeritud 2%", "concrete", 0.98*2400 + 0.02*7850, 2.30, 1.0, "ANSI31", 0.13,
                    "C30/37 concrete, 2% reinforcement", 0.11, 0.015, 0.003, 0.002, "Medium", 80),
            # Generic reinforced concrete (keep for backwards compatibility)
            Material("reinforced concrete", "concrete", 2500, 2.0, 1.2, "ANSI31", 0.15,
                    "Reinforced concrete with steel", 0.13, 0.015, 0.003, 0.002, "High", 100),
            Material("concrete block", "masonry", 1800, 1.2, 0.7, "ANSI32", 0.09,
                    "Lightweight concrete block", 0.075, 0.010, 0.003, 0.002, "High", 60),
            Material("aerated concrete", "masonry", 600, 0.15, 0.5, "DOTS", 0.18,
                    "Autoclaved aerated concrete", 0.16, 0.015, 0.003, 0.002, "Medium", 50),
            # Generic hollow core block (thickness handled separately by layer thickness) now masonry
            Material("hollow core concrete block", "masonry", 1020, 0.6, 0.5, "ANSI32", 0.08,
                    "Generic Columbia Kivi hollow core block, kuivtihedus 1020 kg/m³ (thickness defined per layer)", 0.07, 0.008, 0.002, 0.001, "High", 75),
        ]
        
        # Hollow core slabs with AUTHENTIC data from Betoonelement.ee
        # Densities calculated from actual area weights: density = (area_weight / thickness) × 1000
        hollow_core_slabs = [
            # Precast slabs reclassified under concrete category
            Material("HCE200 hollow core slab", "concrete", 1150, 1.5, 0.8, "ANSI31", 0.12,
                    "200mm HCE hollow core slab, 230 kg/m² area weight", 0.105, 0.012, 0.002, 0.001, "High", 80),
            Material("HCE220 hollow core slab", "concrete", 1227, 1.5, 0.8, "ANSI31", 0.12,
                    "220mm HCE hollow core slab, 270 kg/m² area weight", 0.105, 0.012, 0.002, 0.001, "High", 80),
            Material("HCE265 hollow core slab", "concrete", 1321, 1.6, 0.8, "ANSI31", 0.13,
                    "265mm HCE hollow core slab, 350 kg/m² area weight", 0.11, 0.013, 0.002, 0.002, "High", 80),
            Material("HCE320 hollow core slab", "concrete", 1406, 1.6, 0.8, "ANSI31", 0.13,
                    "320mm HCE hollow core slab, 450 kg/m² area weight", 0.11, 0.013, 0.002, 0.002, "High", 80),
            Material("HCE400 hollow core slab", "concrete", 1500, 1.7, 0.8, "ANSI31", 0.14,
                    "400mm HCE hollow core slab, 600 kg/m² area weight", 0.12, 0.015, 0.003, 0.002, "High", 80),
            Material("HCE500 hollow core slab", "concrete", 1600, 1.8, 0.8, "ANSI31", 0.15,
                    "500mm HCE hollow core slab, 800 kg/m² area weight", 0.13, 0.015, 0.003, 0.002, "High", 80),
        ]
        
        # Insulation materials with detailed CO2 lifecycle data
        # Most insulation materials provide minimal fire resistance (0 minutes per mm)
        insulation_materials = [
            # PIR: CSV GWPTOT A1-A3 ≈ 3.51 kgCO2e/kg
            Material("PIR insulation", "insulation", 35, 0.022, 0.0, "INSUL", 3.8,
                    "Polyisocyanurate foam insulation", 3.51, 0.15, 0.05, 0.10, "Low", 40,
                    a1a3_gwp_tot=3.51, ef_c4=0.06),
            # EPS: CSV GWPTOT A1-A3 ≈ 3.58; EF C4 ≈ 0.057
            Material("EPS insulation", "insulation", 20, 0.035, 0.0, "INSUL", 2.5,
                    "Expanded polystyrene insulation", 3.58, 0.12, 0.04, 0.14, "Medium", 50,
                    a1a3_gwp_tot=3.58, ef_c4=0.057),
            # XPS: CSV GWPTOT A1-A3 ≈ 3.10; EF C4 ≈ 0.057
            Material("XPS insulation", "insulation", 35, 0.030, 0.0, "INSUL", 6.2,
                    "Extruded polystyrene insulation", 3.10, 0.15, 0.05, 0.20, "Low", 50,
                    a1a3_gwp_tot=3.10, ef_c4=0.057),
            # Stone wool (mineral wool): CSV A1-A3 ≈ 1.32
            Material("mineral wool", "insulation", 50, 0.040, 0.1, "INSUL", 1.3,
                    "Rock wool insulation", 1.32, 0.08, 0.02, 0.10, "High", 60,
                    a1a3_gwp_tot=1.32),
            # Glass wool: CSV A1-A3 ≈ 0.92; EF C4 ≈ 0.057
            Material("glass wool", "insulation", 25, 0.040, 0.05, "INSUL", 1.1,
                    "Glass fiber insulation", 0.92, 0.07, 0.02, 0.057, "High", 50,
                    a1a3_gwp_tot=0.92, ef_c4=0.057),
            Material("PUR insulation", "insulation", 40, 0.025, 0.0, "INSUL", 4.2,
                    "Polyurethane foam insulation", 3.9, 0.15, 0.05, 0.10, "Low", 35),
        ]
        
        # Finishing materials with detailed CO2 lifecycle data
        finishing_materials = [
            Material("gypsum plaster", "finish", 1200, 0.40, 0.0, "PLAST", 0.12,
                    "Interior gypsum plaster finish", 0.10, 0.015, 0.003, 0.002, "Medium", 25),
            Material("cement plaster", "finish", 1800, 0.80, 0.3, "PLAST", 0.73,
                    "Exterior cement-based plaster", 0.69, 0.025, 0.005, 0.01, "Low", 30),
            Material("lime plaster", "finish", 1600, 0.70, 0.1, "PLAST", 0.89,
                    "Traditional lime plaster", 0.84, 0.030, 0.005, 0.015, "High", 100),
            # Screed (floor screed) CSV A1-A3 ≈ 0.25
            Material("screed", "finish", 2000, 1.40, 0.2, "EARTH", 0.15,
                    "Cement screed floor finish", 0.25, 0.015, 0.003, 0.006, "Medium", 50,
                    a1a3_gwp_tot=0.25, ef_c3=0.0, ef_c4=0.006),
            Material("cement screed", "finish", 2000, 1.40, 0.2, "EARTH", 0.15,
                    "Cement screed floor finish", 0.25, 0.015, 0.003, 0.006, "Medium", 50,
                    a1a3_gwp_tot=0.25, ef_c3=0.0, ef_c4=0.006),
            Material("ceramic tiles", "finish", 2300, 1.30, 0.0, "SOLID", 0.35,
                    "Ceramic floor tiles", 0.30, 0.025, 0.015, 0.010, "Medium", 30),
            # Gypsum board interior: CSV A1-A3 ≈ 0.26; EF C4 ≈ 0.0002
            Material("gypsum board", "finish", 850, 0.25, 0.3, "GYPSUM", 0.38,
                    "Gypsum drywall board", 0.26, 0.035, 0.015, 0.0002, "High", 30,
                    a1a3_gwp_tot=0.26, ef_c4=0.0002),
            Material("substrate", "landscaping", 1600, 0.5, 0.0, "EARTH", 0.08,
                    "Growing substrate for green roofs", 0.05, 0.02, 0.005, 0.005, "High", 20),
            Material("drainage layer", "landscaping", 400, 0.1, 0.0, "GRAVEL", 0.02,
                    "Drainage gravel layer", 0.015, 0.003, 0.001, 0.001, "High", 50),
            Material("gravel", "landscaping", 1600, 2.0, 0.0, "GRAVEL", 0.02,
                    "Natural gravel aggregate", 0.015, 0.003, 0.001, 0.001, "High", 100),
        ]
        
        # Structural materials with detailed CO2 lifecycle data
        structural_materials = [
            # Structural category removed; assigning specific categories
            Material("steel", "steel", 7850, 50.0, 0.15, "STEEL", 2.3,
                    "Structural steel", 2.1, 0.12, 0.05, 0.03, "High", 80),
            # Timber (sawn coniferous): CSV A1-A3 ≈ -1.57
            Material("timber", "timber", 500, 0.13, 0.8, "WOOD", -0.9,
                    "Structural timber", -1.57, 0.15, 0.05, 0.30, "High", 60,
                    a1a3_gwp_tot=-1.57),
            # CLT: CSV A1-A3 ≈ -1.22
            Material("CLT", "timber", 480, 0.13, 1.0, "WOOD", -0.7,
                    "Cross-laminated timber", -1.22, 0.20, 0.08, 0.12, "High", 80,
                    a1a3_gwp_tot=-1.22),
        ]
        
        # Membrane and barrier materials with detailed CO2 lifecycle data
        membrane_materials = [
            # Bitumen waterproofing membrane: CSV A1-A3 ≈ 0.53
            Material("waterproof membrane", "membrane", 1500, 0.20, 0.0, "SOLID", 3.2,
                    "Waterproofing membrane", 0.53, 0.15, 0.05, 0.10, "Low", 20,
                    a1a3_gwp_tot=0.53),
            # Water vapour barrier, PE: CSV A1-A3 ≈ 2.10
            Material("vapor barrier", "membrane", 950, 0.20, 0.0, "SOLID", 2.1,
                    "Vapor barrier film", 2.10, 0.12, 0.04, 0.16, "Low", 15,
                    a1a3_gwp_tot=2.10),
            Material("windproof membrane", "membrane", 400, 0.10, 0.0, "NET", 1.8,
                    "Breathable windproof membrane", 1.5, 0.12, 0.04, 0.14, "Medium", 25),
        ]

        # Air cavity as a selectable infill (no hatch in drawings)
        air_materials = [
            Material("air cavity", "air", 1.2, 0.026, 0.0, "NONE", 0.0,
                    "Still air gap (no hatch)", 0.0, 0.0, 0.0, 0.0, "High", 100)
        ]
        
        # Add all materials to database
        all_materials = (concrete_materials + insulation_materials + 
                        finishing_materials + structural_materials + 
                        membrane_materials + hollow_core_slabs + air_materials)
        
        for material in all_materials:
            self.add_material(material)
        
        print(f"Loaded {len(self.materials)} materials into database")
    
    def add_material(self, material: Material):
        """Add a material to the database"""
        self.materials[material.name.lower()] = material
    
    def get_material(self, name: str) -> Optional[Material]:
        """Get material by name (case-insensitive)"""
        return self.materials.get(name.lower())
    
    def find_material_by_keywords(self, keywords: List[str]) -> Optional[Material]:
        """Find material by matching keywords"""
        keywords_lower = [kw.lower() for kw in keywords]
        
        for material_name, material in self.materials.items():
            # Check if all keywords are in material name or description
            name_desc = (material_name + " " + material.description).lower()
            if all(kw in name_desc for kw in keywords_lower):
                return material
        
        # Fallback: partial matching
        for material_name, material in self.materials.items():
            name_desc = (material_name + " " + material.description).lower()
            if any(kw in name_desc for kw in keywords_lower):
                return material
        
        return None
    
    def get_materials_by_type(self, material_type: str) -> List[Material]:
        """Get all materials of a specific type"""
        return [mat for mat in self.materials.values() 
                if mat.material_type.lower() == material_type.lower()]
    
    def get_all_materials(self) -> Dict[str, dict]:
        """Get all materials as dictionary for API responses"""
        return {
            name: {
                'name': mat.name,
                'type': mat.material_type,
                'density': mat.density,
                'thermal_conductivity': mat.thermal_conductivity,
                'fire_resistance_per_mm': mat.fire_resistance_per_mm,
                'description': mat.description
            }
            for name, mat in self.materials.items()
        }
    
    def save_to_file(self, filename: str):
        """Save materials database to JSON file"""
        data = {}
        for name, material in self.materials.items():
            data[name] = {
                'name': material.name,
                'material_type': material.material_type,
                'density': material.density,
                'thermal_conductivity': material.thermal_conductivity,
                'fire_resistance_per_mm': material.fire_resistance_per_mm,
                'hatch_pattern': material.hatch_pattern,
                'description': material.description
            }
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    
    def load_from_file(self, filename: str):
        """Load materials database from JSON file"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            self.materials = {}
            for name, mat_data in data.items():
                material = Material(**mat_data)
                self.materials[name] = material
            
            print(f"Loaded {len(self.materials)} materials from {filename}")
            
        except FileNotFoundError:
            print(f"File {filename} not found, using default materials")
        except Exception as e:
            print(f"Error loading materials from {filename}: {e}")


# Testing the material database
if __name__ == "__main__":
    db = MaterialDatabase()
    
    # Test material lookup
    concrete = db.get_material("C30/37 concrete")
    if concrete:
        print(f"Found material: {concrete.name}")
        print(f"  Density: {concrete.density} kg/m³")
        print(f"  Thermal conductivity: {concrete.thermal_conductivity} W/mK")
        print(f"  Fire resistance: {concrete.fire_resistance_per_mm} min/mm")
    
    # Test keyword search
    pir = db.find_material_by_keywords(["PIR"])
    if pir:
        print(f"\nFound insulation: {pir.name}")
        print(f"  Description: {pir.description}")
    
    # List all concrete materials
    concretes = db.get_materials_by_type("concrete")
    print(f"\nFound {len(concretes)} concrete materials:")
    for concrete in concretes:
        print(f"  - {concrete.name}")
