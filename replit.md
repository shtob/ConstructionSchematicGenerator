# Construction Design Automation Tool

## Overview
This project is a Flask-based web application designed to automate the generation of DWG (AutoCAD) schematic drawings from material catalogue selections. Tailored for Estonian construction standards, the system allows users to build constructions by selecting actual materials from a comprehensive catalogue, specifying thicknesses, and generating detailed technical drawings with complete material specifications. The system has transitioned from text-description based to a pure material-catalogue based approach, providing construction professionals with an intuitive workflow from material selection to precise technical drawings.

## User Preferences
Preferred communication style: Simple, everyday language.
UI Design: Construction area field smaller, positioned right of element name.
Layer format: Numbered lists (1, 2, 3...) from inside to outside, not text descriptions.
Material system: Use actual materials from catalogue with complete properties, not independent descriptions.

## System Architecture

### Frontend Architecture
- **Technology**: HTML5, CSS3, JavaScript (ES6+)
- **UI Framework**: Bootstrap 5.3.0 for responsive design, Font Awesome 6.0.0 for icons
- **Architecture Pattern**: Material-based construction builder with three-panel interface
- **Design Principles**: Direct material selection from catalogue, interactive layer building with reordering, real-time construction analysis, thickness specification modals.
- **UI/UX Decisions**: Three-panel layout (Material Catalogue | Construction Builder | Analysis Results), material cards with hover effects, drag-and-drop layer reordering, property visualization with grid layouts, modal-based thickness input for precise control.

### Backend Architecture
- **Framework**: Flask (Python web framework)
- **Architecture Pattern**: Modular design with clear separation of concerns (Web interface, Business logic, Data processing, Output generation).
- **Core Components**:
    - `ConstructionDesigner`: Orchestrates system components, manages layers, performs thermal and weight calculations.
    - `TextParser`: Processes natural language descriptions using regular expressions, extracts thickness and recognizes material keywords with Estonian terminology support.
    - `MaterialDatabase`: Manages a comprehensive database of Estonian construction materials with properties like density, thermal conductivity, fire resistance, and hatch patterns, compliant with Estonian standards. Includes authentic hollow core material specifications and environmental data (CO₂ lifecycle, recyclability).
    - `DrawingGenerator`: Creates AutoCAD R2010 compatible DWG files with layer visualization, material-specific colors, hatch patterns, dimension annotations, and technical specifications using `ezdxf`.
- **Data Storage**: In-memory Python dictionaries for material database, temporary file system for generated DWG files.
- **Data Format**: JSON for API communication, DWG for output.
- **System Design Choices**: Stateless design to allow for horizontal scaling, robust error handling with user-friendly messages, input validation, and file path sanitization for security. Session-based user isolation and an admin panel for managing examples (public/private) and materials.

### Feature Specifications
- **Pure Material-Based Construction**: Complete elimination of text description dependency. Constructions are built by selecting materials from catalogue and specifying thicknesses.
- **Interactive Material Catalogue**: Browse and search materials by category (concrete, insulation, steel, etc.) with complete property display including density, thermal conductivity, and CO₂ factors.
- **Visual Construction Builder**: Three-panel interface allowing drag-and-drop layer building with real-time reordering and property calculation.
- **Thickness Specification**: Modal-based thickness input with material-specific defaults (200mm for concrete, 100mm for insulation, 0mm for membranes).
- **Zero-Thickness Support**: Full support for vapour barriers, membranes, and other materials without physical thickness, displayed as numbered vertical lines in drawings.
- **Real-Time Analysis**: Instant calculation of total thickness, weight per m², U-value, fire resistance, and CO₂ impact as layers are added.
- **Enhanced Layer Display**: Numbered layers (1, 2, 3...) from inside to outside with complete material specifications and environmental impact data.
- **Material Search & Filtering**: Search by name/description and filter by material type for efficient material selection.
- **Legacy Interface**: Old description-based interface available at `/old` route for backward compatibility.
- **Admin Panel**: Comprehensive interface (`/admin?admin_key=admin123`) for CRUD operations on constructions, promotion of user designs to public examples, and management of default examples and core materials.

## External Dependencies

### Python Libraries
- **Flask**: Web framework for HTTP handling and routing.
- **ezdxf**: DWG/DXF file generation library for AutoCAD compatibility.
- **dataclasses**: For structured data representation.

### Frontend Libraries
- **Bootstrap 5.3.0**: UI framework for responsive design.
- **Font Awesome 6.0.0**: Icon library.

### File Format Support
- **Input**: Natural language text, JSON API requests.
- **Output**: DWG files (AutoCAD R2010 format).