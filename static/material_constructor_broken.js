// Material-Based Construction Designer
class MaterialConstructor {
    constructor() {
        this.materials = {};
        this.constructionLayers = [];
        this.selectedMaterial = null;
        this.lastGeneratedConstruction = null;
        this.catalog = [];
        this.init();
    }

    init() {
        this.loadMaterials();
        this.loadCatalog();
    }

    async loadMaterials() {
        try {
            const response = await fetch('/api/materials');
            const data = await response.json();

            if (data.success) {
                this.materials = data.materials;
                this.displayMaterials(Object.values(data.materials));
            }
        } catch (error) {
            console.error('Error loading materials:', error);
        }
    }

    async loadCatalog() {
        try {
            const response = await fetch('/api/construction-catalog');
            const data = await response.json();

            if (data.success) {
                this.catalog = data.constructions;
                this.displayCatalogPresets();
            }
        } catch (error) {
            console.error('Error loading catalog:', error);
        }
    }

    displayCatalogPresets() {
        const container = document.getElementById('constructionPresets');
        if (!container) return;

        const presetsByType = {
            'KL': this.catalog.filter(c => c.name.startsWith('KL')),
            'VS': this.catalog.filter(c => c.name.startsWith('VS')),
            'SS': this.catalog.filter(c => c.name.startsWith('SS')),
            'VP': this.catalog.filter(c => c.name.startsWith('VP'))
        };

        const typeNames = {
            'KL': 'Katuslagi',
            'VS': 'Välisseind',
            'SS': 'Sisesein',
            'VP': 'Vahelagi'
        };

        const presetsHtml = Object.entries(presetsByType)
            .filter(([type, items]) => items.length > 0)
            .map(([type, items]) => `
                <div class="preset-group mb-3">
                    <h6 class="text-muted">${typeNames[type]}</h6>
                    <div class="preset-buttons">
                        ${items.map(preset => `
                            <button class="btn btn-outline-primary btn-sm me-1 mb-1" 
                                    onclick="materialConstructor.loadPreset('${preset.name}')">
                                ${preset.name}
                            </button>
                        `).join('')}
                    </div>
                </div>
            `).join('');

        container.innerHTML = `
            <div class="preset-section">
                <h5 class="mb-3">Estonian Construction Presets</h5>
                ${presetsHtml}
            </div>
        `;
    }

    async loadPreset(presetName) {
        try {
            const response = await fetch(`/api/construction-catalog/${presetName}`);
            const data = await response.json();

            if (data.success) {
                // Set element name
                document.getElementById('elementName').value = presetName;
                
                // Clear existing construction
                this.constructionLayers = [];
                
                // Load layers from preset
                data.construction.layers.forEach((layer, index) => {
                    const material = this.findMaterialByName(layer.material_name);
                    if (material) {
                        this.constructionLayers.push({
                            material: material,
                            thickness: layer.thickness,
                            position: index + 1
                        });
                    } else {
                        console.warn(`Material not found: ${layer.material_name}`);
                    }
                });
                
                this.updateConstructionDisplay();
                this.updateGenerateButton();
                
                // Show success message in console only
                console.log(`Successfully loaded preset: ${presetName}`);
            }
        } catch (error) {
            console.error('Error loading preset:', error);
            alert('Error loading preset construction');
        }
    }

    findMaterialByName(materialName) {
        const material = Object.values(this.materials).find(m => m.name === materialName);
        if (!material) {
            console.log('Available materials:', Object.values(this.materials).map(m => m.name));
            console.log('Looking for:', materialName);
        }
        return material;
    }

    formatCO2(value) {
        if (typeof value !== 'number' || isNaN(value)) return '0';
        
        // Handle very small numbers (less than 0.001) 
        if (Math.abs(value) < 0.001) {
            return value.toFixed(4).replace(/\.?0+$/, '');
        }
        
        // Handle normal numbers - round to 3 decimal places max, remove trailing zeros
        let formatted = value.toFixed(3).replace(/\.?0+$/, '');
        
        // Ensure at least one decimal place for values between 0 and 10
        if (value > 0 && value < 10 && !formatted.includes('.')) {
            formatted += '.0';
        }
        
        return formatted;
    }

    displayMaterials(materials) {
        const container = document.getElementById('materialsList');
        
        const materialItems = materials.map(material => `
            <div class="material-card">
                <div class="material-header">
                    <div class="material-name">${material.name}</div>
                    <div class="material-type-badge">${material.type}</div>
                </div>
                <div class="material-properties">
                    <div class="property">
                        <span class="property-label">ρ:</span>
                        <span class="property-value">${material.density} kg/m³</span>
                    </div>
                    <div class="property">
                        <span class="property-label">λ:</span>
                        <span class="property-value">${material.thermal_conductivity} W/mK</span>
                    </div>
                    <div class="property">
                        <span class="property-label">CO₂:</span>
                        <span class="property-value">${this.formatCO2(material.co2_factor || 0)} kg/kg</span>
                    </div>
                </div>
                <div class="material-actions mt-2">
                    <button class="btn btn-outline-primary btn-sm me-1" onclick="selectMaterial('${material.name}')">
                        <i class="fas fa-plus"></i> Add
                    </button>
                    <button class="btn btn-outline-secondary btn-sm" onclick="materialConstructor.editMaterial('${material.name}')">
                        <i class="fas fa-edit"></i> Edit
                    </button>
                </div>
            </div>
        `).join('');
        
        container.innerHTML = materialItems;
    }

    selectMaterial(materialName) {
        this.selectedMaterial = this.materials[materialName];
        if (!this.selectedMaterial) return;

        // Update modal content
        document.getElementById('selectedMaterialName').textContent = this.selectedMaterial.name;
        document.getElementById('selectedMaterialDescription').textContent = this.selectedMaterial.description;
        
        // Set default thickness based on material type
        const defaultThickness = this.getDefaultThickness(this.selectedMaterial.type);
        document.getElementById('materialThickness').value = defaultThickness;

        // Show thickness modal
        const modal = new bootstrap.Modal(document.getElementById('thicknessModal'));
        modal.show();
    }

    getDefaultThickness(materialType) {
        const defaults = {
            'concrete': 200,
            'insulation': 100,
            'steel': 10,
            'finish': 15,
            'membrane': 0,
            'structural': 150
        };
        return defaults[materialType] || 100;
    }

    addMaterialToConstruction() {
        if (!this.selectedMaterial) return;

        const thickness = parseFloat(document.getElementById('materialThickness').value) || 0;
        
        const layer = {
            material: this.selectedMaterial,
            thickness: thickness,
            position: this.constructionLayers.length + 1
        };

        this.constructionLayers.push(layer);
        this.updateConstructionDisplay();
        this.updateGenerateButton();

        // Close modal
        const modal = bootstrap.Modal.getInstance(document.getElementById('thicknessModal'));
        modal.hide();
    }

    updateConstructionDisplay() {
        const container = document.getElementById('constructionLayers');
        
        if (this.constructionLayers.length === 0) {
            container.innerHTML = `
                <div class="empty-state text-center text-muted py-4">
                    <i class="fas fa-plus-circle fa-2x mb-2"></i>
                    <p>Click materials from the catalogue to add layers</p>
                </div>
            `;
            return;
        }

        const layersHtml = this.constructionLayers.map((layer, index) => `
            <div class="construction-layer">
                <div class="layer-number">${index + 1}</div>
                <div class="layer-content">
                    <div class="layer-material">${layer.material.name}</div>
                    <div class="layer-thickness">${layer.thickness}mm</div>
                    <div class="layer-properties">
                        <small class="text-muted">
                            ρ: ${layer.material.density} kg/m³ | 
                            λ: ${layer.material.thermal_conductivity} W/mK
                        </small>
                    </div>
                </div>
                <div class="layer-actions">
                    <button class="btn btn-sm btn-outline-primary" onclick="moveLayerUp(${index})" 
                            ${index === 0 ? 'disabled' : ''} title="Move up">
                        <i class="fas fa-arrow-up"></i>
                    </button>
                    <button class="btn btn-sm btn-outline-primary" onclick="moveLayerDown(${index})" 
                            ${index === this.constructionLayers.length - 1 ? 'disabled' : ''} title="Move down">
                        <i class="fas fa-arrow-down"></i>
                    </button>
                    <button class="btn btn-sm btn-outline-danger" onclick="removeLayer(${index})" title="Remove layer">
                        <i class="fas fa-trash"></i>
                    </button>
                </div>
            </div>
        `).join('');

        container.innerHTML = layersHtml;
    }

    updateGenerateButton() {
        const btn = document.getElementById('generateBtn');
        btn.disabled = this.constructionLayers.length === 0;
    }

    moveLayerUp(index) {
        if (index === 0) return;
        
        const temp = this.constructionLayers[index];
        this.constructionLayers[index] = this.constructionLayers[index - 1];
        this.constructionLayers[index - 1] = temp;
        
        this.updateLayerPositions();
        this.updateConstructionDisplay();
    }

    moveLayerDown(index) {
        if (index === this.constructionLayers.length - 1) return;
        
        const temp = this.constructionLayers[index];
        this.constructionLayers[index] = this.constructionLayers[index + 1];
        this.constructionLayers[index + 1] = temp;
        
        this.updateLayerPositions();
        this.updateConstructionDisplay();
    }

    removeLayer(index) {
        this.constructionLayers.splice(index, 1);
        this.updateLayerPositions();
        this.updateConstructionDisplay();
        this.updateGenerateButton();
    }

    updateLayerPositions() {
        this.constructionLayers.forEach((layer, index) => {
            layer.position = index + 1;
        });
    }

    clearConstruction() {
        if (this.constructionLayers.length === 0) return;
        
        if (confirm('Are you sure you want to clear all layers?')) {
            this.constructionLayers = [];
            this.updateConstructionDisplay();
            this.updateGenerateButton();
            this.clearResults();
        }
    }

    clearResults() {
        const container = document.getElementById('constructionResults');
        container.innerHTML = `
            <div class="empty-state text-center text-muted py-4">
                <i class="fas fa-calculator fa-2x mb-2"></i>
                <p>Build a construction to see analysis</p>
            </div>
        `;
    }

    async generateConstruction() {
        if (this.constructionLayers.length === 0) return;

        const elementName = document.getElementById('elementName').value.trim() || 'VS-01';
        const area = parseFloat(document.getElementById('area').value) || 100;

        try {
            const response = await fetch('/api/generate-from-materials', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    element_name: elementName,
                    area: area,
                    layers: this.constructionLayers.map(layer => ({
                        material_name: layer.material.name,
                        thickness: layer.thickness,
                        position: layer.position
                    }))
                })
            });

            const data = await response.json();

            if (data.success) {
                this.lastGeneratedConstruction = data;
                this.displayResults(data);
                this.showDrawingModal(data);
            } else {
                this.showError(data.error || 'Failed to generate construction');
            }

        } catch (error) {
            console.error('Error generating construction:', error);
            this.showError('Error generating construction: ' + error.message);
        }
    }

    formatCO2(value) {
        // Round CO2 values to remove floating point precision issues
        if (value < 0.1) {
            return parseFloat(value.toFixed(3)).toString();
        } else if (value < 1) {
            return parseFloat(value.toFixed(2)).toString();
        } else {
            return parseFloat(value.toFixed(1)).toString();
        }
    }

    displayResults(data) {
        const construction = data.construction;
        const properties = construction.properties;
        
        console.log('Full data:', data);
        console.log('Construction:', construction);
        console.log('Properties:', properties);

        const resultsHtml = `
            <div class="construction-summary">
                <h6>${construction.name}</h6>
                <p class="text-muted small">${construction.layers.length} layers, ${(properties.total_thickness || 0)}mm total</p>
            </div>
            
            <div class="properties-grid">
                <div class="property-card">
                    <div class="property-value">${(properties.weight_per_sqm || 0).toFixed(0)}</div>
                    <div class="property-label">kg/m²</div>
                </div>
                <div class="property-card">
                    <div class="property-value">${(properties.thermal_transmittance || 0).toFixed(3)}</div>
                    <div class="property-label">U-Value</div>
                </div>
                <div class="property-card">
                    <div class="property-value">${properties.fire_resistance || 'R0'}</div>
                    <div class="property-label">Fire Class</div>
                </div>
                <div class="property-card">
                    <div class="property-value">${this.formatCO2(properties.co2_per_sqm || 0)}</div>
                    <div class="property-label">CO₂ kg/m²</div>
                </div>
            </div>

            <div class="layers-breakdown mt-3">
                <h6>Layer Breakdown</h6>
                ${construction.layers.map((layer, index) => `
                    <div class="layer-breakdown-item">
                        <div class="layer-number">${index + 1}</div>
                        <div class="layer-info">
                            <div class="layer-name">${layer.material_name || 'Unknown Material'}</div>
                            <div class="layer-specs">
                                ${layer.thickness || 0}mm | ${layer.weight_per_sqm ? layer.weight_per_sqm.toFixed(1) : 'N/A'} kg/m²
                            </div>
                        </div>
                    </div>
                `).join('')}
            </div>
        `;

        document.getElementById('constructionResults').innerHTML = resultsHtml;
    }

    showDrawingModal(data) {
        // Display SVG if available
        if (data.svg_content) {
            document.getElementById('drawingContainer').innerHTML = data.svg_content;
        }

        // Show modal
        const modal = new bootstrap.Modal(document.getElementById('drawingModal'));
        modal.show();
    }

    showError(message) {
        alert('Error: ' + message);
    }
}

// Global functions for HTML onclick handlers
let materialConstructor;

document.addEventListener('DOMContentLoaded', function() {
    materialConstructor = new MaterialConstructor();
});

function selectMaterial(materialName) {
    materialConstructor.selectMaterial(materialName);
}

function addMaterialToConstruction() {
    materialConstructor.addMaterialToConstruction();
}

function moveLayerUp(index) {
    materialConstructor.moveLayerUp(index);
}

function moveLayerDown(index) {
    materialConstructor.moveLayerDown(index);
}

function removeLayer(index) {
    materialConstructor.removeLayer(index);
}

function clearConstruction() {
    materialConstructor.clearConstruction();
}

function generateConstruction() {
    materialConstructor.generateConstruction();
}

function filterMaterials() {
    const searchTerm = document.getElementById('materialSearch').value.toLowerCase();
    const category = document.getElementById('materialCategory').value;
    
    let filteredMaterials = Object.values(materialConstructor.materials);
    
    if (searchTerm) {
        filteredMaterials = filteredMaterials.filter(material => 
            material.name.toLowerCase().includes(searchTerm) ||
            material.description.toLowerCase().includes(searchTerm)
        );
    }
    
    if (category) {
        filteredMaterials = filteredMaterials.filter(material => 
            material.type === category
        );
    }
    
    materialConstructor.displayMaterials(filteredMaterials);
}

function downloadDwg() {
    if (!materialConstructor.lastGeneratedConstruction || !materialConstructor.lastGeneratedConstruction.download_path) {
        alert('No DWG file available for download');
        return;
    }

    fetch('/api/download', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({
            file_path: materialConstructor.lastGeneratedConstruction.download_path
        })
    })
    .then(response => response.blob())
    .then(blob => {
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = 'construction.dwg';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
    })
    .catch(error => {
        console.error('Error downloading DWG:', error);
        alert('Error downloading DWG file');
    });
}

function downloadPdf() {
    if (!materialConstructor.lastGeneratedConstruction) {
        alert('No construction data available for PDF generation');
        return;
    }

    const elementName = document.getElementById('elementName').value.trim() || 'VS-01';
    const area = parseFloat(document.getElementById('area').value) || 100;

    fetch('/api/generate-pdf', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({
            element_name: elementName,
            area: area,
            layers: materialConstructor.constructionLayers.map(layer => ({
                material_name: layer.material.name,
                thickness: layer.thickness,
                position: layer.position
            }))
        })
    })
    .then(response => response.blob())
    .then(blob => {
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `${elementName}_construction_report.pdf`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
    })
    .catch(error => {
        console.error('Error generating PDF:', error);
        alert('Error generating PDF file');
    });
}

// Material creation and editing methods
MaterialConstructor.prototype.openMaterialCreator = function() {
        const form = document.getElementById('materialCreatorForm');
        if (form) form.reset();
        
        this.updateFieldVisibility('');
        
        const modalElement = document.getElementById('materialCreatorModal');
        if (modalElement) {
            const modal = new bootstrap.Modal(modalElement);
            modal.show();
        }
    }

};

MaterialConstructor.prototype.editMaterial = function(materialName) {
        const material = this.materials[materialName];
        if (!material) return;
        
        document.getElementById('materialName').value = material.name;
        document.getElementById('materialType').value = material.type;
        document.getElementById('materialDensity').value = material.density;
        document.getElementById('materialThermalConductivity').value = material.thermal_conductivity;
        document.getElementById('materialLifespan').value = material.lifespan || 50;
        document.getElementById('materialRecyclability').value = material.recyclability || 'Medium';
        document.getElementById('materialDescription').value = material.description || '';
        document.getElementById('materialFireResistance').value = material.fire_resistance_per_mm || 0;
        document.getElementById('materialHatchPattern').value = material.hatch_pattern || 'SOLID';
        document.getElementById('materialCO2Production').value = material.co2_production || 0;
        document.getElementById('materialCO2Transport').value = material.co2_transport || 0;
        document.getElementById('materialCO2Installation').value = material.co2_installation || 0;
        document.getElementById('materialCO2EndOfLife').value = material.co2_end_of_life || 0;
        
        this.updateFieldVisibility(material.type);
        if (material.strength_class) document.getElementById('materialQualityClass').value = material.strength_class;
        if (material.exposure_class) document.getElementById('materialEnvironmentalClass').value = material.exposure_class;
        if (material.reinforcement) document.getElementById('materialReinforcement').value = material.reinforcement;
        
        const modalElement = document.getElementById('materialCreatorModal');
        if (modalElement) {
            const modal = new bootstrap.Modal(modalElement);
            modal.show();
        }
    }

};

MaterialConstructor.prototype.updateFieldVisibility = function(materialType) {
        const environmentalClassRow = document.getElementById('materialEnvironmentalClassRow');
        const qualityClassRow = document.getElementById('materialQualityClassRow');
        const reinforcementRow = document.getElementById('materialReinforcementRow');
        
        [environmentalClassRow, qualityClassRow, reinforcementRow].forEach(row => {
            if (row) row.style.display = 'none';
        });
        
        switch (materialType) {
            case 'concrete':
                if (environmentalClassRow) environmentalClassRow.style.display = 'block';
                if (qualityClassRow) {
                    qualityClassRow.style.display = 'block';
                    this.updateQualityClassOptions('concrete');
                }
                if (reinforcementRow) reinforcementRow.style.display = 'block';
                break;
                
            case 'steel':
                if (environmentalClassRow) {
                    environmentalClassRow.style.display = 'block';
                    this.updateEnvironmentalClassOptions('steel');
                }
                if (qualityClassRow) {
                    qualityClassRow.style.display = 'block';
                    this.updateQualityClassOptions('steel');
                }
                break;
        }
    }
    
};
    
MaterialConstructor.prototype.updateQualityClassOptions = function(materialType) {
        const select = document.getElementById('materialQualityClass');
        if (!select) return;
        
        if (materialType === 'concrete') {
            select.innerHTML = `
                <option value="">Select class...</option>
                <option value="C20/25">C20/25</option>
                <option value="C25/30">C25/30</option>
                <option value="C30/37">C30/37</option>
                <option value="C35/45">C35/45</option>
                <option value="C40/50">C40/50</option>
            `;
        } else if (materialType === 'steel') {
            select.innerHTML = `
                <option value="">Select class...</option>
                <option value="S235">S235</option>
                <option value="S275">S275</option>
                <option value="S355">S355</option>
                <option value="S420">S420</option>
                <option value="S460">S460</option>
            `;
        }
    }
    
};
    
MaterialConstructor.prototype.updateEnvironmentalClassOptions = function(materialType) {
        const select = document.getElementById('materialEnvironmentalClass');
        if (!select) return;
        
        if (materialType === 'steel') {
            select.innerHTML = `
                <option value="">Select class...</option>
                <option value="C1">C1 - Very low corrosivity</option>
                <option value="C2">C2 - Low corrosivity</option>
                <option value="C3">C3 - Medium corrosivity</option>
                <option value="C4">C4 - High corrosivity</option>
                <option value="C5">C5 - Very high corrosivity</option>
            `;
        }
    }
    
};
    
MaterialConstructor.prototype.loadFunctionDefaults = function(materialType) {
        const densityField = document.getElementById('materialDensity');
        const thermalField = document.getElementById('materialThermalConductivity');
        const lifespanField = document.getElementById('materialLifespan');
        const recyclabilityField = document.getElementById('materialRecyclability');
        
        switch (materialType) {
            case 'concrete':
                if (densityField) densityField.value = 2400;
                if (thermalField) thermalField.value = 1.7;
                if (lifespanField) lifespanField.value = 100;
                if (recyclabilityField) recyclabilityField.value = 'High';
                break;
                
            case 'insulation':
                if (densityField) densityField.value = 40;
                if (thermalField) thermalField.value = 0.035;
                if (lifespanField) lifespanField.value = 50;
                if (recyclabilityField) recyclabilityField.value = 'Medium';
                break;
                
            case 'steel':
                if (densityField) densityField.value = 7850;
                if (thermalField) thermalField.value = 50;
                if (lifespanField) lifespanField.value = 75;
                if (recyclabilityField) recyclabilityField.value = 'High';
                break;
                
            case 'finish':
                if (densityField) densityField.value = 1800;
                if (thermalField) thermalField.value = 0.8;
                if (lifespanField) lifespanField.value = 30;
                if (recyclabilityField) recyclabilityField.value = 'Medium';
                break;
                
            case 'membrane':
                if (densityField) densityField.value = 900;
                if (thermalField) thermalField.value = 0.2;
                if (lifespanField) lifespanField.value = 20;
                if (recyclabilityField) recyclabilityField.value = 'Low';
                break;
        }
    }

};

MaterialConstructor.prototype.createMaterial = async function() {
        try {
            const formData = {
                name: document.getElementById('materialName').value.trim(),
                type: document.getElementById('materialType').value,
                density: parseFloat(document.getElementById('materialDensity').value),
                thermal_conductivity: parseFloat(document.getElementById('materialThermalConductivity').value),
                fire_resistance_per_mm: parseFloat(document.getElementById('materialFireResistance').value) || 0,
                hatch_pattern: document.getElementById('materialHatchPattern').value,
                description: document.getElementById('materialDescription').value.trim(),
                lifespan: parseInt(document.getElementById('materialLifespan').value) || 50,
                recyclability: document.getElementById('materialRecyclability').value,
                co2_production: parseFloat(document.getElementById('materialCO2Production').value) || 0,
                co2_transport: parseFloat(document.getElementById('materialCO2Transport').value) || 0,
                co2_installation: parseFloat(document.getElementById('materialCO2Installation').value) || 0,
                co2_end_of_life: parseFloat(document.getElementById('materialCO2EndOfLife').value) || 0
            };
            
            const qualityClass = document.getElementById('materialQualityClass').value;
            const envClass = document.getElementById('materialEnvironmentalClass').value;
            const reinforcement = document.getElementById('materialReinforcement').value.trim();
            
            if (qualityClass) formData.strength_class = qualityClass;
            if (envClass) formData.exposure_class = envClass;
            if (reinforcement) formData.reinforcement = reinforcement;
            
            formData.co2_factor = formData.co2_production + formData.co2_transport + formData.co2_installation + formData.co2_end_of_life;
            
            // For demo purposes, add to local materials without server call
            this.materials[formData.name] = formData;
            this.displayMaterials(Object.values(this.materials));
            
            const modalElement = document.getElementById('materialCreatorModal');
            if (modalElement) {
                const modal = bootstrap.Modal.getInstance(modalElement);
                if (modal) modal.hide();
            }
            
            console.log('Material created successfully:', formData.name);
        } catch (error) {
            console.error('Error creating material:', error);
            alert('Error creating material. Please try again.');
        }
    };

// Initialize the material constructor when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    window.materialConstructor = new MaterialConstructor();
});