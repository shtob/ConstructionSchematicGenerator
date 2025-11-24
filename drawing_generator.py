"""
DWG Drawing Generator
Creates 2D schematic drawings using ezdxf library
"""

import ezdxf
import os
from ezdxf import colors
from ezdxf.enums import TextEntityAlignment
try:
    from ezdxf.enums import MTextEntityAlignment
except Exception:  # fallback for older ezdxf
    class MTextEntityAlignment:
        TOP_LEFT = 1
from typing import List, Tuple
import math
from material_database import MaterialDatabase
from models import ConstructionElement, ConstructionLayer

class DrawingGenerator:
    """Generates DWG drawings of construction elements"""
    
    def __init__(self, material_db: MaterialDatabase):
        """Initialize drawing generator"""
        self.material_db = material_db
        self.scale_factor = 0.2
        self.drawing_width = 800
        self.drawing_height = 600
        self.layer_start_x = 100
        self.layer_start_y = 300
        # Height of the construction layer rectangle region
        self.layer_rect_height = 200
        self.text_height = 3.0
        self.dimension_text_height = 2.0
        self.material_colors = {
            'concrete': colors.GRAY,
            'masonry': colors.MAGENTA,  # reuse prior structural color for masonry
            'insulation': colors.YELLOW,
            'steel': colors.RED,
            'timber': colors.GREEN,
            'finish': colors.GREEN,
            'membrane': colors.BLUE
        }
        # Hatch scaling configuration
        self.hatch_reference_thickness = 100.0  # mm reference
        self.hatch_min_scale = 0.2
        self.hatch_max_scale = 4.0
        self.hatch_min_thickness = 5.0  # avoid division explosion
    
    def generate_dwg(self, construction: ConstructionElement, output_path: str):
        """Generate complete DWG drawing"""
        print(f"Generating DWG drawing for {construction.name}")
        # Enforce DXF extension because we are producing a DXF file, not a binary DWG
        if not output_path.lower().endswith('.dxf'):
            base, _ = os.path.splitext(output_path)
            enforced_path = base + '.dxf'
            print(f"[INFO] Output path changed to DXF: {enforced_path} (original: {output_path})")
            output_path = enforced_path

        doc = ezdxf.new('R2010')
        self._setup_layers(doc)
        self._setup_text_styles(doc)
        msp = doc.modelspace()
        self._draw_construction_layers(msp, construction)
        self._add_dimensions(msp, construction)
        self._add_labels(msp, construction)
        self._add_layer_legend(msp, construction)
        self._add_title_block(msp, construction)
        self._add_drawing_border(msp)
        # Audit to detect structural issues before saving
        auditor = doc.audit()
        if auditor.has_errors:
            print(f"[WARNING] DXF audit found {len(auditor.errors)} error(s); file may still load in AutoCAD.")
        doc.saveas(output_path)
        print(f"DXF saved to: {output_path}")
        return output_path

    # Backward compatible alias making intent clearer
    def generate_dxf(self, construction: ConstructionElement, output_path: str):
        return self.generate_dwg(construction, output_path)
    
    def _setup_layers(self, doc):
        """Setup drawing layers"""
        layers = [
            ('CONSTRUCTION', colors.WHITE, 'CONTINUOUS'),
            ('DIMENSIONS', colors.CYAN, 'CONTINUOUS'),
            ('TEXT', colors.WHITE, 'CONTINUOUS'),
            ('HATCH', colors.GREEN, 'CONTINUOUS'),
            ('TITLE_BLOCK', colors.YELLOW, 'CONTINUOUS'),
            ('BORDER', colors.WHITE, 'CONTINUOUS')
        ]
        for layer_name, color, linetype in layers:
            layer = doc.layers.add(layer_name)
            layer.color = color
            layer.linetype = linetype

    def _setup_text_styles(self, doc):
        """Setup text styles for MTEXT with Unicode support (for λ)."""
        try:
            # Create a TrueType based style to ensure Greek lambda renders.
            # Arial.ttf is widely available on Windows; CAD will substitute if missing.
            if 'LEGEND' not in doc.styles:
                doc.styles.add('LEGEND', font='Arial.ttf')
        except Exception as e:
            print(f"[WARN] Could not add LEGEND text style: {e}")
    
    def _draw_construction_layers(self, msp, construction: ConstructionElement):
        """Draw the layered construction"""
        current_x = self.layer_start_x
        max_height = self.layer_rect_height
        for i, layer in enumerate(construction.layers):
            layer_width = layer.thickness * self.scale_factor
            # Detect optional assembly first to decide hatch behavior
            try:
                assembly = getattr(layer, 'assembly', None)
            except Exception:
                assembly = None
            # Always draw the outer rectangle/border
            self._draw_layer_rectangle(msp, current_x, self.layer_start_y, 
                                    layer_width, max_height, layer)
            # If no assembly, draw base hatch; else skip base hatch to avoid double-visuals
            if not assembly:
                self._add_hatch_pattern(msp, current_x, self.layer_start_y,
                                      layer_width, max_height, layer.material.hatch_pattern)
            else:
                self._draw_repetitive_assembly(msp, current_x, self.layer_start_y,
                                               layer_width, max_height, layer, assembly)
            current_x += layer_width
    
    def _draw_layer_rectangle(self, msp, x: float, y: float, width: float, 
                            height: float, layer: ConstructionLayer):
        """Draw a single layer rectangle"""
        color = self.material_colors.get(layer.material.material_type, colors.WHITE)
        points = [
            (x, y),
            (x + width, y),
            (x + width, y + height),
            (x, y + height),
            (x, y)
        ]
        msp.add_lwpolyline(points, dxfattribs={
            'layer': 'CONSTRUCTION',
            'color': color,
            'lineweight': 25
        })

    def _draw_repetitive_assembly(self, msp, x: float, y: float, width: float, height: float,
                                  layer: ConstructionLayer, assembly) -> None:
        """Draw assembly as two horizontal studs (across section), spaced by assembly.spacing,
        with infill between. Hatch infill first, then draw studs so studs remain visible.
        """
        try:
            # Resolve colors and materials
            member_color = self.material_colors.get(getattr(assembly.member_material, 'material_type', ''), colors.WHITE)
            infill_material = getattr(assembly, 'infill_material', None) or layer.material
            infill_pattern = getattr(infill_material, 'hatch_pattern', 'SOLID')
            infill_is_air = (getattr(infill_material, 'material_type', '').lower() == 'air' or (infill_pattern or '').upper() == 'NONE')
            # Scale parameters
            scaled_spacing = max(float(getattr(assembly, 'spacing', 0.0)) , 1.0) * self.scale_factor
            stud_h = max(float(getattr(assembly, 'member_width', 0.0)), 1.0) * self.scale_factor
            # Infill hatch over full area (kept subtle by pattern) – draw first so studs overlay it
            if not infill_is_air:
                try:
                    self._add_hatch_pattern(msp, x, y, width, height, infill_pattern)
                except Exception:
                    pass
            # Compute two stud band positions along vertical axis
            # Prefer using spacing if it fits; otherwise fall back to quartiles
            top_y = y
            bottom_y = y + height
            center = y + height / 2.0
            # Default positions at 25% and 75%
            y1 = y + height * 0.25 - stud_h / 2.0
            y2 = y + height * 0.75 - stud_h / 2.0
            if scaled_spacing + stud_h * 2 <= height:
                y1 = center - scaled_spacing / 2.0 - stud_h / 2.0
                y2 = center + scaled_spacing / 2.0 - stud_h / 2.0
            # Clamp within bounds
            y1 = max(top_y, min(y1, bottom_y - stud_h))
            y2 = max(top_y, min(y2, bottom_y - stud_h))
            # Draw two horizontal studs spanning full thickness (width of layer)
            for y_pos in (y1, y2):
                pts = [(x, y_pos), (x + width, y_pos), (x + width, y_pos + stud_h), (x, y_pos + stud_h), (x, y_pos)]
                msp.add_lwpolyline(pts, dxfattribs={'layer': 'CONSTRUCTION', 'color': member_color, 'lineweight': 15})
                try:
                    hatch = msp.add_hatch(dxfattribs={'layer': 'HATCH'})
                    hatch.set_solid_fill(color=member_color)
                    hatch.paths.add_polyline_path([(x, y_pos), (x + width, y_pos), (x + width, y_pos + stud_h), (x, y_pos + stud_h)], is_closed=True)
                except Exception:
                    pass
        except Exception as e:
            print(f"[WARN] Failed to draw assembly for layer: {e}")
    
    def _add_hatch_pattern(self, msp, x: float, y: float, width: float, 
                          height: float, pattern_name: str):
        """Add hatch pattern to layer"""
        try:
            boundary = [
                (x, y),
                (x + width, y),
                (x + width, y + height),
                (x, y + height)
            ]
            hatch = msp.add_hatch(dxfattribs={'layer': 'HATCH'})
            # Add boundary path (required for displaying pattern in CAD)
            try:
                path = hatch.paths.add_polyline_path(boundary, is_closed=True)
            except Exception as e:
                print(f"Failed to add hatch boundary path: {e}")
            pattern_upper = (pattern_name or '').upper()
            if pattern_upper in ['ANSI31', 'ANSI32', 'INSUL', 'DOTS', 
                                 'PLAST', 'STEEL', 'WOOD', 'EARTH', 'NET', 'CONCRE', 'CONCRETE',
                                 'HARD_INS', 'SOFT_INS']:
                scale = self._compute_hatch_scale(pattern_upper, width)
                # Map pseudo Tekla-like names to existing base patterns if CAD lacks them
                if pattern_upper == 'HARD_INS':
                    base_pattern = 'ANSI31'  # dense diagonal
                elif pattern_upper == 'SOFT_INS':
                    base_pattern = 'ANSI32'  # slightly different angle/spaced
                elif pattern_upper == 'CONCRE':
                    base_pattern = 'CONCRETE'  # common alias
                else:
                    base_pattern = pattern_upper
                try:
                    hatch.set_pattern_fill(base_pattern, scale=scale)
                except Exception:
                    # Fallback to solid if pattern unsupported in target environment
                    hatch.set_solid_fill(color=colors.GRAY)
            else:
                hatch.set_solid_fill(color=colors.GRAY)
        except Exception as e:
            print(f"Error adding hatch pattern: {e}")

    def _compute_hatch_scale(self, pattern_upper: str, pixel_width: float) -> float:
        """Compute adaptive hatch scale based on original layer thickness.
        pixel_width is width in drawing units (already scaled thickness)."""
        try:
            # Reverse engineer thickness in mm from pixel width & scale_factor
            thickness_mm = pixel_width / self.scale_factor
            t = max(thickness_mm, self.hatch_min_thickness)
            raw = self.hatch_reference_thickness / t
            # Pattern specific multipliers
            if pattern_upper in ('CONCRE', 'CONCRETE'):
                raw *= 0.8
            elif pattern_upper == 'SOFT_INS':
                raw *= 1.3
            elif pattern_upper == 'HARD_INS':
                raw *= 1.0
            # Clamp
            return max(self.hatch_min_scale, min(raw, self.hatch_max_scale))
        except Exception:
            return 1.0
    
    def _add_dimensions(self, msp, construction: ConstructionElement):
        """Add dimension annotations"""
        current_x = self.layer_start_x
        dim_y = self.layer_start_y - 50
        total_width = sum(layer.thickness * self.scale_factor for layer in construction.layers)
        # Some ezdxf versions used here do not expose Modelspace.add_dimension; implement manual dimensions
        arrow = 3
        text_offset = 7
        for layer in construction.layers:
            if layer.thickness > 0:
                layer_width = layer.thickness * self.scale_factor
                # Dimension line
                msp.add_line((current_x, dim_y), (current_x + layer_width, dim_y), dxfattribs={'layer': 'DIMENSIONS'})
                # Extension lines
                msp.add_line((current_x, dim_y), (current_x, dim_y + arrow), dxfattribs={'layer': 'DIMENSIONS'})
                msp.add_line((current_x + layer_width, dim_y), (current_x + layer_width, dim_y + arrow), dxfattribs={'layer': 'DIMENSIONS'})
                # Text centered (broad compatibility)
                txt = msp.add_text(
                    f"{layer.thickness:.0f}mm",
                    height=self.dimension_text_height,
                    dxfattribs={'layer': 'DIMENSIONS'}
                )
                placed = False
                try:
                    # Preferred API
                    txt.set_placement(
                        (current_x + layer_width/2, dim_y - text_offset),
                        align=TextEntityAlignment.MIDDLE_CENTER
                    )
                    placed = True
                except Exception:
                    pass
                if not placed:
                    try:
                        # Older alignment API
                        txt.dxf.insert = (current_x + layer_width/2, dim_y - text_offset)
                    except Exception:
                        pass
                current_x += layer_width

        # Total dimension
        total_dim_y = dim_y + 25
        msp.add_line((self.layer_start_x, total_dim_y), (self.layer_start_x + total_width, total_dim_y), dxfattribs={'layer': 'DIMENSIONS'})
        msp.add_line((self.layer_start_x, total_dim_y), (self.layer_start_x, total_dim_y + arrow), dxfattribs={'layer': 'DIMENSIONS'})
        msp.add_line((self.layer_start_x + total_width, total_dim_y), (self.layer_start_x + total_width, total_dim_y + arrow), dxfattribs={'layer': 'DIMENSIONS'})
        total_txt = msp.add_text(
            f"TOTAL: {construction.total_thickness():.0f}mm",
            height=self.text_height,
            dxfattribs={'layer': 'DIMENSIONS'}
        )
        placed_total = False
        try:
            total_txt.set_placement(
                (self.layer_start_x + total_width/2, total_dim_y + arrow + 2),
                align=TextEntityAlignment.MIDDLE_CENTER
            )
            placed_total = True
        except Exception:
            pass
        if not placed_total:
            try:
                total_txt.dxf.insert = (self.layer_start_x + total_width/2, total_dim_y + arrow + 2)
            except Exception:
                pass
    
    def _add_labels(self, msp, construction: ConstructionElement):
        """Add layer number labels above the section (no material names here)."""
        current_x = self.layer_start_x
        # Place numbers above the section to avoid intersecting dimensions (which are below)
        label_y = self.layer_start_y + self.layer_rect_height + 10
        for i, layer in enumerate(construction.layers):
            layer_width = layer.thickness * self.scale_factor
            # Only draw the layer index at the top
            num_txt = msp.add_text(
                str(i + 1),
                height=self.dimension_text_height,
                dxfattribs={'layer': 'TEXT'}
            )
            try:
                num_txt.set_placement(
                    (current_x + layer_width/2, label_y),
                    align=TextEntityAlignment.MIDDLE_CENTER
                )
            except Exception:
                num_txt.dxf.insert = (current_x + layer_width/2, label_y)
            current_x += layer_width

    def _add_layer_legend(self, msp, construction: ConstructionElement):
        """Add a single MTEXT legend to the right with wrapping and a border.
        Example line: 1. 200mm C25/30 concrete, λ=1.800 W/mK\P    Description text
        """
        # Build legend text with MTEXT newline markers (\P)
        legend_lines = []
        # Prefer a prebuilt description if available (may include sublayers like 2.1/2.2)
        pre_desc = getattr(construction, 'description', None)
        if isinstance(pre_desc, str) and pre_desc.strip():
            legend_lines = [ln.strip() for ln in pre_desc.splitlines() if ln.strip()]
        else:
            for i, layer in enumerate(construction.layers):
                idx = i + 1
                thickness_str = f"{layer.thickness:.0f}mm"
                mat_name = layer.material.name
                lambda_part = ""
                try:
                    if layer.material.thermal_conductivity and layer.material.thermal_conductivity > 0:
                        lambda_part = f", λ={layer.material.thermal_conductivity:.3f} W/mK"
                except Exception:
                    lambda_part = ""
                main_line = f"{idx}. {thickness_str} {mat_name}{lambda_part}"
                legend_lines.append(main_line)
                desc = (layer.material.description or "").strip()
                if desc:
                    legend_lines.append(f"    {desc}")
        legend_text = "\\P".join(legend_lines)
        line_count = len(legend_lines)

        # Compute anchor to the right of the section
        total_width = sum(layer.thickness * self.scale_factor for layer in construction.layers)
        margin = 40
        start_x = self.layer_start_x + total_width + margin
        start_y = self.layer_start_y + self.layer_rect_height - 6
        legend_width = 320  # wrap width in drawing units

        # Add MTEXT with Unicode-capable style
        mtext = msp.add_mtext(
            legend_text,
            dxfattribs={'layer': 'TEXT', 'style': 'LEGEND'}
        )
        try:
            mtext.dxf.char_height = self.dimension_text_height
        except Exception:
            pass
        try:
            mtext.dxf.width = legend_width
        except Exception:
            pass
        try:
            mtext.dxf.attachment_point = MTextEntityAlignment.TOP_LEFT
        except Exception:
            try:
                mtext.dxf.attachment_point = 1  # TOP_LEFT fallback
            except Exception:
                pass
        try:
            mtext.set_location((start_x, start_y), rotation=0)
        except Exception:
            mtext.dxf.insert = (start_x, start_y)

        # Optional border rectangle around the legend for a textbox effect
        padding = 6
        # Approximate height per line (in drawing units)
        line_height = self.dimension_text_height * 2.2
        legend_height = line_count * line_height + padding * 2
        left = start_x - padding
        right = start_x + legend_width + padding
        top = start_y + padding
        bottom = start_y - legend_height
        border_pts = [(left, bottom), (right, bottom), (right, top), (left, top), (left, bottom)]
        try:
            msp.add_lwpolyline(border_pts, dxfattribs={'layer': 'TITLE_BLOCK'})
        except Exception:
            pass
    
    def _add_title_block(self, msp, construction: ConstructionElement):
        """Add title block with construction properties"""
        tb_x = self.drawing_width - 250
        tb_y = 50
        tb_width = 220
        tb_height = 140
        msp.add_lwpolyline([
            (tb_x, tb_y),
            (tb_x + tb_width, tb_y),
            (tb_x + tb_width, tb_y + tb_height),
            (tb_x, tb_y + tb_height),
            (tb_x, tb_y)
        ], dxfattribs={'layer': 'TITLE_BLOCK'})
        
        text_x = tb_x + 5
        text_y = tb_y + tb_height - 10
        line_spacing = 12
        properties = [
            f"{construction.name}",
            "",
            f"KAAL: {construction.weight():.0f} kg/m²",
            f"SOOJAJUHTIVUS: {construction.thermal_conductivity():.3f} W/m²K",
            f"TULEPÜSIVUS: {construction.fire_resistance()}",
            f"PAKSUS: {construction.total_thickness():.0f} mm",
            "",
            f"KIHTIDE ARV: {len(construction.layers)}",
            "",
            "Projektibüroo OÜ",
            "2025"
        ]
        for i, prop in enumerate(properties):
            if prop:
                height = self.text_height if i == 0 else self.dimension_text_height
                msp.add_text(
                    prop,
                    height=height,
                    dxfattribs={'layer': 'TITLE_BLOCK'}
                ).set_placement((text_x, text_y - i * line_spacing))
    
    def _add_drawing_border(self, msp):
        """Add drawing border"""
        margin = 20
        border_points = [
            (margin, margin),
            (self.drawing_width - margin, margin),
            (self.drawing_width - margin, self.drawing_height - margin),
            (margin, self.drawing_height - margin),
            (margin, margin)
        ]
        msp.add_lwpolyline(border_points, dxfattribs={
            'layer': 'BORDER',
            'lineweight': 35
        })