"""
Estonian Construction Document PDF Generator
Creates professional construction documentation following Estonian standards
"""

# Force a non-interactive backend to avoid Tkinter/thread GUI warnings in server context
import matplotlib
matplotlib.use('Agg')  # Must be before importing pyplot

import io
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.backends.backend_pdf import PdfPages
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm, cm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from datetime import datetime
import numpy as np


class EstonianPDFGenerator:
    """Generates Estonian-style construction documentation PDFs"""
    
    def __init__(self):
        self.page_width, self.page_height = A4
        self.margin = 20*mm
        self.title_block_height = 60*mm
        self.drawing_area_height = 120*mm
        
    def generate_construction_pdf(self, material_construction):
        """Generate complete Estonian construction document"""
        buffer = io.BytesIO()
        
        # Create PDF with multiple pages
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=self.margin,
            leftMargin=self.margin,
            topMargin=self.margin,
            bottomMargin=self.margin
        )
        
        story = []
        
        # Page 1: Main construction drawing and specifications
        main_page_elements = self._create_main_construction_page(material_construction)
        for element in main_page_elements:
            story.append(element)
        story.append(PageBreak())
        
        # Page 2: Environmental and detailed analysis
        env_page_elements = self._create_environmental_page(material_construction)
        for element in env_page_elements:
            story.append(element)
        
        doc.build(story)
        buffer.seek(0)
        return buffer
    
    def _create_main_construction_page(self, construction):
        """Create main page with drawing and specifications (Estonian format)"""
        elements = []
        
        # Title block (Estonian format)
        elements.append(self._create_estonian_title_block(construction))
        elements.append(Spacer(1, 10*mm))
        
        # Construction drawing
        drawing_img = self._create_construction_drawing_image(construction)
        if drawing_img:
            elements.append(drawing_img)
            elements.append(Spacer(1, 10*mm))
        
        # Layer description table (numbered Estonian format)
        layer_elements = self._create_layer_description_table(construction)
        for element in layer_elements:
            elements.append(element)
        elements.append(Spacer(1, 10*mm))
        
        # Properties table (Estonian format)
        elements.append(self._create_properties_table(construction))
        
        return elements
    
    def _create_environmental_page(self, construction):
        """Create environmental impact and detailed analysis page"""
        elements = []
        
        # Page title
        title_style = ParagraphStyle(
            'Title',
            fontSize=16,
            fontName='Helvetica-Bold',
            spaceAfter=20,
            alignment=1
        )
        elements.append(Paragraph("Keskkonnamõju ja detailanalüüs", title_style))
        elements.append(Spacer(1, 15*mm))
        
        # CO2 lifecycle breakdown
        elements.append(self._create_co2_breakdown_table(construction))
        elements.append(Spacer(1, 10*mm))
        
        # Material details table
        elements.append(self._create_material_details_table(construction))
        elements.append(Spacer(1, 10*mm))
        
        # Environmental charts
        co2_chart = self._create_co2_chart(construction)
        if co2_chart:
            elements.append(co2_chart)
        
        return elements
    
    def _create_estonian_title_block(self, construction):
        """Create Estonian-style title block matching reference format"""
        
        # Create title block table
        company_info = [
            ['Projektibüroo OÜ', '', '', 'Joonis:', f'{construction.name}', 'Joonise nr:'],
            ['Reg.nr: 14426010', '', '', '', '', f'CD-{construction.name}_v01'],
            ['MTR.nr: EEP004195', '', '', 'Vastutav konstruktor:', '', 'Formaat:'],
            ['Tel.nr: +372 58 609 685', '', '', '', '', 'A4'],
            ['e-mail: info@projektiburoo.ee', '', '', 'Construction Design Tool', '', ''],
            ['', '', '', '(digitaalselt genereeritud)', '', ''],
            ['Töö nr:', 'Projekt:', '', 'Konstruktor:', '', 'Mõõtkava:'],
            ['', 'Automaatne konstruktsioonide', '', 'Süsteem', '', '1:10'],
            ['CD-AUTO', 'genereerimine', '', '', '', ''],
            ['Staadium:', 'Aadress:', '', 'Tehnik:', '', 'Kuupäev:'],
            ['EP', 'Digitaalne platvorm', '', '-', '', datetime.now().strftime('%d.%m.%Y')],
        ]
        
        title_table = Table(company_info, colWidths=[35*mm, 45*mm, 15*mm, 30*mm, 35*mm, 25*mm])
        title_table.setStyle(TableStyle([
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('FONTNAME', (0, 6), (-1, 10), 'Helvetica-Bold'),  # Bold for project info
            ('BACKGROUND', (0, 0), (-1, 5), colors.lightgrey),
        ]))
        
        return title_table
    
    def _create_layer_description_table(self, construction):
        """Create numbered layer description (Estonian format)"""
        
        # Header
        header_style = ParagraphStyle(
            'LayerHeader',
            fontSize=12,
            fontName='Helvetica-Bold',
            spaceAfter=10
        )
        
        elements = []
        
        header_style = ParagraphStyle(
            'LayerHeader',
            fontSize=12,
            fontName='Helvetica-Bold',
            spaceAfter=10
        )
        
        elements.append(Paragraph("KONSTRUKTSIOONI KIHTIDE KIRJELDUS", header_style))
        
        # Layer description text (numbered format)
        layers_text = construction.generate_layer_description()
        
        desc_style = ParagraphStyle(
            'LayerDesc',
            fontSize=10,
            fontName='Helvetica',
            leftIndent=10*mm,
            spaceAfter=5,
            leading=14
        )
        
        elements.append(Paragraph(layers_text.replace('\n', '<br/>'), desc_style))
        
        return elements
    
    def _create_construction_drawing_image(self, construction):
        """Create construction cross-section drawing"""
        try:
            # Create matplotlib figure
            fig, ax = plt.subplots(figsize=(8, 4))
            
            # Drawing parameters
            start_x = 0
            layer_height = 2
            y_pos = 0
            
            # Colors for different material types
            material_colors = {
                'concrete': '#808080',
                'masonry': '#A0522D',
                'insulation': '#FFD700',
                'steel': '#DC143C',
                'timber': '#8B5A2B',
                'finish': '#32CD32',
                'membrane': '#1E90FF'
            }

            # Map our hatch names to matplotlib hatch patterns
            def mp_hatch(pattern: str):
                p = (pattern or '').upper()
                return {
                    'ANSI31': '/',
                    'ANSI32': '\\',
                    'INSUL': '.',
                    'PLAST': '-',
                    'STEEL': 'x',
                    'WOOD': '|',
                    'EARTH': '.',
                    'NET': '+',
                    'SOLID': None,
                    'NONE': None,
                }.get(p, '/')
            
            # Draw layers
            for i, layer in enumerate(construction.layers):
                if layer.thickness > 0:
                    # Calculate layer width (scale factor for visualization)
                    layer_width = layer.thickness / 20  # Scale down for display
                    
                    # Get material color
                    color = material_colors.get(layer.material.material_type, '#CCCCCC')
                    # Detect assembly
                    assembly = getattr(layer, 'assembly', None)

                    if not assembly:
                        # Base layer: draw hatch overlay and light fill
                        # Outline
                        border = patches.Rectangle((start_x, y_pos), layer_width, layer_height,
                                                   linewidth=1, edgecolor='black', facecolor='none')
                        ax.add_patch(border)
                        # Hatch overlay if available
                        hatch_pat = mp_hatch(getattr(layer.material, 'hatch_pattern', 'SOLID'))
                        if hatch_pat:
                            hatch_rect = patches.Rectangle((start_x, y_pos), layer_width, layer_height,
                                                           linewidth=0.5, edgecolor='#666', facecolor='none', hatch=hatch_pat)
                            ax.add_patch(hatch_rect)
                        # Subtle base tint
                        tint = patches.Rectangle((start_x, y_pos), layer_width, layer_height,
                                                 linewidth=0, edgecolor=None, facecolor=color, alpha=0.25)
                        ax.add_patch(tint)
                    else:
                        # Assembly present: draw only border, then infill hatch, then two horizontal studs
                        border = patches.Rectangle((start_x, y_pos), layer_width, layer_height,
                                                   linewidth=1, edgecolor='black', facecolor='none')
                        ax.add_patch(border)
                        # Infill material and hatch mapping
                        infill_mat = getattr(assembly, 'infill_material', None) or layer.material
                        infill_type = (getattr(infill_mat, 'material_type', '') or '').lower()
                        infill_hatch_name = (getattr(infill_mat, 'hatch_pattern', '') or 'SOLID').upper()
                        if infill_type != 'air' and infill_hatch_name != 'NONE':
                            hatch_pat = mp_hatch(infill_hatch_name)
                            if hatch_pat:
                                hatch_rect = patches.Rectangle((start_x, y_pos), layer_width, layer_height,
                                                               linewidth=0, edgecolor='#666', facecolor='none', hatch=hatch_pat)
                                ax.add_patch(hatch_rect)
                        # Two horizontal studs across the section
                        member_color = material_colors.get(getattr(assembly.member_material, 'material_type', ''), '#444444')
                        scaled_spacing = max(float(getattr(assembly, 'spacing', 0.0)), 1.0) / 20
                        stud_h = max(float(getattr(assembly, 'member_width', 0.0)), 1.0) / 20
                        center_y = y_pos + layer_height / 2.0
                        y1 = center_y - scaled_spacing / 2.0 - stud_h / 2.0
                        y2 = center_y + scaled_spacing / 2.0 - stud_h / 2.0
                        if scaled_spacing + 2 * stud_h > layer_height:
                            y1 = y_pos + layer_height * 0.25 - stud_h / 2.0
                            y2 = y_pos + layer_height * 0.75 - stud_h / 2.0
                        y1 = max(y_pos, min(y1, y_pos + layer_height - stud_h))
                        y2 = max(y_pos, min(y2, y_pos + layer_height - stud_h))
                        stud1 = patches.Rectangle((start_x, y1), layer_width, stud_h, linewidth=0, edgecolor=None, facecolor=member_color, alpha=0.6)
                        stud2 = patches.Rectangle((start_x, y2), layer_width, stud_h, linewidth=0, edgecolor=None, facecolor=member_color, alpha=0.6)
                        ax.add_patch(stud1)
                        ax.add_patch(stud2)
                    
                    # Add layer number
                    ax.text(start_x + layer_width/2, y_pos + layer_height/2, 
                           str(i+1), ha='center', va='center', 
                           fontweight='bold', fontsize=12)
                    
                    # Add thickness dimension
                    ax.annotate(f'{layer.thickness:.0f}mm', 
                               xy=(start_x + layer_width/2, y_pos - 0.3),
                               ha='center', va='top', fontsize=9)
                    
                    start_x += layer_width
                else:
                    # Zero thickness layer - draw as vertical line
                    ax.axvline(x=start_x, ymin=0, ymax=1, color='blue', linewidth=2)
                    ax.text(start_x + 0.1, y_pos + layer_height/2, 
                           str(i+1), ha='left', va='center', 
                           fontweight='bold', fontsize=10, color='blue')
            
            # Add total dimension
            total_width = sum(layer.thickness for layer in construction.layers if layer.thickness > 0) / 20
            ax.annotate(f'KOKKU: {construction.total_thickness:.0f}mm', 
                       xy=(total_width/2, y_pos + layer_height + 0.5),
                       ha='center', va='bottom', fontsize=11, fontweight='bold')
            
            # Set axis properties
            ax.set_xlim(-0.5, total_width + 0.5)
            ax.set_ylim(-1, layer_height + 1.5)
            ax.set_aspect('equal')
            ax.axis('off')
            
            # Save to buffer
            img_buffer = io.BytesIO()
            plt.savefig(img_buffer, format='png', dpi=300, bbox_inches='tight')
            plt.close(fig)
            img_buffer.seek(0)
            
            # Create ReportLab image
            from reportlab.platypus import Image
            return Image(img_buffer, width=16*cm, height=8*cm)
            
        except Exception as e:
            print(f"Error creating drawing: {e}")
            return None
    
    def _create_properties_table(self, construction):
        """Create Estonian-style properties table"""
        
        properties_data = [
            ['OMADUS', 'VÄÄRTUS', 'ÜHIK'],
            ['KAAL', f'{construction.total_weight_per_sqm:.0f}', 'kg/m²'],
            ['SOOJAJUHTIVUS', f'{construction.thermal_transmittance:.3f}', 'W/m²K'],
            ['TULEPÜSIVUS', construction.fire_resistance_class, ''],
            ['PAKSUS', f'{construction.total_thickness:.0f}', 'mm'],
            ['KIHTIDE ARV', str(len(construction.layers)), 'tk'],
            ['CO₂ MÕJU', f'{construction.total_co2_per_sqm:.1f}', 'kg CO₂ eq/m²']
        ]
        
        properties_table = Table(properties_data, colWidths=[50*mm, 30*mm, 25*mm])
        properties_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1f5582')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
        ]))
        
        return properties_table
    
    def _create_co2_breakdown_table(self, construction):
        """Create CO2 lifecycle breakdown table"""
        
        # Calculate lifecycle totals
        # Use assembly-aware per-sqm stage impacts when available
        production_total = sum(getattr(layer, 'co2_production_per_sqm', layer.material.co2_production * layer.weight_per_sqm) for layer in construction.layers)
        transport_total = sum(getattr(layer, 'co2_transport_per_sqm', layer.material.co2_transport * layer.weight_per_sqm) for layer in construction.layers)
        installation_total = sum(getattr(layer, 'co2_installation_per_sqm', layer.material.co2_installation * layer.weight_per_sqm) for layer in construction.layers)
        end_of_life_total = sum(getattr(layer, 'co2_end_of_life_per_sqm', layer.material.co2_end_of_life * layer.weight_per_sqm) for layer in construction.layers)
        
        co2_data = [
            ['ELUTSÜKLI ETAPP', 'CO₂ MÕJU', 'OSAKAAL'],
            ['A1-A3: Tootmine', f'{production_total:.2f} kg CO₂ eq/m²', f'{(production_total/construction.total_co2_per_sqm*100):.1f}%'],
            ['A4: Transport', f'{transport_total:.2f} kg CO₂ eq/m²', f'{(transport_total/construction.total_co2_per_sqm*100):.1f}%'],
            ['A5: Paigaldamine', f'{installation_total:.2f} kg CO₂ eq/m²', f'{(installation_total/construction.total_co2_per_sqm*100):.1f}%'],
            ['C1-C4: Elutsükli lõpp', f'{end_of_life_total:.2f} kg CO₂ eq/m²', f'{(end_of_life_total/construction.total_co2_per_sqm*100):.1f}%'],
            ['KOKKU', f'{construction.total_co2_per_sqm:.2f} kg CO₂ eq/m²', '100.0%']
        ]
        
        co2_table = Table(co2_data, colWidths=[60*mm, 45*mm, 25*mm])
        co2_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#28a745')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BACKGROUND', (0, 1), (-1, -2), colors.lightgreen),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#28a745')),
            ('TEXTCOLOR', (0, -1), (-1, -1), colors.whitesmoke),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
        ]))
        
        return co2_table
    
    def _create_material_details_table(self, construction):
        """Create detailed material properties table"""
        
        material_data = [['KIHT', 'MATERJAL', 'PAKSUS', 'TIHEDUS', 'λ', 'TAASKASUTUS', 'ELUIGA']]
        
        for i, layer in enumerate(construction.layers):
            material_data.append([
                str(i + 1),
                layer.material.name,
                f'{layer.thickness:.0f} mm',
                f'{layer.material.density:.0f} kg/m³',
                f'{layer.material.thermal_conductivity:.2f} W/mK',
                layer.material.recyclability,
                f'{layer.material.lifespan} a'
            ])
        
        material_table = Table(material_data, colWidths=[12*mm, 60*mm, 20*mm, 25*mm, 20*mm, 25*mm, 18*mm])
        material_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1f5582')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
        ]))
        
        return material_table
    
    def _create_co2_chart(self, construction):
        """Create CO2 impact visualization chart"""
        try:
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
            
            # Chart 1: CO2 by lifecycle stage
            stages = ['Tootmine', 'Transport', 'Paigaldamine', 'Elutsükli lõpp']
            production = sum(getattr(layer, 'co2_production_per_sqm', layer.material.co2_production * layer.weight_per_sqm) for layer in construction.layers)
            transport = sum(getattr(layer, 'co2_transport_per_sqm', layer.material.co2_transport * layer.weight_per_sqm) for layer in construction.layers)
            installation = sum(getattr(layer, 'co2_installation_per_sqm', layer.material.co2_installation * layer.weight_per_sqm) for layer in construction.layers)
            end_of_life = sum(getattr(layer, 'co2_end_of_life_per_sqm', layer.material.co2_end_of_life * layer.weight_per_sqm) for layer in construction.layers)
            
            raw_values = [production, transport, installation, end_of_life]
            # Clamp tiny negatives (floating point) to zero; detect truly negative data
            cleaned_values = []
            has_real_negative = False
            for v in raw_values:
                if v < -1e-6:
                    has_real_negative = True
                cleaned_values.append(max(v, 0))
            total_positive = sum(cleaned_values)
            colors_chart = ['#ff9999', '#66b3ff', '#99ff99', '#ffcc99']
            if total_positive <= 0 or has_real_negative:
                ax1.text(0.5, 0.5, 'CO₂ andmed puudulikud\n(väärtused <= 0)',
                         ha='center', va='center', fontsize=11, wrap=True)
                ax1.set_axis_off()
            else:
                ax1.pie(cleaned_values, labels=stages, colors=colors_chart, autopct='%1.1f%%', startangle=90)
                ax1.set_title('CO₂ mõju elutsükli etappide kaupa')
            
            # Chart 2: CO2 by material layer
            layer_names = [f'{i+1}. {layer.material.name[:20]}' for i, layer in enumerate(construction.layers)]
            layer_co2_raw = [layer.co2_per_sqm for layer in construction.layers]
            layer_co2 = []
            for v in layer_co2_raw:
                if v is None:
                    layer_co2.append(0)
                else:
                    layer_co2.append(max(v, 0))
            
            bars = ax2.bar(range(len(layer_names)), layer_co2, color='lightcoral')
            ax2.set_xlabel('Kihid')
            ax2.set_ylabel('CO₂ mõju (kg CO₂ eq/m²)')
            ax2.set_title('CO₂ mõju kihtide kaupa')
            ax2.set_xticks(range(len(layer_names)))
            ax2.set_xticklabels([f'{i+1}' for i in range(len(layer_names))])
            
            # Add value labels on bars with clean CO2 formatting
            for bar, value in zip(bars, layer_co2):
                height = bar.get_height()
                clean_value = self._format_co2_clean(value)
                ax2.text(bar.get_x() + bar.get_width()/2., height,
                        clean_value, ha='center', va='bottom', fontsize=8)
            
            plt.tight_layout()
            
            # Save to buffer
            img_buffer = io.BytesIO()
            plt.savefig(img_buffer, format='png', dpi=300, bbox_inches='tight')
            plt.close(fig)
            img_buffer.seek(0)
            
            return Image(img_buffer, width=16*cm, height=8*cm)
            
        except Exception as e:
            print(f"Error creating CO2 chart: {e}")
            return None
    
    def _format_co2_clean(self, value):
        """Clean CO2 formatting to avoid floating point precision issues"""
        if value is None or value == 0:
            return "0.0"
        
        # Round to remove precision errors
        rounded = round(float(value), 3)
        
        # Format based on magnitude
        if rounded >= 1:
            return f"{rounded:.1f}".rstrip('0').rstrip('.')
        elif rounded >= 0.01:
            return f"{rounded:.2f}".rstrip('0').rstrip('.')
        else:
            return f"{rounded:.3f}".rstrip('0').rstrip('.')

# PageBreak imported above