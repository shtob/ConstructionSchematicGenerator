"""
Construction Design Automation Tool - Web Interface
Flask application for generating DWG schematic drawings from text descriptions
"""

from flask import Flask, render_template, request, jsonify, send_file, Response, session
import os
import tempfile
from construction_designer import ConstructionDesigner
from construction_catalog import ConstructionCatalog
from svg_generator import SVGGenerator  
from estonian_pdf_generator import EstonianPDFGenerator
from database_models import db, SavedConstruction, ConstructionExample, UserMaterial, DefaultMaterial, MaterialDefaults, Project
from estonian_material_defaults import initialize_estonian_material_system, get_material_defaults_by_function, get_available_functions, get_functions_by_category
from construction_models import MaterialConstruction, MaterialLayer, create_construction_from_materials
from datetime import datetime
import traceback
import json
import uuid
import io
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, KeepTogether
from reportlab.lib.units import mm, inch
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics import renderPDF
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from io import BytesIO
import base64
from typing import List, Dict, Any, Optional

app = Flask(__name__)

# Setup database configuration
app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://postgres:Ujc12S@localhost:5432/construction_db'
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    "pool_recycle": 300,
    "pool_pre_ping": True,
}
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False  # Suppresses a warning
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or "a secret key"

# Initialize extensions
db.init_app(app)

# Utility: backfill missing class fields into DB (strength/exposure/reinforcement)
def backfill_material_classes():
    """Infer and persist missing kvaliteediklass, keskkonnaklass, and reinforcement for materials.
    Returns a dict with counts of updated rows.
    Must be called within an app context.
    """
    import re as _re
    updated_default = 0
    updated_user = 0
    def _infer_classes_for(name: str, mtype: str):
        nm = (name or '').strip().lower()
        mt = (mtype or '').lower()
        strength = None
        exposure = None
        reinf = None
        if mt == 'concrete':
            m = _re.search(r"c\s*([0-9]{2})\s*[/ ]\s*([0-9]{2})", nm)
            if m:
                strength = f"C{m.group(1)}/{m.group(2)}"
            if 'armeerimata' in nm:
                reinf = 0.0
            else:
                m2 = _re.search(r"armeer(?:itud)?\s*([0-9]+)\s*%", nm)
                if m2:
                    reinf = float(m2.group(1)) / 100.0
            exposure = 'XC1'
        elif mt == 'steel':
            strength = 'S355'
            exposure = 'C3'
        elif mt == 'timber':
            if 'clt' in nm:
                strength = 'CLT'
            elif 'glt' in nm or 'glulam' in nm:
                strength = 'GLT'
            elif 'lvl' in nm:
                strength = 'LVL'
            else:
                strength = 'C24'
        return strength, exposure, reinf
    try:
        # Default materials
        for dm in DefaultMaterial.query.all():
            s, e, r = _infer_classes_for(dm.name, dm.material_type)
            upd = False
            if getattr(dm, 'kvaliteediklass', None) is None and s:
                dm.kvaliteediklass = s
                upd = True
            if dm.material_type and dm.material_type.lower() == 'concrete':
                if getattr(dm, 'keskkonnaklass', None) is None and e:
                    dm.keskkonnaklass = e
                    upd = True
                if getattr(dm, 'reinforcement', None) is None and r is not None:
                    dm.reinforcement = str(r)
                    upd = True
            if upd:
                updated_default += 1
        if updated_default:
            db.session.commit()
        # User materials
        for um in UserMaterial.query.all():
            s, e, r = _infer_classes_for(um.name, um.material_type)
            upd = False
            if getattr(um, 'kvaliteediklass', None) is None and s:
                um.kvaliteediklass = s
                upd = True
            if um.material_type and um.material_type.lower() == 'concrete':
                if getattr(um, 'keskkonnaklass', None) is None and e:
                    um.keskkonnaklass = e
                    upd = True
                if getattr(um, 'reinforcement', None) is None and r is not None:
                    um.reinforcement = str(r)
                    upd = True
            if upd:
                updated_user += 1
        if updated_user:
            db.session.commit()
        return {'default_updated': updated_default, 'user_updated': updated_user}
    except Exception as _err:
        db.session.rollback()
        raise

# Initialize the construction designer and SVG generator
with app.app_context():
    db.create_all()
    # Lightweight migration: ensure new column exists (PostgreSQL specific). Safe no-op if already exists.
    try:
        from sqlalchemy import text
        db.session.execute(text("ALTER TABLE construction_examples ADD COLUMN IF NOT EXISTS calculated_u_value DOUBLE PRECISION"))
        db.session.execute(text("ALTER TABLE construction_examples ADD COLUMN IF NOT EXISTS preview_svg TEXT"))
        db.session.execute(text("ALTER TABLE construction_examples ADD COLUMN IF NOT EXISTS locked BOOLEAN DEFAULT FALSE"))
        db.session.execute(text("ALTER TABLE construction_examples ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT NOW()"))
        db.session.execute(text("ALTER TABLE saved_constructions ADD COLUMN IF NOT EXISTS preview_svg TEXT"))
        db.session.execute(text("ALTER TABLE saved_constructions ADD COLUMN IF NOT EXISTS project_id INTEGER"))
        # Create projects table if it does not exist
        db.session.execute(text("""
            CREATE TABLE IF NOT EXISTS projects (
                id SERIAL PRIMARY KEY,
                name VARCHAR(200) NOT NULL,
                user_session VARCHAR(100) NOT NULL,
                created_at TIMESTAMP DEFAULT NOW()
            )
        """))
        db.session.commit()
    except Exception as mig_err:
        print(f"Migration warning (calculated_u_value): {mig_err}")
    # Initialize Estonian material system
    initialize_estonian_material_system()
    # Post-initialization normalization: remove deprecated categories and duplicate variants
    try:
        # Reclassify any old 'precast' or 'structural' DefaultMaterial & UserMaterial rows
        deprecated_types = ['precast', 'structural']
        dm_changed = 0
        for dm in DefaultMaterial.query.filter(DefaultMaterial.material_type.in_(deprecated_types)).all():
            if dm.material_type == 'precast':
                dm.material_type = 'concrete'
            elif dm.material_type == 'structural':
                lowered = (dm.name or '').lower()
                if 'steel' in lowered:
                    dm.material_type = 'steel'
                elif any(k in lowered for k in ['timber', 'clt', 'wood']):
                    dm.material_type = 'timber'
                else:
                    dm.material_type = 'concrete'
            dm_changed += 1
        um_changed = 0
        for um in UserMaterial.query.filter(UserMaterial.material_type.in_(deprecated_types)).all():
            if um.material_type == 'precast':
                um.material_type = 'concrete'
            elif um.material_type == 'structural':
                lowered = (um.name or '').lower()
                if 'steel' in lowered:
                    um.material_type = 'steel'
                elif any(k in lowered for k in ['timber', 'clt', 'wood']):
                    um.material_type = 'timber'
                else:
                    # Many legacy 'structural' entries likely concrete or timber; default to concrete
                    um.material_type = 'concrete'
            um_changed += 1
        # Remove duplicate C30/37 structural concrete if still present (after code removal)
        dup = DefaultMaterial.query.filter_by(name='C30/37 structural concrete').first()
        if dup:
            db.session.delete(dup)
        if dm_changed or um_changed or dup:
            db.session.commit()
        if dm_changed or um_changed:
            print(f"Normalization updated {dm_changed} default and {um_changed} user materials")
    except Exception as norm_err:
        print(f"Normalization skipped due to error: {norm_err}")
    
    # Backfill U-values for default examples that don't have one yet
    try:
        from database_models import ConstructionExample, DefaultMaterial
        from material_database import Material as CoreMaterial
        from construction_models import MaterialLayer, MaterialConstruction, RepetitiveAssembly
        import json as _json

        def _build_mc(name, element_type, layers_spec):
            constructed_layers = []
            for idx, layer in enumerate(layers_spec, start=1):
                mat_name = layer.get('material_name') if isinstance(layer, dict) else None
                if not mat_name:
                    continue
                # Attempt core material DB first
                material_obj = designer.material_db.get_material(mat_name)
                if not material_obj:
                    db_mat = DefaultMaterial.query.filter_by(name=mat_name).first()
                    if db_mat:
                        material_obj = CoreMaterial(
                            name=db_mat.name,
                            material_type=db_mat.material_type,
                            density=db_mat.density,
                            thermal_conductivity=db_mat.thermal_conductivity,
                            fire_resistance_per_mm=db_mat.fire_resistance_per_mm,
                            hatch_pattern=db_mat.hatch_pattern,
                            co2_factor=db_mat.co2_factor,
                            description=db_mat.description,
                            co2_production=db_mat.co2_production,
                            co2_transport=db_mat.co2_transport,
                            co2_installation=db_mat.co2_installation,
                            co2_end_of_life=db_mat.co2_end_of_life,
                            recyclability=db_mat.recyclability,
                            lifespan=db_mat.lifespan
                        )
                if not material_obj:
                    continue
                assembly_spec = layer.get('assembly') if isinstance(layer, dict) else None
                assembly = None
                if assembly_spec and isinstance(assembly_spec, dict):
                    member_name = assembly_spec.get('member_material_name')
                    infill_name = assembly_spec.get('infill_material_name')
                    member_mat = designer.material_db.get_material(member_name) if member_name else None
                    infill_mat = designer.material_db.get_material(infill_name) if infill_name else material_obj
                    try:
                        member_width = float(assembly_spec.get('member_width', 0))
                        spacing = float(assembly_spec.get('spacing', 0))
                    except Exception:
                        member_width = 0
                        spacing = 0
                    rotate90 = bool(assembly_spec.get('rotate90', False)) if isinstance(assembly_spec, dict) else False
                    if member_mat and spacing > 0 and member_width > 0:
                        assembly = RepetitiveAssembly(member_material=member_mat, member_width=member_width, spacing=spacing, infill_material=infill_mat, rotate90=rotate90)
                constructed_layers.append(MaterialLayer(material=material_obj, thickness=float(layer.get('thickness', 0)), position=idx, assembly=assembly, ventilated=(layer.get('ventilated') if isinstance(layer, dict) else None)))
            if constructed_layers:
                return MaterialConstruction(name=name, layers=constructed_layers, element_type=element_type)
            return None

        updated = 0
        for ex in ConstructionExample.query.filter_by(is_default=True).all():
            if ex.calculated_u_value is None and ex.layers_json:
                try:
                    layers_spec = _json.loads(ex.layers_json)
                except Exception:
                    layers_spec = []
                mc_obj = _build_mc(ex.name, ex.element_name or 'wall', layers_spec)
                if mc_obj:
                    ex.calculated_u_value = mc_obj.thermal_transmittance
                    updated += 1
        if updated:
            db.session.commit()
            print(f"Backfilled U-values for {updated} default construction examples")
    except Exception as backfill_err:
        print(f"Backfill of default U-values failed: {backfill_err}")
    # Backfill missing material class fields (strength/exposure/reinforcement)
    try:
        res = backfill_material_classes()
        if res.get('default_updated') or res.get('user_updated'):
            print(f"Backfilled class fields: {res}")
    except Exception as cls_err:
        print(f"Class fields backfill failed: {cls_err}")
    
designer = ConstructionDesigner()
catalog = ConstructionCatalog(designer.material_db)
svg_gen = SVGGenerator(designer.material_db)

# Global variable to track hidden default examples
hidden_default_examples = set()

def get_user_session():
    """Get or create a user session ID"""
    if 'user_id' not in session:
        session['user_id'] = str(uuid.uuid4())
    return session['user_id']

def is_admin():
    """Check if current user is admin (simple check based on special admin key)"""
    admin_key = request.headers.get('X-Admin-Key') or request.args.get('admin_key')
    return admin_key == os.environ.get('ADMIN_KEY', 'admin123')  # Change this in production

def _resolve_material(name: str):
    """Resolve a material by name, preferring session user materials, then public user materials, then defaults, then core DB.
    Returns a material_database.Material instance or None.
    """
    if not name:
        return None
    try:
        from material_database import Material as CoreMaterial
        # 1) User-owned material for this session
        try:
            user_session = get_user_session()
            um = UserMaterial.query.filter_by(name=name, user_session=user_session).first()
            if um:
                return CoreMaterial(
                    name=um.name,
                    material_type=um.material_type.lower(),
                    density=um.density,
                    thermal_conductivity=um.thermal_conductivity,
                    fire_resistance_per_mm=um.fire_resistance_per_mm,
                    hatch_pattern=um.hatch_pattern,
                    co2_factor=um.co2_factor,
                    description=um.description,
                    co2_production=um.co2_production,
                    co2_transport=um.co2_transport,
                    co2_installation=um.co2_installation,
                    co2_end_of_life=um.co2_end_of_life,
                    recyclability=um.recyclability,
                    lifespan=um.lifespan
                )
        except Exception:
            pass
        # 2) Public user material
        try:
            pum = UserMaterial.query.filter_by(name=name, is_public=True).first()
            if pum:
                return CoreMaterial(
                    name=pum.name,
                    material_type=pum.material_type.lower(),
                    density=pum.density,
                    thermal_conductivity=pum.thermal_conductivity,
                    fire_resistance_per_mm=pum.fire_resistance_per_mm,
                    hatch_pattern=pum.hatch_pattern,
                    co2_factor=pum.co2_factor,
                    description=pum.description,
                    co2_production=pum.co2_production,
                    co2_transport=pum.co2_transport,
                    co2_installation=pum.co2_installation,
                    co2_end_of_life=pum.co2_end_of_life,
                    recyclability=pum.recyclability,
                    lifespan=pum.lifespan
                )
        except Exception:
            pass
        # 3) Default material override
        try:
            dm = DefaultMaterial.query.filter_by(name=name).first()
            if dm and not dm.is_hidden:
                return CoreMaterial(
                    name=dm.name,
                    material_type=dm.material_type.lower(),
                    density=dm.density,
                    thermal_conductivity=dm.thermal_conductivity,
                    fire_resistance_per_mm=dm.fire_resistance_per_mm,
                    hatch_pattern=dm.hatch_pattern,
                    co2_factor=dm.co2_factor,
                    description=dm.description,
                    co2_production=dm.co2_production,
                    co2_transport=dm.co2_transport,
                    co2_installation=dm.co2_installation,
                    co2_end_of_life=dm.co2_end_of_life,
                    recyclability=dm.recyclability,
                    lifespan=dm.lifespan
                )
        except Exception:
            pass
        # 4) Core material DB
        try:
            cm = designer.material_db.get_material(name)
            if cm:
                return cm
        except Exception:
            pass
    except Exception as _e:
        print(f"Material resolve failed for '{name}': {_e}")
    return None

def _normalize_legacy_material_name(name: str) -> Optional[str]:
    """Map legacy or slightly different material names to current canonical names.
    - Strip embedded thickness tokens like '200mm'
    - Map 'Cxx/yy concrete' -> 'Cxx/yy armeerimata'
    - If indicates reinforcement but lacks %, default to 1%
    - Normalize Estonian variants (armeeritud/armeeritud)
    Returns a new name or None if no change.
    """
    try:
        import re
        raw = (name or '').strip()
        if not raw:
            return None
        nm = raw
        # Remove thickness tokens like '200mm' or '(200 mm)'
        nm = re.sub(r"\(\s*\)", " ", nm)
        nm = re.sub(r"\b\d{1,3}(?:[\.,]\d{1,2})?\s*mm\b", "", nm, flags=re.IGNORECASE).strip()
        # Collapse spaces
        nm = re.sub(r"\s{2,}", " ", nm)
        low = nm.lower()
        # Parse C xx/yy
        m = re.search(r"c\s*([0-9]{2})\s*[/ ]\s*([0-9]{2})", low)
        if m:
            klass = f"C{m.group(1)}/{m.group(2)}"
            # reinforcement?
            has_reinf_word = ('reinforc' in low) or ('armeer' in low) or ('armeerit' in low)
            perc = None
            mp = re.search(r"([0-9]+)\s*%", low)
            if mp:
                try:
                    p = int(mp.group(1))
                    perc = 2 if p >= 2 else (1 if p >= 1 else 0)
                except Exception:
                    perc = None
            if has_reinf_word:
                if perc is None:
                    perc = 1
                return f"{klass} armeeritud {perc}%"
            # if explicitly non-reinforced
            if 'armeerimata' in low or 'non-reinforced' in low or 'plain' in low:
                return f"{klass} armeerimata"
            # if mentions 'concrete' but not reinforcement
            if 'concrete' in low:
                return f"{klass} armeerimata"
            # otherwise, leave class-only unchanged
            return f"{klass}"
        # Timber/wood mappings
        # Common timber strength class shorthand
        if low in ('c24', 'c16', 'c30', 'c14'):
            return 'timber'
        # Estonian alias for timber batten/rail often used as studs
        if 'alusroov' in low:
            return 'timber'
        if 'glulam' in low or 'glt' in low:
            return 'timber'
        if 'wood' in low or 'puit' in low or 'timber' in low:
            return 'timber'
        # Gypsum board (drywall) mappings
        # Matches: kipsplaat, gipsplaat, gypsum board, drywall, GK/GKL/GKB abbreviations, Knauf references with plaat
        if ('kipsplaat' in low or 'gipsplaat' in low or 'gypsum board' in low or 'drywall' in low or
            re.search(r'\bgk(l|b|f|i)?\b', low) or  # GK, GKL, GKB, GKF, GKI
            ('knauf' in low and 'plaat' in low) or ('gip' in low and 'plaat' in low)):
            return 'gypsum board'
        # Plaster mappings (gypsum vs cement)
        if 'krohv' in low or 'plaster' in low:
            if 'cement' in low or 'tsement' in low:
                return 'cement plaster'
            else:
                return 'gypsum plaster'
        # Generic mappings
        if 'reinforced concrete' in low or 'armeeritud betoon' in low or 'armeer' in low:
            return 'reinforced concrete'
        return nm if nm != raw else None
    except Exception:
        return None

def _resolve_material_any(name: str):
    """Resolve material by exact name first, then try legacy normalization fallbacks.
    Returns a material_database.Material or None.
    """
    m = _resolve_material(name)
    if m:
        return m
    alias = _normalize_legacy_material_name(name)
    if alias and alias != name:
        m = _resolve_material(alias)
        if m:
            return m
    # If still not found and it's some concrete-ish name, provide conservative defaults
    low = (name or '').lower()
    if 'concrete' in low or 'betoon' in low:
        # Prefer generic reinforced concrete which exists in core DB
        m = _resolve_material('reinforced concrete')
        if m:
            return m
        # Or a reasonable default class
        m = _resolve_material('C30/37 armeerimata')
        if m:
            return m
    return None

@app.route('/')
def index():
    """Main page - new material-based interface"""
    return render_template('material_constructor.html')

@app.route('/api/session')
def api_session():
    """Return the current server-side user_session ID so the UI can display or copy it.
    This helps users understand that projects are scoped to the current browser session.
    """
    try:
        uid = get_user_session()
        return jsonify({"user_session": uid})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/old')
def old_interface():
    """Old description-based interface"""
    return render_template('index.html')

@app.route('/api/materials')
def get_materials():
    """Get list of available materials including user materials"""
    try:
        user_session = get_user_session()
        import re
        def _try_float(v):
            try:
                if v is None:
                    return None
                if isinstance(v, (int, float)):
                    return float(v)
                s = str(v).strip()
                # Accept values like '1%' or '0.01'
                if s.endswith('%'):
                    return float(s[:-1].strip()) / 100.0
                return float(s)
            except Exception:
                return None
        def _infer_classes_by_name(name: str, mtype: str):
            """Infer strength/exposure class and reinforcement from material name and type.
            Returns (strength_class, exposure_class, reinforcement_float_or_None)
            """
            mtype = (mtype or '').lower()
            nm = (name or '').strip().lower()
            strength = None
            exposure = None
            reinf = None
            if mtype == 'concrete':
                # Strength class like C25/30, tolerate variants like 'C 25/30' or 'C25 30'
                try:
                    m = re.search(r"c\s*([0-9]{2})\s*[/ ]\s*([0-9]{2})", nm, re.IGNORECASE)
                    if m:
                        strength = f"C{m.group(1)}/{m.group(2)}"
                except Exception:
                    pass
                # Reinforcement
                if 'armeerimata' in nm:
                    reinf = 0.0
                else:
                    try:
                        m = re.search(r"armeer(?:itud)?\s*([0-9]+)\s*%", nm)
                        if m:
                            reinf = float(m.group(1)) / 100.0
                    except Exception:
                        reinf = None
                # Default exposure class for generic concrete if missing
                exposure = 'XC1'
            elif mtype == 'steel':
                strength = 'S355'
                exposure = 'C3'
            elif mtype == 'timber':
                # Identify engineered timber variants by name
                if 'clt' in nm:
                    strength = 'CLT'
                elif 'glt' in nm or 'glulam' in nm:
                    strength = 'GLT'
                elif 'lvl' in nm:
                    strength = 'LVL'
                else:
                    strength = 'C24'
                exposure = None
            return strength, exposure, reinf
        def extract_thickness(name: str):
            """Return (base_name, thickness_mm or None) by parsing patterns like '12.5mm', '12 mm', '(12mm)'."""
            if not name:
                return name, None
            # Common patterns: number (optional decimal/comma) + optional space + mm; allow parentheses
            pat = re.compile(r"\b(\d{1,3}(?:[\.,]\d{1,2})?)\s*mm\b", re.IGNORECASE)
            m = pat.search(name)
            if not m:
                return name.strip(), None
            raw = m.group(1).replace(',', '.')
            try:
                thickness = float(raw)
            except Exception:
                thickness = None
            # Remove the matched token and any surrounding parentheses/extra spaces
            base = (pat.sub('', name)).replace('()','').strip()
            base = re.sub(r"\s*\(\s*\)\s*", " ", base).strip()
            base = re.sub(r"\s{2,}", " ", base)
            return base, thickness
        
    # Get database overrides for core materials
        default_overrides = {dm.name: dm for dm in DefaultMaterial.query.all()}
        
        # Start with core materials from MaterialDatabase, applying overrides and hidden status
        materials = {}
        for name, core_material in designer.material_db.materials.items():
            # Check if this core material has a database override
            if name in default_overrides:
                override = default_overrides[name]
                # Skip hidden materials completely
                if override.is_hidden:
                    continue
                
                # Use overridden properties if they exist
                base_name, def_thk = extract_thickness(override.name)
                # Do not rename DB rows here; only use base_name for display/default_thickness
                s_cls, e_cls, reinf = _infer_classes_by_name(base_name, override.material_type)
                materials[base_name] = {
                    'name': base_name,
                    'type': override.material_type,
                    'density': override.density,
                    'thermal_conductivity': override.thermal_conductivity,
                    'fire_resistance_per_mm': override.fire_resistance_per_mm,
                    'description': override.description,
                    'co2_factor': override.co2_factor,
                    'hatch_pattern': override.hatch_pattern,
                    'co2_production': override.co2_production,
                    'co2_transport': override.co2_transport,
                    'co2_installation': override.co2_installation,
                    'co2_end_of_life': override.co2_end_of_life,
                    'recyclability': override.recyclability,
                    'lifespan': override.lifespan,
                    'is_user_material': False,
                    'strength_class': getattr(override, 'kvaliteediklass', None) or s_cls,
                    'exposure_class': getattr(override, 'keskkonnaklass', None) or e_cls,
                    # DefaultMaterial.reinforcement is stored as text; try to parse float if possible; else inferred
                    'reinforcement': (None if getattr(override, 'reinforcement', None) is None else _try_float(getattr(override, 'reinforcement', None))) if getattr(override, 'reinforcement', None) is not None else reinf,
                    'default_thickness': def_thk
                }
            else:
                # Use original core material properties
                base_name, def_thk = extract_thickness(core_material.name)
                s_cls, e_cls, reinf = _infer_classes_by_name(base_name, core_material.material_type)
                materials[base_name] = {
                    'name': base_name,
                    'type': core_material.material_type,
                    'density': core_material.density,
                    'thermal_conductivity': core_material.thermal_conductivity,
                    'fire_resistance_per_mm': core_material.fire_resistance_per_mm,
                    'description': core_material.description,
                    'co2_factor': core_material.co2_factor,
                    'hatch_pattern': core_material.hatch_pattern,
                    'co2_production': core_material.co2_production,
                    'co2_transport': core_material.co2_transport,
                    'co2_installation': core_material.co2_installation,
                    'co2_end_of_life': core_material.co2_end_of_life,
                    'recyclability': core_material.recyclability,
                    'lifespan': core_material.lifespan,
                    'is_user_material': False,
                    'strength_class': s_cls,
                    'exposure_class': e_cls,
                    'reinforcement': reinf,
                    'default_thickness': def_thk
                }
        
        # Add any custom default materials that don't override core materials
        for default_name, default_material in default_overrides.items():
            if (default_name not in designer.material_db.materials and 
                not default_material.is_hidden):
                base_name, def_thk = extract_thickness(default_material.name)
                # Do not rename DB rows here; only use base_name for display/default_thickness
                s_cls, e_cls, reinf = _infer_classes_by_name(base_name, default_material.material_type)
                materials[base_name] = {
                    'name': base_name,
                    'type': default_material.material_type,
                    'density': default_material.density,
                    'thermal_conductivity': default_material.thermal_conductivity,
                    'fire_resistance_per_mm': default_material.fire_resistance_per_mm,
                    'description': default_material.description,
                    'co2_factor': default_material.co2_factor,
                    'hatch_pattern': default_material.hatch_pattern,
                    'co2_production': default_material.co2_production,
                    'co2_transport': default_material.co2_transport,
                    'co2_installation': default_material.co2_installation,
                    'co2_end_of_life': default_material.co2_end_of_life,
                    'recyclability': default_material.recyclability,
                    'lifespan': default_material.lifespan,
                    'is_user_material': False,
                    'strength_class': getattr(default_material, 'kvaliteediklass', None) or s_cls,
                    'exposure_class': getattr(default_material, 'keskkonnaklass', None) or e_cls,
                    'reinforcement': (None if getattr(default_material, 'reinforcement', None) is None else _try_float(getattr(default_material, 'reinforcement', None))) if getattr(default_material, 'reinforcement', None) is not None else reinf,
                    'default_thickness': def_thk
                }
        
        # Get user materials (personal and public)
        user_materials = UserMaterial.query.filter(
            (UserMaterial.user_session == user_session) | 
            (UserMaterial.is_public == True)
        ).all()
        # Ensure user's own materials override any public ones with same name in the final map
        def _own_key(m):
            return 1 if m.user_session == user_session else 0
        user_materials = sorted(user_materials, key=_own_key)
        
        # Add user materials to the list
        for user_mat in user_materials:
            base_name, def_thk = extract_thickness(user_mat.name)
            # Do not rename DB rows here; only use base_name for display/default_thickness
            # Determine ownership for edit semantics
            owned_by_user = (user_mat.user_session == user_session)
            s_cls, e_cls, reinf = _infer_classes_by_name(base_name, user_mat.material_type)
            materials[base_name] = {
                'name': base_name,
                'type': user_mat.material_type,
                'density': user_mat.density,
                'thermal_conductivity': user_mat.thermal_conductivity,
                'fire_resistance_per_mm': user_mat.fire_resistance_per_mm,
                'description': user_mat.description,
                'co2_factor': user_mat.co2_factor,
                'hatch_pattern': user_mat.hatch_pattern,
                'co2_production': user_mat.co2_production,
                'co2_transport': user_mat.co2_transport,
                'co2_installation': user_mat.co2_installation,
                'co2_end_of_life': user_mat.co2_end_of_life,
                'recyclability': user_mat.recyclability,
                'lifespan': user_mat.lifespan,
                'is_user_material': True,
                'user_owned': owned_by_user,
                'id': user_mat.id,
                'strength_class': user_mat.kvaliteediklass or s_cls,
                'exposure_class': user_mat.keskkonnaklass or e_cls,
                # UserMaterial.reinforcement is text; attempt float; else inferred
                'reinforcement': (None if user_mat.reinforcement is None else _try_float(user_mat.reinforcement)) if user_mat.reinforcement is not None else reinf,
                'default_thickness': def_thk
            }
        
        # Debug: log distinct types being served to help verify category normalization
        served_types = sorted({m['type'] for m in materials.values()})
        print(f"[DEBUG] /api/materials serving material types: {served_types}")
        return jsonify({
            'success': True,
            'materials': materials
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/debug/material-types')
def debug_material_types():
    """Return distinct material_type values from DefaultMaterial and UserMaterial for debugging."""
    try:
        default_types = sorted({t for (t,) in db.session.query(DefaultMaterial.material_type).distinct() if t})
        user_types = sorted({t for (t,) in db.session.query(UserMaterial.material_type).distinct() if t})
        combined = sorted({*default_types, *user_types})
        return jsonify({
            'default_material_types': default_types,
            'user_material_types': user_types,
            'all_material_types': combined
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/admin/backfill-material-classes', methods=['POST'])
def api_backfill_material_classes():
    """Admin endpoint to backfill missing material class fields into the database."""
    if not is_admin():
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    try:
        res = backfill_material_classes()
        return jsonify({'success': True, 'updated': res})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/generate-from-materials', methods=['POST'])
def generate_from_materials():
    """Generate construction from material list (new material-based approach)"""
    try:
        data = request.get_json()
        element_name = data.get('element_name', 'VS-01')
        area = float(data.get('area', 100))
        layers_data = data.get('layers', [])

        if not layers_data:
            return jsonify({'success': False, 'error': 'No layers provided'})

        # Create construction layers from material data
        construction_layers = []
        for layer_data in layers_data:
            material_name = layer_data.get('material_name')
            thickness = float(layer_data.get('thickness', 0))
            position = int(layer_data.get('position', 1))
            assembly_spec = layer_data.get('assembly')  # optional
            overrides = layer_data.get('overrides') or {}

            # Get material from database - first try MaterialDatabase, then DefaultMaterial table
            material = _resolve_material(material_name)
            # Apply optional overrides for effective properties (e.g., concrete with reinforcement)
            if material and overrides:
                try:
                    from material_database import Material as Mat
                    density = float(overrides.get('density', material.density))
                    lamb = float(overrides.get('thermal_conductivity', material.thermal_conductivity))
                    material = Mat(
                        name=material.name,
                        material_type=material.material_type,
                        density=density,
                        thermal_conductivity=lamb,
                        fire_resistance_per_mm=material.fire_resistance_per_mm,
                        hatch_pattern=material.hatch_pattern,
                        co2_factor=material.co2_factor,
                        description=material.description,
                        co2_production=getattr(material, 'co2_production', 0.0),
                        co2_transport=getattr(material, 'co2_transport', 0.0),
                        co2_installation=getattr(material, 'co2_installation', 0.0),
                        co2_end_of_life=getattr(material, 'co2_end_of_life', 0.0),
                        recyclability=getattr(material, 'recyclability', 'Medium'),
                        lifespan=getattr(material, 'lifespan', 50)
                    )
                except Exception as _ovr_err:
                    print(f"Override application skipped: {_ovr_err}")

            if not material:
                return jsonify({'success': False, 'error': f'Material not found: {material_name}'})

            # Create material layer using construction_models
            from construction_models import MaterialLayer, MaterialConstruction, RepetitiveAssembly
            assembly = None
            if assembly_spec and isinstance(assembly_spec, dict):
                # Resolve materials for assembly
                member_name = assembly_spec.get('member_material_name') or assembly_spec.get('member_material')
                infill_name = assembly_spec.get('infill_material_name') or assembly_spec.get('infill_material')
                member_width = float(assembly_spec.get('member_width', 0))
                spacing = float(assembly_spec.get('spacing', 0))
                # Resolve member material; fallback to layer material if missing/unknown
                member_mat = _resolve_material(member_name) if member_name else None
                if member_mat is None and member_name:
                    # Try DefaultMaterial table as fallback
                    try:
                        from database_models import DefaultMaterial
                        db_member = DefaultMaterial.query.filter_by(name=member_name).first()
                        if db_member:
                            from material_database import Material as Mat
                            member_mat = Mat(
                                name=db_member.name,
                                material_type=db_member.material_type.lower(),
                                density=db_member.density,
                                thermal_conductivity=db_member.thermal_conductivity,
                                fire_resistance_per_mm=db_member.fire_resistance_per_mm,
                                hatch_pattern=db_member.hatch_pattern,
                                co2_factor=db_member.co2_factor,
                                description=db_member.description,
                                co2_production=db_member.co2_production,
                                co2_transport=db_member.co2_transport,
                                co2_installation=db_member.co2_installation,
                                co2_end_of_life=db_member.co2_end_of_life,
                                recyclability=db_member.recyclability,
                                lifespan=db_member.lifespan
                            )
                    except Exception:
                        member_mat = None
                if member_mat is None:
                    member_mat = material
                # Resolve infill; default to layer material; fallback to layer material if unknown
                infill_mat = _resolve_material(infill_name) if infill_name else material
                if infill_mat is None and infill_name:
                    # Try DefaultMaterial for infill as well
                    try:
                        from database_models import DefaultMaterial
                        db_infill = DefaultMaterial.query.filter_by(name=infill_name).first()
                        if db_infill:
                            from material_database import Material as Mat
                            infill_mat = Mat(
                                name=db_infill.name,
                                material_type=db_infill.material_type.lower(),
                                density=db_infill.density,
                                thermal_conductivity=db_infill.thermal_conductivity,
                                fire_resistance_per_mm=db_infill.fire_resistance_per_mm,
                                hatch_pattern=db_infill.hatch_pattern,
                                co2_factor=db_infill.co2_factor,
                                description=db_infill.description,
                                co2_production=db_infill.co2_production,
                                co2_transport=db_infill.co2_transport,
                                co2_installation=db_infill.co2_installation,
                                co2_end_of_life=db_infill.co2_end_of_life,
                                recyclability=db_infill.recyclability,
                                lifespan=db_infill.lifespan
                            )
                    except Exception:
                        infill_mat = None
                if infill_mat is None:
                    infill_mat = material
                if member_mat and member_width > 0 and spacing > 0:
                    rotate90 = bool(assembly_spec.get('rotate90', False)) if isinstance(assembly_spec, dict) else False
                    assembly = RepetitiveAssembly(
                        member_material=member_mat,
                        member_width=member_width,
                        spacing=spacing,
                        infill_material=infill_mat,
                        rotate90=rotate90
                    )
            layer = MaterialLayer(
                material=material,
                thickness=thickness,
                position=position,
                assembly=assembly,
                ventilated=(layer_data.get('ventilated') if isinstance(layer_data, dict) else None),
                custom_description=(layer_data.get('description') if isinstance(layer_data, dict) else None)
            )
            construction_layers.append(layer)

        # Create MaterialConstruction object
        construction = MaterialConstruction(
            name=element_name,
            layers=construction_layers,
            area=area
        )

        # Generate SVG drawing
        svg_content = svg_gen.generate_svg_from_material_construction(construction)

        # Generate DWG file
        output_dir = tempfile.mkdtemp()
        dwg_filename = f"{element_name}.dxf"
        dwg_path = os.path.join(output_dir, dwg_filename)

        try:
            # Convert to old format for DWG generation
            old_layers = []
            for layer in construction_layers:
                from models import ConstructionLayer
                old_layer = ConstructionLayer(
                    material=layer.material,
                    thickness=layer.thickness,
                    position=layer.position
                )
                # Carry over optional repetitive assembly so renderers can depict it
                try:
                    if getattr(layer, 'assembly', None) is not None:
                        setattr(old_layer, 'assembly', layer.assembly)
                except Exception:
                    pass
                old_layers.append(old_layer)

            from models import ConstructionElement
            old_element = ConstructionElement(
                name=element_name,
                description=construction.generate_layer_description(),
                layers=old_layers
            )

            designer.drawing_gen.generate_dwg(old_element, dwg_path)
            dwg_generated = True
        except Exception as e:
            print(f"DWG generation failed: {e}")
            dwg_generated = False

        return jsonify({
            'success': True,
            'construction': construction.to_dict(),
            'svg_content': svg_content,
            'legend_text': construction.generate_layer_description(),
            'dwg_available': dwg_generated,
            'download_path': dwg_path if dwg_generated else None,
            # Provide advanced U-value from construction (matches front-end saved value logic)
            'u_value': construction.thermal_transmittance
        })

    except Exception as e:
        print(f"Error in generate_from_materials: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/generate', methods=['POST'])
def generate_drawing():
    """Generate DWG drawing from text description (legacy method)"""
    try:
        data = request.get_json()
        description = data.get('description', '').strip()
        element_name = data.get('element_name', 'VS-01').strip()
        area = float(data.get('area', 1.0))
        
        if not description:
            return jsonify({
                'success': False,
                'error': 'Construction description is required'
            }), 400
            
        if area <= 0:
            return jsonify({
                'success': False,
                'error': 'Area must be greater than 0'
            }), 400
        
        # Parse the description
        layers = designer.parser.parse_description(description)
        
        if not layers:
            return jsonify({
                'success': False,
                'error': 'Could not parse any valid layers from description'
            }), 400
        
        # Generate the construction element
        construction = designer.create_construction_element(
            name=element_name,
            description=description,
            layers=layers
        )
        
        # Generate SVG for immediate display
        svg_content = svg_gen.generate_svg(construction)
        
        # Generate DXF drawing (AutoCAD compatible format)
        dwg_path = None
        dwg_error = None
        try:
            temp_dir = tempfile.mkdtemp()
            dwg_path = os.path.join(temp_dir, f"{element_name}.dxf")
            designer.drawing_gen.generate_dwg(construction, dwg_path)
        except Exception as e:
            dwg_error = str(e)
            print(f"DWG generation failed: {e}")
        
        # Calculate properties for response including CO2 impact
        properties = {
            'total_thickness': construction.total_thickness(),
            'weight': construction.weight(),
            'thermal_conductivity': construction.thermal_conductivity(),
            'fire_resistance': construction.fire_resistance(),
            'layers_count': len(construction.layers),
            'co2_per_sqm': construction.co2_impact_per_sqm(),
            'co2_total': construction.co2_impact_total(area),
            'area': area
        }
        
        result = {
            'success': True,
            'construction': {
                'name': construction.name,
                'properties': properties,
                'layers': [
                    {
                        'material': layer.material.name,
                        'thickness': layer.thickness,
                        'position': layer.position
                    }
                    for layer in construction.layers
                ]
            },
            'svg_content': svg_content,
            'message': 'Drawing generated successfully'
        }
        
        if dwg_path:
            result['dwg_path'] = dwg_path
            result['dwg_available'] = True
        else:
            result['dwg_available'] = False
            result['dwg_error'] = dwg_error
        
        return jsonify(result)
        
    except Exception as e:
        print(f"Error generating drawing: {str(e)}")
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': f'Failed to generate drawing: {str(e)}'
        }), 500

@app.route('/api/download', methods=['POST'])
def download_file():
    """Download generated DWG file"""
    try:
        data = request.get_json()
        file_path = data.get('file_path')
        
        if not file_path:
            return jsonify({
                'success': False,
                'error': 'File path is required'
            }), 400
            
        if os.path.exists(file_path) and (file_path.endswith('.dwg') or file_path.endswith('.dxf')):
            # Always force .dxf in the downloaded filename to prevent invalid DWG mislabeling
            base_name = os.path.splitext(os.path.basename(file_path))[0]
            filename = f"{base_name}.dxf"
            return send_file(file_path, as_attachment=True, download_name=filename)
        else:
            return jsonify({
                'success': False,
                'error': 'File not found or invalid file type'
            }), 404
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/generate-pdf', methods=['POST'])
def generate_pdf():
    """Generate PDF report with construction details and CO2 environmental impact graphs.

    This endpoint is now fully wired to the material-based Estonian PDF generator so that
    all CO₂ values come from the new MaterialConstruction pipeline with stage-aware
    lifecycle data. Legacy text-based PDF generation using ConstructionElement has
    been removed to avoid inconsistent CO₂ calculations.
    """
    try:
        data = request.get_json() or {}
        description = (data.get('description') or '').strip()
        element_name = (data.get('element_name') or 'VS-04').strip()
        area = float(data.get('area', 100))

        # Primary path: explicit material-based layers from the UI
        layers_data = data.get('layers') or data.get('layers_data')
        if layers_data and isinstance(layers_data, list) and len(layers_data) > 0:
            # Normalize payload to expected shape
            normalized = {
                'element_name': element_name,
                'area': area,
                'layers': layers_data
            }
            return generate_estonian_pdf_from_materials(normalized)

        # Fallback: if no layers provided, try example by element_name (for old saves)
        try:
            from database_models import ConstructionExample
            example = ConstructionExample.query.filter_by(name=element_name, is_default=True).first()
            if example and example.layers_json:
                try:
                    example_layers = json.loads(example.layers_json)
                except Exception:
                    example_layers = []
                if example_layers:
                    normalized = {
                        'element_name': element_name,
                        'area': area,
                        'layers': example_layers
                    }
                    return generate_estonian_pdf_from_materials(normalized)
        except Exception:
            pass

        # If we still have nothing to build from, return a clear error
        return jsonify({
            'success': False,
            'error': 'No layers provided for PDF generation (material-based CO₂ pipeline is required)'
        }), 400
        
    except Exception as e:
        print(f"Error generating PDF: {str(e)}")
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': f'Failed to generate PDF: {str(e)}'
        }), 500

def create_co2_lifecycle_chart(construction):
    """Deprecated: legacy CO₂ chart builder kept for backward compatibility.

    New PDFs use EstonianPDFGenerator with assembly-aware, stage-based CO₂
    from construction_models.MaterialLayer. This stub remains only to avoid
    import errors for any old code paths and should not be used for new PDFs.
    """
    raise NotImplementedError("create_co2_lifecycle_chart is deprecated; use EstonianPDFGenerator instead")

def create_construction_drawing(construction):
    """Create construction cross-section drawing using matplotlib"""
    try:
        # Create figure
        fig, ax = plt.subplots(figsize=(10, 6))
        
        # Drawing parameters
        start_x = 1
        start_y = 2
        width = 8
        current_y = start_y
        
        # Colors for different material types
        material_colors = {
            'concrete': '#95a5a6',
            'insulation': '#f1c40f',
            'steel': '#34495e',
            'membrane': '#e74c3c',
            'finish': '#3498db',
            'masonry': '#7f8c8d',
            'timber': '#8e6e53'
        }
        
        # Draw layers from bottom to top
        for i, layer in enumerate(construction.layers):
            # Scale thickness for visualization (convert mm to drawing units)
            layer_height = layer.thickness / 50  # Scale factor
            
            # Get color based on material type
            color = material_colors.get(layer.material.material_type, '#bdc3c7')
            
            # Draw rectangle for layer
            rect = patches.Rectangle(
                (start_x, current_y), width, layer_height,
                linewidth=1, edgecolor='black', facecolor=color, alpha=0.8
            )
            ax.add_patch(rect)
            
            # Add material label
            label_y = current_y + layer_height/2
            ax.text(start_x + width + 0.2, label_y, 
                   f"{layer.material.name} ({layer.thickness:.0f}mm)",
                   va='center', fontsize=9)
            
            # Add dimension line and text
            dim_x = start_x - 0.5
            ax.plot([dim_x, dim_x], [current_y, current_y + layer_height], 'k-', linewidth=1)
            ax.text(dim_x - 0.2, label_y, f"{layer.thickness:.0f}", 
                   ha='right', va='center', fontsize=8)
            
            current_y += layer_height
        
        # Add total dimension
        total_height = current_y - start_y
        ax.plot([start_x - 0.7, start_x - 0.7], [start_y, current_y], 'k-', linewidth=2)
        ax.text(start_x - 0.9, start_y + total_height/2, 
               f"Total\n{construction.total_thickness():.0f}mm", 
               ha='right', va='center', fontsize=10, fontweight='bold')
        
        # Customize plot
        ax.set_xlim(0, 12)
        ax.set_ylim(start_y - 0.5, current_y + 0.5)
        ax.set_aspect('equal')
        ax.axis('off')
        ax.set_title(f"Construction Cross-Section: {construction.name}", 
                    fontsize=12, fontweight='bold', pad=20)
        
        plt.tight_layout()
        
        # Save to BytesIO
        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='PNG', dpi=150, bbox_inches='tight')
        img_buffer.seek(0)
        plt.close()
        
        # Create ReportLab image
        return Image(img_buffer, width=160*mm, height=96*mm)
        
    except Exception as e:
        print(f"Error creating construction drawing: {str(e)}")
        return None

@app.route('/api/material/<path:material_name>')
def get_material_details(material_name):
    """Get detailed information about a specific material"""
    try:
        # URL decode the material name
        from urllib.parse import unquote
        material_name = unquote(material_name)
        
        # Check for database override first
        default_override = DefaultMaterial.query.filter_by(name=material_name).first()
        if default_override:
            # Skip hidden materials
            if default_override.is_hidden:
                return jsonify({
                    'success': False,
                    'error': 'Material not found'
                }), 404
            
            # Use override properties
            material_data = {
                'name': default_override.name,
                'type': default_override.material_type,
                'description': default_override.description,
                'basic_properties': {
                    'density': default_override.density,
                    'thermal_conductivity': default_override.thermal_conductivity,
                    'fire_resistance_per_mm': default_override.fire_resistance_per_mm,
                    'hatch_pattern': default_override.hatch_pattern
                },
                'environmental_impact': {
                    'total_co2': default_override.co2_factor,
                    'lifecycle_breakdown': {
                        'production': default_override.co2_production,
                        'transport': default_override.co2_transport,
                        'installation': default_override.co2_installation,
                        'end_of_life': default_override.co2_end_of_life
                    },
                    'recyclability': default_override.recyclability,
                    'lifespan': default_override.lifespan
                }
            }
        else:
            # Use core material properties
            material = designer.material_db.get_material(material_name)
            if not material:
                return jsonify({
                    'success': False,
                    'error': 'Material not found'
                }), 404
            
            # Convert material to detailed dictionary including lifecycle data
            material_data = {
                'name': material.name,
                'type': material.material_type,
                'description': material.description,
                'basic_properties': {
                    'density': material.density,
                    'thermal_conductivity': material.thermal_conductivity,
                    'fire_resistance_per_mm': material.fire_resistance_per_mm,
                    'hatch_pattern': material.hatch_pattern
                },
                'environmental_impact': {
                    'total_co2': material.co2_factor,
                    'lifecycle_breakdown': {
                        'production': material.co2_production,
                        'transport': material.co2_transport,
                        'installation': material.co2_installation,
                        'end_of_life': material.co2_end_of_life
                    },
                    'recyclability': material.recyclability,
                    'lifespan': material.lifespan
                }
            }
        
        return jsonify({
            'success': True,
            'material': material_data
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/svg/<element_name>')
def get_svg(element_name):
    """Generate and serve SVG drawing"""
    try:
        # This is a simple endpoint for direct SVG access
        # In practice, SVG content is returned in the generate endpoint
        return jsonify({
            'success': False,
            'error': 'Use /api/generate endpoint for SVG generation'
        }), 400
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/examples')
def get_examples():
    """Get example construction descriptions including saved ones"""
    try:
        # Load default examples from database to ensure admin changes persist and are shown
        db_defaults = []
        try:
            defaults = ConstructionExample.query.filter_by(is_default=True).order_by(ConstructionExample.created_at.desc()).all()
            for ex in defaults:
                db_defaults.append({
                    'id': ex.id,
                    'name': ex.name,
                    'description': ex.description or '',
                    'element_name': ex.element_name or 'wall',
                    'is_default': True
                })
        except Exception as _e:
            print(f"Error loading DB defaults for /api/examples: {_e}")
            db_defaults = []
        
        # Get saved examples from database
        saved_examples = []
        try:
            user_session = get_user_session()
            
            # Get user's personal saved examples
            personal_constructions = SavedConstruction.query.filter_by(
                user_session=user_session, 
                is_example=True,
                is_public_example=False
            ).order_by(SavedConstruction.created_at.desc()).all()
            
            # Get public examples promoted by admin
            public_constructions = SavedConstruction.query.filter_by(
                is_public_example=True
            ).order_by(SavedConstruction.promoted_at.desc()).all()
            
            # Add personal examples
            for construction in personal_constructions:
                saved_examples.append({
                    'id': f'saved_{construction.id}',
                    'name': f'{construction.name} (My Construction)',
                    'description': construction.description,
                    'element_name': construction.element_name,
                    'is_default': False,
                    'is_personal': True,
                    'created_at': construction.created_at.isoformat()
                })
            
            # Add public examples
            for construction in public_constructions:
                saved_examples.append({
                    'id': f'public_{construction.id}',
                    'name': f'{construction.name} (Community)',
                    'description': construction.description,
                    'element_name': construction.element_name,
                    'is_default': False,
                    'is_personal': False,
                    'created_at': construction.promoted_at.isoformat()
                })
                
        except Exception as e:
            print(f"Error loading saved examples: {e}")
        
        # Combine default and saved examples (DB defaults first)
        all_examples = db_defaults + saved_examples
        
        return jsonify({
            'success': True,
            'examples': all_examples
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/save_construction', methods=['POST'])
def legacy_save_construction():
    """(Legacy) Save a textual construction description (deprecated in favor of /api/save-construction)."""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': 'No data provided'
            }), 400
        
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        element_name = data.get('element_name', '').strip()
        layers_data = data.get('layers_data')
        add_to_examples = data.get('add_to_examples', False)
        
        if not name or not description or not element_name:
            return jsonify({
                'success': False,
                'error': 'Name, description, and element name are required'
            }), 400
        
        user_session = get_user_session()
        
        # Create new saved construction
        construction = SavedConstruction(
            name=name,
            description=description,
            element_name=element_name,
            layers_data=json.dumps(layers_data) if layers_data else None,
            user_session=user_session,
            is_example=add_to_examples
        )
        
        db.session.add(construction)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'construction': construction.to_dict(),
            'message': f'Construction saved successfully{"" if not add_to_examples else " and added to examples"}'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/saved_constructions')
def get_saved_constructions():
    """Get user's saved constructions"""
    try:
        user_session = get_user_session()
        constructions = SavedConstruction.query.filter_by(
            user_session=user_session
        ).order_by(SavedConstruction.created_at.desc()).all()
        
        return jsonify({
            'success': True,
            'constructions': [c.to_dict() for c in constructions]
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/delete_construction/<int:construction_id>', methods=['DELETE'])
def delete_construction(construction_id):
    """Delete a saved construction"""
    try:
        user_session = get_user_session()
        construction = SavedConstruction.query.filter_by(
            id=construction_id,
            user_session=user_session
        ).first()
        
        if not construction:
            return jsonify({
                'success': False,
                'error': 'Construction not found'
            }), 404
        
        db.session.delete(construction)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Construction deleted successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# Admin endpoints
@app.route('/admin')
def admin_panel():
    """Admin panel for managing constructions"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    return render_template('admin.html')

@app.route('/api/admin/saved-constructions', methods=['GET'])
def admin_list_saved_constructions():
    """List all SavedConstruction rows (admin only)."""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        saved = SavedConstruction.query.order_by(SavedConstruction.created_at.desc()).all()
        return jsonify({'success': True, 'saved': [s.to_dict() for s in saved]})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/examples', methods=['GET'])
def admin_list_examples():
    """List construction examples from database (admin only)."""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        from database_models import ConstructionExample
        examples = ConstructionExample.query.order_by(ConstructionExample.created_at.desc()).all()
        out = []
        for ex in examples:
            out.append({
                'id': ex.id,
                'name': ex.name,
                'description': ex.description,
                'element_name': ex.element_name,
                'is_default': ex.is_default,
                'created_at': ex.created_at.isoformat(),
                'locked': getattr(ex, 'locked', False),
                'updated_at': ex.updated_at.isoformat() if getattr(ex, 'updated_at', None) else None
            })
        return jsonify({'success': True, 'examples': out})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/examples/<int:example_id>', methods=['GET'])
def admin_get_example(example_id):
    """Get a ConstructionExample with layers for editing (admin only)."""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        ex = ConstructionExample.query.get_or_404(example_id)
        layers = []
        try:
            layers = json.loads(ex.layers_json) if ex.layers_json else []
        except Exception:
            layers = []
        return jsonify({'success': True, 'example': {
            'id': ex.id,
            'name': ex.name,
            'description': ex.description,
            'element_name': ex.element_name,
            'is_default': ex.is_default,
            'calculated_u_value': ex.calculated_u_value,
            'created_at': ex.created_at.isoformat(),
            'layers': layers
        }})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

def _build_mc_for_layers(name: str, element_type: str, layers_spec: List[Dict[str, Any]]):
    """Helper to construct MaterialConstruction for U-value recompute and SVG rendering.
    Uses resilient material resolution (including legacy aliases) and preserves repetitive assemblies.
    """
    try:
        from material_database import Material as CoreMaterial
        from construction_models import MaterialLayer as _ML, MaterialConstruction as _MC, RepetitiveAssembly as _RA
        constructed_layers = []
        for idx, layer in enumerate(layers_spec, start=1):
            mat_name = layer.get('material_name') if isinstance(layer, dict) else None
            if not mat_name:
                continue
            # Robust resolution for base material (defaults, user, core + legacy aliases)
            material_obj = _resolve_material_any(mat_name)
            if not material_obj:
                # Fallback to default DB to synthesize a core material object
                db_mat = DefaultMaterial.query.filter_by(name=mat_name).first()
                if db_mat:
                    material_obj = CoreMaterial(
                        name=db_mat.name,
                        material_type=db_mat.material_type,
                        density=db_mat.density,
                        thermal_conductivity=db_mat.thermal_conductivity,
                        fire_resistance_per_mm=db_mat.fire_resistance_per_mm,
                        hatch_pattern=db_mat.hatch_pattern,
                        co2_factor=db_mat.co2_factor,
                        description=db_mat.description,
                        co2_production=db_mat.co2_production,
                        co2_transport=db_mat.co2_transport,
                        co2_installation=db_mat.co2_installation,
                        co2_end_of_life=db_mat.co2_end_of_life,
                        recyclability=db_mat.recyclability,
                        lifespan=db_mat.lifespan
                    )
            if not material_obj:
                continue
            assembly_spec = layer.get('assembly') if isinstance(layer, dict) else None
            assembly = None
            if assembly_spec and isinstance(assembly_spec, dict):
                member_name = assembly_spec.get('member_material_name')
                infill_name = assembly_spec.get('infill_material_name')
                # Resolve member/infill with the same robust resolver
                member_mat = _resolve_material_any(member_name) if member_name else None
                infill_mat = _resolve_material_any(infill_name) if infill_name else material_obj
                if infill_mat is None:
                    infill_mat = material_obj
                try:
                    member_width = float(assembly_spec.get('member_width', 0))
                    spacing = float(assembly_spec.get('spacing', 0))
                except Exception:
                    member_width = 0
                    spacing = 0
                rotate90 = bool(assembly_spec.get('rotate90', False)) if isinstance(assembly_spec, dict) else False
                # If member fails to resolve, default to base layer material to still render studs
                if member_mat is None:
                    member_mat = material_obj
                if spacing > 0 and member_width > 0:
                    assembly = _RA(member_material=member_mat, member_width=member_width, spacing=spacing, infill_material=infill_mat, rotate90=rotate90)
            thickness = float(layer.get('thickness', 0)) if isinstance(layer, dict) else 0
            constructed_layers.append(_ML(material=material_obj, thickness=thickness, position=idx, assembly=assembly, ventilated=(layer.get('ventilated') if isinstance(layer, dict) else None), custom_description=(layer.get('description') if isinstance(layer, dict) else None)))
        if constructed_layers:
            return _MC(name=name, layers=constructed_layers, element_type=element_type)
    except Exception as _err:
        print(f"[WARN] U-value recompute failed: {_err}")
    return None

@app.route('/api/preview-co2', methods=['POST'])
def api_preview_co2():
    """Return assembly-aware CO₂ per layer and total for preview.

    This uses the same MaterialConstruction pipeline as PDF generation so
    that the main preview and exported PDFs report identical CO₂ values
    for a given set of layers (including stud+infill assemblies).
    """
    try:
        data = request.get_json() or {}
        name = (data.get('element_name') or 'Preview').strip()
        element_type = (data.get('element_type') or 'wall').strip()
        layers_spec = data.get('layers') or []
        if not isinstance(layers_spec, list) or not layers_spec:
            return jsonify({'success': False, 'error': 'No layers provided'}), 400

        mc_obj = _build_mc_for_layers(name, element_type, layers_spec)
        if not mc_obj:
            return jsonify({'success': False, 'error': 'Could not build construction'}), 400

        out_layers = []
        for idx, layer in enumerate(mc_obj.layers, start=1):
            # Prefer stage-aware co2_per_sqm property if available on MaterialLayer
            co2_val = getattr(layer, 'co2_per_sqm', None)
            if co2_val is None:
                # Fallback: weight_per_sqm * material.co2_factor
                try:
                    co2_val = layer.weight_per_sqm * getattr(layer.material, 'co2_factor', 0.0)
                except Exception:
                    co2_val = 0.0
            out_layers.append({
                'index': idx,
                'material_name': layer.material.name,
                'thickness': layer.thickness,
                'co2_per_sqm': co2_val,
                'description': getattr(layer, 'custom_description', None) or None,
                'assembly': layer.assembly.to_dict() if getattr(layer, 'assembly', None) else None
            })

        total_co2 = getattr(mc_obj, 'total_co2_per_sqm', None)
        if total_co2 is None:
            try:
                total_co2 = sum(l['co2_per_sqm'] for l in out_layers)
            except Exception:
                total_co2 = 0.0

        return jsonify({
            'success': True,
            'name': mc_obj.name,
            'element_type': mc_obj.element_type,
            'total_co2_per_sqm': total_co2,
            'layers': out_layers
        })
    except Exception as e:
        print(f"Error in /api/preview-co2: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/examples/<int:example_id>/update-layers', methods=['POST'])
def admin_update_example_layers(example_id):
    """Update layers (thickness etc.) for a ConstructionExample and recompute U-value."""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        ex = ConstructionExample.query.get_or_404(example_id)
        data = request.get_json() or {}
        layers = data.get('layers') or []
        # Persist layers_json
        ex.layers_json = json.dumps(layers)
        # Recompute U-value
        mc_obj = _build_mc_for_layers(ex.name, ex.element_name or 'wall', layers)
        if mc_obj:
            ex.calculated_u_value = mc_obj.thermal_transmittance
        db.session.commit()
        return jsonify({'success': True, 'calculated_u_value': ex.calculated_u_value})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/examples/<int:example_id>/promote-default', methods=['POST'])
def admin_promote_example_default(example_id):
    """Mark a ConstructionExample as default (admin only)."""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        ex = ConstructionExample.query.get_or_404(example_id)
        ex.is_default = True
        db.session.commit()
        return jsonify({'success': True, 'message': f'Example "{ex.name}" promoted to default'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/examples/<int:example_id>/demote-default', methods=['POST'])
def admin_demote_example_default(example_id):
    """Unmark a ConstructionExample as default (admin only)."""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        ex = ConstructionExample.query.get_or_404(example_id)
        ex.is_default = False
        db.session.commit()
        return jsonify({'success': True, 'message': f'Example "{ex.name}" demoted from default'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/saved/<int:saved_id>', methods=['GET'])
def admin_get_saved(saved_id):
    """Get a SavedConstruction with layers for editing (admin only)."""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        sc = SavedConstruction.query.get_or_404(saved_id)
        layers = []
        try:
            layers = json.loads(sc.layers_data) if sc.layers_data else []
        except Exception:
            layers = []
        out = sc.to_dict()
        out['layers'] = layers
        return jsonify({'success': True, 'saved': out})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/saved/<int:saved_id>/update-layers', methods=['POST'])
def admin_update_saved_layers(saved_id):
    """Update layers (thickness etc.) for a SavedConstruction."""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        sc = SavedConstruction.query.get_or_404(saved_id)
        data = request.get_json() or {}
        layers = data.get('layers') or []
        sc.layers_data = json.dumps(layers)
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/delete-example', methods=['POST'])
def admin_delete_example():
    """Delete ConstructionExample(s) by id or name (admin only).
    Payload: { id?: int, name?: str, only_default?: bool=True }
    """
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        from database_models import ConstructionExample
        data = request.get_json() or {}
        ex_id = data.get('id')
        name = (data.get('name') or '').strip()
        only_default = data.get('only_default', True)

        q = ConstructionExample.query
        if ex_id:
            q = q.filter_by(id=ex_id)
        if name:
            q = q.filter_by(name=name)
        if only_default:
            q = q.filter_by(is_default=True)

        matches = q.all()
        if not matches:
            return jsonify({'success': False, 'error': 'No matching examples found'}), 404
        deleted = 0
        for ex in matches:
            db.session.delete(ex)
            deleted += 1
        db.session.commit()
        return jsonify({'success': True, 'deleted': deleted})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/constructions')
def admin_get_all_constructions():
    """Get all constructions including default examples for admin review"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        # Get all saved constructions
        saved_constructions = SavedConstruction.query.order_by(
            SavedConstruction.created_at.desc()
        ).all()
        
        # Load default examples from DB for admin view
        default_examples = []
        try:
            defs = ConstructionExample.query.filter_by(is_default=True).order_by(ConstructionExample.created_at.desc()).all()
            for ex in defs:
                default_examples.append({
                    'id': ex.id,
                    'name': ex.name,
                    'description': ex.description or '',
                    'element_name': ex.element_name or 'wall',
                    'is_default': True,
                    'is_example': True,
                    'is_public_example': False,
                    'is_hidden': False,
                    'created_at': ex.created_at.isoformat() if ex.created_at else None,
                    'user_session': 'system',
                    'promoted_by_admin': None,
                    'promoted_at': None
                })
        except Exception as _e:
            print(f"Error loading DB defaults for admin view: {_e}")
        
        # Combine saved and default constructions
        all_constructions = [c.to_dict() for c in saved_constructions] + default_examples
        
        return jsonify({
            'success': True,
            'constructions': all_constructions
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/promote/<int:construction_id>', methods=['POST'])
def admin_promote_construction(construction_id):
    """Promote a user construction to public example"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        construction = SavedConstruction.query.get_or_404(construction_id)
        
        # Promote to public example
        construction.is_public_example = True
        construction.promoted_by_admin = get_user_session()  # Admin's session
        construction.promoted_at = datetime.utcnow()
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Construction "{construction.name}" promoted to public example'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/demote/<int:construction_id>', methods=['POST'])
def admin_demote_construction(construction_id):
    """Demote a construction from public examples"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        construction = SavedConstruction.query.get_or_404(construction_id)
        
        # Demote from public example
        construction.is_public_example = False
        construction.promoted_by_admin = None
        construction.promoted_at = None
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Construction "{construction.name}" demoted from public examples'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/delete/<construction_id>', methods=['DELETE'])
def admin_delete_construction(construction_id):
    """Admin delete any construction"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        # Handle default constructions - toggle hide/show
        if str(construction_id).startswith('default_'):
            if construction_id in hidden_default_examples:
                hidden_default_examples.remove(construction_id)
                message = f'Default example {construction_id} is now visible'
            else:
                hidden_default_examples.add(construction_id)
                message = f'Default example {construction_id} is now hidden'
            
            return jsonify({
                'success': True,
                'message': message
            })
        
        construction = SavedConstruction.query.get_or_404(construction_id)
        construction_name = construction.name
        
        db.session.delete(construction)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Construction "{construction_name}" deleted successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/create', methods=['POST'])
def admin_create_construction():
    """Create a new construction (admin only)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': 'No data provided'
            }), 400
        
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        element_name = data.get('element_name', '').strip()
        make_public = data.get('make_public', False)
        
        if not name or not description or not element_name:
            return jsonify({
                'success': False,
                'error': 'Name, description, and element name are required'
            }), 400
        
        # Create new construction
        construction = SavedConstruction(
            name=name,
            description=description,
            element_name=element_name,
            user_session='admin',
            is_example=True,
            is_public_example=make_public,
            promoted_by_admin='admin' if make_public else None,
            promoted_at=datetime.utcnow() if make_public else None
        )
        
        db.session.add(construction)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'construction': construction.to_dict(),
            'message': f'Construction "{name}" created successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/edit/<construction_id>', methods=['PUT'])
def admin_edit_construction(construction_id):
    """Edit a construction (admin only)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        
        # Handle default examples by updating the in-memory examples
        if str(construction_id).startswith('default_'):
            # This is a default example - we'll store it as a new construction marked as default
            construction = SavedConstruction(
                name=data['name'].strip(),
                description=data['description'].strip(),
                element_name=data['element_name'].strip(),
                user_session='system',
                is_example=True,
                is_public_example=True,  # Make it public
                promoted_by_admin='system',
                promoted_at=datetime.utcnow()
            )
            
            db.session.add(construction)
            db.session.commit()
            
            return jsonify({
                'success': True,
                'construction': construction.to_dict(),
                'message': f'Default example updated and saved as "{construction.name}"'
            })
        
        construction = SavedConstruction.query.get_or_404(construction_id)
        
        # Update fields
        if 'name' in data:
            construction.name = data['name'].strip()
        if 'description' in data:
            construction.description = data['description'].strip()
        if 'element_name' in data:
            construction.element_name = data['element_name'].strip()
        
        if not construction.name or not construction.description or not construction.element_name:
            return jsonify({
                'success': False,
                'error': 'Name, description, and element name are required'
            }), 400
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'construction': construction.to_dict(),
            'message': f'Construction "{construction.name}" updated successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# =================== MATERIAL MANAGEMENT API ===================

@app.route('/api/user/materials')
def get_user_materials():
    """Get user's personal materials"""
    try:
        user_session = get_user_session()
        
        # Get user's personal materials
        user_materials = UserMaterial.query.filter_by(
            user_session=user_session
        ).order_by(UserMaterial.created_at.desc()).all()
        
        # Get public materials (promoted by admin)
        public_materials = UserMaterial.query.filter_by(
            is_public=True
        ).order_by(UserMaterial.created_at.desc()).all()
        
        return jsonify({
            'success': True,
            'user_materials': [m.to_dict() for m in user_materials],
            'public_materials': [m.to_dict() for m in public_materials]
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/user/materials', methods=['POST'])
def create_user_material():
    """Create a new user material"""
    try:
        data = request.get_json()
        user_session = get_user_session()
        
        # Validate required fields
        required_fields = ['name', 'material_type', 'density', 'thermal_conductivity']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({
                    'success': False,
                    'error': f'Field "{field}" is required'
                }), 400
        
        # Check if material name already exists for this user
        existing = UserMaterial.query.filter_by(
            name=data['name'].strip(),
            user_session=user_session
        ).first()
        
        if existing:
            return jsonify({
                'success': False,
                'error': f'Material "{data["name"]}" already exists in your collection'
            }), 400
        
        # Create new material
        material = UserMaterial(
            name=data['name'].strip(),
            material_type=data['material_type'].strip(),
            density=float(data['density']),
            thermal_conductivity=float(data['thermal_conductivity']),
            fire_resistance_per_mm=float(data.get('fire_resistance_per_mm', 0.0)),
            hatch_pattern=data.get('hatch_pattern', 'ANSI31').strip(),
            co2_factor=float(data.get('co2_factor', 0.0)),
            description=data.get('description', '').strip(),
            co2_production=float(data.get('co2_production', 0.0)),
            co2_transport=float(data.get('co2_transport', 0.0)),
            co2_installation=float(data.get('co2_installation', 0.0)),
            co2_end_of_life=float(data.get('co2_end_of_life', 0.0)),
            recyclability=data.get('recyclability', 'Low').strip(),
            lifespan=int(data.get('lifespan', 50)),
            user_session=user_session
        )
        
        db.session.add(material)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'material': material.to_dict(),
            'message': f'Material "{material.name}" created successfully'
        })
        
    except ValueError as e:
        return jsonify({
            'success': False,
            'error': f'Invalid number format: {str(e)}'
        }), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/user/materials/<int:material_id>', methods=['DELETE'])
def delete_user_material(material_id):
    """Delete user's personal material"""
    try:
        user_session = get_user_session()
        
        material = UserMaterial.query.filter_by(
            id=material_id,
            user_session=user_session
        ).first()
        
        if not material:
            return jsonify({
                'success': False,
                'error': 'Material not found or not owned by you'
            }), 404
        
        material_name = material.name
        db.session.delete(material)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Material "{material_name}" deleted successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# =================== ADMIN MATERIAL MANAGEMENT ===================

@app.route('/api/admin/materials')
def admin_get_all_materials():
    """Get all materials for admin review (core materials as editable defaults)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        # Get all core materials from MaterialDatabase (33 materials) as editable defaults
        all_materials = []
        
        # Get existing custom default materials from database
        existing_defaults = {m.name: m for m in DefaultMaterial.query.all()}
        
        # Convert core materials to editable format, avoiding duplicates
        for name, material in designer.material_db.materials.items():
            if material.name in existing_defaults:
                # Use the custom version from database (includes hidden status)
                existing_material = existing_defaults[material.name]
                material_dict = existing_material.to_dict()
                # Check if this is a core material override
                core_material_id = f'core_{name.lower().replace(" ", "_").replace("/", "_")}'
                if any(core_mat.name == material.name for core_mat in designer.material_db.materials.values()):
                    # This is a core material with database override
                    material_dict['is_core'] = True
                    material_dict['type'] = 'core'
                    material_dict['id'] = core_material_id
                else:
                    # This is a custom default material
                    material_dict['is_core'] = False
                    material_dict['is_custom_default'] = True
                    material_dict['type'] = 'default'
            else:
                # Create editable version of core material
                material_dict = {
                    'id': f'core_{name.lower().replace(" ", "_").replace("/", "_")}',
                    'name': material.name,
                    'type': 'core',
                    'material_type': material.material_type,
                    'density': material.density,
                    'thermal_conductivity': material.thermal_conductivity,
                    'fire_resistance_per_mm': material.fire_resistance_per_mm,
                    'hatch_pattern': material.hatch_pattern,
                    'co2_factor': material.co2_factor,
                    'description': material.description,
                    'co2_production': material.co2_production,
                    'co2_transport': material.co2_transport,
                    'co2_installation': material.co2_installation,
                    'co2_end_of_life': material.co2_end_of_life,
                    'recyclability': material.recyclability,
                    'lifespan': material.lifespan,
                    'is_core': True,
                    'is_hidden': False,  # Core materials are not hidden by default
                    'created_at': None,
                    'updated_at': None
                }
            
            all_materials.append(material_dict)
        
        # Add any custom defaults that don't exist in core materials
        for default_material in existing_defaults.values():
            if not any(m['name'] == default_material.name for m in all_materials):
                material_dict = default_material.to_dict()
                material_dict['is_core'] = False
                material_dict['is_custom_default'] = True
                all_materials.append(material_dict)
        
        # Sort by name for consistency
        all_materials.sort(key=lambda x: x['name'])
        
        return jsonify({
            'success': True,
            'materials': all_materials
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/users')
def admin_get_all_user_materials():
    """Get all user materials for admin review"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        # Get all user materials
        user_materials = UserMaterial.query.order_by(UserMaterial.created_at.desc()).all()
        
        return jsonify({
            'success': True,
            'materials': [m.to_dict() for m in user_materials]
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/promote/<int:material_id>', methods=['POST'])
def admin_promote_material(material_id):
    """Promote a user material to public"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        material = UserMaterial.query.get_or_404(material_id)
        
        # Promote to public material
        material.is_public = True
        material.promoted_by_admin = get_user_session()
        material.promoted_at = datetime.utcnow()
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Material "{material.name}" promoted to public'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/demote/<int:material_id>', methods=['POST'])
def admin_demote_material(material_id):
    """Demote a material from public"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        material = UserMaterial.query.get_or_404(material_id)
        
        # Demote from public
        material.is_public = False
        material.promoted_by_admin = None
        material.promoted_at = None
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Material "{material.name}" demoted from public'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/delete/<int:material_id>', methods=['DELETE'])
def admin_delete_material(material_id):
    """Admin delete any user material"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        material = UserMaterial.query.get_or_404(material_id)
        
        material_name = material.name
        db.session.delete(material)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Material "{material_name}" deleted successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/create', methods=['POST'])
def admin_create_default_material():
    """Create a new default material (admin only)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['name', 'material_type', 'density', 'thermal_conductivity']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({
                    'success': False,
                    'error': f'Field "{field}" is required'
                }), 400
        
        # Check if material name already exists
        existing = DefaultMaterial.query.filter_by(name=data['name']).first()
        if existing:
            return jsonify({
                'success': False,
                'error': f'Material "{data["name"]}" already exists'
            }), 400
        
        # Create new default material
        material = DefaultMaterial(
            name=data['name'].strip(),
            material_type=data['material_type'].strip(),
            density=float(data['density']),
            thermal_conductivity=float(data['thermal_conductivity']),
            fire_resistance_per_mm=float(data.get('fire_resistance_per_mm', 0.0)),
            hatch_pattern=data.get('hatch_pattern', 'ANSI31').strip(),
            co2_factor=float(data.get('co2_factor', 0.0)),
            description=data.get('description', '').strip(),
            co2_production=float(data.get('co2_production', 0.0)),
            co2_transport=float(data.get('co2_transport', 0.0)),
            co2_installation=float(data.get('co2_installation', 0.0)),
            co2_end_of_life=float(data.get('co2_end_of_life', 0.0)),
            recyclability=data.get('recyclability', 'Low').strip(),
            lifespan=int(data.get('lifespan', 50))
        )
        
        db.session.add(material)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Default material "{material.name}" created successfully',
            'material': material.to_dict()
        })
        
    except ValueError as e:
        return jsonify({
            'success': False,
            'error': f'Invalid number format: {str(e)}'
        }), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/default', methods=['POST'])
def admin_create_default_material_legacy():
    """Create a new default material (admin only) - Legacy endpoint"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['name', 'material_type', 'density', 'thermal_conductivity']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({
                    'success': False,
                    'error': f'Field "{field}" is required'
                }), 400
        
        # Check if material name already exists
        existing = DefaultMaterial.query.filter_by(name=data['name'].strip()).first()
        if existing:
            return jsonify({
                'success': False,
                'error': f'Default material "{data["name"]}" already exists'
            }), 400
        
        # Create new default material
        material = DefaultMaterial(
            name=data['name'].strip(),
            material_type=data['material_type'].strip(),
            density=float(data['density']),
            thermal_conductivity=float(data['thermal_conductivity']),
            fire_resistance_per_mm=float(data.get('fire_resistance_per_mm', 0.0)),
            hatch_pattern=data.get('hatch_pattern', 'ANSI31').strip(),
            co2_factor=float(data.get('co2_factor', 0.0)),
            description=data.get('description', '').strip(),
            co2_production=float(data.get('co2_production', 0.0)),
            co2_transport=float(data.get('co2_transport', 0.0)),
            co2_installation=float(data.get('co2_installation', 0.0)),
            co2_end_of_life=float(data.get('co2_end_of_life', 0.0)),
            recyclability=data.get('recyclability', 'Low').strip(),
            lifespan=int(data.get('lifespan', 50))
        )
        
        db.session.add(material)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'material': material.to_dict(),
            'message': f'Default material "{material.name}" created successfully'
        })
        
    except ValueError as e:
        return jsonify({
            'success': False,
            'error': f'Invalid number format: {str(e)}'
        }), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/hide/<int:material_id>', methods=['POST'])
def admin_hide_default_material(material_id):
    """Hide/Show a default material (admin only)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        hide = data.get('hide', True)
        
        material = DefaultMaterial.query.get_or_404(material_id)
        material.is_hidden = hide
        material.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        status = "hidden" if material.is_hidden else "visible"
        return jsonify({
            'success': True,
            'message': f'Default material "{material.name}" is now {status}',
            'is_hidden': material.is_hidden
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/default/<int:material_id>', methods=['DELETE'])
def admin_delete_default_material(material_id):
    """Delete a default material (admin only)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        material = DefaultMaterial.query.get_or_404(material_id)
        
        material_name = material.name
        db.session.delete(material)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Default material "{material_name}" deleted successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/default/<int:material_id>/edit', methods=['GET'])
def admin_get_default_material(material_id):
    """Get a default material for editing (admin only)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        material = DefaultMaterial.query.get_or_404(material_id)
        
        return jsonify({
            'success': True,
            'material': material.to_dict()
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/core/<material_id>/toggle-visibility', methods=['POST'])
def admin_toggle_core_material_visibility(material_id):
    """Toggle visibility of a core material by creating/removing a hidden override (admin only)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        # Find the core material by ID
        material_name = None
        for name, material in designer.material_db.materials.items():
            if f'core_{name.lower().replace(" ", "_").replace("/", "_")}' == material_id:
                material_name = name
                break
        
        if not material_name:
            return jsonify({
                'success': False,
                'error': 'Core material not found'
            }), 404
        
        # Check if there's already a hidden override for this core material
        existing_override = DefaultMaterial.query.filter_by(name=material_name).first()
        
        if existing_override:
            # Toggle the hidden status
            existing_override.is_hidden = not existing_override.is_hidden
            existing_override.updated_at = datetime.utcnow()
            db.session.commit()
            
            status = "hidden" if existing_override.is_hidden else "visible"
            return jsonify({
                'success': True,
                'message': f'Core material "{material_name}" is now {status}',
                'is_hidden': existing_override.is_hidden
            })
        else:
            # Create a hidden override
            core_material = designer.material_db.materials[material_name]
            hidden_override = DefaultMaterial(
                name=material_name,
                material_type=core_material.material_type,
                density=core_material.density,
                thermal_conductivity=core_material.thermal_conductivity,
                fire_resistance_per_mm=core_material.fire_resistance_per_mm,
                hatch_pattern=core_material.hatch_pattern,
                co2_factor=core_material.co2_factor,
                description=core_material.description,
                co2_production=core_material.co2_production,
                co2_transport=core_material.co2_transport,
                co2_installation=core_material.co2_installation,
                co2_end_of_life=core_material.co2_end_of_life,
                recyclability=core_material.recyclability,
                lifespan=core_material.lifespan,
                is_hidden=True  # Hide by default when creating override
            )
            
            db.session.add(hidden_override)
            db.session.commit()
            
            return jsonify({
                'success': True,
                'message': f'Core material "{material_name}" is now hidden',
                'is_hidden': True
            })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/core/<material_id>/edit', methods=['GET'])
def admin_get_core_material(material_id):
    """Get a core material for editing (admin only)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        # Extract material name from core material ID and find the actual current values
        material_name = None
        original_material = None
        
        for name, material in designer.material_db.materials.items():
            if f'core_{name.lower().replace(" ", "_").replace("/", "_")}' == material_id:
                material_name = material.name
                original_material = material
                break
        
        if not original_material:
            return jsonify({
                'success': False,
                'error': 'Core material not found'
            }), 404
        
        # Check if there's a database override with updated values
        database_override = DefaultMaterial.query.filter_by(name=material_name).first()
        
        if database_override:
            # Use the updated values from database override
            return jsonify({
                'success': True,
                'material': {
                    'id': material_id,
                    'name': database_override.name,
                    'material_type': database_override.material_type,
                    'density': database_override.density,
                    'thermal_conductivity': database_override.thermal_conductivity,
                    'fire_resistance_per_mm': database_override.fire_resistance_per_mm,
                    'hatch_pattern': database_override.hatch_pattern,
                    'co2_factor': database_override.co2_factor,
                    'description': database_override.description,
                    'co2_production': database_override.co2_production,
                    'co2_transport': database_override.co2_transport,
                    'co2_installation': database_override.co2_installation,
                    'co2_end_of_life': database_override.co2_end_of_life,
                    'recyclability': database_override.recyclability,
                    'lifespan': database_override.lifespan
                }
            })
        else:
            # Use original core material values
            return jsonify({
                'success': True,
                'material': {
                    'id': material_id,
                    'name': original_material.name,
                    'material_type': original_material.material_type,
                    'density': original_material.density,
                    'thermal_conductivity': original_material.thermal_conductivity,
                    'fire_resistance_per_mm': original_material.fire_resistance_per_mm,
                    'hatch_pattern': original_material.hatch_pattern,
                    'co2_factor': original_material.co2_factor,
                    'description': original_material.description,
                    'co2_production': original_material.co2_production,
                    'co2_transport': original_material.co2_transport,
                    'co2_installation': original_material.co2_installation,
                    'co2_end_of_life': original_material.co2_end_of_life,
                    'recyclability': original_material.recyclability,
                    'lifespan': original_material.lifespan
                }
            })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/core/<material_id>', methods=['PUT'])
def admin_edit_core_material(material_id):
    """Edit a core material by creating/updating a default material override (admin only)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        
        # Find the original core material
        original_material = None
        material_name = None
        for name, mat in designer.material_db.materials.items():
            if f'core_{name.lower().replace(" ", "_").replace("/", "_")}' == material_id:
                original_material = mat
                material_name = mat.name
                break
        
        if not original_material:
            return jsonify({
                'success': False,
                'error': 'Core material not found'
            }), 404
        
        # Check if a default material override already exists
        existing_default = DefaultMaterial.query.filter_by(name=material_name).first()
        
        if existing_default:
            # Update existing override
            existing_default.material_type = data.get('material_type', existing_default.material_type)
            existing_default.density = float(data.get('density', existing_default.density))
            existing_default.thermal_conductivity = float(data.get('thermal_conductivity', existing_default.thermal_conductivity))
            existing_default.fire_resistance_per_mm = float(data.get('fire_resistance_per_mm', existing_default.fire_resistance_per_mm))
            existing_default.hatch_pattern = data.get('hatch_pattern', existing_default.hatch_pattern)
            existing_default.co2_factor = float(data.get('co2_factor', existing_default.co2_factor))
            existing_default.description = data.get('description', existing_default.description)
            existing_default.co2_production = float(data.get('co2_production', existing_default.co2_production))
            existing_default.co2_transport = float(data.get('co2_transport', existing_default.co2_transport))
            existing_default.co2_installation = float(data.get('co2_installation', existing_default.co2_installation))
            existing_default.co2_end_of_life = float(data.get('co2_end_of_life', existing_default.co2_end_of_life))
            existing_default.recyclability = data.get('recyclability', existing_default.recyclability)
            existing_default.lifespan = int(data.get('lifespan', existing_default.lifespan))
            existing_default.updated_at = datetime.utcnow()
            
            db.session.commit()
            
            return jsonify({
                'success': True,
                'material': existing_default.to_dict(),
                'message': f'Material "{material_name}" updated successfully'
            })
        else:
            # Create new default material override
            new_material = DefaultMaterial(
                name=material_name,
                material_type=data.get('material_type', original_material.material_type),
                density=float(data.get('density', original_material.density)),
                thermal_conductivity=float(data.get('thermal_conductivity', original_material.thermal_conductivity)),
                fire_resistance_per_mm=float(data.get('fire_resistance_per_mm', original_material.fire_resistance_per_mm)),
                hatch_pattern=data.get('hatch_pattern', original_material.hatch_pattern),
                co2_factor=float(data.get('co2_factor', original_material.co2_factor)),
                description=data.get('description', original_material.description),
                co2_production=float(data.get('co2_production', original_material.co2_production)),
                co2_transport=float(data.get('co2_transport', original_material.co2_transport)),
                co2_installation=float(data.get('co2_installation', original_material.co2_installation)),
                co2_end_of_life=float(data.get('co2_end_of_life', original_material.co2_end_of_life)),
                recyclability=data.get('recyclability', original_material.recyclability),
                lifespan=int(data.get('lifespan', original_material.lifespan))
            )
            
            db.session.add(new_material)
            db.session.commit()
            
            return jsonify({
                'success': True,
                'material': new_material.to_dict(),
                'message': f'Material "{material_name}" override created successfully'
            })
        
    except ValueError as e:
        return jsonify({
            'success': False,
            'error': f'Invalid number format: {str(e)}'
        }), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/default/<int:material_id>', methods=['PUT'])
def admin_edit_default_material(material_id):
    """Edit a default material (admin only)"""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        material = DefaultMaterial.query.get_or_404(material_id)
        
        # Update fields
        material.material_type = data.get('material_type', material.material_type)
        material.density = float(data.get('density', material.density))
        material.thermal_conductivity = float(data.get('thermal_conductivity', material.thermal_conductivity))
        material.fire_resistance_per_mm = float(data.get('fire_resistance_per_mm', material.fire_resistance_per_mm))
        material.hatch_pattern = data.get('hatch_pattern', material.hatch_pattern)
        material.co2_factor = float(data.get('co2_factor', material.co2_factor))
        material.description = data.get('description', material.description)
        material.co2_production = float(data.get('co2_production', material.co2_production))
        material.co2_transport = float(data.get('co2_transport', material.co2_transport))
        material.co2_installation = float(data.get('co2_installation', material.co2_installation))
        material.co2_end_of_life = float(data.get('co2_end_of_life', material.co2_end_of_life))
        material.recyclability = data.get('recyclability', material.recyclability)
        material.lifespan = int(data.get('lifespan', material.lifespan))
        material.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'material': material.to_dict(),
            'message': f'Material "{material.name}" updated successfully'
        })
        
    except ValueError as e:
        return jsonify({
            'success': False,
            'error': f'Invalid number format: {str(e)}'
        }), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/admin/materials/promote-to-default/<int:user_material_id>', methods=['POST'])
def admin_promote_user_material_to_default(user_material_id):
    """Promote a UserMaterial to DefaultMaterial (admin only)."""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        um = UserMaterial.query.get_or_404(user_material_id)
        # Prevent duplicates by name
        existing = DefaultMaterial.query.filter_by(name=um.name).first()
        if existing:
            return jsonify({'success': False, 'error': f'Default material "{um.name}" already exists'}), 400
        dm = DefaultMaterial(
            name=um.name,
            material_type=um.material_type,
            density=um.density,
            thermal_conductivity=um.thermal_conductivity,
            fire_resistance_per_mm=um.fire_resistance_per_mm,
            hatch_pattern=um.hatch_pattern,
            description=um.description,
            function=um.function,
            profile_width=um.profile_width,
            step=um.step,
            layer_descriptions=um.layer_descriptions,
            keskkonnaklass=um.keskkonnaklass,
            kvaliteediklass=um.kvaliteediklass,
            reinforcement=um.reinforcement,
            example_product=um.example_product,
            sd_value=um.sd_value,
            co2_factor=um.co2_factor,
            co2_production=um.co2_production,
            co2_transport=um.co2_transport,
            co2_installation=um.co2_installation,
            co2_end_of_life=um.co2_end_of_life,
            recyclability=um.recyclability,
            lifespan=um.lifespan,
            is_hidden=False
        )
        db.session.add(dm)
        db.session.commit()
        return jsonify({'success': True, 'message': f'User material "{um.name}" promoted to default', 'default_material': dm.to_dict()})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/materials/demote-to-user/<int:default_material_id>', methods=['POST'])
def admin_demote_default_material_to_user(default_material_id):
    """Demote a DefaultMaterial to a UserMaterial (admin only)."""
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        dm = DefaultMaterial.query.get_or_404(default_material_id)
        # Create a user material copy (public by default so regular users can still see it)
        um = UserMaterial(
            name=dm.name,
            material_type=dm.material_type,
            density=dm.density,
            thermal_conductivity=dm.thermal_conductivity,
            fire_resistance_per_mm=dm.fire_resistance_per_mm,
            hatch_pattern=dm.hatch_pattern,
            description=dm.description,
            function=dm.function,
            profile_width=dm.profile_width,
            step=dm.step,
            layer_descriptions=dm.layer_descriptions,
            keskkonnaklass=dm.keskkonnaklass,
            kvaliteediklass=dm.kvaliteediklass,
            reinforcement=dm.reinforcement,
            example_product=dm.example_product,
            sd_value=dm.sd_value,
            co2_factor=dm.co2_factor,
            co2_production=dm.co2_production,
            co2_transport=dm.co2_transport,
            co2_installation=dm.co2_installation,
            co2_end_of_life=dm.co2_end_of_life,
            recyclability=dm.recyclability,
            lifespan=dm.lifespan,
            user_session='admin',
            is_public=True
        )
        db.session.add(um)
        # Optionally delete default after demote
        db.session.delete(dm)
        db.session.commit()
        return jsonify({'success': True, 'message': f'Default material "{um.name}" demoted to user material', 'user_material': um.to_dict()})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

# Estonian Material System API Endpoints

@app.route('/api/material/functions')
def get_material_functions():
    """Get all available material functions for Estonian construction"""
    try:
        functions = get_available_functions()
        return jsonify({
            'success': True,
            'functions': functions
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/material/functions/<category>')
def get_functions_by_construction_category(category):
    """Get material functions filtered by construction category (KL, PP, SO, SS, VL, VS)"""
    try:
        functions = get_functions_by_category(category)
        return jsonify({
            'success': True,
            'category': category,
            'functions': functions
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/material/defaults/<function>')
def get_function_defaults(function):
    """Get default values for a specific material function"""
    try:
        defaults = get_material_defaults_by_function(function)
        if defaults:
            return jsonify({
                'success': True,
                'function': function,
                'defaults': defaults
            })
        else:
            return jsonify({
                'success': False,
                'error': f'No defaults found for function: {function}'
            }), 404
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/material/create/enhanced', methods=['POST'])
def create_enhanced_material():
    """Create a new material with Estonian construction standard properties"""
    try:
        data = request.get_json()
        user_session = get_user_session()
        
        # Validate required fields
        required_fields = ['name', 'material_type', 'density', 'thermal_conductivity']
        for field in required_fields:
            if field not in data:
                return jsonify({
                    'success': False,
                    'error': f'Missing required field: {field}'
                }), 400
        
        # Create enhanced user material
        material = UserMaterial(
            name=data['name'],
            material_type=data['material_type'],
            density=float(data['density']),
            thermal_conductivity=float(data['thermal_conductivity']),
            fire_resistance_per_mm=float(data.get('fire_resistance_per_mm', 0.0)),
            hatch_pattern=data.get('hatch_pattern', 'ANSI31'),
            description=data.get('description', ''),
            
            # Estonian construction properties
            function=data.get('function'),
            profile_width=data.get('profile_width'),
            step=data.get('step'),
            layer_descriptions=data.get('layer_descriptions'),
            keskkonnaklass=data.get('keskkonnaklass'),
            kvaliteediklass=data.get('kvaliteediklass'),
            reinforcement=data.get('reinforcement'),
            example_product=data.get('example_product'),
            sd_value=float(data['sd_value']) if data.get('sd_value') else None,
            
            # Environmental properties
            co2_factor=float(data.get('co2_factor', 0.0)),
            co2_production=float(data.get('co2_production', 0.0)),
            co2_transport=float(data.get('co2_transport', 0.0)),
            co2_installation=float(data.get('co2_installation', 0.0)),
            co2_end_of_life=float(data.get('co2_end_of_life', 0.0)),
            recyclability=data.get('recyclability', 'Low'),
            lifespan=int(data.get('lifespan', 50)),
            
            user_session=user_session
        )
        
        db.session.add(material)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Enhanced material created successfully',
            'material': material.to_dict()
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/materials/edit-save', methods=['POST'])
def edit_save_material():
    """Edit-save semantics for materials.
    Payload:
      {
        original_name: str,
        is_user_material: bool,
        user_owned?: bool,
        id?: int,  # for user materials
        fields: {
          name, type, density, thermal_conductivity, fire_resistance_per_mm?, hatch_pattern?, description?,
          lifespan?, recyclability?, co2_production?, co2_transport?, co2_installation?, co2_end_of_life?,
          strength_class?, exposure_class?, reinforcement?
        }
      }
    Behavior:
      - If editing a user-owned material (id and user_owned true): update in place.
      - Else (default or public material): if any changes vs. default/public baseline, create a UserMaterial copy
        for current session with same name (shadow). If no changes, do nothing.
    """
    try:
        data = request.get_json() or {}
        user_session = get_user_session()
        original_name = (data.get('original_name') or '').strip()
        is_user_material = bool(data.get('is_user_material'))
        user_owned = bool(data.get('user_owned'))
        mat_id = data.get('id')
        fields = data.get('fields') or {}

        # Normalize numeric fields
        def nf(key, default=None):
            v = fields.get(key)
            try:
                return float(v)
            except Exception:
                return default
        def sf(key, default=''):
            v = fields.get(key)
            return ('' if v is None else str(v)) if default is None else (str(v).strip() if v is not None else default)

        # If editing user-owned material => update in place
        if is_user_material and user_owned and mat_id:
            um = UserMaterial.query.filter_by(id=int(mat_id), user_session=user_session).first()
            if not um:
                return jsonify({'success': False, 'error': 'User material not found or not owned'}), 404
            um.name = sf('name', um.name)
            um.material_type = sf('type', um.material_type)
            um.density = nf('density', um.density) or um.density
            um.thermal_conductivity = nf('thermal_conductivity', um.thermal_conductivity) or um.thermal_conductivity
            um.fire_resistance_per_mm = nf('fire_resistance_per_mm', um.fire_resistance_per_mm) or um.fire_resistance_per_mm
            um.hatch_pattern = sf('hatch_pattern', um.hatch_pattern)
            um.description = sf('description', um.description)
            um.lifespan = int(nf('lifespan', um.lifespan) or um.lifespan)
            um.recyclability = sf('recyclability', um.recyclability)
            um.co2_production = nf('co2_production', um.co2_production) or um.co2_production
            um.co2_transport = nf('co2_transport', um.co2_transport) or um.co2_transport
            um.co2_installation = nf('co2_installation', um.co2_installation) or um.co2_installation
            um.co2_end_of_life = nf('co2_end_of_life', um.co2_end_of_life) or um.co2_end_of_life
            um.co2_factor = (um.co2_production or 0) + (um.co2_transport or 0) + (um.co2_installation or 0) + (um.co2_end_of_life or 0)
            # Estonian fields
            um.kvaliteediklass = sf('strength_class', um.kvaliteediklass)
            um.keskkonnaklass = sf('exposure_class', um.keskkonnaklass)
            reinf = fields.get('reinforcement')
            um.reinforcement = None if reinf is None else str(reinf)
            db.session.commit()
            return jsonify({'success': True, 'material': um.to_dict(), 'updated': True, 'shadow_created': False})

        # Else, find baseline: default or public user material
        baseline = DefaultMaterial.query.filter_by(name=original_name).first()
        baseline_type = 'default'
        if not baseline:
            # Try public user material (visible to all)
            baseline_um = UserMaterial.query.filter_by(name=original_name, is_public=True).first()
            if baseline_um:
                baseline = baseline_um
                baseline_type = 'public_user'
        if not baseline:
            # Fallback: use core material as baseline so core-only materials can be shadow-edited
            try:
                core_mat = designer.material_db.get_material(original_name)
            except Exception:
                core_mat = None
            if core_mat:
                baseline = core_mat
                baseline_type = 'core'
            else:
                return jsonify({'success': False, 'error': 'Baseline material not found'}), 404

        # Compare fields to see if there are changes
        def _val(obj, key, default=None):
            try:
                # Core material uses 'material_type'; models use same; keep generic get
                return getattr(obj, key)
            except Exception:
                return default
        def _changed():
            # Compare significant fields
            comparisons = [
                (sf('name', _val(baseline, 'name')), _val(baseline, 'name')),
                (sf('type', _val(baseline, 'material_type')), _val(baseline, 'material_type')),
                (nf('density', _val(baseline, 'density')), _val(baseline, 'density')),
                (nf('thermal_conductivity', _val(baseline, 'thermal_conductivity')), _val(baseline, 'thermal_conductivity')),
                (nf('fire_resistance_per_mm', _val(baseline, 'fire_resistance_per_mm')), _val(baseline, 'fire_resistance_per_mm')),
                (sf('hatch_pattern', _val(baseline, 'hatch_pattern')), _val(baseline, 'hatch_pattern')),
                (sf('description', _val(baseline, 'description') or ''), _val(baseline, 'description') or ''),
                (int(nf('lifespan', _val(baseline, 'lifespan') or 0) or 0), _val(baseline, 'lifespan') or 0),
                (sf('recyclability', _val(baseline, 'recyclability')), _val(baseline, 'recyclability')),
                (nf('co2_production', _val(baseline, 'co2_production')), _val(baseline, 'co2_production')),
                (nf('co2_transport', _val(baseline, 'co2_transport')), _val(baseline, 'co2_transport')),
                (nf('co2_installation', _val(baseline, 'co2_installation')), _val(baseline, 'co2_installation')),
                (nf('co2_end_of_life', _val(baseline, 'co2_end_of_life')), _val(baseline, 'co2_end_of_life')),
                (sf('strength_class', _val(baseline, 'kvaliteediklass')), _val(baseline, 'kvaliteediklass')),
                (sf('exposure_class', _val(baseline, 'keskkonnaklass')), _val(baseline, 'keskkonnaklass')),
            ]
            # reinforcement text vs float tolerant compare
            reinf_in = fields.get('reinforcement')
            reinf_base = _val(baseline, 'reinforcement')
            try:
                rin = None if reinf_in is None else float(reinf_in)
            except Exception:
                rin = None
            try:
                rbase = None if reinf_base is None else float(str(reinf_base).replace('%',''))/ (100.0 if '%' in str(reinf_base) else 1.0)
            except Exception:
                rbase = None
            comparisons.append((rin, rbase))
            for a, b in comparisons:
                if a != b:
                    return True
            return False

        has_changes = _changed()
        if not has_changes:
            return jsonify({'success': True, 'updated': False, 'shadow_created': False, 'message': 'No changes detected'})

        # Create a per-user shadow copy
        name_to_use = sf('name', _val(baseline, 'name'))
        new_um = UserMaterial(
            name=name_to_use,
            material_type=sf('type', _val(baseline, 'material_type')),
            density=nf('density', _val(baseline, 'density')) or 0.0,
            thermal_conductivity=nf('thermal_conductivity', _val(baseline, 'thermal_conductivity')) or 0.0,
            fire_resistance_per_mm=nf('fire_resistance_per_mm', _val(baseline, 'fire_resistance_per_mm')) or 0.0,
            hatch_pattern=sf('hatch_pattern', _val(baseline, 'hatch_pattern') or 'ANSI31'),
            description=sf('description', _val(baseline, 'description') or ''),
            co2_production=nf('co2_production', _val(baseline, 'co2_production') or 0.0) or 0.0,
            co2_transport=nf('co2_transport', _val(baseline, 'co2_transport') or 0.0) or 0.0,
            co2_installation=nf('co2_installation', _val(baseline, 'co2_installation') or 0.0) or 0.0,
            co2_end_of_life=nf('co2_end_of_life', _val(baseline, 'co2_end_of_life') or 0.0) or 0.0,
            recyclability=sf('recyclability', _val(baseline, 'recyclability') or 'Medium'),
            lifespan=int(nf('lifespan', _val(baseline, 'lifespan') or 50) or 50),
            user_session=user_session,
            is_public=False
        )
        new_um.co2_factor = (new_um.co2_production or 0) + (new_um.co2_transport or 0) + (new_um.co2_installation or 0) + (new_um.co2_end_of_life or 0)
        # Estonian fields
        new_um.kvaliteediklass = sf('strength_class', _val(baseline, 'kvaliteediklass'))
        new_um.keskkonnaklass = sf('exposure_class', _val(baseline, 'keskkonnaklass'))
        reinf = fields.get('reinforcement')
        new_um.reinforcement = None if reinf is None else str(reinf)
        db.session.add(new_um)
        db.session.commit()
        return jsonify({'success': True, 'material': new_um.to_dict(), 'updated': False, 'shadow_created': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.errorhandler(404)
def not_found(error):
    return jsonify({
        'success': False,
        'error': 'Endpoint not found'
    }), 404

def generate_estonian_pdf_from_materials(data):
    """Generate Estonian-style PDF from material layers"""
    try:
        from estonian_pdf_generator import EstonianPDFGenerator
        
        element_name = data.get('element_name', 'VS-01').strip()
        area = float(data.get('area', 100))
        layers_data = data.get('layers', [])
        
        # Create construction from material layers
        construction_layers = []
        for layer_data in layers_data:
            material_name = layer_data.get('material_name')
            thickness = float(layer_data.get('thickness', 0))
            position = int(layer_data.get('position', 1))
            assembly_spec = layer_data.get('assembly')
            
            # Get material from database - first try MaterialDatabase, then DefaultMaterial table
            material = _resolve_material(material_name)
            
            if not material:
                return jsonify({'success': False, 'error': f'Material not found: {material_name}'}), 400
            
            from construction_models import MaterialLayer, RepetitiveAssembly
            # Optional repetitive assembly
            assembly = None
            if assembly_spec and isinstance(assembly_spec, dict):
                member_name = assembly_spec.get('member_material_name') or assembly_spec.get('member_material')
                infill_name = assembly_spec.get('infill_material_name') or assembly_spec.get('infill_material')
                try:
                    member_width = float(assembly_spec.get('member_width', 0))
                except Exception:
                    member_width = 0
                try:
                    spacing = float(assembly_spec.get('spacing', 0))
                except Exception:
                    spacing = 0
                member_mat = _resolve_material(member_name) if member_name else None
                if member_mat is None and member_name:
                    # Fallback to DefaultMaterial table
                    try:
                        from database_models import DefaultMaterial as _DM
                        db_member = _DM.query.filter_by(name=member_name).first()
                        if db_member:
                            from material_database import Material as _Mat
                            member_mat = _Mat(
                                name=db_member.name,
                                material_type=db_member.material_type.lower(),
                                density=db_member.density,
                                thermal_conductivity=db_member.thermal_conductivity,
                                fire_resistance_per_mm=db_member.fire_resistance_per_mm,
                                hatch_pattern=db_member.hatch_pattern,
                                co2_factor=db_member.co2_factor,
                                description=db_member.description,
                                co2_production=db_member.co2_production,
                                co2_transport=db_member.co2_transport,
                                co2_installation=db_member.co2_installation,
                                co2_end_of_life=db_member.co2_end_of_life,
                                recyclability=db_member.recyclability,
                                lifespan=db_member.lifespan
                            )
                    except Exception:
                        member_mat = None
                if member_mat is None:
                    member_mat = material
                # Default infill to current layer material if omitted; fallback via DefaultMaterial table
                infill_mat = _resolve_material(infill_name) if infill_name else material
                if infill_mat is None and infill_name:
                    try:
                        from database_models import DefaultMaterial as _DM
                        db_infill = _DM.query.filter_by(name=infill_name).first()
                        if db_infill:
                            from material_database import Material as _Mat
                            infill_mat = _Mat(
                                name=db_infill.name,
                                material_type=db_infill.material_type.lower(),
                                density=db_infill.density,
                                thermal_conductivity=db_infill.thermal_conductivity,
                                fire_resistance_per_mm=db_infill.fire_resistance_per_mm,
                                hatch_pattern=db_infill.hatch_pattern,
                                co2_factor=db_infill.co2_factor,
                                description=db_infill.description,
                                co2_production=db_infill.co2_production,
                                co2_transport=db_infill.co2_transport,
                                co2_installation=db_infill.co2_installation,
                                co2_end_of_life=db_infill.co2_end_of_life,
                                recyclability=db_infill.recyclability,
                                lifespan=db_infill.lifespan
                            )
                    except Exception:
                        infill_mat = None
                if infill_mat is None:
                    infill_mat = material
                if member_mat and member_width > 0 and spacing > 0:
                    rotate90 = bool(assembly_spec.get('rotate90')) if isinstance(assembly_spec, dict) else False
                    assembly = RepetitiveAssembly(
                        member_material=member_mat,
                        member_width=member_width,
                        spacing=spacing,
                        infill_material=infill_mat,
                        rotate90=rotate90
                    )
            layer = MaterialLayer(
                material=material,
                thickness=thickness,
                position=position,
                assembly=assembly,
                ventilated=(layer_data.get('ventilated') if isinstance(layer_data, dict) else None),
                # CRITICAL: carry over per-layer custom description so PDF legend matches preview legend
                custom_description=(layer_data.get('description') if isinstance(layer_data, dict) else None)
            )
            construction_layers.append(layer)
        
        # Create MaterialConstruction
        from construction_models import MaterialConstruction
        material_construction = MaterialConstruction(
            name=element_name,
            layers=construction_layers,
            area=area
        )
        
        # Generate Estonian-style PDF
        pdf_generator = EstonianPDFGenerator()
        buffer = pdf_generator.generate_construction_pdf(material_construction)
        
        return send_file(
            buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f'{element_name}_estonian_construction_report.pdf'
        )
        
    except Exception as e:
        print(f"Error generating Estonian PDF: {str(e)}")
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': f'Failed to generate Estonian PDF: {str(e)}'
        }), 500

@app.route('/api/construction-presets')
def get_construction_presets():
    """Get construction presets/examples for the material constructor"""
    try:
        from database_models import ConstructionExample
        
        # Get default examples from database (using is_default instead of is_public)
        examples = ConstructionExample.query.filter_by(is_default=True).all()
        
        # Session-based overrides for preset U-values
        user_session = get_user_session()
        preset_overrides = session.get('preset_overrides', {}) or {}

        presets = []
        recomputed = False
        for example in examples:
            layers_data = []
            total_thickness = 0
            if example.layers_json:
                try:
                    layers_data = json.loads(example.layers_json)
                    total_thickness = sum(layer.get('thickness', 0) for layer in layers_data)
                except Exception:
                    pass
            # If U missing, compute on-the-fly and persist
            if example.calculated_u_value is None and layers_data:
                try:
                    from material_database import Material as CoreMaterial
                    from construction_models import MaterialLayer, MaterialConstruction, RepetitiveAssembly
                    constructed_layers = []
                    for idx, layer in enumerate(layers_data, start=1):
                        mat_name = layer.get('material_name')
                        if not mat_name:
                            continue
                        db_material = DefaultMaterial.query.filter_by(name=mat_name).first()
                        material_obj = _resolve_material_any(mat_name)
                        if not material_obj and db_material:
                            material_obj = CoreMaterial(
                                name=db_material.name,
                                material_type=db_material.material_type,
                                density=db_material.density,
                                thermal_conductivity=db_material.thermal_conductivity,
                                fire_resistance_per_mm=db_material.fire_resistance_per_mm,
                                hatch_pattern=db_material.hatch_pattern,
                                co2_factor=db_material.co2_factor,
                                description=db_material.description,
                                co2_production=db_material.co2_production,
                                co2_transport=db_material.co2_transport,
                                co2_installation=db_material.co2_installation,
                                co2_end_of_life=db_material.co2_end_of_life,
                                recyclability=db_material.recyclability,
                                lifespan=db_material.lifespan
                            )
                        if not material_obj:
                            continue
                        assembly_spec = layer.get('assembly') if isinstance(layer, dict) else None
                        assembly = None
                        if assembly_spec and isinstance(assembly_spec, dict):
                            member_name = assembly_spec.get('member_material_name')
                            infill_name = assembly_spec.get('infill_material_name')
                            member_mat = _resolve_material_any(member_name) if member_name else None
                            if member_mat is None and member_name:
                                try:
                                    from database_models import DefaultMaterial as _DM
                                    db_member = _DM.query.filter_by(name=member_name).first()
                                    if db_member:
                                        from material_database import Material as _Mat
                                        member_mat = _Mat(
                                            name=db_member.name,
                                            material_type=db_member.material_type,
                                            density=db_member.density,
                                            thermal_conductivity=db_member.thermal_conductivity,
                                            fire_resistance_per_mm=db_member.fire_resistance_per_mm,
                                            hatch_pattern=db_member.hatch_pattern,
                                            co2_factor=db_member.co2_factor,
                                            description=db_member.description,
                                            co2_production=db_member.co2_production,
                                            co2_transport=db_member.co2_transport,
                                            co2_installation=db_member.co2_installation,
                                            co2_end_of_life=db_member.co2_end_of_life,
                                            recyclability=db_member.recyclability,
                                            lifespan=db_member.lifespan
                                        )
                                except Exception:
                                    member_mat = None
                            if member_mat is None:
                                member_mat = material_obj
                            infill_mat = _resolve_material_any(infill_name) if infill_name else material_obj
                            if infill_mat is None and infill_name:
                                try:
                                    from database_models import DefaultMaterial as _DM
                                    db_infill = _DM.query.filter_by(name=infill_name).first()
                                    if db_infill:
                                        from material_database import Material as _Mat
                                        infill_mat = _Mat(
                                            name=db_infill.name,
                                            material_type=db_infill.material_type,
                                            density=db_infill.density,
                                            thermal_conductivity=db_infill.thermal_conductivity,
                                            fire_resistance_per_mm=db_infill.fire_resistance_per_mm,
                                            hatch_pattern=db_infill.hatch_pattern,
                                            co2_factor=db_infill.co2_factor,
                                            description=db_infill.description,
                                            co2_production=db_infill.co2_production,
                                            co2_transport=db_infill.co2_transport,
                                            co2_installation=db_infill.co2_installation,
                                            co2_end_of_life=db_infill.co2_end_of_life,
                                            recyclability=db_infill.recyclability,
                                            lifespan=db_infill.lifespan
                                        )
                                except Exception:
                                    infill_mat = None
                            if infill_mat is None:
                                infill_mat = material_obj
                            try:
                                member_width = float(assembly_spec.get('member_width', 0))
                                spacing = float(assembly_spec.get('spacing', 0))
                            except Exception:
                                member_width = 0
                                spacing = 0
                            rotate90 = bool(assembly_spec.get('rotate90', False)) if isinstance(assembly_spec, dict) else False
                            if member_mat and member_width > 0 and spacing > 0:
                                assembly = RepetitiveAssembly(member_material=member_mat, member_width=member_width, spacing=spacing, infill_material=infill_mat, rotate90=rotate90)
                        constructed_layers.append(MaterialLayer(material=material_obj, thickness=float(layer.get('thickness', 0)), position=idx, assembly=assembly, ventilated=(layer.get('ventilated') if isinstance(layer, dict) else None)))
                    if constructed_layers:
                        mc_tmp = MaterialConstruction(name=example.name, layers=constructed_layers, element_type=example.element_name)
                        example.calculated_u_value = mc_tmp.thermal_transmittance
                        recomputed = True
                except Exception as ucalc_err:
                    print(f"Preset on-the-fly U calc failed for {example.name}: {ucalc_err}")
            # Use session override if present
            override = None
            try:
                override = float(preset_overrides.get(example.name, {}).get('u_value')) if preset_overrides.get(example.name) else None
            except Exception:
                override = None
            base_u = example.calculated_u_value
            if override is not None:
                u_value_display = f"{override:.3f}"
            else:
                u_value_display = f"{base_u:.3f}" if base_u is not None else "N/A"
            presets.append({
                'name': example.name,
                # Keep original human-entered description semantics
                'description': (example.description or ''),
                'marker': example.name,
                'layers': layers_data,
                'total_thickness': total_thickness,
                'u_value': u_value_display,
                'id': example.id,
                'is_user_saved': False
            })
        
        if recomputed:
            try:
                db.session.commit()
            except Exception:
                db.session.rollback()
        # Also include user's saved constructions
        try:
            user_session = get_user_session()
            user_saved = SavedConstruction.query.filter_by(user_session=user_session, is_example=True, is_public_example=False).order_by(SavedConstruction.created_at.desc()).all()
            for sc in user_saved:
                try:
                    layers_data = json.loads(sc.layers_data) if sc.layers_data else []
                except Exception:
                    layers_data = []
                total_thickness = sum(layer.get('thickness', 0) for layer in layers_data) if layers_data else 0
                # Compute U on the fly for saved construction
                u_val_str = 'N/A'
                if layers_data:
                    try:
                        from material_database import Material as CoreMaterial
                        from construction_models import MaterialLayer, MaterialConstruction, RepetitiveAssembly
                        constructed_layers = []
                        for idx, layer in enumerate(layers_data, start=1):
                            mat_name = layer.get('material_name')
                            if not mat_name:
                                continue
                            db_material = DefaultMaterial.query.filter_by(name=mat_name).first()
                            material_obj = designer.material_db.get_material(mat_name)
                            if not material_obj and db_material:
                                material_obj = CoreMaterial(
                                    name=db_material.name,
                                    material_type=db_material.material_type,
                                    density=db_material.density,
                                    thermal_conductivity=db_material.thermal_conductivity,
                                    fire_resistance_per_mm=db_material.fire_resistance_per_mm,
                                    hatch_pattern=db_material.hatch_pattern,
                                    co2_factor=db_material.co2_factor,
                                    description=db_material.description,
                                    co2_production=db_material.co2_production,
                                    co2_transport=db_material.co2_transport,
                                    co2_installation=db_material.co2_installation,
                                    co2_end_of_life=db_material.co2_end_of_life,
                                    recyclability=db_material.recyclability,
                                    lifespan=db_material.lifespan
                                )
                            if not material_obj:
                                continue
                            assembly_spec = layer.get('assembly') if isinstance(layer, dict) else None
                            assembly = None
                            if assembly_spec and isinstance(assembly_spec, dict):
                                member_name = assembly_spec.get('member_material_name')
                                infill_name = assembly_spec.get('infill_material_name')
                                member_mat = _resolve_material_any(member_name) if member_name else None
                                if member_mat is None and member_name:
                                    try:
                                        from database_models import DefaultMaterial as _DM
                                        db_member = _DM.query.filter_by(name=member_name).first()
                                        if db_member:
                                            from material_database import Material as _Mat
                                            member_mat = _Mat(
                                                name=db_member.name,
                                                material_type=db_member.material_type,
                                                density=db_member.density,
                                                thermal_conductivity=db_member.thermal_conductivity,
                                                fire_resistance_per_mm=db_member.fire_resistance_per_mm,
                                                hatch_pattern=db_member.hatch_pattern,
                                                co2_factor=db_member.co2_factor,
                                                description=db_member.description,
                                                co2_production=db_member.co2_production,
                                                co2_transport=db_member.co2_transport,
                                                co2_installation=db_member.co2_installation,
                                                co2_end_of_life=db_member.co2_end_of_life,
                                                recyclability=db_member.recyclability,
                                                lifespan=db_member.lifespan
                                            )
                                    except Exception:
                                        member_mat = None
                                if member_mat is None:
                                    member_mat = material_obj
                                infill_mat = designer.material_db.get_material(infill_name) if infill_name else material_obj
                                if infill_mat is None and infill_name:
                                    try:
                                        from database_models import DefaultMaterial as _DM
                                        db_infill = _DM.query.filter_by(name=infill_name).first()
                                        if db_infill:
                                            from material_database import Material as _Mat
                                            infill_mat = _Mat(
                                                name=db_infill.name,
                                                material_type=db_infill.material_type,
                                                density=db_infill.density,
                                                thermal_conductivity=db_infill.thermal_conductivity,
                                                fire_resistance_per_mm=db_infill.fire_resistance_per_mm,
                                                hatch_pattern=db_infill.hatch_pattern,
                                                co2_factor=db_infill.co2_factor,
                                                description=db_infill.description,
                                                co2_production=db_infill.co2_production,
                                                co2_transport=db_infill.co2_transport,
                                                co2_installation=db_infill.co2_installation,
                                                co2_end_of_life=db_infill.co2_end_of_life,
                                                recyclability=db_infill.recyclability,
                                                lifespan=db_infill.lifespan
                                            )
                                    except Exception:
                                        infill_mat = None
                                if infill_mat is None:
                                    infill_mat = material_obj
                                try:
                                    member_width = float(assembly_spec.get('member_width', 0))
                                    spacing = float(assembly_spec.get('spacing', 0))
                                except Exception:
                                    member_width = 0
                                    spacing = 0
                                if member_mat and member_width > 0 and spacing > 0:
                                    rotate90 = bool(assembly_spec.get('rotate90', False)) if isinstance(assembly_spec, dict) else False
                                    assembly = RepetitiveAssembly(member_material=member_mat, member_width=member_width, spacing=spacing, infill_material=infill_mat, rotate90=rotate90)
                            constructed_layers.append(MaterialLayer(material=material_obj, thickness=float(layer.get('thickness', 0)), position=idx, assembly=assembly, ventilated=(layer.get('ventilated') if isinstance(layer, dict) else None)))
                        if constructed_layers:
                            mc_tmp = MaterialConstruction(name=sc.name, layers=constructed_layers, element_type=sc.element_name)
                            u_val_str = f"{mc_tmp.thermal_transmittance:.3f}"
                            try:
                                legend_text = mc_tmp.generate_layer_description()
                            except Exception:
                                legend_text = sc.description or f"Construction with {len(layers_data)} layers"
                        else:
                            legend_text = sc.description or f"Construction with {len(layers_data)} layers"
                    except Exception:
                        u_val_str = 'N/A'
                        legend_text = sc.description or f"Construction with {len(layers_data)} layers"
                presets.append({
                    'name': sc.name,
                    # Keep original human-entered description semantics
                    'description': (sc.description or ''),
                    'marker': sc.name,
                    'layers': layers_data,
                    'total_thickness': total_thickness,
                    'u_value': u_val_str,
                    'id': sc.id,
                    'is_user_saved': True
                })
            # Also include public "community" examples promoted by admin
            try:
                public_constructions = SavedConstruction.query.filter_by(is_public_example=True).order_by(SavedConstruction.promoted_at.desc()).all()
                for sc in public_constructions:
                    try:
                        layers_data = json.loads(sc.layers_data) if sc.layers_data else []
                    except Exception:
                        layers_data = []
                    total_thickness = sum(layer.get('thickness', 0) for layer in layers_data) if layers_data else 0
                    u_val_str = 'N/A'
                    if layers_data:
                        try:
                            from construction_models import MaterialLayer, MaterialConstruction, RepetitiveAssembly
                            constructed_layers = []
                            for idx, layer in enumerate(layers_data, start=1):
                                mat_name = layer.get('material_name')
                                if not mat_name:
                                    continue
                                material_obj = _resolve_material_any(mat_name)
                                if not material_obj:
                                    continue
                                assembly_spec = layer.get('assembly') if isinstance(layer, dict) else None
                                assembly = None
                                if assembly_spec and isinstance(assembly_spec, dict):
                                    member_name = assembly_spec.get('member_material_name')
                                    infill_name = assembly_spec.get('infill_material_name')
                                    member_mat = _resolve_material_any(member_name) if member_name else None
                                    if member_mat is None:
                                        member_mat = material_obj
                                    infill_mat = _resolve_material_any(infill_name) if infill_name else material_obj
                                    if infill_mat is None:
                                        infill_mat = material_obj
                                    try:
                                        member_width = float(assembly_spec.get('member_width', 0))
                                        spacing = float(assembly_spec.get('spacing', 0))
                                    except Exception:
                                        member_width = 0
                                        spacing = 0
                                    if member_mat and member_width > 0 and spacing > 0:
                                        rotate90 = bool(assembly_spec.get('rotate90', False)) if isinstance(assembly_spec, dict) else False
                                        assembly = RepetitiveAssembly(member_material=member_mat, member_width=member_width, spacing=spacing, infill_material=infill_mat, rotate90=rotate90)
                                constructed_layers.append(MaterialLayer(material=material_obj, thickness=float(layer.get('thickness', 0)), position=idx, assembly=assembly, ventilated=(layer.get('ventilated') if isinstance(layer, dict) else None)))
                            if constructed_layers:
                                mc_tmp = MaterialConstruction(name=sc.name, layers=constructed_layers, element_type=sc.element_name)
                                u_val_str = f"{mc_tmp.thermal_transmittance:.3f}"
                                try:
                                    legend_text = mc_tmp.generate_layer_description()
                                except Exception:
                                    legend_text = sc.description or f"Construction with {len(layers_data)} layers"
                            else:
                                legend_text = sc.description or f"Construction with {len(layers_data)} layers"
                        except Exception:
                            u_val_str = 'N/A'
                            legend_text = sc.description or f"Construction with {len(layers_data)} layers"
                    presets.append({
                        'name': sc.name,
                        # Keep original human-entered description semantics
                        'description': (sc.description or ''),
                        'marker': sc.name,
                        'layers': layers_data,
                        'total_thickness': total_thickness,
                        'u_value': u_val_str,
                        'id': sc.id,
                        'is_user_saved': False
                    })
            except Exception as _pe:
                print(f"Warning loading public community examples into presets: {_pe}")
        except Exception as _e:
            print(f"Warning loading saved constructions into presets: {_e}")

        return jsonify({
            'success': True,
            'presets': presets
        })
        
    except Exception as e:
        print(f"Error loading construction presets: {str(e)}")
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# New minimal APIs for restructured UI
@app.route('/api/construction-defaults', methods=['GET'])
def api_construction_defaults():
    try:
        items = []
        for ex in ConstructionExample.query.filter_by(is_default=True).all():
            # compute lightweight stats
            layers_spec = []
            try:
                layers_spec = json.loads(ex.layers_json) if ex.layers_json else []
            except Exception:
                layers_spec = []
            total_thickness = sum((float(l.get('thickness', 0)) if isinstance(l, dict) else 0) for l in layers_spec) if layers_spec else 0
            layers_count = len(layers_spec) if layers_spec else 0
            items.append({
                'id': ex.id,
                'name': ex.name,
                'element_type': ex.element_name,
                # Keep original human-entered description semantics for listings
                'description': (ex.description or ''),
                'u_value': ex.calculated_u_value,
                'total_thickness': total_thickness,
                'layers_count': layers_count,
                'has_preview': True if ex.preview_svg else False,
                'preview_url': f"/api/construction/{ex.id}/preview.svg"
            })
        return jsonify({'success': True, 'defaults': items})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/construction/<int:example_id>/preview.svg', methods=['GET'])
def api_construction_preview(example_id):
    try:
        ex = ConstructionExample.query.get_or_404(example_id)
        # Always consider layers to decide whether to regenerate (to ensure studs appear)
        layers_spec = []
        try:
            layers_spec = json.loads(ex.layers_json) if ex.layers_json else []
        except Exception:
            layers_spec = []
        # Detect if any layer has a repetitive assembly
        has_assembly = any(isinstance(l, dict) and isinstance(l.get('assembly'), dict) for l in (layers_spec or []))
        if ex.preview_svg and not has_assembly:
            # Safe to return stored preview if no assemblies are present
            return Response(ex.preview_svg, mimetype='image/svg+xml')
        # Build MC and (re)generate preview to include studs correctly
        mc = _build_mc_for_layers(ex.name, ex.element_name or 'wall', layers_spec)
        if not mc:
            return Response('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="50"></svg>', mimetype='image/svg+xml')
        svg_str = svg_gen.generate_svg_from_material_construction(mc)
        # Cache regenerated preview if assemblies are present to avoid stale images
        try:
            if has_assembly:
                ex.preview_svg = svg_str
                db.session.commit()
        except Exception:
            db.session.rollback()
        return Response(svg_str, mimetype='image/svg+xml')
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/projects', methods=['GET', 'POST'])
def api_projects():
    try:
        user_id = get_user_session()
        if request.method == 'POST':
            data = request.get_json() or {}
            name = (data.get('name') or '').strip()
            if not name:
                return jsonify({'success': False, 'error': 'Project name required'}), 400
            p = Project(name=name, user_session=user_id)
            db.session.add(p)
            db.session.commit()
            return jsonify({'success': True, 'project': p.to_dict()})
        # GET
        # Sort projects by name ascending for a predictable UX
        try:
            projects = Project.query.filter_by(user_session=user_id).order_by(Project.name.asc()).all()
        except Exception:
            # Fallback to created_at if name ordering fails
            projects = Project.query.filter_by(user_session=user_id).order_by(Project.created_at.desc()).all()
        return jsonify({'success': True, 'projects': [p.to_dict() for p in projects]})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/my-library', methods=['GET'])
def api_my_library():
    try:
        user_id = get_user_session()
        # Return projects with their constructions (IDs and names only)
        # Sort projects by name for consistent display
        try:
            projects = Project.query.filter_by(user_session=user_id).order_by(Project.name.asc()).all()
        except Exception:
            projects = Project.query.filter_by(user_session=user_id).all()
        out = []
        for p in projects:
            # Sort constructions by marker (name)
            try:
                items = SavedConstruction.query.filter_by(user_session=user_id, project_id=p.id).order_by(SavedConstruction.name.asc()).all()
            except Exception:
                items = SavedConstruction.query.filter_by(user_session=user_id, project_id=p.id).order_by(SavedConstruction.created_at.desc()).all()
            out.append({
                'project': p.to_dict(),
                'constructions': [
                    {
                        'id': s.id,
                        'name': s.name,
                        'description': s.description,
                        'has_preview': True if s.preview_svg else False
                    } for s in items
                ]
            })
        return jsonify({'success': True, 'library': out})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/project/<int:project_id>/constructions', methods=['GET'])
def api_project_constructions(project_id: int):
    """List saved constructions for a given project belonging to current session."""
    try:
        user_id = get_user_session()
        # Verify ownership
        proj = Project.query.filter_by(id=project_id, user_session=user_id).first()
        if not proj:
            return jsonify({'success': False, 'error': 'Project not found'}), 404
        # Sort by marker (name) to make lists predictable
        try:
            rows = SavedConstruction.query.filter_by(user_session=user_id, project_id=project_id).order_by(SavedConstruction.name.asc()).all()
        except Exception:
            rows = SavedConstruction.query.filter_by(user_session=user_id, project_id=project_id).order_by(SavedConstruction.created_at.desc()).all()
        items = []
        for sc in rows:
            # Try to compute U-value cheaply if layers available
            u_val = None
            total_thickness = 0
            layers_count = 0
            legend_text = None
            try:
                layers = json.loads(sc.layers_data) if sc.layers_data else []
                layers_count = len(layers) if layers else 0
                total_thickness = sum((float(l.get('thickness', 0)) if isinstance(l, dict) else 0) for l in layers) if layers else 0
                mc_tmp = _build_mc_for_layers(sc.name, sc.element_name or 'wall', layers)
                if mc_tmp:
                    u_val = float(mc_tmp.thermal_transmittance)
                    try:
                        legend_text = mc_tmp.generate_layer_description()
                    except Exception:
                        legend_text = sc.description or ''
            except Exception:
                u_val = None
                legend_text = sc.description or ''
            items.append({
                'id': sc.id,
                'name': sc.name,
                # Keep original human-entered description semantics for listings
                'description': (sc.description or ''),
                'u_value': u_val,
                'total_thickness': total_thickness,
                'layers_count': layers_count,
                'has_preview': True if sc.preview_svg else False,
                'preview_url': f"/api/saved-construction/{sc.id}/preview.svg"
            })
        return jsonify({'success': True, 'constructions': items, 'project': proj.to_dict()})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/project/<int:project_id>', methods=['DELETE'])
def api_delete_project(project_id: int):
    """Delete a project and all its saved constructions for the current session."""
    try:
        user_id = get_user_session()
        proj = Project.query.filter_by(id=project_id, user_session=user_id).first()
        if not proj:
            return jsonify({'success': False, 'error': 'Project not found'}), 404
        # Delete saved constructions under this project for the user
        try:
            SavedConstruction.query.filter_by(user_session=user_id, project_id=project_id).delete(synchronize_session=False)
        except Exception:
            pass
        db.session.delete(proj)
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/save-construction', methods=['POST'])
def api_save_construction_material_based():
    """Save a material-based construction to user space; not default by itself."""
    try:
        data = request.get_json() or {}
        name = (data.get('name') or '').strip()
        desc = (data.get('description') or '').strip()
        element_type = (data.get('element_type') or 'wall').strip()
        layers = data.get('layers') or []
        project_id = data.get('project_id')
        save_mode = (data.get('save_mode') or '').strip().lower()  # 'copy' | 'update' | ''
        saved_id = data.get('saved_id')
        if not name or not layers:
            return jsonify({'success': False, 'error': 'name and layers are required'}), 400
        user_id = get_user_session()
        # Upsert by (user_session, project_id, name)
        proj_id_int = int(project_id) if project_id is not None else None
        # Name conflict finder in this project
        conflict = SavedConstruction.query.filter_by(user_session=user_id, name=name, project_id=proj_id_int).first()

        # If explicit save_mode provided, follow stricter rules
        if save_mode == 'copy':
            if conflict:
                return jsonify({'success': False, 'error': 'Marker already in use in this project'}), 409
            sc = SavedConstruction(
                name=name,
                description=desc,
                element_name=element_type,
                layers_data=json.dumps(layers),
                user_session=user_id,
                is_example=True,
                is_public_example=False,
                project_id=proj_id_int
            )
            db.session.add(sc)
        elif save_mode == 'update':
            # Must target an existing record by id
            if not saved_id:
                return jsonify({'success': False, 'error': 'saved_id required for update'}), 400
            target = SavedConstruction.query.filter_by(id=int(saved_id), user_session=user_id).first()
            if not target:
                return jsonify({'success': False, 'error': 'Target not found'}), 404
            # Prevent accidental overwrite of a different record when renaming
            if name != target.name and conflict and conflict.id != target.id:
                return jsonify({'success': False, 'error': 'Marker already in use in this project'}), 409
            target.name = name
            target.description = desc or target.description or ''
            target.element_name = element_type
            target.layers_data = json.dumps(layers)
            target.project_id = proj_id_int
            sc = target
        else:
            # Backward-compatible behavior: upsert by (user, project, name)
            if conflict:
                conflict.description = desc or conflict.description or ''
                conflict.element_name = element_type
                conflict.layers_data = json.dumps(layers)
                sc = conflict
            else:
                sc = SavedConstruction(
                    name=name,
                    description=desc,
                    element_name=element_type,
                    layers_data=json.dumps(layers),
                    user_session=user_id,
                    is_example=True,
                    is_public_example=False,
                    project_id=proj_id_int
                )
                db.session.add(sc)
        # Compute U and preview on save (optional, not critical)
        mc = _build_mc_for_layers(name, element_type, layers)
        if mc:
            try:
                sc.preview_svg = svg_gen.generate_svg_from_material_construction(mc)
            except Exception:
                pass
        db.session.commit()
        # Return computed U if available
        u_val = mc.thermal_transmittance if mc else None
        return jsonify({'success': True, 'id': sc.id, 'name': sc.name, 'u_value': u_val})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/saved-construction/<int:saved_id>', methods=['GET'])
def api_get_saved_construction(saved_id: int):
    """Return saved construction details and layers for current session."""
    try:
        user_id = get_user_session()
        sc = SavedConstruction.query.filter_by(id=saved_id, user_session=user_id).first()
        if not sc:
            return jsonify({'success': False, 'error': 'Not found'}), 404
        layers = []
        try:
            layers = json.loads(sc.layers_data) if sc.layers_data else []
        except Exception:
            layers = []
        # Compute U optionally
        u_val = None
        legend_text = sc.description or ''
        mc_tmp = _build_mc_for_layers(sc.name, sc.element_name or 'wall', layers)
        if mc_tmp:
            try:
                u_val = float(mc_tmp.thermal_transmittance)
            except Exception:
                u_val = None
            try:
                legend_text = mc_tmp.generate_layer_description()
            except Exception:
                legend_text = sc.description or ''
        # Keep original human-entered description semantics in 'description'; legend is computed separately when needed client-side
        return jsonify({'success': True, 'id': sc.id, 'name': sc.name, 'description': (sc.description or ''), 'element_type': sc.element_name, 'layers': layers, 'u_value': u_val, 'project_id': sc.project_id})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/saved-construction/<int:saved_id>', methods=['DELETE'])
def api_delete_saved_construction(saved_id: int):
    """Delete a saved construction owned by current session."""
    try:
        user_id = get_user_session()
        sc = SavedConstruction.query.filter_by(id=saved_id, user_session=user_id).first()
        if not sc:
            return jsonify({'success': False, 'error': 'Not found'}), 404
        db.session.delete(sc)
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/marker-available')
def api_marker_available():
    """Check if a marker (name) is available within a project for the current session.
    Query params: project_id (int), name (str)
    Returns: { success: true, available: bool }
    """
    try:
        user_id = get_user_session()
        project_id = request.args.get('project_id', type=int)
        name = (request.args.get('name') or '').strip()
        if not project_id or not name:
            return jsonify({'success': False, 'error': 'project_id and name required'}), 400
        existing = SavedConstruction.query.filter_by(user_session=user_id, project_id=project_id, name=name).first()
        return jsonify({'success': True, 'available': existing is None})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/saved-construction/<int:saved_id>/preview.svg', methods=['GET'])
def api_saved_construction_preview(saved_id: int):
    """Return SVG preview for a saved construction, generating from layers if necessary."""
    try:
        user_id = get_user_session()
        sc = SavedConstruction.query.filter_by(id=saved_id, user_session=user_id).first()
        if not sc:
            return jsonify({'success': False, 'error': 'Not found'}), 404
        if sc.preview_svg:
            return Response(sc.preview_svg, mimetype='image/svg+xml')
        layers = []
        try:
            layers = json.loads(sc.layers_data) if sc.layers_data else []
        except Exception:
            layers = []
        mc = _build_mc_for_layers(sc.name, sc.element_name or 'wall', layers)
        if not mc:
            return Response('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="50"></svg>', mimetype='image/svg+xml')
        svg_str = svg_gen.generate_svg_from_material_construction(mc)
        return Response(svg_str, mimetype='image/svg+xml')
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/admin/promote-to-default/<int:saved_id>', methods=['POST'])
def admin_promote_saved_to_default(saved_id):
    """Promote a SavedConstruction into ConstructionExample as default, allowing rename/marker edits.
    Optional JSON body: { name?: str, element_name?: str, description?: str, element_type?: str }
    If a default example with the same name exists, it will be updated in place instead of creating a duplicate.
    """
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        sc = SavedConstruction.query.get_or_404(saved_id)
        body = request.get_json() or {}
        new_name = (body.get('name') or sc.name or '').strip()
        # element_name is used as a marker code in UI
        new_element = (body.get('element_name') or sc.element_name or '').strip()
        # element_type drives U-value calc behavior (e.g., wall vs roof)
        element_type = (body.get('element_type') or 'wall').strip()
        new_desc = (body.get('description') or sc.description or '').strip()
        force_update = bool(body.get('force') or False)
        lock_on_promote = True if body.get('lock') is None else bool(body.get('lock'))

        # Parse layers from saved construction
        try:
            layers = json.loads(sc.layers_data) if sc.layers_data else []
        except Exception:
            layers = []

        # Upsert ConstructionExample by name to avoid duplicates
        ex = ConstructionExample.query.filter_by(name=new_name).first()
        if ex and getattr(ex, 'locked', False) and not force_update:
            # Respect lock: do not overwrite an existing locked default
            return jsonify({'success': False, 'error': 'Target default is locked; use force=true to override'}), 409
        if ex:
            ex.description = new_desc
            ex.element_name = new_element
            ex.is_default = True
            ex.layers_json = json.dumps(layers)
            ex.calculated_u_value = None  # will be recalculated below
        else:
            ex = ConstructionExample(
                name=new_name,
                description=new_desc,
                element_name=new_element,
                is_default=True,
                layers_json=json.dumps(layers),
                calculated_u_value=None
            )
            db.session.add(ex)

        # Generate U-value and preview if possible
        mc = _build_mc_for_layers(ex.name, element_type or 'wall', layers)
        if mc:
            try:
                ex.calculated_u_value = mc.thermal_transmittance
                ex.preview_svg = svg_gen.generate_svg_from_material_construction(mc)
            except Exception:
                pass

        # Apply lock preference
        try:
            if lock_on_promote:
                ex.locked = True
            ex.updated_at = datetime.utcnow()
        except Exception:
            pass
        db.session.commit()
        return jsonify({'success': True, 'message': f'Promoted "{ex.name}" to defaults', 'example_id': ex.id})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/preset-override', methods=['POST'])
def set_preset_override():
    """Set a session-based override for a default preset's precalculated U-value.
    Payload: { name: str, u_value: float }
    """
    try:
        data = request.get_json() or {}
        name = (data.get('name') or '').strip()
        u_value = data.get('u_value')
        if not name or u_value is None:
            return jsonify({'success': False, 'error': 'name and u_value are required'}), 400
        # Ensure this name exists as a default preset
        from database_models import ConstructionExample
        example = ConstructionExample.query.filter_by(name=name, is_default=True).first()
        if not example:
            return jsonify({'success': False, 'error': 'Preset not found'}), 404
        # Store in session overrides
        overrides = session.get('preset_overrides', {}) or {}
        overrides[name] = {'u_value': float(u_value), 'at': datetime.utcnow().isoformat()}
        session['preset_overrides'] = overrides
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/debug/material-class-report')
def debug_material_class_report():
    """Report which materials are missing strength/exposure/reinforcement and what will be defined.
    Scans core materials, default overrides, and user materials (public + current session).
    """
    try:
        user_session = get_user_session()
        import re as _re
        def _try_float_local(v):
            try:
                if v is None:
                    return None
                if isinstance(v, (int, float)):
                    return float(v)
                s = str(v).strip()
                if s.endswith('%'):
                    return float(s[:-1].strip())/100.0
                return float(s)
            except Exception:
                return None
        def _infer(name, mtype):
            nm = (name or '').strip().lower()
            mtype = (mtype or '').lower()
            strength = None
            exposure = None
            reinf = None
            if mtype == 'concrete':
                m = _re.search(r"c\s*([0-9]{2})\s*[/ ]\s*([0-9]{2})", nm)
                if m:
                    strength = f"C{m.group(1)}/{m.group(2)}"
                if 'armeerimata' in nm:
                    reinf = 0.0
                else:
                    m2 = _re.search(r"armeer(?:itud)?\s*([0-9]+)\s*%", nm)
                    if m2:
                        reinf = float(m2.group(1))/100.0
                exposure = 'XC1'
            elif mtype == 'steel':
                strength = 'S355'
                exposure = 'C3'
            elif mtype == 'timber':
                if 'clt' in nm:
                    strength = 'CLT'
                elif 'glt' in nm or 'glulam' in nm:
                    strength = 'GLT'
                elif 'lvl' in nm:
                    strength = 'LVL'
                else:
                    strength = 'C24'
            return strength, exposure, reinf
        report = []
        # Core materials
        for key, mat in designer.material_db.materials.items():
            s, e, r = _infer(mat.name, mat.material_type)
            report.append({
                'name': mat.name,
                'type': mat.material_type,
                'source': 'core',
                'existing': {'strength_class': None, 'exposure_class': None, 'reinforcement': None},
                'defined': {'strength_class': s, 'exposure_class': e, 'reinforcement': r},
                'missing': {'strength_class': True, 'exposure_class': True if mat.material_type.lower()=='concrete' else False, 'reinforcement': True if mat.material_type.lower()=='concrete' else False},
                'action': 'inferred'
            })
        # Default materials
        for dm in DefaultMaterial.query.all():
            s, e, r = _infer(dm.name, dm.material_type)
            existing_s = getattr(dm, 'kvaliteediklass', None)
            existing_e = getattr(dm, 'keskkonnaklass', None)
            existing_r = _try_float_local(getattr(dm, 'reinforcement', None))
            report.append({
                'name': dm.name,
                'type': dm.material_type,
                'source': 'default',
                'existing': {'strength_class': existing_s, 'exposure_class': existing_e, 'reinforcement': existing_r},
                'defined': {'strength_class': existing_s or s, 'exposure_class': existing_e or e, 'reinforcement': (existing_r if existing_r is not None else r)},
                'missing': {'strength_class': existing_s is None, 'exposure_class': existing_e is None and dm.material_type.lower()=='concrete', 'reinforcement': existing_r is None and dm.material_type.lower()=='concrete'},
                'action': 'inferred' if (existing_s is None or (dm.material_type.lower()=='concrete' and (existing_e is None or existing_r is None))) else 'kept'
            })
        # User materials (public + owned)
        user_mats = UserMaterial.query.filter((UserMaterial.is_public==True) | (UserMaterial.user_session==user_session)).all()
        for um in user_mats:
            s, e, r = _infer(um.name, um.material_type)
            existing_s = getattr(um, 'kvaliteediklass', None)
            existing_e = getattr(um, 'keskkonnaklass', None)
            existing_r = _try_float_local(getattr(um, 'reinforcement', None))
            report.append({
                'name': um.name,
                'type': um.material_type,
                'source': 'user-public' if um.is_public else 'user-owned',
                'existing': {'strength_class': existing_s, 'exposure_class': existing_e, 'reinforcement': existing_r},
                'defined': {'strength_class': existing_s or s, 'exposure_class': existing_e or e, 'reinforcement': (existing_r if existing_r is not None else r)},
                'missing': {'strength_class': existing_s is None, 'exposure_class': existing_e is None and um.material_type.lower()=='concrete', 'reinforcement': existing_r is None and um.material_type.lower()=='concrete'},
                'action': 'inferred' if (existing_s is None or (um.material_type.lower()=='concrete' and (existing_e is None or existing_r is None))) else 'kept'
            })
        # Sort by type then name
        report.sort(key=lambda x: (x['type'], x['name']))
        return jsonify({'success': True, 'report': report})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/admin/import-default-construction', methods=['POST'])
def admin_import_default_construction():
    """Admin: Import a default construction (upsert) with material name mapping.
    Payload accepts either { constructions: [ ... ] } or a single { marker, name, element_type, layers } object under key 'construction'.
    Optionally, payload may include { materials: [ ... ] } to create/update DefaultMaterial entries referenced by layers.
    Behavior:
    - Maps Estonian/material names to canonical names already present in core or DefaultMaterial DB.
    - Upserts ConstructionExample by marker (stored in name) to avoid duplicates.
    - Persists layers_json, computes U-value and preview.
    """
    if not is_admin():
        return jsonify({'error': 'Unauthorized'}), 403
    try:
        # Be tolerant of clients that don't set content-type or send raw JSON strings
        data = request.get_json(silent=True) or {}
        if not data and request.data:
            try:
                data = json.loads(request.data.decode('utf-8', errors='ignore'))
            except Exception:
                data = {}
        # Accept either {constructions: [...]} or {construction: {...}} or the object itself
        candidates = []
        if isinstance(data.get('constructions'), list):
            candidates = data['constructions']
        elif isinstance(data.get('construction'), dict):
            candidates = [data['construction']]
        else:
            # If payload is a single construction, try to treat the whole body as the object
            if all(k in data for k in ('marker', 'layers')):
                candidates = [data]
        if not candidates:
            return jsonify({'success': False, 'error': 'No constructions provided'}), 400

        # Optional: create/update default materials provided in payload before importing constructions
        mats = data.get('materials')
        global_force = bool(data.get('force') or False)
        if isinstance(mats, list) and mats:
            created = 0
            updated = 0
            for m in mats:
                try:
                    nm = (m.get('name') or '').strip()
                    if not nm:
                        continue
                    dm = DefaultMaterial.query.filter_by(name=nm).first()
                    if dm is None:
                        # Create new default material with provided fields
                        dm = DefaultMaterial(
                            name=nm,
                            material_type=m.get('material_type') or 'other',
                            density=float(m.get('density')) if m.get('density') is not None else 0.0,
                            thermal_conductivity=float(m.get('thermal_conductivity')) if m.get('thermal_conductivity') is not None else 0.2,
                            fire_resistance_per_mm=float(m.get('fire_resistance_per_mm')) if m.get('fire_resistance_per_mm') is not None else 0.0,
                            hatch_pattern=m.get('hatch_pattern') or 'ANSI31',
                            description=m.get('description') or '',
                            # Extended fields (optional)
                            kvaliteediklass=m.get('kvaliteediklass'),
                            keskkonnaklass=m.get('keskkonnaklass'),
                            reinforcement=m.get('reinforcement'),
                            example_product=m.get('example_product'),
                            sd_value=float(m.get('sd_value')) if m.get('sd_value') is not None else None,
                            co2_factor=float(m.get('co2_factor')) if m.get('co2_factor') is not None else 0.0,
                            co2_production=float(m.get('co2_production')) if m.get('co2_production') is not None else 0.0,
                            co2_transport=float(m.get('co2_transport')) if m.get('co2_transport') is not None else 0.0,
                            co2_installation=float(m.get('co2_installation')) if m.get('co2_installation') is not None else 0.0,
                            co2_end_of_life=float(m.get('co2_end_of_life')) if m.get('co2_end_of_life') is not None else 0.0,
                            recyclability=m.get('recyclability') or 'Medium',
                            lifespan=int(m.get('lifespan')) if m.get('lifespan') is not None else 50
                        )
                        db.session.add(dm)
                        created += 1
                    elif global_force:
                        # Update existing material with provided fields if force=true
                        dm.material_type = m.get('material_type') or dm.material_type
                        dm.density = float(m.get('density')) if m.get('density') is not None else dm.density
                        dm.thermal_conductivity = float(m.get('thermal_conductivity')) if m.get('thermal_conductivity') is not None else dm.thermal_conductivity
                        dm.fire_resistance_per_mm = float(m.get('fire_resistance_per_mm')) if m.get('fire_resistance_per_mm') is not None else dm.fire_resistance_per_mm
                        dm.hatch_pattern = m.get('hatch_pattern') or dm.hatch_pattern
                        dm.description = m.get('description') or dm.description
                        # Extended
                        if m.get('kvaliteediklass') is not None:
                            dm.kvaliteediklass = m.get('kvaliteediklass')
                        if m.get('keskkonnaklass') is not None:
                            dm.keskkonnaklass = m.get('keskkonnaklass')
                        if m.get('reinforcement') is not None:
                            dm.reinforcement = m.get('reinforcement')
                        if m.get('example_product') is not None:
                            dm.example_product = m.get('example_product')
                        if m.get('sd_value') is not None:
                            try:
                                dm.sd_value = float(m.get('sd_value'))
                            except Exception:
                                pass
                        if m.get('co2_factor') is not None:
                            dm.co2_factor = float(m.get('co2_factor'))
                        if m.get('co2_production') is not None:
                            dm.co2_production = float(m.get('co2_production'))
                        if m.get('co2_transport') is not None:
                            dm.co2_transport = float(m.get('co2_transport'))
                        if m.get('co2_installation') is not None:
                            dm.co2_installation = float(m.get('co2_installation'))
                        if m.get('co2_end_of_life') is not None:
                            dm.co2_end_of_life = float(m.get('co2_end_of_life'))
                        if m.get('recyclability') is not None:
                            dm.recyclability = m.get('recyclability')
                        if m.get('lifespan') is not None:
                            try:
                                dm.lifespan = int(m.get('lifespan'))
                            except Exception:
                                pass
                        dm.updated_at = datetime.utcnow()
                        updated += 1
                except Exception as _mat_err:
                    print(f"Material import skipped for {m.get('name')}: {_mat_err}")
            if created or updated:
                try:
                    db.session.commit()
                except Exception as _matc:
                    db.session.rollback()
                    print(f"Error committing imported materials: {_matc}")

        imported = []

        # Local mapping helper: returns a canonical name or original if already resolved
        def map_name(n: str) -> str:
            if not n:
                return n
            nm = (n or '').strip()
            mapping = {
                # Gypsum boards
                'kipsplaat 12.5 mm': 'Kipsplaat (12.5mm)',
                'kipsplaat 12,5 mm': 'Kipsplaat (12.5mm)',
                # Mineral wool variants
                'mineraalvill isover acoustic 70 mm': 'Mineral wool insulation',
                'mineraalvill 200 mm (karkassi vahele)': 'Mineral wool insulation',
                'mineraalvill 50 mm (roovi vahel)': 'Mineral wool insulation',
                # Membranes
                'aurutõke pe-kile sd≥100 m': 'PE aurutõke 0.2mm',
                'aurutõke': 'PE aurutõke 0.2mm',
                'tuuletõkke kipsplaat või kangas': 'windproof membrane',
                'tuuletõke': 'windproof membrane',
                # Timber members / battens
                'c24 puit': 'Timber C24 structural',
                'puitroov 45×45 mm': 'Alusroov',
                'puitroov 45x45 mm': 'Alusroov',
                'roov 28×70 mm': 'Alusroov',
                'roov 28x70 mm': 'Alusroov',
                # Composite finish
                'larson fr komposiitplaat 4 mm': 'Composite viimistlusplaat 4mm',
                'komposiitplaat 4 mm': 'Composite viimistlusplaat 4mm'
            }
            key = nm.lower()
            if key in mapping:
                return mapping[key]
            # Try robust resolver; if found, keep original
            if _resolve_material_any(nm):
                return nm
            # Fallback: legacy normalization (e.g., maps kipsplaat -> gypsum board etc.)
            alias = _normalize_legacy_material_name(nm)
            return alias or nm

        from database_models import ConstructionExample

        for c in candidates:
            marker = (c.get('marker') or '').strip() or (c.get('name') or '').strip() or 'UNNAMED'
            human_name = (c.get('name') or marker).strip()
            element_type = (c.get('element_type') or 'wall').strip()
            force_update = bool(c.get('force') or data.get('force') or False)
            layers_in = c.get('layers') or []
            # Build a mapped layers list compatible with our engine
            mapped_layers = []
            for i, lyr in enumerate(layers_in, start=1):
                if not isinstance(lyr, dict):
                    continue
                pos = int(lyr.get('position', i))
                thk = float(lyr.get('thickness', 0) or 0)
                desc = lyr.get('description')
                mat = map_name(lyr.get('material_name'))
                assembly = lyr.get('assembly') if isinstance(lyr.get('assembly'), dict) else None

                # Special handling: ventilated cavities and battened layers
                # - For items recognized as pure battens (Roov/Alusroov) with specified thickness, model as air cavity + assembly
                #   Layers 8-9 in provided spec fit this pattern
                base_is_batten = (mat in ('Alusroov',))
                assembly_out = None
                if assembly:
                    # Map member/infill names
                    m_member = map_name(assembly.get('member_material_name')) if assembly.get('member_material_name') else None
                    m_infill = map_name(assembly.get('infill_material_name')) if assembly.get('infill_material_name') else None
                    try:
                        m_w = float(assembly.get('member_width', 0) or 0)
                    except Exception:
                        m_w = 0.0
                    try:
                        m_s = float(assembly.get('spacing', 0) or 0)
                    except Exception:
                        m_s = 0.0
                    rot = bool(assembly.get('rotate90', False))
                    assembly_out = {
                        'member_material_name': m_member or 'Alusroov',
                        'infill_material_name': m_infill or mat,
                        'member_width': m_w,
                        'spacing': m_s,
                        'rotate90': rot
                    }
                # Convert obvious batten layers to air cavity base for correct thermal model/visuals
                if base_is_batten:
                    base_mat = 'air cavity'
                else:
                    base_mat = mat

                mapped_layers.append({
                    'position': pos,
                    'material_name': base_mat,
                    'thickness': thk,
                    'description': desc,
                    **({'assembly': assembly_out} if assembly_out else {})
                })

            # Upsert by marker as display name (keep consistency with defaults list)
            ex = ConstructionExample.query.filter_by(name=marker, is_default=True).first()
            if ex and getattr(ex, 'locked', False) and not force_update:
                # Respect lock: skip updating this example
                imported.append({'name': ex.name, 'skipped_locked': True})
            else:
                if not ex:
                    ex = ConstructionExample(name=marker, description=human_name, element_name=element_type, is_default=True)
                    db.session.add(ex)
                else:
                    ex.description = human_name
                    ex.element_name = element_type
                    ex.is_default = True
                ex.layers_json = json.dumps(mapped_layers)
                # Compute U-value and preview
                mc = _build_mc_for_layers(ex.name, element_type, mapped_layers)
                if mc:
                    try:
                        ex.calculated_u_value = float(mc.thermal_transmittance)
                        ex.preview_svg = svg_gen.generate_svg_from_material_construction(mc)
                    except Exception:
                        ex.calculated_u_value = None
                # Stamp update time for auditing
                try:
                    ex.updated_at = datetime.utcnow()
                except Exception:
                    pass
                imported.append({'name': ex.name})

        db.session.commit()
        return jsonify({'success': True, 'imported': imported})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/load-preset', methods=['POST'])
def load_construction_preset():
    """Load a specific construction preset by name from defaults, user examples, or session-saved items."""
    try:
        data = request.get_json() or {}
        preset_name = (data.get('preset_name') or '').strip()

        if not preset_name:
            return jsonify({'success': False, 'error': 'Preset name is required'}), 400

        from database_models import ConstructionExample, SavedConstruction, DefaultMaterial as _DM
        from material_database import Material as CoreMaterial
        from construction_models import MaterialLayer, MaterialConstruction, RepetitiveAssembly

        def build_layers(layers_spec):
            constructed = []
            for idx, layer in enumerate(layers_spec or [], start=1):
                mat_name = layer.get('material_name') if isinstance(layer, dict) else None
                if not mat_name:
                    continue
                db_material = _DM.query.filter_by(name=mat_name).first()
                material_obj = _resolve_material_any(mat_name)
                if not material_obj and db_material:
                    material_obj = CoreMaterial(
                        name=db_material.name,
                        material_type=db_material.material_type,
                        density=db_material.density,
                        thermal_conductivity=db_material.thermal_conductivity,
                        fire_resistance_per_mm=db_material.fire_resistance_per_mm,
                        hatch_pattern=db_material.hatch_pattern,
                        co2_factor=db_material.co2_factor,
                        description=db_material.description,
                        co2_production=db_material.co2_production,
                        co2_transport=db_material.co2_transport,
                        co2_installation=db_material.co2_installation,
                        co2_end_of_life=db_material.co2_end_of_life,
                        recyclability=db_material.recyclability,
                        lifespan=db_material.lifespan
                    )
                if not material_obj:
                    continue
                assembly_spec = layer.get('assembly') if isinstance(layer, dict) else None
                assembly = None
                if assembly_spec and isinstance(assembly_spec, dict):
                    member_name = assembly_spec.get('member_material_name')
                    infill_name = assembly_spec.get('infill_material_name')
                    member_mat = _resolve_material_any(member_name) if member_name else None
                    if member_mat is None and member_name:
                        try:
                            db_member = _DM.query.filter_by(name=member_name).first()
                            if db_member:
                                from material_database import Material as _Mat
                                member_mat = _Mat(
                                    name=db_member.name,
                                    material_type=db_member.material_type,
                                    density=db_member.density,
                                    thermal_conductivity=db_member.thermal_conductivity,
                                    fire_resistance_per_mm=db_member.fire_resistance_per_mm,
                                    hatch_pattern=db_member.hatch_pattern,
                                    co2_factor=db_member.co2_factor,
                                    description=db_member.description,
                                    co2_production=db_member.co2_production,
                                    co2_transport=db_member.co2_transport,
                                    co2_installation=db_member.co2_installation,
                                    co2_end_of_life=db_member.co2_end_of_life,
                                    recyclability=db_member.recyclability,
                                    lifespan=db_member.lifespan
                                )
                        except Exception:
                            member_mat = None
                    if member_mat is None:
                        member_mat = material_obj
                    infill_mat = _resolve_material_any(infill_name) if infill_name else material_obj
                    if infill_mat is None and infill_name:
                        try:
                            db_infill = _DM.query.filter_by(name=infill_name).first()
                            if db_infill:
                                from material_database import Material as _Mat
                                infill_mat = _Mat(
                                    name=db_infill.name,
                                    material_type=db_infill.material_type,
                                    density=db_infill.density,
                                    thermal_conductivity=db_infill.thermal_conductivity,
                                    fire_resistance_per_mm=db_infill.fire_resistance_per_mm,
                                    hatch_pattern=db_infill.hatch_pattern,
                                    co2_factor=db_infill.co2_factor,
                                    description=db_infill.description,
                                    co2_production=db_infill.co2_production,
                                    co2_transport=db_infill.co2_transport,
                                    co2_installation=db_infill.co2_installation,
                                    co2_end_of_life=db_infill.co2_end_of_life,
                                    recyclability=db_infill.recyclability,
                                    lifespan=db_infill.lifespan
                                )
                        except Exception:
                            infill_mat = None
                    if infill_mat is None:
                        infill_mat = material_obj
                    try:
                        member_width = float(assembly_spec.get('member_width', 0))
                        spacing = float(assembly_spec.get('spacing', 0))
                    except Exception:
                        member_width = 0
                        spacing = 0
                    if member_mat and member_width > 0 and spacing > 0:
                        assembly = RepetitiveAssembly(member_material=member_mat, member_width=member_width, spacing=spacing, infill_material=infill_mat)
                constructed.append(MaterialLayer(material=material_obj, thickness=float(layer.get('thickness', 0)), position=idx, assembly=assembly, ventilated=(layer.get('ventilated') if isinstance(layer, dict) else None)))
            return constructed

        # 1) Try default examples first
        example = ConstructionExample.query.filter_by(name=preset_name, is_default=True).first()

        layers = []
        description = ''
        element_type = 'wall'
        name_to_return = preset_name
        u_value = None

        if example:
            layers = json.loads(example.layers_json) if example.layers_json else []
            description = example.description or ''
            element_type = example.element_name or 'wall'
            if example.calculated_u_value is None and layers:
                try:
                    mc_tmp = MaterialConstruction(name=example.name, layers=build_layers(layers), element_type=element_type)
                    example.calculated_u_value = mc_tmp.thermal_transmittance
                    db.session.commit()
                except Exception as ucalc_err:
                    print(f"On-demand U calc failed (default): {ucalc_err}")
            u_value = example.calculated_u_value
        else:
            # 2) Try non-default examples by name
            example = ConstructionExample.query.filter_by(name=preset_name, is_default=False).first()
            if example:
                layers = json.loads(example.layers_json) if example.layers_json else []
                description = example.description or ''
                element_type = example.element_name or 'wall'
                if example.calculated_u_value is None and layers:
                    try:
                        mc_tmp = MaterialConstruction(name=example.name, layers=build_layers(layers), element_type=element_type)
                        example.calculated_u_value = mc_tmp.thermal_transmittance
                        db.session.commit()
                    except Exception as ucalc_err:
                        print(f"On-demand U calc failed (user ex): {ucalc_err}")
                u_value = example.calculated_u_value
                name_to_return = example.name
            else:
                # 3) Fallback to session's SavedConstruction by name
                try:
                    user_session = get_user_session()
                    sc = SavedConstruction.query.filter_by(user_session=user_session, name=preset_name).first()
                    if sc:
                        layers = json.loads(sc.layers_data) if sc.layers_data else []
                        description = sc.description or ''
                        element_type = sc.element_name or 'wall'
                        try:
                            mc_tmp = MaterialConstruction(name=sc.name, layers=build_layers(layers), element_type=element_type)
                            u_value = mc_tmp.thermal_transmittance
                        except Exception as ucalc_err:
                            print(f"On-demand U calc failed (saved): {ucalc_err}")
                        name_to_return = sc.name
                except Exception as fbe:
                    print(f"SavedConstruction fallback failed: {fbe}")

        if layers is None or len(layers) == 0:
            return jsonify({'success': False, 'error': 'Preset not found'}), 404

        # Normalize material names in returned layers for better client-side resolution
        norm_layers = []
        try:
            for lyr in layers:
                if isinstance(lyr, dict):
                    nm = lyr.get('material_name')
                    alias = _normalize_legacy_material_name(nm)
                    ml = dict(lyr)
                    if alias:
                        ml['material_name'] = alias
                    # Normalize assembly names too
                    asm = ml.get('assembly')
                    if isinstance(asm, dict):
                        mm = asm.get('member_material_name')
                        im = asm.get('infill_material_name')
                        mm_alias = _normalize_legacy_material_name(mm)
                        im_alias = _normalize_legacy_material_name(im)
                        if mm_alias:
                            asm['member_material_name'] = mm_alias
                        if im_alias:
                            asm['infill_material_name'] = im_alias
                    norm_layers.append(ml)
                else:
                    norm_layers.append(lyr)
        except Exception:
            norm_layers = layers
        return jsonify({
            'success': True,
            'layers': norm_layers,
            'name': name_to_return,
            'description': description,
            'u_value': u_value,
            'marker': name_to_return,
            'label': (description or '').strip()
        })
    except Exception as e:
        print(f"Error loading construction preset: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/save-construction-legacy', methods=['POST'])
def save_construction():
    """Persist (or update) a construction example and compute U-value once."""
    try:
        data = request.get_json() or {}
        name = data.get('name') or 'Custom Construction'
        layers = data.get('layers') or []
        element_type = data.get('element_type') or 'wall'
        # Helper imported inline for consistency with load & backfill logic
        from material_database import Material as CoreMaterial
        from construction_models import MaterialLayer, MaterialConstruction, RepetitiveAssembly
        constructed_layers = []
        for idx, layer in enumerate(layers, start=1):
            mat_name = layer.get('material_name')
            if not mat_name:
                continue
            material_obj = _resolve_material_any(mat_name)
            if not material_obj:
                continue
            # Apply optional overrides for effective properties
            overrides = layer.get('overrides') or {}
            if overrides:
                try:
                    from material_database import Material as _Mat
                    density = float(overrides.get('density', material_obj.density))
                    lamb = float(overrides.get('thermal_conductivity', material_obj.thermal_conductivity))
                    material_obj = _Mat(
                        name=material_obj.name,
                        material_type=material_obj.material_type,
                        density=density,
                        thermal_conductivity=lamb,
                        fire_resistance_per_mm=material_obj.fire_resistance_per_mm,
                        hatch_pattern=material_obj.hatch_pattern,
                        co2_factor=material_obj.co2_factor,
                        description=material_obj.description,
                        co2_production=getattr(material_obj, 'co2_production', 0.0),
                        co2_transport=getattr(material_obj, 'co2_transport', 0.0),
                        co2_installation=getattr(material_obj, 'co2_installation', 0.0),
                        co2_end_of_life=getattr(material_obj, 'co2_end_of_life', 0.0),
                        recyclability=getattr(material_obj, 'recyclability', 'Medium'),
                        lifespan=getattr(material_obj, 'lifespan', 50)
                    )
                except Exception as _ovr_err:
                    print(f"Override (compute) skipped: {_ovr_err}")
            # Apply optional overrides (density, lambda)
            overrides = layer.get('overrides') or {}
            if overrides:
                try:
                    from material_database import Material as _Mat
                    density = float(overrides.get('density', material_obj.density))
                    lamb = float(overrides.get('thermal_conductivity', material_obj.thermal_conductivity))
                    material_obj = _Mat(
                        name=material_obj.name,
                        material_type=material_obj.material_type,
                        density=density,
                        thermal_conductivity=lamb,
                        fire_resistance_per_mm=material_obj.fire_resistance_per_mm,
                        hatch_pattern=material_obj.hatch_pattern,
                        co2_factor=material_obj.co2_factor,
                        description=material_obj.description,
                        co2_production=getattr(material_obj, 'co2_production', 0.0),
                        co2_transport=getattr(material_obj, 'co2_transport', 0.0),
                        co2_installation=getattr(material_obj, 'co2_installation', 0.0),
                        co2_end_of_life=getattr(material_obj, 'co2_end_of_life', 0.0),
                        recyclability=getattr(material_obj, 'recyclability', 'Medium'),
                        lifespan=getattr(material_obj, 'lifespan', 50)
                    )
                except Exception as _ovr_err:
                    print(f"Override (save) skipped: {_ovr_err}")
            assembly_spec = layer.get('assembly') if isinstance(layer, dict) else None
            assembly = None
            if assembly_spec and isinstance(assembly_spec, dict):
                member_name = assembly_spec.get('member_material_name')
                infill_name = assembly_spec.get('infill_material_name')
                member_mat = _resolve_material_any(member_name) if member_name else None
                if member_mat is None and member_name:
                    try:
                        from database_models import DefaultMaterial as _DM
                        db_member = _DM.query.filter_by(name=member_name).first()
                        if db_member:
                            from material_database import Material as _Mat
                            member_mat = _Mat(
                                name=db_member.name,
                                material_type=db_member.material_type.lower(),
                                density=db_member.density,
                                thermal_conductivity=db_member.thermal_conductivity,
                                fire_resistance_per_mm=db_member.fire_resistance_per_mm,
                                hatch_pattern=db_member.hatch_pattern,
                                co2_factor=db_member.co2_factor,
                                description=db_member.description,
                                co2_production=db_member.co2_production,
                                co2_transport=db_member.co2_transport,
                                co2_installation=db_member.co2_installation,
                                co2_end_of_life=db_member.co2_end_of_life,
                                recyclability=db_member.recyclability,
                                lifespan=db_member.lifespan
                            )
                    except Exception:
                        member_mat = None
                if member_mat is None:
                    member_mat = material_obj
                infill_mat = _resolve_material_any(infill_name) if infill_name else material_obj
                if infill_mat is None and infill_name:
                    try:
                        from database_models import DefaultMaterial as _DM
                        db_infill = _DM.query.filter_by(name=infill_name).first()
                        if db_infill:
                            from material_database import Material as _Mat
                            infill_mat = _Mat(
                                name=db_infill.name,
                                material_type=db_infill.material_type.lower(),
                                density=db_infill.density,
                                thermal_conductivity=db_infill.thermal_conductivity,
                                fire_resistance_per_mm=db_infill.fire_resistance_per_mm,
                                hatch_pattern=db_infill.hatch_pattern,
                                co2_factor=db_infill.co2_factor,
                                description=db_infill.description,
                                co2_production=db_infill.co2_production,
                                co2_transport=db_infill.co2_transport,
                                co2_installation=db_infill.co2_installation,
                                co2_end_of_life=db_infill.co2_end_of_life,
                                recyclability=db_infill.recyclability,
                                lifespan=db_infill.lifespan
                            )
                    except Exception:
                        infill_mat = None
                if infill_mat is None:
                    infill_mat = material_obj
                try:
                    member_width = float(assembly_spec.get('member_width', 0))
                    spacing = float(assembly_spec.get('spacing', 0))
                except Exception:
                    member_width = 0
                    spacing = 0
                rotate90 = bool(assembly_spec.get('rotate90', False)) if isinstance(assembly_spec, dict) else False
                if member_mat and member_width > 0 and spacing > 0:
                    assembly = RepetitiveAssembly(member_material=member_mat, member_width=member_width, spacing=spacing, infill_material=infill_mat, rotate90=rotate90)
            constructed_layers.append(MaterialLayer(material=material_obj, thickness=float(layer.get('thickness', 0)), position=idx, assembly=assembly, ventilated=(layer.get('ventilated') if isinstance(layer, dict) else None), custom_description=(layer.get('description') if isinstance(layer, dict) else None)))
        if not constructed_layers:
            return jsonify({'success': False, 'error': 'No valid layers provided'}), 400
        mc = MaterialConstruction(name=name, layers=constructed_layers, element_type=element_type)
        u_val = mc.thermal_transmittance

        # Upsert example (non-default by definition for user save)
        from database_models import ConstructionExample
        example = ConstructionExample.query.filter_by(name=name, is_default=False).first()
        if not example:
            example = ConstructionExample(name=name, description=data.get('description') or '', element_name=element_type, is_default=False)
            db.session.add(example)
        example.layers_json = json.dumps(layers)
        example.calculated_u_value = u_val
        db.session.commit()

        # Also upsert a session-owned SavedConstruction so it appears for this user and persists across refresh
        try:
            from database_models import SavedConstruction
            user_session = get_user_session()
            saved = SavedConstruction.query.filter_by(name=name, user_session=user_session).first()
            if not saved:
                saved = SavedConstruction(
                    name=name,
                    description=data.get('description') or '',
                    element_name=element_type,
                    layers_data=json.dumps(layers),
                    user_session=user_session,
                    is_example=True,
                    is_public_example=False
                )
                db.session.add(saved)
            else:
                saved.description = data.get('description') or saved.description or ''
                saved.element_name = element_type
                saved.layers_data = json.dumps(layers)
            db.session.commit()
        except Exception as _sc_err:
            db.session.rollback()
            print(f"Warning: could not upsert SavedConstruction for session: {_sc_err}")
        try:
            # Also set a session override so the UI reflects new value without reload
            overrides = session.get('preset_overrides', {}) or {}
            overrides[example.name] = {'u_value': float(u_val), 'at': datetime.utcnow().isoformat()}
            session['preset_overrides'] = overrides
        except Exception:
            pass
        return jsonify({'success': True, 'name': example.name, 'u_value': u_val})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/compute-u-value', methods=['POST'])
def compute_u_value():
    """Compute advanced U-value for provided layers without saving.
    Expects JSON: { layers: [ {material_name, thickness, assembly?}, ...], element_type }
    Returns: { success, u_value }
    """
    try:
        data = request.get_json() or {}
        layers = data.get('layers') or []
        element_type = data.get('element_type') or 'wall'
        name = data.get('name') or 'Temp'
        from material_database import Material as CoreMaterial
        from construction_models import MaterialLayer, MaterialConstruction, RepetitiveAssembly
        constructed_layers = []
        for idx, layer in enumerate(layers, start=1):
            mat_name = layer.get('material_name')
            if not mat_name:
                continue
            material_obj = _resolve_material(mat_name)
            if not material_obj:
                continue
            assembly_spec = layer.get('assembly') if isinstance(layer, dict) else None
            assembly = None
            if assembly_spec and isinstance(assembly_spec, dict):
                member_name = assembly_spec.get('member_material_name')
                infill_name = assembly_spec.get('infill_material_name')
                member_mat = _resolve_material(member_name) if member_name else None
                if member_mat is None and member_name:
                    try:
                        from database_models import DefaultMaterial as _DM
                        db_member = _DM.query.filter_by(name=member_name).first()
                        if db_member:
                            from material_database import Material as _Mat
                            member_mat = _Mat(
                                name=db_member.name,
                                material_type=db_member.material_type.lower(),
                                density=db_member.density,
                                thermal_conductivity=db_member.thermal_conductivity,
                                fire_resistance_per_mm=db_member.fire_resistance_per_mm,
                                hatch_pattern=db_member.hatch_pattern,
                                co2_factor=db_member.co2_factor,
                                description=db_member.description,
                                co2_production=db_member.co2_production,
                                co2_transport=db_member.co2_transport,
                                co2_installation=db_member.co2_installation,
                                co2_end_of_life=db_member.co2_end_of_life,
                                recyclability=db_member.recyclability,
                                lifespan=db_member.lifespan
                            )
                    except Exception:
                        member_mat = None
                if member_mat is None:
                    member_mat = material_obj
                infill_mat = _resolve_material(infill_name) if infill_name else material_obj
                if infill_mat is None and infill_name:
                    try:
                        from database_models import DefaultMaterial as _DM
                        db_infill = _DM.query.filter_by(name=infill_name).first()
                        if db_infill:
                            from material_database import Material as _Mat
                            infill_mat = _Mat(
                                name=db_infill.name,
                                material_type=db_infill.material_type.lower(),
                                density=db_infill.density,
                                thermal_conductivity=db_infill.thermal_conductivity,
                                fire_resistance_per_mm=db_infill.fire_resistance_per_mm,
                                hatch_pattern=db_infill.hatch_pattern,
                                co2_factor=db_infill.co2_factor,
                                description=db_infill.description,
                                co2_production=db_infill.co2_production,
                                co2_transport=db_infill.co2_transport,
                                co2_installation=db_infill.co2_installation,
                                co2_end_of_life=db_infill.co2_end_of_life,
                                recyclability=db_infill.recyclability,
                                lifespan=db_infill.lifespan
                            )
                    except Exception:
                        infill_mat = None
                if infill_mat is None:
                    infill_mat = material_obj
                try:
                    member_width = float(assembly_spec.get('member_width', 0))
                    spacing = float(assembly_spec.get('spacing', 0))
                except Exception:
                    member_width = 0
                    spacing = 0
                rotate90 = bool(assembly_spec.get('rotate90', False)) if isinstance(assembly_spec, dict) else False
                if member_mat and member_width > 0 and spacing > 0:
                    assembly = RepetitiveAssembly(member_material=member_mat, member_width=member_width, spacing=spacing, infill_material=infill_mat, rotate90=rotate90)
            constructed_layers.append(MaterialLayer(material=material_obj, thickness=float(layer.get('thickness', 0)), position=idx, assembly=assembly, ventilated=(layer.get('ventilated') if isinstance(layer, dict) else None)))
        if not constructed_layers:
            return jsonify({'success': False, 'error': 'No valid layers provided'}), 400
        mc = MaterialConstruction(name=name, layers=constructed_layers, element_type=element_type)
        return jsonify({'success': True, 'u_value': mc.thermal_transmittance})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/preview-from-layers', methods=['POST'])
def preview_from_layers():
    """Return SVG preview and legend for provided layers without generating DWG.
    Expects JSON: { element_name: str, layers: [ {material_name, thickness, assembly?}, ...], element_type? }
    Returns: { success, svg_content, legend_text, u_value }
    """
    try:
        data = request.get_json() or {}
        layers = data.get('layers') or []
        element_type = data.get('element_type') or 'wall'
        name = (data.get('element_name') or data.get('name') or 'Preview').strip()
        from material_database import Material as CoreMaterial
        from construction_models import MaterialLayer, MaterialConstruction, RepetitiveAssembly
        constructed_layers = []
        for idx, layer in enumerate(layers, start=1):
            mat_name = layer.get('material_name')
            if not mat_name:
                continue
            material_obj = _resolve_material(mat_name)
            if not material_obj:
                continue
            assembly_spec = layer.get('assembly') if isinstance(layer, dict) else None
            assembly = None
            if assembly_spec and isinstance(assembly_spec, dict):
                member_name = assembly_spec.get('member_material_name')
                infill_name = assembly_spec.get('infill_material_name')
                member_mat = _resolve_material(member_name) if member_name else None
                if member_mat is None and member_name:
                    try:
                        from database_models import DefaultMaterial as _DM
                        db_member = _DM.query.filter_by(name=member_name).first()
                        if db_member:
                            from material_database import Material as _Mat
                            member_mat = _Mat(
                                name=db_member.name,
                                material_type=db_member.material_type.lower(),
                                density=db_member.density,
                                thermal_conductivity=db_member.thermal_conductivity,
                                fire_resistance_per_mm=db_member.fire_resistance_per_mm,
                                hatch_pattern=db_member.hatch_pattern,
                                co2_factor=db_member.co2_factor,
                                description=db_member.description,
                                co2_production=db_member.co2_production,
                                co2_transport=db_member.co2_transport,
                                co2_installation=db_member.co2_installation,
                                co2_end_of_life=db_member.co2_end_of_life,
                                recyclability=db_member.recyclability,
                                lifespan=db_member.lifespan
                            )
                    except Exception:
                        member_mat = None
                if member_mat is None:
                    member_mat = material_obj
                infill_mat = _resolve_material(infill_name) if infill_name else material_obj
                if infill_mat is None and infill_name:
                    try:
                        from database_models import DefaultMaterial as _DM
                        db_infill = _DM.query.filter_by(name=infill_name).first()
                        if db_infill:
                            from material_database import Material as _Mat
                            infill_mat = _Mat(
                                name=db_infill.name,
                                material_type=db_infill.material_type.lower(),
                                density=db_infill.density,
                                thermal_conductivity=db_infill.thermal_conductivity,
                                fire_resistance_per_mm=db_infill.fire_resistance_per_mm,
                                hatch_pattern=db_infill.hatch_pattern,
                                co2_factor=db_infill.co2_factor,
                                description=db_infill.description,
                                co2_production=db_infill.co2_production,
                                co2_transport=db_infill.co2_transport,
                                co2_installation=db_infill.co2_installation,
                                co2_end_of_life=db_infill.co2_end_of_life,
                                recyclability=db_infill.recyclability,
                                lifespan=db_infill.lifespan
                            )
                    except Exception:
                        infill_mat = None
                if infill_mat is None:
                    infill_mat = material_obj
                try:
                    member_width = float(assembly_spec.get('member_width', 0))
                    spacing = float(assembly_spec.get('spacing', 0))
                except Exception:
                    member_width = 0
                    spacing = 0
                rotate90 = bool(assembly_spec.get('rotate90', False)) if isinstance(assembly_spec, dict) else False
                if member_mat and member_width > 0 and spacing > 0:
                    assembly = RepetitiveAssembly(member_material=member_mat, member_width=member_width, spacing=spacing, infill_material=infill_mat, rotate90=rotate90)
            constructed_layers.append(MaterialLayer(
                material=material_obj,
                thickness=float(layer.get('thickness', 0)),
                position=idx,
                assembly=assembly,
                ventilated=(layer.get('ventilated') if isinstance(layer, dict) else None),
                custom_description=(layer.get('description') if isinstance(layer, dict) else None)
            ))
        if not constructed_layers:
            return jsonify({'success': False, 'error': 'No valid layers provided'}), 400
        mc = MaterialConstruction(name=name, layers=constructed_layers, element_type=element_type)
        svg = svg_gen.generate_svg_from_material_construction(mc)
        legend = mc.generate_layer_description()
        return jsonify({'success': True, 'svg_content': svg, 'legend_text': legend, 'u_value': mc.thermal_transmittance})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/construction-catalog')
def get_construction_catalog():
    """Get list of predefined constructions"""
    try:
        catalog_list = catalog.get_catalog_list()
        return jsonify({
            'success': True,
            'constructions': catalog_list
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/construction-catalog/<name>')
def get_catalog_construction(name):
    """Get a specific construction from catalog"""
    try:
        construction = catalog.get_construction(name)
        return jsonify({
            'success': True,
            'construction': construction.to_dict()
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.errorhandler(500)
def internal_error(error):
    return jsonify({
        'success': False,
        'error': 'Internal server error'
    }), 500

if __name__ == '__main__':
    # Get port from environment or default to 5000
    port = int(os.environ.get('PORT', 5000))
    
    print("Starting Construction Design Automation Tool...")
    print(f"Available at: http://0.0.0.0:{port}")
    
    # Run the application with proper configuration for deployment
    app.run(host='0.0.0.0', port=port, debug=False)
