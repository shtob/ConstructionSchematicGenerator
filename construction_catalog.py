"""
Estonian Construction Catalog
Predefined construction examples from the Estonian construction standards PDF
"""

from typing import List, Dict
from construction_models import MaterialConstruction, MaterialLayer
from material_database import MaterialDatabase


class ConstructionCatalog:
    """Manages predefined construction examples"""
    
    def __init__(self, material_db: MaterialDatabase):
        self.material_db = material_db
        self.catalog = {}
        self._create_catalog()
    
    def _create_catalog(self):
        """Create the catalog of predefined constructions"""
        
        # KL-01: Roof construction 
        kl01_specs = [
            {"material_name": "reinforced concrete", "thickness": 200},
            {"material_name": "vapor barrier", "thickness": 0},
            {"material_name": "PIR insulation", "thickness": 120},
            {"material_name": "waterproof membrane", "thickness": 0}
        ]
        self.catalog["KL-01"] = {
            "name": "KL-01", 
            "description": "Katuslagi - reinforced concrete roof with PIR insulation",
            "specs": kl01_specs
        }
        
        # KL-02: Alternative roof construction
        kl02_specs = [
            {"material_name": "reinforced concrete", "thickness": 200},
            {"material_name": "vapor barrier", "thickness": 0},
            {"material_name": "mineral wool", "thickness": 150},
            {"material_name": "waterproof membrane", "thickness": 0}
        ]
        self.catalog["KL-02"] = {
            "name": "KL-02",
            "description": "Katuslagi - concrete roof with mineral wool insulation", 
            "specs": kl02_specs
        }
        
        # KL-03: Lightweight roof construction
        kl03_specs = [
            {"material_name": "HCE200 hollow core slab", "thickness": 200},
            {"material_name": "vapor barrier", "thickness": 0},
            {"material_name": "EPS insulation", "thickness": 100},
            {"material_name": "waterproof membrane", "thickness": 0}
        ]
        self.catalog["KL-03"] = {
            "name": "KL-03",
            "description": "Katuslagi - hollow core slab with EPS insulation",
            "specs": kl03_specs
        }
        
        # KL-04: Insulated roof construction
        kl04_specs = [
            {"material_name": "reinforced concrete", "thickness": 180},
            {"material_name": "vapor barrier", "thickness": 0},
            {"material_name": "XPS insulation", "thickness": 140},
            {"material_name": "waterproof membrane", "thickness": 0}
        ]
        self.catalog["KL-04"] = {
            "name": "KL-04",
            "description": "Katuslagi - concrete roof with XPS insulation",
            "specs": kl04_specs
        }
        
        # KL-05: High performance roof
        kl05_specs = [
            {"material_name": "reinforced concrete", "thickness": 200},
            {"material_name": "vapor barrier", "thickness": 0},
            {"material_name": "PIR insulation", "thickness": 200},
            {"material_name": "waterproof membrane", "thickness": 0}
        ]
        self.catalog["KL-05"] = {
            "name": "KL-05",
            "description": "Katuslagi - high performance insulated roof",
            "specs": kl05_specs
        }
        
        # VS-01: External wall construction
        vs01_specs = [
            {"material_name": "gypsum plaster", "thickness": 15},
            {"material_name": "hollow core concrete block", "thickness": 190},
            {"material_name": "mineral wool", "thickness": 150},
            {"material_name": "cement plaster", "thickness": 20}
        ]
        self.catalog["VS-01"] = {
            "name": "VS-01",
            "description": "Välissein - hollow core block with mineral wool insulation",
            "specs": vs01_specs
        }
        
        # VS-02: Concrete external wall
        vs02_specs = [
            {"material_name": "gypsum plaster", "thickness": 15},
            {"material_name": "C30/37 concrete", "thickness": 200},
            {"material_name": "EPS insulation", "thickness": 100},
            {"material_name": "cement plaster", "thickness": 20}
        ]
        self.catalog["VS-02"] = {
            "name": "VS-02",
            "description": "Välissein - concrete wall with EPS insulation",
            "specs": vs02_specs
        }
        
        # VS-03: Lightweight external wall
        vs03_specs = [
            {"material_name": "gypsum plaster", "thickness": 12},
            {"material_name": "hollow core concrete block", "thickness": 140},
            {"material_name": "PIR insulation", "thickness": 120},
            {"material_name": "cement plaster", "thickness": 15}
        ]
        self.catalog["VS-03"] = {
            "name": "VS-03",
            "description": "Välissein - lightweight hollow core with PIR insulation",
            "specs": vs03_specs
        }
        
        # VS-04: Heavy duty external wall
        vs04_specs = [
            {"material_name": "gypsum plaster", "thickness": 20},
            {"material_name": "hollow core concrete block", "thickness": 240},
            {"material_name": "mineral wool", "thickness": 200},
            {"material_name": "cement plaster", "thickness": 25}
        ]
        self.catalog["VS-04"] = {
            "name": "VS-04",
            "description": "Välissein - heavy duty hollow core with thick insulation",
            "specs": vs04_specs
        }
        
        # SS-01: Internal wall
        ss01_specs = [
            {"material_name": "gypsum plaster", "thickness": 12},
            {"material_name": "hollow core concrete block", "thickness": 90},
            {"material_name": "gypsum plaster", "thickness": 12}
        ]
        self.catalog["SS-01"] = {
            "name": "SS-01",
            "description": "Sisesein - internal hollow core block wall",
            "specs": ss01_specs
        }
        
        # SS-02: Reinforced internal wall
        ss02_specs = [
            {"material_name": "gypsum plaster", "thickness": 15},
            {"material_name": "C25/30 concrete", "thickness": 150},
            {"material_name": "gypsum plaster", "thickness": 15}
        ]
        self.catalog["SS-02"] = {
            "name": "SS-02", 
            "description": "Sisesein - reinforced concrete internal wall",
            "specs": ss02_specs
        }
        
        # VP-01: Floor construction
        vp01_specs = [
            {"material_name": "ceramic tiles", "thickness": 10},
            {"material_name": "cement screed", "thickness": 50},
            {"material_name": "EPS insulation", "thickness": 50},
            {"material_name": "HCE200 hollow core slab", "thickness": 200}
        ]
        self.catalog["VP-01"] = {
            "name": "VP-01",
            "description": "Vahelaagi - floor with ceramic tiles and insulation",
            "specs": vp01_specs
        }
        
        # VP-02: Heavy duty floor
        vp02_specs = [
            {"material_name": "ceramic tiles", "thickness": 12},
            {"material_name": "cement screed", "thickness": 80},
            {"material_name": "mineral wool", "thickness": 60},
            {"material_name": "HCE265 hollow core slab", "thickness": 265}
        ]
        self.catalog["VP-02"] = {
            "name": "VP-02",
            "description": "Vahelaagi - heavy duty floor with mineral wool",
            "specs": vp02_specs
        }
    
    def get_construction(self, name: str) -> MaterialConstruction:
        """Create a MaterialConstruction from catalog entry"""
        if name not in self.catalog:
            raise ValueError(f"Construction {name} not found in catalog")
        
        entry = self.catalog[name]
        layers = []
        
        for i, spec in enumerate(entry["specs"], 1):
            material = self.material_db.get_material(spec["material_name"])
            if material:
                layer = MaterialLayer(
                    material=material,
                    thickness=spec["thickness"],
                    position=i
                )
                layers.append(layer)
        
        if layers:
            return MaterialConstruction(
                name=entry["name"],
                layers=layers,
                description=entry["description"]
            )
        raise ValueError(f"Could not create construction {name} - materials not found")
    
    def get_catalog_list(self) -> List[Dict]:
        """Get list of all catalog entries"""
        return [
            {
                "name": name,
                "description": entry["description"],
                "layers_count": len(entry["specs"])
            }
            for name, entry in self.catalog.items()
        ]
    
    def get_catalog_by_type(self, construction_type: str) -> List[Dict]:
        """Get catalog entries by type (KL, VS, SS, VP)"""
        return [
            {
                "name": name,
                "description": entry["description"],
                "layers_count": len(entry["specs"])
            }
            for name, entry in self.catalog.items()
            if name.startswith(construction_type)
        ]