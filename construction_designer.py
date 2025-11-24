"""
Main Construction Designer Class
Coordinates parsing, material database, and drawing generation
"""

from typing import List, Optional
from material_database import MaterialDatabase
from material_interpolation import MaterialInterpolationDatabase, InterpolatedMaterial
from models import ConstructionLayer, ConstructionElement, Material
from text_parser import TextParser
from drawing_generator import DrawingGenerator


class ConstructionDesigner:
    """Main class that coordinates all components"""
    
    def __init__(self):
        """Initialize the construction designer with all components"""
        self.material_db = MaterialDatabase()
        self.interpolation_db = MaterialInterpolationDatabase()
        self.parser = TextParser(self.material_db)
        self.drawing_gen = DrawingGenerator(self.material_db)
        print("Construction Designer initialized successfully")
        print(f"Loaded {len(self.material_db.materials)} materials")
    
    def create_construction_element(self, name: str, description: str, 
                                 layers: List[ConstructionLayer],
                                 element_type: str = "wall",
                                 thermal_bridge_psi: float = 0.0,
                                 area: float = 100.0) -> ConstructionElement:
        """Create a complete construction element from layers"""
        sorted_layers = sorted(layers, key=lambda x: x.position)
        element = ConstructionElement(
            name=name,
            description=description,
            layers=sorted_layers,
            element_type=element_type,
            thermal_bridge_psi=thermal_bridge_psi,
            area=area
        )
        print(f"Created construction element '{name}':")
        print(f"  Total thickness: {element.total_thickness():.1f} mm")
        print(f"  Weight: {element.weight():.1f} kg/m²")
        print(f"  U-value: {element.thermal_conductivity():.3f} W/m²K")
        print(f"  Fire resistance: {element.fire_resistance()}")
        print(f"  Layers: {len(element.layers)}")
        return element
    
    def generate_from_description(self, description: str, 
                                element_name: str = "VS-01",
                                output_path: str = "output.dwg",
                                element_type: str = "wall",
                                thermal_bridge_psi: float = 0.0,
                                area: float = 100.0) -> ConstructionElement:
        """Complete pipeline: parse description and generate DWG"""
        print(f"Processing description: {description}")
        layers = self.parser.parse_description(description)
        if not layers:
            raise ValueError("Could not parse any valid layers from description")
        element = self.create_construction_element(
            name=element_name,
            description=description,
            layers=layers,
            element_type=element_type,
            thermal_bridge_psi=thermal_bridge_psi,
            area=area
        )
        self.drawing_gen.generate_dwg(element, output_path)
        print(f"DWG file generated: {output_path}")
        return element
    
    def list_available_materials(self) -> List[str]:
        """Get list of all available material names"""
        return list(self.material_db.materials.keys())
    
    def get_material_info(self, material_name: str) -> Optional[dict]:
        """Get detailed information about a specific material"""
        material = self.material_db.get_material(material_name)
        if material:
            return {
                'name': material.name,
                'type': material.material_type,
                'density': material.density,
                'thermal_conductivity': material.thermal_conductivity,
                'fire_resistance_per_mm': material.fire_resistance_per_mm,
                'hatch_pattern': material.hatch_pattern,
                'description': material.description
            }
        return None