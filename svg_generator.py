"""
SVG Drawing Generator
Creates 2D schematic drawings as SVG for web display
"""

from typing import List, Tuple
from models import ConstructionElement, ConstructionLayer
from material_database import MaterialDatabase
from construction_models import MaterialConstruction

class SVGGenerator:
    """Generates SVG drawings of construction elements"""
    
    def __init__(self, material_db: MaterialDatabase):
        """Initialize SVG generator"""
        self.material_db = material_db
        self.scale_factor = 0.5
        self.drawing_width = 800
        self.drawing_height = 400
        self.layer_start_x = 50
        self.layer_start_y = 150
        self.layer_height = 100
        self.material_colors = {
            'concrete': '#808080',
            'masonry': '#A0522D',  # Sienna tone for masonry
            'insulation': '#FFD700',
            'steel': '#DC143C',
            'timber': '#8B5A2B',
            'finish': '#32CD32',
            'membrane': '#1E90FF'
        }
        self.hatch_patterns = {
            'ANSI31': 'diagonal-lines',
            'ANSI32': 'diagonal-lines-reverse',
            'INSUL': 'dots',
            'PLAST': 'horizontal-lines',
            'STEEL': 'cross-hatch',
            'WOOD': 'wood-grain',
            'EARTH': 'speckled',
            'NET': 'mesh',
            'SOLID': 'solid'
        }
    
    def generate_svg(self, construction: ConstructionElement) -> str:
        """Generate complete SVG drawing"""
        print(f"Generating SVG drawing for {construction.name}")
        svg_content = f'''<?xml version="1.0" encoding="UTF-8"?>
<svg width="{self.drawing_width}" height="{self.drawing_height}" 
     viewBox="0 0 {self.drawing_width} {self.drawing_height}"
     xmlns="http://www.w3.org/2000/svg">
    <defs>
        {self._generate_patterns()}
    </defs>
    <rect width="100%" height="100%" fill="white" stroke="#ddd"/>
    {self._generate_construction_layers(construction)}
    {self._generate_dimensions(construction)}
    {self._generate_labels(construction)}
    {self._generate_title_block(construction)}
</svg>'''
        return svg_content

    # Backward compatibility: legacy code may still call generatesvg (without underscore)
    # Keep this thin alias so any stale reference won't crash.
    def generatesvg(self, construction: ConstructionElement) -> str:  # pragma: no cover
        return self.generate_svg(construction)
    
    def generate_svg_from_material_construction(self, construction: MaterialConstruction) -> str:
        """Generate SVG from MaterialConstruction object"""
        old_layers = []
        for layer in construction.layers:
            old_layer = ConstructionLayer(
                material=layer.material,
                thickness=layer.thickness,
                position=layer.position
            )
            # Preserve optional assembly so downstream rendering can show studs
            try:
                if getattr(layer, 'assembly', None) is not None:
                    setattr(old_layer, 'assembly', layer.assembly)
            except Exception:
                pass
            old_layers.append(old_layer)

        old_element = ConstructionElement(
            name=construction.name,
            description=construction.description or construction.generate_layer_description(),
            layers=old_layers,
            element_type=construction.element_type,
            thermal_bridge_psi=construction.thermal_bridge_psi,
            area=construction.area
        )
        try:
            setattr(old_element, 'material_construction', construction)
        except Exception:
            pass
        # Generate base SVG (legend is handled in UI; do not insert side legend here)
        svg = self.generate_svg(old_element)
        return svg
    
    def _generate_patterns(self) -> str:
        """Generate SVG pattern definitions"""
        patterns = """
        <pattern id="diagonal-lines" patternUnits="userSpaceOnUse" width="8" height="8">
            <path d="M0,8 L8,0" stroke="#666" stroke-width="1"/>
        </pattern>
        <pattern id="diagonal-lines-reverse" patternUnits="userSpaceOnUse" width="8" height="8">
            <path d="M0,0 L8,8" stroke="#666" stroke-width="1"/>
        </pattern>
        <pattern id="dots" patternUnits="userSpaceOnUse" width="10" height="10">
            <circle cx="5" cy="5" r="1" fill="#666"/>
        </pattern>
        <pattern id="horizontal-lines" patternUnits="userSpaceOnUse" width="1" height="6">
            <path d="M0,3 L1,3" stroke="#666" stroke-width="1"/>
        </pattern>
        <pattern id="cross-hatch" patternUnits="userSpaceOnUse" width="8" height="8">
            <path d="M0,8 L8,0 M0,0 L8,8" stroke="#666" stroke-width="1"/>
        </pattern>
        <pattern id="wood-grain" patternUnits="userSpaceOnUse" width="12" height="6">
            <path d="M0,3 Q6,1 12,3" stroke="#666" stroke-width="1" fill="none"/>
        </pattern>
        <pattern id="speckled" patternUnits="userSpaceOnUse" width="12" height="12">
            <circle cx="3" cy="3" r="0.5" fill="#666"/>
            <circle cx="9" cy="7" r="0.5" fill="#666"/>
            <circle cx="6" cy="10" r="0.5" fill="#666"/>
        </pattern>
        <pattern id="mesh" patternUnits="userSpaceOnUse" width="6" height="6">
            <path d="M0,3 L6,3 M3,0 L3,6" stroke="#666" stroke-width="1"/>
        </pattern>
        """
        return patterns
    
    def _generate_construction_layers(self, construction: ConstructionElement) -> str:
        """Generate SVG elements for construction layers"""
        layers_svg = ""
        current_x = self.layer_start_x
        for layer in construction.layers:
            layer_width = layer.thickness * self.scale_factor
            pattern = self.hatch_patterns.get(layer.material.hatch_pattern, 'solid')
            color = self.material_colors.get(layer.material.material_type, '#FFFFFF')
            # Detect assembly presence before drawing base fill
            try:
                assembly = getattr(layer, 'assembly', None)
            except Exception:
                assembly = None
            if assembly:
                # Draw only border for base rectangle to avoid double fills
                layers_svg += f'''\n    <rect x="{current_x}" y="{self.layer_start_y}" width="{layer_width}" height="{self.layer_height}" fill="none" stroke="#333" stroke-width="0.5"/>\n            '''
            else:
                # Normal base fill (pattern + light color overlay)
                layers_svg += f'''\n    <rect x="{current_x}" y="{self.layer_start_y}" width="{layer_width}" height="{self.layer_height}"\n          fill="url(#{pattern})" stroke="#333" stroke-width="0.5"/>\n    <rect x="{current_x}" y="{self.layer_start_y}" width="{layer_width}" height="{self.layer_height}"\n          fill="{color}" fill-opacity="0.3" stroke="#333" stroke-width="0.5"/>\n            '''
            if assembly:
                # Determine infill: explicit, else layer material
                infill_mat = getattr(assembly, 'infill_material', None) or layer.material
                infill_type = (getattr(infill_mat, 'material_type', '') or '').lower()
                infill_hatch = (getattr(infill_mat, 'hatch_pattern', '') or 'SOLID').upper()
                no_hatch = (infill_type == 'air' or infill_hatch == 'NONE')
                # Determine colors
                member_color = self.material_colors.get(getattr(assembly.member_material, 'material_type', '') or getattr(layer.material, 'material_type', ''), '#000000')
                # Scale parameters
                scaled_spacing = max(assembly.spacing, 1.0) * self.scale_factor
                stud_h = max(assembly.member_width, 1.0) * self.scale_factor
                # Infill hatch first (subtle)
                if not no_hatch:
                    infill_pattern = self.hatch_patterns.get(infill_hatch, 'diagonal-lines')
                    layers_svg += f"\n    <rect x=\"{current_x}\" y=\"{self.layer_start_y}\" width=\"{layer_width}\" height=\"{self.layer_height}\" fill=\"url(#{infill_pattern})\" fill-opacity=\"0.25\" stroke=\"none\"/>\n"
                # Orientation: horizontal studs (default) or vertical when rotate90
                rotate90 = bool(getattr(assembly, 'rotate90', False))
                if not rotate90:
                    # Compute two horizontal studs across the section
                    center_y = self.layer_start_y + self.layer_height / 2.0
                    y1 = center_y - scaled_spacing / 2.0 - stud_h / 2.0
                    y2 = center_y + scaled_spacing / 2.0 - stud_h / 2.0
                    if scaled_spacing + 2 * stud_h > self.layer_height:
                        y1 = self.layer_start_y + self.layer_height * 0.25 - stud_h / 2.0
                        y2 = self.layer_start_y + self.layer_height * 0.75 - stud_h / 2.0
                    y1 = max(self.layer_start_y, min(y1, self.layer_start_y + self.layer_height - stud_h))
                    y2 = max(self.layer_start_y, min(y2, self.layer_start_y + self.layer_height - stud_h))
                    # Draw two horizontal studs spanning full layer width
                    layers_svg += f"\n    <rect x=\"{current_x}\" y=\"{y1}\" width=\"{layer_width}\" height=\"{stud_h}\" fill=\"{member_color}\" fill-opacity=\"0.55\" stroke=\"none\"/>\n"
                    layers_svg += f"    <rect x=\"{current_x}\" y=\"{y2}\" width=\"{layer_width}\" height=\"{stud_h}\" fill=\"{member_color}\" fill-opacity=\"0.55\" stroke=\"none\"/>\n"
                else:
                    # Vertical studs: two columns along x within the layer thickness
                    center_x = current_x + layer_width / 2.0
                    x1 = center_x - scaled_spacing / 2.0 - stud_h / 2.0
                    x2 = center_x + scaled_spacing / 2.0 - stud_h / 2.0
                    if scaled_spacing + 2 * stud_h > layer_width:
                        x1 = current_x + layer_width * 0.25 - stud_h / 2.0
                        x2 = current_x + layer_width * 0.75 - stud_h / 2.0
                    x1 = max(current_x, min(x1, current_x + layer_width - stud_h))
                    x2 = max(current_x, min(x2, current_x + layer_width - stud_h))
                    # Draw two vertical studs spanning full layer height
                    layers_svg += f"\n    <rect x=\"{x1}\" y=\"{self.layer_start_y}\" width=\"{stud_h}\" height=\"{self.layer_height}\" fill=\"{member_color}\" fill-opacity=\"0.55\" stroke=\"none\"/>\n"
                    layers_svg += f"    <rect x=\"{x2}\" y=\"{self.layer_start_y}\" width=\"{stud_h}\" height=\"{self.layer_height}\" fill=\"{member_color}\" fill-opacity=\"0.55\" stroke=\"none\"/>\n"
            current_x += layer_width
        return layers_svg
    
    def _generate_dimensions(self, construction: ConstructionElement) -> str:
        """Generate dimension annotations"""
        dimensions_svg = ""
        current_x = self.layer_start_x
        # Place the layer dimension row lower to avoid intersections with the drawing
        dim_y = self.layer_start_y + self.layer_height + 35
        total_width = sum(layer.thickness * self.scale_factor for layer in construction.layers)

        # Estimate the maximum vertical extent of rotated layer dimension texts
        font_size_layer = 10
        est_char_w = 0.6 * font_size_layer
        text_offset_from_line = 10  # legacy gap value (kept for reference in spacing calcs)
        per_layer_offset = 1        # actual visual offset from the dim line for label anchoring
        max_rotated_text_height = 0.0
        # Visible perpendicular tick marks at dimension endpoints
        tick_len = 8
        half_tick = tick_len / 2
        # For collision avoidance between consecutive labels
        min_gap = 1  # px
        last_right_x = None

        for layer in construction.layers:
            if layer.thickness > 0:
                layer_width = layer.thickness * self.scale_factor
                # Draw layer dimension line
                dimensions_svg += f'''
    <line x1="{current_x}" y1="{dim_y}" x2="{current_x + layer_width}" y2="{dim_y}"
          stroke="#000" stroke-width="1"/>
                '''
                # Add perpendicular tick marks at both ends of the layer dimension line
                dimensions_svg += f'''
    <line x1="{current_x}" y1="{dim_y - half_tick}" x2="{current_x}" y2="{dim_y + half_tick}"
          stroke="#000" stroke-width="2"/>
    <line x1="{current_x + layer_width}" y1="{dim_y - half_tick}" x2="{current_x + layer_width}" y2="{dim_y + half_tick}"
          stroke="#000" stroke-width="2"/>
                '''
                # Compute text placement: center on segment; rotate -90 below the line
                thickness_str = f"{layer.thickness:.0f}mm"
                est_height = est_char_w * len(thickness_str)  # vertical extent when rotated
                if est_height > max_rotated_text_height:
                    max_rotated_text_height = est_height
                y_text = dim_y + per_layer_offset
                # Horizontal extent when rotated is roughly the font size
                est_width_x = font_size_layer
                x_center = current_x + layer_width / 2.0
                # Avoid overlap with previous label's box (left-to-right)
                if last_right_x is not None:
                    curr_left = x_center - est_width_x / 2.0
                    needed_left = last_right_x + min_gap
                    if curr_left < needed_left:
                        shift = needed_left - curr_left
                        x_center += shift
                # Update last_right_x for next label
                left_x = x_center - est_width_x / 2.0
                right_x = x_center + est_width_x / 2.0
                last_right_x = right_x
                # Draw text centered at x_center; translate to the line and hang below by baseline math
                dimensions_svg += f'''
    <g transform="translate({x_center}, {dim_y}) rotate(-90)">
        <text x="{- ( est_width_x+9)}" y="0" text-anchor="middle"
              font-family="Arial, sans-serif" font-size="{font_size_layer}" fill="#000">{thickness_str}</text>
    </g>
                '''
                current_x += layer_width

        # Place total dimension line below the furthest-protruding layer label
        total_gap = 12  # extra margin below the longest layer label
        total_dim_y = dim_y + per_layer_offset + max_rotated_text_height + total_gap
        # Draw overall dimension line spanning total width
        dimensions_svg += f'''
    <line x1="{self.layer_start_x}" y1="{total_dim_y}" 
          x2="{self.layer_start_x + total_width}" y2="{total_dim_y}"
          stroke="#000" stroke-width="2"/>
        '''
        # Add perpendicular tick marks at the ends of the overall dimension line
        dimensions_svg += f'''
    <line x1="{self.layer_start_x}" y1="{total_dim_y - half_tick}" x2="{self.layer_start_x}" y2="{total_dim_y + half_tick}"
          stroke="#000" stroke-width="2"/>
    <line x1="{self.layer_start_x + total_width}" y1="{total_dim_y - half_tick}" x2="{self.layer_start_x + total_width}" y2="{total_dim_y + half_tick}"
          stroke="#000" stroke-width="2"/>
        '''
        # Overall dimension text: horizontal, below the overall line
        dimensions_svg += f'''
    <text x="{self.layer_start_x + total_width/2}" y="{total_dim_y + 12}"
          text-anchor="middle" font-family="Arial, sans-serif" font-size="14" font-weight="bold"
          fill="#000">TOTAL: {construction.total_thickness():.0f}mm</text>
        '''
        return dimensions_svg
    
    def _generate_labels(self, construction: ConstructionElement) -> str:
        """Generate numeric labels (index) for each layer to correspond with the legend below."""
        labels_svg = ""
        current_x = self.layer_start_x
        label_y = self.layer_start_y - 20
        for i, layer in enumerate(construction.layers):
            if layer.thickness > 0:
                layer_width = layer.thickness * self.scale_factor
                # Use simple layer index (1-based) as the label
                label_name = str(i + 1)
                labels_svg += f'''
    <text x="{current_x + layer_width/2}" y="{label_y}"
          text-anchor="middle" font-family="Arial, sans-serif" font-size="10" font-weight="bold"
          fill="#333">{label_name}</text>
                '''
                current_x += layer_width
            else:
                # Zero-thickness: still place index label at segment start
                label_name = str(i + 1)
                labels_svg += f'''
    <text x="{current_x + 5}" y="{label_y}"
          font-family="Arial, sans-serif" font-size="9" font-weight="bold"
          fill="#333">{label_name}</text>
                '''
        return labels_svg
    
    def _generate_title_block(self, construction: ConstructionElement) -> str:
        """Generate title block with construction properties.
        Prefer advanced MaterialConstruction U-value if original object attached as 'material_construction'."""
        tb_x = self.drawing_width - 250
        tb_y = 20
        tb_width = 230
        tb_height = 180
        # Resolve U-value with preference for advanced algorithm
        try:
            if hasattr(construction, 'material_construction') and hasattr(construction.material_construction, 'thermal_transmittance'):
                u_val = construction.material_construction.thermal_transmittance
            else:
                u_val = construction.thermal_conductivity()
        except Exception:
            try:
                u_val = construction.thermal_conductivity()
            except Exception:
                u_val = 0.0
        # Resolve weight per sqm: prefer MaterialConstruction (assembly-aware) when attached
        try:
            if hasattr(construction, 'material_construction') and hasattr(construction.material_construction, 'total_weight_per_sqm'):
                w_val = construction.material_construction.total_weight_per_sqm
            else:
                w_val = construction.weight()
        except Exception:
            w_val = construction.weight()
        title_block_svg = f'''
    <rect x="{tb_x}" y="{tb_y}" width="{tb_width}" height="{tb_height}"
          fill="white" stroke="#333" stroke-width="2"/>
    <text x="{tb_x + 10}" y="{tb_y + 25}"
          font-family="Arial, sans-serif" font-size="18" font-weight="bold"
          fill="#333">{construction.name}</text>
    <text x="{tb_x + 10}" y="{tb_y + 50}" font-family="Arial, sans-serif" font-size="12" fill="#333">
                <tspan x="{tb_x + 10}" dy="0">KAAL: {w_val:.0f} kg/m²</tspan>
        <tspan x="{tb_x + 10}" dy="15">SOOJAJUHTIVUS: {u_val:.3f} W/m²K</tspan>
        <tspan x="{tb_x + 10}" dy="15">TULEPÜSIVUS: {construction.fire_resistance()}</tspan>
        <tspan x="{tb_x + 10}" dy="15">PAKSUS: {construction.total_thickness():.0f} mm</tspan>
        <tspan x="{tb_x + 10}" dy="15">KIHTIDE ARV: {len(construction.layers)}</tspan>
    </text>
    <text x="{tb_x + 10}" y="{tb_y + 140}" font-family="Arial, sans-serif" font-size="10" fill="#666">
        <tspan x="{tb_x + 10}" dy="0">Projektibüroo OÜ</tspan>
        <tspan x="{tb_x + 10}" dy="12">Construction Design Tool</tspan>
        <tspan x="{tb_x + 10}" dy="12">2025</tspan>
    </text>
    <rect x="{tb_x + 150}" y="{tb_y + 50}" width="70" height="40"
          fill="#f0f0f0" stroke="#333" stroke-width="1"/>
    <text x="{tb_x + 185}" y="{tb_y + 75}"
          text-anchor="middle" font-family="Arial, sans-serif" font-size="16" font-weight="bold"
          fill="#333">{construction.name}</text>
        '''
        return title_block_svg