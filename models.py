"""
Data Models for Construction Design Tool
Shared data structures to avoid circular imports
"""
from dataclasses import dataclass, field
from typing import List, Optional
import logging
from material_database import Material
from construction_settings import ConstructionSettings

# Configure logging
logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

@dataclass
class ConstructionLayer:
    """Represents a single layer in a construction element"""
    material: Material
    thickness: float  # in mm
    position: int  # layer order from inside to outside

    def __post_init__(self):
        """Validate layer properties"""
        if self.thickness < 0:
            raise ValueError(f"Layer thickness cannot be negative: {self.thickness} mm")
        if self.material.thermal_conductivity <= 0 and self.thickness > 0:
            logger.warning(f"Layer {self.material.name} has invalid thermal conductivity {self.material.thermal_conductivity} W/mK")
        if self.thickness == 0 and self.material.thermal_conductivity > 0:
            logger.warning(f"Zero-thickness layer {self.material.name} has non-zero thermal conductivity")

    def weight_per_sqm(self) -> float:
        """Calculate weight per square meter for this layer"""
        return (self.thickness / 1000) * self.material.density

    def thermal_resistance(self) -> float:
        """Calculate thermal resistance R-value for this layer"""
        if self.thickness == 0:
            return 0.0
        if self.material.thermal_conductivity <= 0:
            logger.warning(f"Skipping thermal resistance for {self.material.name} due to invalid thermal conductivity")
            return 0.0
        return (self.thickness / 1000) / self.material.thermal_conductivity

    def co2_impact_per_sqm(self) -> float:
        """Calculate CO2 impact per square meter for this layer"""
        weight_per_sqm = self.weight_per_sqm()
        return weight_per_sqm * self.material.co2_factor


@dataclass  
class ConstructionElement:
    """Represents a complete construction element (wall, floor, etc.)"""
    name: str
    description: str
    layers: List[ConstructionLayer]
    element_type: str = "wall"
    thermal_bridge_psi: float = 0.0
    area: float = 100.0

    def __post_init__(self):
        """Validate construction element"""
        if not self.layers:
            raise ValueError("ConstructionElement must have at least one layer")
        if self.thermal_bridge_psi < 0:
            raise ValueError("Thermal bridge ψ-value cannot be negative")
        if self.area <= 0:
            raise ValueError("Area must be positive")

    def total_thickness(self) -> float:
        """Total thickness of all layers in mm"""
        return float(sum(layer.thickness for layer in self.layers))

    def weight(self) -> float:
        """Total weight per square meter in kg/m²"""
        return float(sum(layer.weight_per_sqm() for layer in self.layers))

    def thermal_conductivity(self) -> float:
        """Overall U-value (thermal transmittance) in W/m²K"""
        # Get surface resistances from settings
        surface_resistance = ConstructionSettings.get_surface_resistance(self.element_type)
        R_si = surface_resistance.R_si
        R_se = surface_resistance.R_se

        total_r = sum(layer.thermal_resistance() for layer in self.layers)
        total_r += R_si + R_se

        if total_r <= 0:
            logger.warning(f"Total thermal resistance is zero or negative for {self.name}")
            return 0.0

        u_value = 1 / total_r
        if self.thermal_bridge_psi > 0 and self.area > 0:
            u_value += self.thermal_bridge_psi / self.area
            logger.info(f"Applied thermal bridge correction: ψ={self.thermal_bridge_psi} W/mK, area={self.area} m²")

        return float(u_value) if u_value > 0 else 0.0

    def fire_resistance(self) -> str:
        """Fire resistance classification based on actual layer thicknesses"""
        total_fire_minutes = 0.0
        for layer in self.layers:
            layer_fire_resistance = layer.thickness * layer.material.fire_resistance_per_mm
            total_fire_minutes += layer_fire_resistance
        if total_fire_minutes >= 240:
            return "R240"
        elif total_fire_minutes >= 180:
            return "R180"
        elif total_fire_minutes >= 120:
            return "R120"
        elif total_fire_minutes >= 90:
            return "R90"
        elif total_fire_minutes >= 60:
            return "R60"
        elif total_fire_minutes >= 30:
            return "R30"
        elif total_fire_minutes >= 15:
            return "R15"
        else:
            return "R0"

    def co2_impact_per_sqm(self) -> float:
        """Total CO2 impact per square meter in kg CO2 eq/m²"""
        return sum(layer.co2_impact_per_sqm() for layer in self.layers)

    def co2_impact_total(self, area: float) -> float:
        """Total CO2 impact for given area in kg CO2 eq"""
        return self.co2_impact_per_sqm() * area


@dataclass
class ParsedLayer:
    """Temporary structure for parsed layer information"""
    thickness: float
    material_keywords: List[str]
    raw_text: str
    position: int = 0