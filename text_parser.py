"""
Text Parser for Construction Descriptions
Parses natural language descriptions into structured construction layers
"""

import re
from typing import List, Optional, Tuple
from material_database import MaterialDatabase, Material
from models import ConstructionLayer, ParsedLayer


class TextParser:
    """Parser for construction element descriptions"""
    
    def __init__(self, material_db: MaterialDatabase):
        """Initialize parser with material database"""
        self.material_db = material_db
        
        # Regex patterns for parsing
        self.thickness_pattern = re.compile(r'(\d+(?:\.\d+)?)\s*mm')
        self.layer_separators = [',', ';', '+', 'then', 'followed by']
        
        # Common material keywords and their mappings
        self.material_aliases = {
            'concrete': ['concrete', 'beton', 'betoon'],
            'insulation': ['insulation', 'isolatsioon', 'foam', 'wool'],
            'pir': ['pir', 'polyisocyanurate'],
            'eps': ['eps', 'polystyrene', 'styrofoam'],
            'steel': ['steel', 'rebar', 'reinforcement'],
            'plaster': ['plaster', 'render', 'coating'],
            'membrane': ['membrane', 'barrier', 'film'],
            'screed': ['screed', 'segu'],
            'tiles': ['tiles', 'tile', 'plaadid'],
            'substrate': ['substrate', 'substraat', 'growing medium'],
            'drainage': ['drainage', 'drenaaž'],
            'gravel': ['gravel', 'kruus'],
            'gypsum': ['gypsum', 'kipsplaat']
        }
    
    def parse_description(self, description: str) -> List[ConstructionLayer]:
        """Parse construction description into layers"""
        
        print(f"Parsing description: {description}")
        
        # Clean and normalize the input
        description = self._normalize_text(description)
        
        # Split into potential layers
        layer_texts = self._split_into_layers(description)
        
        # Parse each layer
        parsed_layers = []
        for i, layer_text in enumerate(layer_texts):
            parsed_layer = self._parse_single_layer(layer_text, i)
            if parsed_layer:
                parsed_layers.append(parsed_layer)
        
        # Convert to ConstructionLayer objects
        construction_layers = []
        for parsed in parsed_layers:
            material = self._find_material(parsed.material_keywords)
            if material:
                layer = ConstructionLayer(
                    material=material,
                    thickness=parsed.thickness,
                    position=parsed.position
                )
                construction_layers.append(layer)
                print(f"  Layer {parsed.position}: {material.name} - {parsed.thickness}mm")
            else:
                print(f"  Warning: Could not identify material for: {parsed.raw_text}")
        
        return construction_layers
    
    def _normalize_text(self, text: str) -> str:
        """Normalize input text"""
        # Convert to lowercase and clean up
        text = text.lower().strip()
        
        # Remove common prefixes
        prefixes = ['exterior wall', 'interior wall', 'floor', 'roof', 'wall']
        for prefix in prefixes:
            if text.startswith(prefix):
                text = text[len(prefix):].strip()
                if text.startswith(','):
                    text = text[1:].strip()
                break
        
        return text
    
    def _split_into_layers(self, text: str) -> List[str]:
        """Split description into individual layer descriptions"""
        
        # Check for numbered list format (1. 2. 3. etc.)
        numbered_pattern = re.compile(r'^\s*(\d+)\.\s*(.+)', re.MULTILINE)
        numbered_matches = numbered_pattern.findall(text)
        
        if numbered_matches:
            # Extract just the layer descriptions (without numbers)
            return [match[1].strip() for match in numbered_matches]
        
        # Try different separators
        for separator in self.layer_separators:
            if separator in text:
                parts = [part.strip() for part in text.split(separator) if part.strip()]
                if len(parts) > 1:
                    return parts
        
        # If no separators found, try to detect multiple thickness mentions
        thickness_matches = list(self.thickness_pattern.finditer(text))
        if len(thickness_matches) > 1:
            # Split at thickness boundaries
            parts = []
            last_end = 0
            
            for match in thickness_matches:
                start = match.start()
                if last_end < start:
                    # Include some context before the thickness
                    context_start = max(0, start - 50)
                    part = text[context_start:match.end()]
                    if part.strip():
                        parts.append(part.strip())
                last_end = match.end()
            
            # Add remaining text
            if last_end < len(text):
                remaining = text[last_end:].strip()
                if remaining and parts:
                    parts[-1] += " " + remaining
            
            if len(parts) > 1:
                return parts
        
        # Fallback: return as single layer
        return [text]
    
    def _parse_single_layer(self, layer_text: str, position: int) -> Optional[ParsedLayer]:
        """Parse a single layer description"""
        
        layer_text = layer_text.strip()
        if not layer_text:
            return None
        
        # Extract thickness
        thickness_match = self.thickness_pattern.search(layer_text)
        
        if not thickness_match:
            print(f"  Warning: No thickness found in: {layer_text}")
            # For layers without thickness, use 0mm and process as zero-thickness layer
            thickness = 0.0
            material_text = layer_text
        else:
            thickness = float(thickness_match.group(1))
            # Extract material keywords
            # Remove thickness from text to focus on material description
            material_text = layer_text.replace(thickness_match.group(0), '').strip()
        
        # Clean up common connecting words
        material_text = re.sub(r'\b(of|layer|thickness)\b', '', material_text).strip()
        material_text = re.sub(r'\s+', ' ', material_text)  # normalize whitespace
        
        # Extract keywords
        keywords = self._extract_material_keywords(material_text)
        
        return ParsedLayer(
            thickness=thickness,
            material_keywords=keywords,
            raw_text=layer_text,
            position=position
        )
    
    def _extract_material_keywords(self, text: str) -> List[str]:
        """Extract material-related keywords from text"""
        
        # Check for specific HCE slab designations first
        hce_match = re.search(r'hce\s*(\d+)', text.lower())
        if hce_match:
            hce_number = hce_match.group(1)
            keywords = [f"hce{hce_number}", "hollow", "core", "slab"]
            return keywords
        
        # Split into words and clean
        words = re.findall(r'\w+', text.lower())
        
        # Remove common non-material words
        stop_words = {'the', 'a', 'an', 'with', 'and', 'or', 'of', 'in', 'on', 'at',
                     'to', 'for', 'as', 'is', 'are', 'was', 'were', 'layer', 'outer',
                     'inner', 'external', 'internal', 'mm', 'thick', 'thickness'}
        
        keywords = [word for word in words if word not in stop_words and len(word) > 1]
        
        return keywords
    
    def _find_material(self, keywords: List[str]) -> Optional[Material]:
        """Find best matching material for given keywords"""
        
        if not keywords:
            return None
        
        # Check for HCE slab (use closest available HCE material as fallback)
        for keyword in keywords:
            if keyword.startswith("hce") and len(keyword) > 3:
                # Find closest HCE material by checking all HCE materials
                for material_name in self.material_db.materials.keys():
                    if "hce" in material_name.lower() and "hollow core slab" in material_name.lower():
                        return self.material_db.materials[material_name]
        
        # Try exact keyword matching first
        material = self.material_db.find_material_by_keywords(keywords)
        if material:
            return material
        
        # Try alias matching
        for alias_group, aliases in self.material_aliases.items():
            if any(kw in aliases for kw in keywords):
                # Look for materials of this type
                materials = self.material_db.get_materials_by_type(alias_group)
                if materials:
                    # Return the first/most common one
                    return materials[0]
        
        # Try partial matching with individual keywords
        for keyword in keywords:
            for material_name, material in self.material_db.materials.items():
                if keyword in material_name or keyword in material.description.lower():
                    return material
        
        # Special handling for concrete grades
        concrete_keywords = [kw for kw in keywords if any(c.isdigit() for c in kw)]
        if concrete_keywords:
            # Look for concrete with grade specification
            for kw in concrete_keywords:
                material = self.material_db.get_material(f"{kw} concrete")
                if material:
                    return material
            
            # Fallback to generic concrete
            return self.material_db.get_material("c30/37 concrete")
        
        # Check for common zero-thickness materials
        zero_thickness_materials = {
            'vapour barrier': 'vapour barrier',
            'vapor barrier': 'vapour barrier', 
            'membrane': 'waterproof membrane',
            'waterproof': 'waterproof membrane',
            'felt': 'roofing felt',
            'paper': 'building paper'
        }
        
        for keyword in keywords:
            for key, material_name in zero_thickness_materials.items():
                if key in keyword.lower():
                    material = self.material_db.get_material(material_name)
                    if material:
                        return material
        
        print(f"  Warning: Could not find material for keywords: {keywords}")
        return None
    
    def suggest_materials(self, keywords: List[str]) -> List[Material]:
        """Suggest possible materials based on keywords"""
        suggestions = []
        
        for material in self.material_db.materials.values():
            score = 0
            name_desc = (material.name + " " + material.description).lower()
            
            for keyword in keywords:
                if keyword.lower() in name_desc:
                    score += 1
            
            if score > 0:
                suggestions.append((material, score))
        
        # Sort by score and return materials
        suggestions.sort(key=lambda x: x[1], reverse=True)
        return [material for material, score in suggestions[:5]]


# Testing the parser
if __name__ == "__main__":
    from material_database import MaterialDatabase
    
    # Initialize
    db = MaterialDatabase()
    parser = TextParser(db)
    
    # Test descriptions
    test_descriptions = [
        "Exterior wall, 180mm C30/37 concrete, 140mm PIR insulation, outer concrete layer C30/37 70mm",
        "Interior wall, 100mm concrete block, 50mm mineral wool, 100mm concrete block",
        "Floor, 200mm reinforced concrete, 100mm EPS insulation, 50mm screed",
        "200mm concrete, 150mm PIR, 20mm plaster"
    ]
    
    for desc in test_descriptions:
        print(f"\n{'='*60}")
        print(f"Testing: {desc}")
        print('='*60)
        
        layers = parser.parse_description(desc)
        
        if layers:
            total_thickness = sum(layer.thickness for layer in layers)
            print(f"\nParsed {len(layers)} layers, total thickness: {total_thickness}mm")
        else:
            print("No layers parsed!")
