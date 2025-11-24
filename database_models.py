"""
Database Models for Construction Design Tool
SQLAlchemy models for storing user constructions and examples
"""

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from datetime import datetime
import json

class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)

class Project(db.Model):
    """User project folder for organizing constructions"""
    __tablename__ = 'projects'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    user_session = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'user_session': self.user_session[:8] + '...' if self.user_session else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class SavedConstruction(db.Model):
    """Model for saving user construction descriptions"""
    __tablename__ = 'saved_constructions'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    element_name = db.Column(db.String(50), nullable=False)
    layers_data = db.Column(db.Text, nullable=True)  # JSON string of layer details
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_example = db.Column(db.Boolean, default=False)  # True if added to personal examples
    is_public_example = db.Column(db.Boolean, default=False)  # True if promoted to global examples
    user_session = db.Column(db.String(100), nullable=True)  # For session-based storage
    promoted_by_admin = db.Column(db.String(100), nullable=True)  # Admin who promoted it
    promoted_at = db.Column(db.DateTime, nullable=True)  # When it was promoted
    # Optional preview SVG and project linkage
    preview_svg = db.Column(db.Text, nullable=True)
    project_id = db.Column(db.Integer, db.ForeignKey('projects.id'), nullable=True)
    project = db.relationship('Project', backref='constructions', lazy=True)
    
    def to_dict(self):
        """Convert to dictionary for JSON response"""
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'element_name': self.element_name,
            'layers_data': json.loads(self.layers_data) if self.layers_data else None,
            'created_at': self.created_at.isoformat(),
            'is_example': self.is_example,
            'is_public_example': self.is_public_example,
            'user_session': self.user_session[:8] + '...' if self.user_session else None,  # Masked for privacy
            'promoted_by_admin': self.promoted_by_admin,
            'promoted_at': self.promoted_at.isoformat() if self.promoted_at else None,
            'preview_svg': True if self.preview_svg else False,
            'project_id': self.project_id
        }

class ConstructionExample(db.Model):
    """Model for construction examples (both default and user-created)"""
    __tablename__ = 'construction_examples'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    element_name = db.Column(db.String(50), nullable=False)
    is_default = db.Column(db.Boolean, default=False)  # True for system examples
    layers_json = db.Column(db.Text, nullable=True)  # JSON string of layer specifications
    calculated_u_value = db.Column(db.Float, nullable=True)  # Persisted U-value
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    preview_svg = db.Column(db.Text, nullable=True)
    # Lock to protect admin-curated defaults from being overwritten by imports/seeding
    locked = db.Column(db.Boolean, default=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        """Convert to dictionary for JSON response"""
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'element_name': self.element_name,
            'is_default': self.is_default,
            'calculated_u_value': self.calculated_u_value,
            'created_at': self.created_at.isoformat(),
            'has_preview': True if self.preview_svg else False,
            'locked': self.locked,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

class UserMaterial(db.Model):
    """Model for user-created materials"""
    __tablename__ = 'user_materials'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    material_type = db.Column(db.String(100), nullable=False)
    
    # Basic material properties
    density = db.Column(db.Float, nullable=False)
    thermal_conductivity = db.Column(db.Float, nullable=False)
    fire_resistance_per_mm = db.Column(db.Float, nullable=False, default=0.0)
    hatch_pattern = db.Column(db.String(50), nullable=False, default='ANSI31')
    description = db.Column(db.Text, nullable=True)
    
    # New properties from Estonian construction standards
    function = db.Column(db.String(100), nullable=True)  # katusekate, puittala, soojustus, aurutõkke
    profile_width = db.Column(db.String(100), nullable=True)  # profile/width specifications
    step = db.Column(db.String(100), nullable=True)  # step measurements (s. in file)
    layer_descriptions = db.Column(db.Text, nullable=True)  # märkused, separated by comma
    keskkonnaklass = db.Column(db.String(50), nullable=True)  # environmental class
    kvaliteediklass = db.Column(db.String(50), nullable=True)  # quality class (for concrete)
    reinforcement = db.Column(db.String(200), nullable=True)  # reinforcement definition
    example_product = db.Column(db.String(200), nullable=True)  # example product name
    sd_value = db.Column(db.Float, nullable=True)  # sd-väärtus (water vapor diffusion)
    
    # Environmental impact
    co2_factor = db.Column(db.Float, nullable=False, default=0.0)
    co2_production = db.Column(db.Float, nullable=False, default=0.0)
    co2_transport = db.Column(db.Float, nullable=False, default=0.0)
    co2_installation = db.Column(db.Float, nullable=False, default=0.0)
    co2_end_of_life = db.Column(db.Float, nullable=False, default=0.0)
    recyclability = db.Column(db.String(20), nullable=False, default='Low')
    lifespan = db.Column(db.Integer, nullable=False, default=50)
    
    # User management
    user_session = db.Column(db.String(100), nullable=False)  # Owner session
    is_public = db.Column(db.Boolean, default=False)  # True if promoted by admin
    promoted_by_admin = db.Column(db.String(100), nullable=True)
    promoted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        """Convert to dictionary for JSON response"""
        return {
            'id': self.id,
            'name': self.name,
            'material_type': self.material_type,
            
            # Basic properties
            'density': self.density,
            'thermal_conductivity': self.thermal_conductivity,
            'fire_resistance_per_mm': self.fire_resistance_per_mm,
            'hatch_pattern': self.hatch_pattern,
            'description': self.description,
            
            # Estonian construction properties
            'function': self.function,
            'profile_width': self.profile_width,
            'step': self.step,
            'layer_descriptions': self.layer_descriptions,
            'keskkonnaklass': self.keskkonnaklass,
            'kvaliteediklass': self.kvaliteediklass,
            'reinforcement': self.reinforcement,
            'example_product': self.example_product,
            'sd_value': self.sd_value,
            
            # Environmental impact
            'co2_factor': self.co2_factor,
            'co2_production': self.co2_production,
            'co2_transport': self.co2_transport,
            'co2_installation': self.co2_installation,
            'co2_end_of_life': self.co2_end_of_life,
            'recyclability': self.recyclability,
            'lifespan': self.lifespan,
            
            # User management
            'user_session': self.user_session[:8] + '...' if self.user_session else None,
            'is_public': self.is_public,
            'promoted_by_admin': self.promoted_by_admin,
            'promoted_at': self.promoted_at.isoformat() if self.promoted_at else None,
            'created_at': self.created_at.isoformat()
        }

class DefaultMaterial(db.Model):
    """Model for default system materials (editable by admin)"""
    __tablename__ = 'default_materials'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False, unique=True)
    material_type = db.Column(db.String(100), nullable=False)
    
    # Basic material properties
    density = db.Column(db.Float, nullable=False)
    thermal_conductivity = db.Column(db.Float, nullable=False)
    fire_resistance_per_mm = db.Column(db.Float, nullable=False, default=0.0)
    hatch_pattern = db.Column(db.String(50), nullable=False, default='ANSI31')
    description = db.Column(db.Text, nullable=True)
    
    # New properties from Estonian construction standards
    function = db.Column(db.String(100), nullable=True)  # katusekate, puittala, soojustus, aurutõkke
    profile_width = db.Column(db.String(100), nullable=True)  # profile/width specifications
    step = db.Column(db.String(100), nullable=True)  # step measurements (s. in file)
    layer_descriptions = db.Column(db.Text, nullable=True)  # märkused, separated by comma
    keskkonnaklass = db.Column(db.String(50), nullable=True)  # environmental class
    kvaliteediklass = db.Column(db.String(50), nullable=True)  # quality class (for concrete)
    reinforcement = db.Column(db.String(200), nullable=True)  # reinforcement definition
    example_product = db.Column(db.String(200), nullable=True)  # example product name
    sd_value = db.Column(db.Float, nullable=True)  # sd-väärtus (water vapor diffusion)
    
    # Environmental impact
    co2_factor = db.Column(db.Float, nullable=False, default=0.0)
    co2_production = db.Column(db.Float, nullable=False, default=0.0)
    co2_transport = db.Column(db.Float, nullable=False, default=0.0)
    co2_installation = db.Column(db.Float, nullable=False, default=0.0)
    co2_end_of_life = db.Column(db.Float, nullable=False, default=0.0)
    recyclability = db.Column(db.String(20), nullable=False, default='Low')
    lifespan = db.Column(db.Integer, nullable=False, default=50)
    
    # System management
    is_hidden = db.Column(db.Boolean, default=False)  # True if admin has hidden this material
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        """Convert to dictionary for JSON response"""
        return {
            'id': self.id,
            'name': self.name,
            'material_type': self.material_type,
            
            # Basic properties
            'density': self.density,
            'thermal_conductivity': self.thermal_conductivity,
            'fire_resistance_per_mm': self.fire_resistance_per_mm,
            'hatch_pattern': self.hatch_pattern,
            'description': self.description,
            
            # Estonian construction properties
            'function': self.function,
            'profile_width': self.profile_width,
            'step': self.step,
            'layer_descriptions': self.layer_descriptions,
            'keskkonnaklass': self.keskkonnaklass,
            'kvaliteediklass': self.kvaliteediklass,
            'reinforcement': self.reinforcement,
            'example_product': self.example_product,
            'sd_value': self.sd_value,
            
            # Environmental impact
            'co2_factor': self.co2_factor,
            'co2_production': self.co2_production,
            'co2_transport': self.co2_transport,
            'co2_installation': self.co2_installation,
            'co2_end_of_life': self.co2_end_of_life,
            'recyclability': self.recyclability,
            'lifespan': self.lifespan,
            
            # System management
            'is_hidden': self.is_hidden,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


class MaterialDefaults(db.Model):
    """Model for storing default material property templates based on function"""
    __tablename__ = 'material_defaults'
    
    id = db.Column(db.Integer, primary_key=True)
    function = db.Column(db.String(100), nullable=False, unique=True)  # Primary function identifier
    
    # Default values for new materials
    default_density = db.Column(db.Float, nullable=True)
    default_thermal_conductivity = db.Column(db.Float, nullable=True)
    default_thickness = db.Column(db.Float, nullable=True)  # Default thickness in mm
    default_profile_width = db.Column(db.String(100), nullable=True)
    default_step = db.Column(db.String(100), nullable=True)
    default_layer_descriptions = db.Column(db.Text, nullable=True)
    default_keskkonnaklass = db.Column(db.String(50), nullable=True)
    default_kvaliteediklass = db.Column(db.String(50), nullable=True)
    default_reinforcement = db.Column(db.String(200), nullable=True)
    default_example_product = db.Column(db.String(200), nullable=True)
    default_sd_value = db.Column(db.Float, nullable=True)
    default_fire_resistance_per_mm = db.Column(db.Float, nullable=True)
    default_hatch_pattern = db.Column(db.String(50), nullable=True)
    
    # Construction category mapping
    construction_category = db.Column(db.String(50), nullable=True)  # KL, PP, SO, SS, VL, VS
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        """Convert to dictionary for JSON response"""
        return {
            'id': self.id,
            'function': self.function,
            'construction_category': self.construction_category,
            'default_density': self.default_density,
            'default_thermal_conductivity': self.default_thermal_conductivity,
            'default_thickness': self.default_thickness,
            'default_profile_width': self.default_profile_width,
            'default_step': self.default_step,
            'default_layer_descriptions': self.default_layer_descriptions,
            'default_keskkonnaklass': self.default_keskkonnaklass,
            'default_kvaliteediklass': self.default_kvaliteediklass,
            'default_reinforcement': self.default_reinforcement,
            'default_example_product': self.default_example_product,
            'default_sd_value': self.default_sd_value,
            'default_fire_resistance_per_mm': self.default_fire_resistance_per_mm,
            'default_hatch_pattern': self.default_hatch_pattern,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }