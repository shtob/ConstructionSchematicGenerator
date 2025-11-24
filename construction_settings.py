"""
Construction Settings
Centralized configuration for construction-related parameters, including surface resistances
"""

from dataclasses import dataclass
from typing import Dict

@dataclass
class SurfaceResistance:
    """Surface resistance values for a construction type"""
    R_si: float  # Internal surface resistance (m²K/W)
    R_se: float  # External surface resistance (m²K/W)

class ConstructionSettings:
    """Configuration for construction parameters"""
    
    # Surface resistances per EN ISO 6946
    SURFACE_RESISTANCES: Dict[str, SurfaceResistance] = {
        "wall": SurfaceResistance(R_si=0.13, R_se=0.04),  # Vertical surfaces
        "roof": SurfaceResistance(R_si=0.10, R_se=0.04),  # Horizontal, upward heat flow
        "floor": SurfaceResistance(R_si=0.17, R_se=0.04),  # Horizontal, downward heat flow
    }
    
    @classmethod
    def get_surface_resistance(cls, element_type: str) -> SurfaceResistance:
        """Get surface resistance for the given element type"""
        return cls.SURFACE_RESISTANCES.get(element_type.lower(), cls.SURFACE_RESISTANCES["wall"])