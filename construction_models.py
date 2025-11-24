"""
Construction Models for Material-Based Layer System
Defines structures for constructions composed of actual materials from the catalogue
"""

from dataclasses import dataclass
from typing import List, Dict, Optional
import logging
from material_database import Material
from construction_settings import ConstructionSettings

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

@dataclass
class MaterialLayer:
    """A construction layer using an actual material from the catalogue"""
    material: Material
    thickness: float
    position: int
    # Optional repetitive assembly (e.g., studs with spacing and infill)
    assembly: Optional['RepetitiveAssembly'] = None
    # Optional: mark air layer as ventilated cavity (affects U-calculation)
    ventilated: Optional[bool] = None
    # Optional: user-provided legend line override for this layer (without index number)
    custom_description: Optional[str] = None
    
    def __post_init__(self):
        if self.thickness < 0:
            raise ValueError(f"Layer thickness cannot be negative: {self.thickness} mm")
        if self.material.thermal_conductivity <= 0 and self.thickness > 0:
            logger.warning(f"Layer {self.material.name} has invalid thermal conductivity {self.material.thermal_conductivity} W/mK")
        if self.thickness == 0 and self.material.thermal_conductivity > 0:
            logger.warning(f"Zero-thickness layer {self.material.name} has non-zero thermal conductivity")

    @property
    def weight_per_sqm(self) -> float:
        asm = getattr(self, 'assembly', None)
        if asm and getattr(asm, 'spacing', 0) and getattr(asm, 'member_width', 0):
            try:
                spacing = float(getattr(asm, 'spacing', 0) or 0)
                member_width = float(getattr(asm, 'member_width', 0) or 0)
                if spacing > 0 and member_width > 0:
                    f = max(0.0, min(1.0, member_width / spacing))
                    d_member = float(getattr(getattr(asm, 'member_material', self.material), 'density', self.material.density) or self.material.density)
                    d_infill = float(getattr(getattr(asm, 'infill_material', self.material), 'density', self.material.density) or self.material.density)
                    eff_density = f * d_member + (1.0 - f) * d_infill
                    return (eff_density * self.thickness) / 1000.0
            except Exception:
                # Fallback to homogeneous computation
                pass
        return (self.material.density * self.thickness) / 1000
    
    @property
    def thermal_resistance(self) -> float:
        if self.thickness == 0:
            return 0.0
        if self.material.thermal_conductivity <= 0:
            logger.warning(f"Skipping thermal resistance for {self.material.name} due to invalid thermal conductivity")
            return 0.0
        return (self.thickness / 1000) / self.material.thermal_conductivity
    
    @property
    def co2_per_sqm(self) -> float:
        asm = getattr(self, 'assembly', None)
        if asm and getattr(asm, 'spacing', 0) and getattr(asm, 'member_width', 0):
            try:
                spacing = float(getattr(asm, 'spacing', 0) or 0)
                member_width = float(getattr(asm, 'member_width', 0) or 0)
                if spacing > 0 and member_width > 0:
                    f = max(0.0, min(1.0, member_width / spacing))
                    mm = getattr(asm, 'member_material', self.material)
                    im = getattr(asm, 'infill_material', self.material)
                    d_m = self.thickness / 1000.0
                    w_member = d_m * float(getattr(mm, 'density', self.material.density) or self.material.density)
                    w_infill = d_m * float(getattr(im, 'density', self.material.density) or self.material.density)
                    return (
                        f * w_member * float(getattr(mm, 'co2_factor', self.material.co2_factor) or self.material.co2_factor)
                        + (1.0 - f) * w_infill * float(getattr(im, 'co2_factor', self.material.co2_factor) or self.material.co2_factor)
                    )
            except Exception:
                # Fallback to homogeneous computation
                pass
        return self.weight_per_sqm * self.material.co2_factor

    @property
    def co2_production_per_sqm(self) -> float:
        asm = getattr(self, 'assembly', None)
        if asm and getattr(asm, 'spacing', 0) and getattr(asm, 'member_width', 0):
            try:
                spacing = float(getattr(asm, 'spacing', 0) or 0)
                member_width = float(getattr(asm, 'member_width', 0) or 0)
                if spacing > 0 and member_width > 0:
                    f = max(0.0, min(1.0, member_width / spacing))
                    mm = getattr(asm, 'member_material', self.material)
                    im = getattr(asm, 'infill_material', self.material)
                    d_m = self.thickness / 1000.0
                    w_member = d_m * float(getattr(mm, 'density', self.material.density) or self.material.density)
                    w_infill = d_m * float(getattr(im, 'density', self.material.density) or self.material.density)
                    return (
                        f * w_member * float(getattr(mm, 'co2_production', 0.0) or 0.0)
                        + (1.0 - f) * w_infill * float(getattr(im, 'co2_production', 0.0) or 0.0)
                    )
            except Exception:
                pass
        return self.weight_per_sqm * float(getattr(self.material, 'co2_production', 0.0) or 0.0)

    @property
    def co2_transport_per_sqm(self) -> float:
        asm = getattr(self, 'assembly', None)
        if asm and getattr(asm, 'spacing', 0) and getattr(asm, 'member_width', 0):
            try:
                spacing = float(getattr(asm, 'spacing', 0) or 0)
                member_width = float(getattr(asm, 'member_width', 0) or 0)
                if spacing > 0 and member_width > 0:
                    f = max(0.0, min(1.0, member_width / spacing))
                    mm = getattr(asm, 'member_material', self.material)
                    im = getattr(asm, 'infill_material', self.material)
                    d_m = self.thickness / 1000.0
                    w_member = d_m * float(getattr(mm, 'density', self.material.density) or self.material.density)
                    w_infill = d_m * float(getattr(im, 'density', self.material.density) or self.material.density)
                    return (
                        f * w_member * float(getattr(mm, 'co2_transport', 0.0) or 0.0)
                        + (1.0 - f) * w_infill * float(getattr(im, 'co2_transport', 0.0) or 0.0)
                    )
            except Exception:
                pass
        return self.weight_per_sqm * float(getattr(self.material, 'co2_transport', 0.0) or 0.0)

    @property
    def co2_installation_per_sqm(self) -> float:
        asm = getattr(self, 'assembly', None)
        if asm and getattr(asm, 'spacing', 0) and getattr(asm, 'member_width', 0):
            try:
                spacing = float(getattr(asm, 'spacing', 0) or 0)
                member_width = float(getattr(asm, 'member_width', 0) or 0)
                if spacing > 0 and member_width > 0:
                    f = max(0.0, min(1.0, member_width / spacing))
                    mm = getattr(asm, 'member_material', self.material)
                    im = getattr(asm, 'infill_material', self.material)
                    d_m = self.thickness / 1000.0
                    w_member = d_m * float(getattr(mm, 'density', self.material.density) or self.material.density)
                    w_infill = d_m * float(getattr(im, 'density', self.material.density) or self.material.density)
                    return (
                        f * w_member * float(getattr(mm, 'co2_installation', 0.0) or 0.0)
                        + (1.0 - f) * w_infill * float(getattr(im, 'co2_installation', 0.0) or 0.0)
                    )
            except Exception:
                pass
        return self.weight_per_sqm * float(getattr(self.material, 'co2_installation', 0.0) or 0.0)

    @property
    def co2_end_of_life_per_sqm(self) -> float:
        asm = getattr(self, 'assembly', None)
        if asm and getattr(asm, 'spacing', 0) and getattr(asm, 'member_width', 0):
            try:
                spacing = float(getattr(asm, 'spacing', 0) or 0)
                member_width = float(getattr(asm, 'member_width', 0) or 0)
                if spacing > 0 and member_width > 0:
                    f = max(0.0, min(1.0, member_width / spacing))
                    mm = getattr(asm, 'member_material', self.material)
                    im = getattr(asm, 'infill_material', self.material)
                    d_m = self.thickness / 1000.0
                    w_member = d_m * float(getattr(mm, 'density', self.material.density) or self.material.density)
                    w_infill = d_m * float(getattr(im, 'density', self.material.density) or self.material.density)
                    return (
                        f * w_member * float(getattr(mm, 'co2_end_of_life', 0.0) or 0.0)
                        + (1.0 - f) * w_infill * float(getattr(im, 'co2_end_of_life', 0.0) or 0.0)
                    )
            except Exception:
                pass
        return self.weight_per_sqm * float(getattr(self.material, 'co2_end_of_life', 0.0) or 0.0)
    
    @property
    def fire_resistance_minutes(self) -> float:
        return self.material.fire_resistance_per_mm * self.thickness
    
    def to_dict(self) -> Dict:
        data = {
            'position': self.position,
            'thickness': self.thickness,
            'material_name': self.material.name,
            'material_type': self.material.material_type,
            'density': self.material.density,
            'thermal_conductivity': self.material.thermal_conductivity,
            'fire_resistance_per_mm': self.material.fire_resistance_per_mm,
            'hatch_pattern': self.material.hatch_pattern,
            'co2_factor': self.material.co2_factor,
            'description': self.material.description,
            'weight_per_sqm': self.weight_per_sqm,
            'thermal_resistance': self.thermal_resistance,
            'co2_per_sqm': self.co2_per_sqm,
            'fire_resistance_minutes': self.fire_resistance_minutes,
            'co2_production': self.material.co2_production,
            'co2_transport': self.material.co2_transport,
            'co2_installation': self.material.co2_installation,
            'co2_end_of_life': self.material.co2_end_of_life,
            'recyclability': self.material.recyclability,
            'lifespan': self.material.lifespan
        }
        if self.assembly:
            data['assembly'] = self.assembly.to_dict()
        if self.ventilated is not None:
            data['ventilated'] = self.ventilated
        if self.custom_description is not None:
            data['custom_description'] = self.custom_description
        return data


@dataclass
class RepetitiveAssembly:
    """Defines a repetitive structure inside a layer (e.g., studs + infill)."""
    member_material: Material
    member_width: float  # width orthogonal to thickness (e.g., 45mm)
    spacing: float       # center-to-center spacing along plane (e.g., 400mm)
    infill_material: Material
    # Optional: rotate members 90 degrees for rendering and legend; does not affect U-value
    rotate90: bool = False

    def to_dict(self) -> Dict:
        return {
            'member_material_name': self.member_material.name,
            'member_width': self.member_width,
            'spacing': self.spacing,
            'infill_material_name': self.infill_material.name,
            'rotate90': bool(self.rotate90)
        }


@dataclass
class MaterialConstruction:
    """A construction composed of material layers"""
    name: str
    layers: List[MaterialLayer]
    area: float = 100.0
    description: Optional[str] = None
    element_type: str = "wall"
    thermal_bridge_psi: float = 0.0
    # Optional point thermal bridge parameters (fasteners), per EN ISO 6946
    # n [1/m²] and chi [W/K] contribute ΔU = n * chi
    fasteners_per_m2: float = 0.0
    fastener_chi_W_per_K: float = 0.0

    def __post_init__(self):
        if not self.layers:
            raise ValueError("MaterialConstruction must have at least one layer")
        if self.thermal_bridge_psi < 0:
            raise ValueError("Thermal bridge ψ-value cannot be negative")
        if self.area <= 0:
            raise ValueError("Area must be positive")

    @property
    def total_thickness(self) -> float:
        return sum(layer.thickness for layer in self.layers)
    
    @property
    def total_weight_per_sqm(self) -> float:
        return sum(layer.weight_per_sqm for layer in self.layers)
    
    @property
    def total_weight(self) -> float:
        return self.total_weight_per_sqm * self.area
    
    @property
    def thermal_transmittance(self) -> float:
        """Compute U-value per EN ISO 6946 using lower/upper limit method, with backward-compatible behavior.
        Summary:
        - Ventilated air layer (material_type=='air' and ventilated=True or None): exclude the air layer itself (R=0)
          and exclude the immediate exterior neighbor (inside->outside ordering ⇒ next index). Matches prior behavior.
        - Unventilated air layer (material_type=='air' and ventilated=False): use a simple orientation/thickness-based
          R lookup (coarse approximation of ISO 6946 tables).
        - Inhomogeneous layers (studs/infill) via RepetitiveAssembly are treated as in-plane inhomogeneity:
          Lower limit: layer-level area-weighted conductivity; Upper limit: enumerate sections and parallel-sum.
        - Add surface resistances (R_si + R_se), then average of lower/upper. Add linear bridges (ψ/A) and point
          fasteners (n·χ) to U.
        """
        if not self.layers:
            return 0.0

        # Helper: simple unventilated air layer R lookup by orientation and thickness
        def air_layer_R_unventilated(thickness_mm: float, element_type: str) -> float:
            t = max(0.0, float(thickness_mm))
            orient = (element_type or 'wall').lower()
            # Very coarse bins, typical values (m²K/W); conservative mid-range
            if t < 10:
                wall, roof, floor = 0.12, 0.11, 0.15
            elif t < 25:
                wall, roof, floor = 0.15, 0.13, 0.18
            elif t < 50:
                wall, roof, floor = 0.18, 0.16, 0.22
            else:
                wall, roof, floor = 0.18, 0.18, 0.23
            if orient == 'roof':
                return roof
            if orient == 'floor':
                return floor
            return wall

        # Determine excluded indices for ventilated cavities (and their immediate exterior neighbors)
        excluded: set[int] = set()
        n_layers = len(self.layers)
        for i, lyr in enumerate(self.layers):
            mtype = (getattr(lyr.material, 'material_type', '') or '').lower()
            if mtype == 'air':
                is_ventilated = True if lyr.ventilated is None else bool(lyr.ventilated)
                if is_ventilated:
                    excluded.add(i)
                    if i + 1 < n_layers:
                        excluded.add(i + 1)

        surface_resistance = ConstructionSettings.get_surface_resistance(self.element_type)
        R_si, R_se = surface_resistance.R_si, surface_resistance.R_se

        # Lower limit: for each layer, area-weight effective conductivity; sum resistances of layers
        def layer_R_lower(layer: MaterialLayer, idx: int) -> float:
            if idx in excluded:
                return 0.0
            mtype = (getattr(layer.material, 'material_type', '') or '').lower()
            # Air layer handling
            if mtype == 'air':
                is_ventilated = True if layer.ventilated is None else bool(layer.ventilated)
                if is_ventilated:
                    return 0.0
                # unventilated -> tabulated R
                return air_layer_R_unventilated(layer.thickness, self.element_type)

            d_m = layer.thickness / 1000.0
            if d_m <= 0:
                return 0.0
            base_lambda = float(getattr(layer.material, 'thermal_conductivity', 0.0) or 0.0)
            assembly = getattr(layer, 'assembly', None)
            if assembly:
                try:
                    member_lambda = float(getattr(assembly.member_material, 'thermal_conductivity', base_lambda) or base_lambda)
                    infill_lambda = float(getattr(assembly.infill_material, 'thermal_conductivity', base_lambda) or base_lambda)
                    spacing = float(getattr(assembly, 'spacing', 0) or 0)
                    member_width = float(getattr(assembly, 'member_width', 0) or 0)
                    if spacing > 0 and member_width > 0:
                        f_raw = member_width / spacing
                        f = max(0.0, min(1.0, f_raw))
                        eff_lambda = f * member_lambda + (1.0 - f) * infill_lambda
                        if eff_lambda > 0:
                            return d_m / eff_lambda
                except Exception as e:
                    logger.warning(f"Assembly lower-limit fallback (layer {idx+1}): {e}")
            # Homogeneous fallback
            if base_lambda > 0:
                return d_m / base_lambda
            return 0.0

        # Upper limit (orientation-aware):
        # Build an effective sequence of layers where consecutive inhomogeneous layers
        # with the same orientation (rotate90 equal) are grouped to emulate aligned framing.
        # Each effective entry is either:
        # - ("hom", R_layer)
        # - ("inhom", [(f_eff, R_member_path), (1-f_eff, R_infill_path)])
        effective: List[tuple[str, any]] = []

        def _flush_group(group_layers: List[MaterialLayer], orientation_same: bool):
            nonlocal effective
            if not group_layers:
                return
            # Build combined inhomogeneous entry across the group
            f_eff = 0.0
            R_member = 0.0
            R_infill = 0.0
            valid = False
            for gl in group_layers:
                d_m = gl.thickness / 1000.0
                if d_m <= 0:
                    continue
                base_lambda = float(getattr(gl.material, 'thermal_conductivity', 0.0) or 0.0)
                asm = getattr(gl, 'assembly', None)
                if not asm:
                    # Treat as homogeneous in the group (adds same R to both paths)
                    if base_lambda > 0:
                        addR = d_m / base_lambda
                        R_member += addR
                        R_infill += addR
                        valid = True
                    continue
                try:
                    member_lambda = float(getattr(asm.member_material, 'thermal_conductivity', base_lambda) or base_lambda)
                    infill_lambda = float(getattr(asm.infill_material, 'thermal_conductivity', base_lambda) or base_lambda)
                    spacing = float(getattr(asm, 'spacing', 0) or 0)
                    member_width = float(getattr(asm, 'member_width', 0) or 0)
                    if spacing > 0 and member_width > 0:
                        f_raw = member_width / spacing
                        f_local = max(0.0, min(1.0, f_raw))
                        # For aligned grouping, use conservative f_eff = max(f)
                        f_eff = max(f_eff, f_local)
                        # Add series R for each path
                        if member_lambda > 0:
                            R_member += d_m / member_lambda
                        if infill_lambda > 0:
                            R_infill += d_m / infill_lambda
                        valid = True
                except Exception as _:
                    # fallback: add homogeneous using base_lambda
                    if base_lambda > 0:
                        addR = d_m / base_lambda
                        R_member += addR
                        R_infill += addR
                        valid = True
            if valid:
                # Guard f_eff within [0,1]
                f_eff = max(0.0, min(1.0, f_eff))
                effective.append(("inhom", [(f_eff, R_member), (1.0 - f_eff, R_infill)]))

        # Build effective sequence
        pending_group: List[MaterialLayer] = []
        pending_ori: Optional[int] = None  # 0 or 90

        for i, layer in enumerate(self.layers):
            if i in excluded:
                continue
            mtype = (getattr(layer.material, 'material_type', '') or '').lower()
            # Air layer handling (treat as homogeneous with tabulated or zero R)
            if mtype == 'air':
                is_ventilated = True if layer.ventilated is None else bool(layer.ventilated)
                if is_ventilated:
                    # Flush any pending group first
                    if pending_group:
                        _flush_group(pending_group, True)
                        pending_group = []
                        pending_ori = None
                    # Ventilated cavity adds nothing (skip)
                    continue
                else:
                    if pending_group:
                        _flush_group(pending_group, True)
                        pending_group = []
                        pending_ori = None
                    R_air = air_layer_R_unventilated(layer.thickness, self.element_type)
                    effective.append(("hom", R_air))
                    continue

            d_m = layer.thickness / 1000.0
            if d_m <= 0:
                continue
            base_lambda = float(getattr(layer.material, 'thermal_conductivity', 0.0) or 0.0)
            assembly = getattr(layer, 'assembly', None)
            if assembly:
                # Determine orientation (0 or 90)
                ori = 90 if bool(getattr(assembly, 'rotate90', False)) else 0
                if pending_group and pending_ori == ori:
                    pending_group.append(layer)
                else:
                    # Flush previous group, then start a new one
                    if pending_group:
                        _flush_group(pending_group, True)
                    pending_group = [layer]
                    pending_ori = ori
                continue
            # Homogeneous layer: flush any pending group, then add as homogeneous
            if pending_group:
                _flush_group(pending_group, True)
                pending_group = []
                pending_ori = None
            if base_lambda > 0:
                effective.append(("hom", d_m / base_lambda))
            else:
                effective.append(("hom", 0.0))

        # Flush leftover group
        if pending_group:
            _flush_group(pending_group, True)

        # Enumerate sections across effective sequence
        sections: List[tuple[float, float]] = [(1.0, 0.0)]
        for kind, payload in effective:
            if kind == "hom":
                R_layer = float(payload) if payload is not None else 0.0
                sections = [(frac, R + R_layer) for (frac, R) in sections]
            else:
                # payload is [(f_eff, R_member), (1-f_eff, R_infill)]
                variants = payload  # type: ignore
                new_sections: List[tuple[float, float]] = []
                for (frac, R_accum) in sections:
                    for (f_var, R_var) in variants:
                        if f_var <= 0:
                            continue
                        new_sections.append((frac * f_var, R_accum + float(R_var)))
                sections = new_sections if new_sections else sections

        # Compute R_lower and R_upper, then average
        R_layers_lower = sum(layer_R_lower(layer, idx) for idx, layer in enumerate(self.layers))
        R_lower = R_si + R_layers_lower + R_se

        # Upper: parallel combination across sections (include surface resistances equally)
        U_upper_sum = 0.0
        for frac, R_wo_surf in sections:
            R_tot_sec = R_si + R_wo_surf + R_se
            if R_tot_sec > 0 and frac > 0:
                U_upper_sum += frac / R_tot_sec
        R_upper = (1.0 / U_upper_sum) if U_upper_sum > 0 else 0.0

        # Combine
        R_candidates = [r for r in (R_lower, R_upper) if r and r > 0]
        if not R_candidates:
            return 0.0
        if len(R_candidates) == 1:
            R_combined = R_candidates[0]
        else:
            R_combined = 0.5 * (R_lower + R_upper)

        u_value = 1.0 / R_combined

        # Add linear bridges (ψ/A)
        if self.thermal_bridge_psi > 0 and self.area > 0:
            u_value += self.thermal_bridge_psi / self.area

        # Add point fasteners: ΔU = n·χ
        if self.fasteners_per_m2 > 0 and self.fastener_chi_W_per_K > 0:
            u_value += self.fasteners_per_m2 * self.fastener_chi_W_per_K

        return float(u_value)

    def to_dict(self) -> Dict:
        return {
            'name': self.name,
            'total_thickness': self.total_thickness,
            'u_value': self.thermal_transmittance,
            'layers': [l.to_dict() for l in self.layers]
        }
    
    @property
    def total_co2_per_sqm(self) -> float:
        return sum(layer.co2_per_sqm for layer in self.layers)
    
    @property
    def total_co2_impact(self) -> float:
        return self.total_co2_per_sqm * self.area
    
    @property
    def fire_resistance_class(self) -> str:
        total_minutes = sum(layer.fire_resistance_minutes for layer in self.layers)
        if total_minutes >= 240:
            return "R240"
        elif total_minutes >= 180:
            return "R180"
        elif total_minutes >= 120:
            return "R120"
        elif total_minutes >= 90:
            return "R90"
        elif total_minutes >= 60:
            return "R60"
        elif total_minutes >= 30:
            return "R30"
        else:
            return "R0"
    
    def generate_layer_description(self) -> str:
        """Build legend text from per-layer custom descriptions when available,
        otherwise emit a concise default line per layer, including studs info if present."""
        lines: List[str] = []
        for i, layer in enumerate(self.layers, 1):
            # Prefer user-provided custom description (without index)
            custom = getattr(layer, 'custom_description', None)
            if isinstance(custom, str) and custom.strip():
                lines.append(f"{i}. {custom.strip()}")
                continue
            # Default concise description
            base_name = getattr(getattr(layer, 'assembly', None), 'infill_material', None).name if getattr(layer, 'assembly', None) else layer.material.name
            base_txt = f"{base_name} – {layer.thickness:.0f} mm"
            asm = getattr(layer, 'assembly', None)
            if asm and getattr(asm, 'member_width', 0) and getattr(asm, 'spacing', 0):
                mm_name = getattr(getattr(asm, 'member_material', None), 'name', 'member')
                studs_txt = f"; {mm_name} {asm.member_width:.0f}×{layer.thickness:.0f} @ {asm.spacing:.0f} mm"
                lines.append(f"{i}. {base_txt}{studs_txt}")
            else:
                lines.append(f"{i}. {base_txt}")
        return "\n".join(lines)
    
    def _format_co2_clean(self, value):
        if value is None or value == 0:
            return "0.0"
        rounded = round(float(value), 3)
        if rounded >= 1:
            return f"{rounded:.1f}".rstrip('0').rstrip('.')
        elif rounded >= 0.01:
            return f"{rounded:.2f}".rstrip('0').rstrip('.')
        else:
            return f"{rounded:.3f}".rstrip('0').rstrip('.')
    
    def to_dict(self) -> Dict:
        return {
            'name': self.name,
            'area': self.area,
            'description': self.description or self.generate_layer_description(),
            'element_type': self.element_type,
            'thermal_bridge_psi': self.thermal_bridge_psi,
            'layers': [layer.to_dict() for layer in self.layers],
            'properties': {
                'total_thickness': self.total_thickness,
                'weight_per_sqm': self.total_weight_per_sqm,
                'total_weight': self.total_weight,
                'thermal_transmittance': self.thermal_transmittance,
                'fire_resistance': self.fire_resistance_class,
                'co2_per_sqm': self.total_co2_per_sqm,
                'co2_total': self.total_co2_impact,
                'layers_count': len(self.layers)
            }
        }


def create_construction_from_materials(name: str, material_specs: List[Dict], area: float = 100.0, element_type: str = "wall", thermal_bridge_psi: float = 0.0) -> MaterialConstruction:
    layers = []
    for i, spec in enumerate(material_specs, 1):
        layer = MaterialLayer(
            material=spec['material'],
            thickness=spec['thickness'],
            position=i
        )
        layers.append(layer)
    return MaterialConstruction(
        name=name,
        layers=layers,
        area=area,
        element_type=element_type,
        thermal_bridge_psi=thermal_bridge_psi
    )