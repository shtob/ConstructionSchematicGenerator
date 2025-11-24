# Material Database Files for AI App Creator

This package contains comprehensive material database specifications extracted from the Estonian Construction Design Tool for use in similar AI applications.

## Files Overview

### 1. material_properties_schema.csv
**Purpose**: Complete data schema definition for construction materials
**Contains**:
- Property names and data types
- Required vs optional fields
- Value ranges and validation rules
- Units of measurement
- Example values

**Key Properties**:
- `name`: Material identifier
- `type`: Category (concrete, insulation, structural, etc.)
- `density`: kg/m³
- `thermal_conductivity`: W/mK
- `fire_resistance_per_mm`: minutes per mm thickness
- `co2_factor`: Lifecycle CO₂ impact
- `hatch_pattern`: DXF drawing pattern
- Environmental data (recyclability, lifespan)

### 2. material_type_defaults.csv
**Purpose**: Default values and thickness recommendations for each material category
**Contains**:
- Default thickness values for common applications
- Typical property ranges by material type
- Standard hatch patterns
- Common use cases
- Recyclability and lifespan defaults

**Material Categories (Updated Taxonomy)**:
- `concrete`: Cast in-place and precast concrete elements (default 200mm; legacy precast mapped here)
- `masonry`: Hollow core blocks, concrete blocks, aerated concrete, clay units (default 200mm)
- `insulation`: Thermal barriers (default 100mm)
- `membrane`: Barriers and waterproofing (default 0mm - nominal / no thickness)
- `finish`: Interior/exterior finishes and coatings
- `landscaping`: Green roof and drainage materials
- `timber`: Solid, engineered and CLT timber structural elements (reclassified from legacy structural)
- `steel`: Steel profiles and reinforcement (reclassified from legacy structural)

### 3. material_catalog_export.csv
**Purpose**: Complete database export with all 39 authentic Estonian materials
**Contains**:
- Real material specifications from Estonian suppliers
- Authentic Columbia Kivi hollow core blocks
- Betoonelement.ee hollow core slabs with verified densities
- Complete CO₂ lifecycle analysis data
- Estonian construction standard compliance

### 4. material_validation_rules.csv
**Purpose**: Comprehensive validation rules for material data integrity
**Contains**:
- Required field validations
- Value range checks (min/max)
- Material-type specific logical checks
- Consistency rules for related properties
- Error messages for validation failures

## Usage in AI Applications

### Data Integration
```python
# Load material schema
schema = pd.read_csv('material_properties_schema.csv')

# Load defaults for material creation
defaults = pd.read_csv('material_type_defaults.csv')

# Load complete material database
materials = pd.read_csv('material_catalog_export.csv')

# Load validation rules
validation = pd.read_csv('material_validation_rules.csv')
```

### Material Creation Workflow
1. **Select Material Type**: Use `material_type_defaults.csv` to get default values
2. **Apply Schema**: Use `material_properties_schema.csv` for property structure
3. **Validate Data**: Use `material_validation_rules.csv` for data integrity
4. **Reference Examples**: Use `material_catalog_export.csv` for authentic examples

### Key Features
- **Estonian Standards Compliance**: All materials meet Estonian construction codes
- **Environmental Data**: Complete CO₂ lifecycle analysis (A1-A3, A4, A5, C1-C4)
- **Authentic Specifications**: Real supplier data, not synthetic/mock values
- **DXF Integration**: Proper hatch patterns for technical drawings
- **Thickness Management**: Zero-thickness support for membranes and barriers

### Application Examples
- Construction design automation tools
- Building information modeling (BIM) systems
- Environmental impact calculators
- Material specification databases
- Construction cost estimation tools

## Data Quality Notes

### Authentic Data Sources
- **Columbia Kivi**: Hollow core blocks with verified densities
- **Betoonelement.ee**: Hollow core slabs with area weight specifications
- **Estonian Standards**: EVS-EN building codes compliance
- **Environmental Data**: Lifecycle assessment data from industry sources

### Validation Standards
- Physical property ranges validated against material science
- CO₂ factors based on EPD (Environmental Product Declarations)
- Fire resistance values per EN 1992 (Eurocode 2)
- Thermal properties per EN ISO 6946

### No Synthetic Data
All values are derived from:
- Material supplier specifications
- Estonian construction standards
- Industry databases
- Authentic building projects

This ensures AI applications built with this data maintain professional accuracy and regulatory compliance.