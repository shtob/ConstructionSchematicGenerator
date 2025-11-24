"""
Sample Construction Descriptions
Examples for testing the construction design automation tool
"""

# Sample descriptions matching Estonian construction standards
SAMPLE_DESCRIPTIONS = [
    {
        "name": "Exterior Wall VS-04 (From Document)",
        "element_name": "VS-04",
        "description": "Exterior wall, 180mm C30/37 concrete, 140mm PIR insulation, outer concrete layer C30/37 70mm",
        "expected_layers": 3,
        "expected_thickness": 390,  # 180 + 140 + 70
        "notes": "Based on the uploaded construction document"
    },
    
    {
        "name": "Interior Wall VS-01",
        "element_name": "VS-01", 
        "description": "Interior wall, 100mm concrete block, 50mm mineral wool, 100mm concrete block",
        "expected_layers": 3,
        "expected_thickness": 250,
        "notes": "Standard interior partition wall"
    },
    
    {
        "name": "Floor Construction PL-01",
        "element_name": "PL-01",
        "description": "Floor, 200mm reinforced concrete, 100mm EPS insulation, 50mm screed",
        "expected_layers": 3,
        "expected_thickness": 350,
        "notes": "Ground floor with insulation"
    },
    
    {
        "name": "Roof Construction KA-01",
        "element_name": "KA-01", 
        "description": "Roof, 150mm concrete slab, 200mm PIR insulation, waterproof membrane",
        "expected_layers": 3,
        "expected_thickness": 350,
        "notes": "Flat roof construction"
    },
    
    {
        "name": "External Wall VS-02",
        "element_name": "VS-02",
        "description": "External wall, 200mm aerated concrete, 150mm XPS insulation, 20mm cement plaster",
        "expected_layers": 3,
        "expected_thickness": 370,
        "notes": "Lightweight external wall"
    },
    
    {
        "name": "Basement Wall VS-03",
        "element_name": "VS-03",
        "description": "Basement wall, 250mm C25/30 concrete, 100mm XPS insulation, waterproof membrane",
        "expected_layers": 3,
        "expected_thickness": 350,
        "notes": "Below-grade wall construction"
    },
    
    {
        "name": "Timber Frame Wall VS-05",
        "element_name": "VS-05",
        "description": "Timber frame wall, 15mm gypsum plaster, 150mm timber, 150mm mineral wool, 50mm timber, 20mm cement plaster",
        "expected_layers": 5,
        "expected_thickness": 385,
        "notes": "Wooden frame construction"
    },
    
    {
        "name": "Suspended Floor PL-02", 
        "element_name": "PL-02",
        "description": "Suspended floor, 200mm reinforced concrete, 80mm PIR insulation, 70mm screed",
        "expected_layers": 3,
        "expected_thickness": 350,
        "notes": "Upper floor construction"
    },
    
    {
        "name": "Green Roof KA-02",
        "element_name": "KA-02",
        "description": "Green roof, 200mm concrete slab, waterproof membrane, 150mm EPS insulation, 100mm growing medium",
        "expected_layers": 4,
        "expected_thickness": 450,
        "notes": "Extensive green roof system"
    },
    
    {
        "name": "Sandwich Panel Wall VS-06",
        "element_name": "VS-06", 
        "description": "Sandwich wall, 80mm concrete, 120mm PIR insulation, 80mm concrete",
        "expected_layers": 3,
        "expected_thickness": 280,
    "notes": "Concrete sandwich panel"
    }
]

def get_sample_by_name(name: str):
    """Get a sample description by name"""
    for sample in SAMPLE_DESCRIPTIONS:
        if sample["name"] == name:
            return sample
    return None

def get_samples_by_element_type(element_type: str):
    """Get samples filtered by element type (VS, PL, KA)"""
    return [sample for sample in SAMPLE_DESCRIPTIONS 
            if sample["element_name"].startswith(element_type)]

def print_all_samples():
    """Print all sample descriptions for reference"""
    print("Available Sample Construction Descriptions:")
    print("=" * 60)
    
    for i, sample in enumerate(SAMPLE_DESCRIPTIONS, 1):
        print(f"\n{i}. {sample['name']} ({sample['element_name']})")
        print(f"   Description: {sample['description']}")
        print(f"   Expected: {sample['expected_layers']} layers, {sample['expected_thickness']}mm total")
        print(f"   Notes: {sample['notes']}")

if __name__ == "__main__":
    print_all_samples()
    
    # Test a specific sample
    print("\n" + "="*60)
    print("Testing VS-04 Sample:")
    print("="*60)
    
    vs04 = get_sample_by_name("Exterior Wall VS-04 (From Document)")
    if vs04:
        print(f"Element: {vs04['element_name']}")
        print(f"Description: {vs04['description']}")
        print(f"This matches the uploaded construction drawing document")
