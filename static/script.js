// Construction Design Automation Tool - Frontend JavaScript

class ConstructionTool {
    constructor() {
        this.builderLayers = [];
        this.materials = {};
        this.init();
        this.loadExamples();
        this.loadMaterials();
        this.loadUserMaterials();
    }

    init() {
        // Form submission
        document.getElementById('constructionForm').addEventListener('submit', (e) => {
            e.preventDefault();
            this.generateDrawing();
        });

        // Download buttons (will be activated after successful generation)
        document.addEventListener('click', (e) => {
            if (e.target.id === 'downloadBtn' || e.target.closest('#downloadBtn')) {
                this.downloadFile();
            }
            if (e.target.id === 'downloadPdfBtn' || e.target.closest('#downloadPdfBtn')) {
                this.downloadPdf();
            }
        });
    }

    async loadExamples() {
        try {
            const response = await fetch('/api/examples');
            const data = await response.json();

            if (data.success) {
                this.displayExamples(data.examples);
            }
        } catch (error) {
            console.error('Error loading examples:', error);
        }
    }

    async loadMaterials() {
        try {
            const response = await fetch('/api/materials');
            const data = await response.json();

            if (data.success) {
                this.materials = data.materials;
                this.displayMaterials(data.materials);
                this.populateLayerMaterialSelect();
            }
        } catch (error) {
            console.error('Error loading materials:', error);
        }
    }

    displayExamples(examples) {
        const container = document.getElementById('examples');
        
        container.innerHTML = examples.map(example => {
            const escapedDescription = example.description.replace(/'/g, "\\'").replace(/\n/g, '\\n');
            return `
                <div class="example-item" onclick="constructionTool.useExample('${escapedDescription}', '${example.element_name}')">
                    <div class="example-name">${example.name}</div>
                    <div class="example-description">${example.description.replace(/\n/g, '<br>')}</div>
                    <div class="example-element">Element: ${example.element_name}</div>
                </div>
            `;
        }).join('');
    }

    displayMaterials(materials) {
        const container = document.getElementById('materialsList');
        
        const materialItems = Object.entries(materials).map(([key, material]) => `
            <div class="material-item clickable" onclick="constructionTool.showMaterialDetails('${material.name}')">
                <div class="material-name">${material.name}</div>
                <div class="material-type">${material.type}</div>
                <div class="material-props">
                    ρ: ${material.density} kg/m³<br>
                    λ: ${material.thermal_conductivity} W/mK<br>
                    Fire: ${material.fire_resistance}<br>
                    <small class="text-success">CO₂: ${material.co2_factor} kg CO₂ eq/kg</small>
                </div>
                <div class="material-action">
                    <i class="fas fa-info-circle"></i> Click for details
                </div>
            </div>
        `).join('');
        
        container.innerHTML = materialItems;
    }

    useExample(description, elementName) {
        // Unescape the description
        const unescapedDescription = description.replace(/\\n/g, '\n').replace(/\\'/g, "'");
        document.getElementById('description').value = unescapedDescription;
        document.getElementById('elementName').value = elementName;
        
        // Highlight the form briefly
        const form = document.getElementById('constructionForm');
        form.style.backgroundColor = '#e3f2fd';
        setTimeout(() => {
            form.style.backgroundColor = '';
        }, 1000);
    }

    async generateDrawing() {
        const description = document.getElementById('description').value.trim();
        const elementName = document.getElementById('elementName').value.trim();
        const area = parseFloat(document.getElementById('area').value);

        // Validate input using the updated validation method
        const validationErrors = this.validateInput(description, elementName, area);
        if (validationErrors.length > 0) {
            this.showError(validationErrors.join('<br>'));
            return;
        }

        // Show loading state
        this.showLoading();

        try {
            const response = await fetch('/api/generate', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    description: description,
                    element_name: elementName,
                    area: area
                })
            });

            const data = await response.json();

            if (data.success) {
                this.showSuccess(data);
            } else {
                this.showError(data.error || 'Unknown error occurred');
            }

        } catch (error) {
            console.error('Error generating drawing:', error);
            this.showError('Network error: Could not connect to server');
        }
    }

    showLoading() {
        document.getElementById('results').classList.add('d-none');
        document.getElementById('errorAlert').classList.add('d-none');
        document.getElementById('successResults').classList.add('d-none');
        document.getElementById('loadingSpinner').classList.remove('d-none');
    }

    showError(message) {
        document.getElementById('loadingSpinner').classList.add('d-none');
        document.getElementById('successResults').classList.add('d-none');
        document.getElementById('results').classList.add('d-none');
        
        document.getElementById('errorMessage').textContent = message;
        document.getElementById('errorAlert').classList.remove('d-none');
    }

    showSuccess(data) {
        document.getElementById('loadingSpinner').classList.add('d-none');
        document.getElementById('errorAlert').classList.add('d-none');
        document.getElementById('results').classList.add('d-none');
        
        // Store download path for later use
        this.downloadPath = data.dwg_path;
        this.dwgAvailable = data.dwg_available;
        // Store last construction layers for PDF generation (material-based)
        try {
            if (data && data.construction && Array.isArray(data.construction.layers)) {
                this.lastConstructionLayers = data.construction.layers;
            }
        } catch(_) {}
        
        // Display SVG drawing if available
        if (data.svg_content) {
            this.displaySVGDrawing(data.svg_content);
        }
        
        // Display construction properties
        this.displayConstructionProperties(data.construction);
        
        // Display layers information
        this.displayLayersInfo(data.construction.layers);
        
        // Update download button based on DWG availability
        this.updateDownloadButton();
        
        document.getElementById('successResults').classList.remove('d-none');
        document.getElementById('successResults').classList.add('fade-in');
    }

    displayConstructionProperties(construction) {
        const properties = construction.properties;
        
        const propertiesHtml = `
            <div class="properties-grid">
                <div class="property-item">
                    <div class="property-value">${properties.total_thickness.toFixed(0)}</div>
                    <div class="property-label">Total Thickness</div>
                    <div class="property-unit">mm</div>
                </div>
                <div class="property-item">
                    <div class="property-value">${properties.weight.toFixed(0)}</div>
                    <div class="property-label">Weight</div>
                    <div class="property-unit">kg/m²</div>
                </div>
                <div class="property-item">
                    <div class="property-value">${properties.thermal_conductivity.toFixed(3)}</div>
                    <div class="property-label">U-Value</div>
                    <div class="property-unit">W/m²K</div>
                </div>
                <div class="property-item">
                    <div class="property-value">${properties.fire_resistance}</div>
                    <div class="property-label">Fire Resistance</div>
                    <div class="property-unit"></div>
                </div>
                <div class="property-item">
                    <div class="property-value">${properties.layers_count}</div>
                    <div class="property-label">Layers</div>
                    <div class="property-unit">count</div>
                </div>
                <div class="property-item">
                    <div class="property-value">${construction.name}</div>
                    <div class="property-label">Element Code</div>
                    <div class="property-unit"></div>
                </div>
            </div>
            <div class="co2-section mt-3">
                <h6><i class="fas fa-leaf me-2 text-success"></i>CO₂ Environmental Impact</h6>
                <div class="properties-grid">
                    <div class="property-item">
                        <div class="property-value">${properties.area.toFixed(1)}</div>
                        <div class="property-label">Construction Area</div>
                        <div class="property-unit">m²</div>
                    </div>
                    <div class="property-item">
                        <div class="property-value">${properties.co2_per_sqm.toFixed(1)}</div>
                        <div class="property-label">CO₂ per m²</div>
                        <div class="property-unit">kg CO₂ eq/m²</div>
                    </div>
                    <div class="property-item co2-total">
                        <div class="property-value text-primary">${properties.co2_total.toFixed(0)}</div>
                        <div class="property-label">Total CO₂ Impact</div>
                        <div class="property-unit">kg CO₂ eq</div>
                    </div>
                    <div class="property-item">
                        <div class="property-value">${(properties.co2_total/1000).toFixed(2)}</div>
                        <div class="property-label">Tonnes CO₂ eq</div>
                        <div class="property-unit">tonnes</div>
                    </div>
                </div>
            </div>
        `;
        
        document.getElementById('constructionProperties').innerHTML = propertiesHtml;
    }

    displayLayersInfo(layers) {
        const layersHtml = layers.map((layer, index) => `
            <div class="layer-item">
                <div class="layer-number">${index + 1}</div>
                <div class="layer-info">
                    <div class="layer-material">${layer.material_name || layer.material}</div>
                    <div class="layer-thickness">${layer.thickness}mm thick</div>
                    <div class="layer-properties">
                        <small class="text-muted">
                            ρ: ${layer.density || 'N/A'} kg/m³ | 
                            λ: ${layer.thermal_conductivity || 'N/A'} W/mK | 
                            Weight: ${layer.weight_per_sqm ? layer.weight_per_sqm.toFixed(1) : 'N/A'} kg/m²
                        </small>
                    </div>
                    ${layer.co2_per_sqm ? `<div class="layer-co2"><small class="text-success">CO₂: ${layer.co2_per_sqm.toFixed(2)} kg CO₂ eq/m²</small></div>` : ''}
                </div>
            </div>
        `).join('');
        
        document.getElementById('layersInfo').innerHTML = layersHtml;
    }

    displaySVGDrawing(svgContent) {
        // Create or update SVG display area
        let svgContainer = document.getElementById('svgContainer');
        if (!svgContainer) {
            // Add SVG container to the success results section
            const successResults = document.getElementById('successResults');
            const svgSection = document.createElement('div');
            svgSection.innerHTML = `
                <div class="card mb-3">
                    <div class="card-header">
                        <h6 class="mb-0">
                            <i class="fas fa-eye me-2"></i>
                            Construction Drawing
                        </h6>
                    </div>
                    <div class="card-body text-center">
                        <div id="svgContainer" class="svg-drawing-container">
                            <!-- SVG will be inserted here -->
                        </div>
                    </div>
                </div>
            `;
            // Insert before the construction properties
            const propertiesCard = successResults.querySelector('.card');
            successResults.insertBefore(svgSection, propertiesCard);
            svgContainer = document.getElementById('svgContainer');
        }
        
        // Insert the SVG content
        svgContainer.innerHTML = svgContent;
        
        // Make SVG responsive
        const svg = svgContainer.querySelector('svg');
        if (svg) {
            svg.style.maxWidth = '100%';
            svg.style.height = 'auto';
            svg.style.border = '1px solid #ddd';
            svg.style.borderRadius = '4px';
        }
    }

    updateDownloadButton() {
        const downloadBtn = document.getElementById('downloadBtn');
        if (this.dwgAvailable && this.downloadPath) {
            downloadBtn.innerHTML = '<i class="fas fa-download me-2"></i>Download DWG File';
            downloadBtn.className = 'btn btn-success';
            downloadBtn.disabled = false;
        } else {
            downloadBtn.innerHTML = '<i class="fas fa-exclamation-triangle me-2"></i>DWG Generation Failed';
            downloadBtn.className = 'btn btn-warning';
            downloadBtn.disabled = true;
            downloadBtn.title = 'DWG generation encountered an error. SVG drawing is available above.';
        }
    }

    async downloadFile() {
        if (!this.dwgAvailable || !this.downloadPath) {
            this.showError('DWG file is not available for download. Please use the SVG visualization above.');
            return;
        }

        try {
            // Send POST request to download endpoint
            const response = await fetch('/api/download', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    file_path: this.downloadPath
                })
            });

            if (response.ok) {
                // Create blob from response and trigger download
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const link = document.createElement('a');
                link.href = url;
                link.download = this.downloadPath.split('/').pop();
                document.body.appendChild(link);
                link.click();
                document.body.removeChild(link);
                window.URL.revokeObjectURL(url);
            } else {
                const errorData = await response.json();
                this.showError('Download failed: ' + (errorData.error || 'Unknown error'));
            }
            
        } catch (error) {
            console.error('Error downloading file:', error);
            this.showError('Error downloading file: ' + error.message);
        }
    }

    async downloadPdf() {
        try {
            // Get current form data for PDF generation
            const description = (document.getElementById('description')?.value || '').trim();
            const elementNameRaw = (document.getElementById('elementName')?.value || '').trim();
            const elementName = elementNameRaw || 'VS-01';
            const area = parseFloat(document.getElementById('area')?.value) || 100;

            // Prefer material-based generation if we have layers from last result
            if (!(Array.isArray(this.lastConstructionLayers) && this.lastConstructionLayers.length > 0) && !description) {
                this.showError('No construction data available for PDF generation');
                return;
            }

            let payload;
            if (Array.isArray(this.lastConstructionLayers) && this.lastConstructionLayers.length > 0) {
                const layers = this.lastConstructionLayers.map(l => ({
                    material_name: l.material,
                    thickness: l.thickness,
                    position: l.position
                }));
                payload = { element_name: elementName, area, layers };
            } else {
                // Fallback to legacy description-based generation
                payload = { description, element_name: elementName, area };
            }

            // Send POST request to PDF generation endpoint
            const response = await fetch('/api/generate-pdf', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            if (response.ok) {
                // Create blob from response and trigger download
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const link = document.createElement('a');
                link.href = url;
                link.download = `${elementName}_construction_report.pdf`;
                document.body.appendChild(link);
                link.click();
                document.body.removeChild(link);
                window.URL.revokeObjectURL(url);
            } else {
                const errorData = await response.json();
                this.showError('PDF generation failed: ' + (errorData.error || 'Unknown error'));
            }
            
        } catch (error) {
            console.error('Error generating PDF:', error);
            this.showError('Error generating PDF: ' + error.message);
        }
    }

    // Utility method to format numbers
    formatNumber(num, decimals = 2) {
        return parseFloat(num).toFixed(decimals);
    }

    // Method to validate input before submission
    validateInput(description, elementName, area) {
        const errors = [];
        
        if (!description || description.length < 10) {
            errors.push('Description must be at least 10 characters long');
        }
        
        if (!elementName || elementName.length < 2) {
            errors.push('Element name must be at least 2 characters long');
        }
        
        if (!area || isNaN(area) || area <= 0) {
            errors.push('Area must be a valid number greater than 0');
        }
        
        // Check for thickness mentions in description
        const thicknessPattern = /\d+\s*mm/gi;
        if (!thicknessPattern.test(description)) {
            errors.push('Description should include layer thicknesses (e.g., "100mm")');
        }
        
        return errors;
    }

    async showMaterialDetails(materialName) {
        try {
            const response = await fetch(`/api/material/${encodeURIComponent(materialName)}`);
            const data = await response.json();
            
            if (data.success) {
                this.displayMaterialModal(data.material);
            } else {
                this.showError('Failed to load material details: ' + data.error);
            }
        } catch (error) {
            console.error('Error loading material details:', error);
            this.showError('Error loading material details: ' + error.message);
        }
    }

    displayMaterialModal(material) {
        document.getElementById('materialName').textContent = material.name;
        
        const modalContent = `
            <div class="row">
                <div class="col-md-6">
                    <h6><i class="fas fa-cog me-2"></i>Basic Properties</h6>
                    <div class="property-list">
                        <div class="property-row">
                            <span class="property-label">Material Type:</span>
                            <span class="property-value">${material.type}</span>
                        </div>
                        <div class="property-row">
                            <span class="property-label">Density:</span>
                            <span class="property-value">${material.basic_properties.density} kg/m³</span>
                        </div>
                        <div class="property-row">
                            <span class="property-label">Thermal Conductivity:</span>
                            <span class="property-value">${material.basic_properties.thermal_conductivity} W/mK</span>
                        </div>
                        <div class="property-row">
                            <span class="property-label">Fire Resistance:</span>
                            <span class="property-value">${material.basic_properties.fire_resistance}</span>
                        </div>
                        <div class="property-row">
                            <span class="property-label">Expected Lifespan:</span>
                            <span class="property-value">${material.environmental_impact.lifespan} years</span>
                        </div>
                    </div>
                </div>
                <div class="col-md-6">
                    <h6><i class="fas fa-leaf me-2 text-success"></i>Environmental Impact</h6>
                    <div class="property-list">
                        <div class="property-row highlight">
                            <span class="property-label">Total CO₂ Impact:</span>
                            <span class="property-value text-primary"><strong>${material.environmental_impact.total_co2} kg CO₂ eq/kg</strong></span>
                        </div>
                        <div class="property-row">
                            <span class="property-label">Recyclability:</span>
                            <span class="property-value badge bg-${this.getRecyclabilityColor(material.environmental_impact.recyclability)}">${material.environmental_impact.recyclability}</span>
                        </div>
                    </div>
                    
                    <h6 class="mt-4"><i class="fas fa-chart-pie me-2"></i>CO₂ Lifecycle Breakdown</h6>
                    <div class="co2-breakdown">
                        <div class="breakdown-item">
                            <div class="breakdown-bar">
                                <div class="breakdown-fill" style="width: ${this.getPercentage(material.environmental_impact.lifecycle_breakdown.production, material.environmental_impact.total_co2)}%"></div>
                            </div>
                            <div class="breakdown-label">
                                <span>Production (A1-A3)</span>
                                <span class="breakdown-value">${material.environmental_impact.lifecycle_breakdown.production} kg CO₂ eq/kg</span>
                            </div>
                        </div>
                        <div class="breakdown-item">
                            <div class="breakdown-bar">
                                <div class="breakdown-fill transport" style="width: ${this.getPercentage(material.environmental_impact.lifecycle_breakdown.transport, material.environmental_impact.total_co2)}%"></div>
                            </div>
                            <div class="breakdown-label">
                                <span>Transport (A4)</span>
                                <span class="breakdown-value">${material.environmental_impact.lifecycle_breakdown.transport} kg CO₂ eq/kg</span>
                            </div>
                        </div>
                        <div class="breakdown-item">
                            <div class="breakdown-bar">
                                <div class="breakdown-fill installation" style="width: ${this.getPercentage(material.environmental_impact.lifecycle_breakdown.installation, material.environmental_impact.total_co2)}%"></div>
                            </div>
                            <div class="breakdown-label">
                                <span>Installation (A5)</span>
                                <span class="breakdown-value">${material.environmental_impact.lifecycle_breakdown.installation} kg CO₂ eq/kg</span>
                            </div>
                        </div>
                        <div class="breakdown-item">
                            <div class="breakdown-bar">
                                <div class="breakdown-fill end-of-life" style="width: ${this.getPercentage(material.environmental_impact.lifecycle_breakdown.end_of_life, material.environmental_impact.total_co2)}%"></div>
                            </div>
                            <div class="breakdown-label">
                                <span>End of Life (C1-C4)</span>
                                <span class="breakdown-value">${material.environmental_impact.lifecycle_breakdown.end_of_life} kg CO₂ eq/kg</span>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
            
            <div class="row mt-4">
                <div class="col-12">
                    <div class="alert alert-info">
                        <i class="fas fa-info-circle me-2"></i>
                        <strong>Description:</strong> ${material.description}
                    </div>
                </div>
            </div>
        `;
        
        document.getElementById('materialDetails').innerHTML = modalContent;
        
        // Show the modal
        const modal = new bootstrap.Modal(document.getElementById('materialModal'));
        modal.show();
    }

    getRecyclabilityColor(recyclability) {
        switch(recyclability.toLowerCase()) {
            case 'high': return 'success';
            case 'medium': return 'warning';
            case 'low': return 'danger';
            default: return 'secondary';
        }
    }

    getPercentage(value, total) {
        if (total <= 0) return 0;
        return Math.max(5, (Math.abs(value) / Math.abs(total)) * 100); // Minimum 5% for visibility
    }

    // Layer Builder Functions
    openLayerBuilder() {
        this.builderLayers = [];
        this.updateLayersList();
        this.updateDescriptionPreview();
        
        const modal = new bootstrap.Modal(document.getElementById('layerBuilderModal'));
        modal.show();
    }

    populateLayerMaterialSelect() {
        const select = document.getElementById('layerMaterial');
        if (!select || !this.materials) return;
        
        // Clear existing options except the first one
        select.innerHTML = '<option value="">Select material...</option>';
        
        // Add materials grouped by type
        const materialsByType = {};
        Object.entries(this.materials).forEach(([key, material]) => {
            const type = material.type || 'other';
            if (!materialsByType[type]) {
                materialsByType[type] = [];
            }
            materialsByType[type].push({...material, key: key}); // Add the key for lookup
        });
        
        // Add options grouped by type
        Object.entries(materialsByType).forEach(([type, materials]) => {
            const optgroup = document.createElement('optgroup');
            optgroup.label = type.charAt(0).toUpperCase() + type.slice(1);
            
            materials.forEach(material => {
                const option = document.createElement('option');
                option.value = material.key; // Use the key for lookup
                option.textContent = `${material.name} (${material.density} kg/m³)`;
                optgroup.appendChild(option);
            });
            
            select.appendChild(optgroup);
        });
    }

    addLayer() {
        console.log('Adding layer...'); // Debug log
        const materialSelect = document.getElementById('layerMaterial');
        const thicknessInput = document.getElementById('layerThickness');
        
        if (!materialSelect || !thicknessInput) {
            console.error('Material select or thickness input not found');
            return;
        }
        
        const materialName = materialSelect.value;
        const thickness = parseFloat(thicknessInput.value);
        
        console.log('Material name:', materialName, 'Thickness:', thickness); // Debug log
        
        // Validation
        if (!materialName) {
            this.showError('Please select a material');
            return;
        }
        
        if (!thickness || thickness <= 0) {
            this.showError('Please enter a valid thickness');
            return;
        }
        
        // Get material details using the material key
        const material = this.materials[materialName];
        
        console.log('Found material:', material); // Debug log
        
        if (!material) {
            this.showError('Selected material not found: ' + materialName);
            console.error('Available materials:', Object.keys(this.materials));
            return;
        }
        
        // Add layer to list
        const layer = {
            id: Date.now(), // Simple unique ID
            material: material,
            thickness: thickness,
            position: this.builderLayers.length
        };
        
        this.builderLayers.push(layer);
        console.log('Layer added, total layers:', this.builderLayers.length); // Debug log
        
        // Reset form
        materialSelect.value = '';
        thicknessInput.value = '';
        
        // Update UI
        this.updateLayersList();
        this.updateDescriptionPreview();
    }

    removeLayer(layerId) {
        this.builderLayers = this.builderLayers.filter(layer => layer.id !== layerId);
        this.updateLayersList();
        this.updateDescriptionPreview();
    }

    moveLayer(layerId, direction) {
        const currentIndex = this.builderLayers.findIndex(layer => layer.id === layerId);
        if (currentIndex === -1) return;
        
        let newIndex;
        if (direction === 'up' && currentIndex > 0) {
            newIndex = currentIndex - 1;
        } else if (direction === 'down' && currentIndex < this.builderLayers.length - 1) {
            newIndex = currentIndex + 1;
        } else {
            return; // No movement needed
        }
        
        // Swap layers
        [this.builderLayers[currentIndex], this.builderLayers[newIndex]] = 
        [this.builderLayers[newIndex], this.builderLayers[currentIndex]];
        
        this.updateLayersList();
        this.updateDescriptionPreview();
    }

    updateLayersList() {
        const container = document.getElementById('layersList');
        
        if (this.builderLayers.length === 0) {
            container.innerHTML = `
                <div class="text-center text-muted py-4">
                    <i class="fas fa-layer-group fa-2x mb-2"></i>
                    <p class="mb-0">No layers added yet</p>
                    <small>Add materials to build your construction</small>
                </div>
            `;
            return;
        }
        
        const layersHTML = this.builderLayers.map((layer, index) => `
            <div class="layer-item" data-layer-id="${layer.id}">
                <div class="layer-content">
                    <div class="layer-info">
                        <div class="layer-material">
                            <strong>${layer.material.name}</strong>
                            <span class="badge bg-secondary ms-2">${layer.material.type}</span>
                        </div>
                        <div class="layer-details">
                            <span class="layer-thickness">${layer.thickness}mm</span>
                            <small class="text-muted ms-2">
                                ρ: ${layer.material.density} kg/m³, 
                                λ: ${layer.material.thermal_conductivity} W/mK
                            </small>
                        </div>
                    </div>
                    <div class="layer-controls">
                        <div class="btn-group btn-group-sm">
                            <button type="button" class="btn btn-outline-primary" 
                                    onclick="constructionTool.moveLayer(${layer.id}, 'up')"
                                    ${index === 0 ? 'disabled' : ''}>
                                <i class="fas fa-arrow-up"></i>
                            </button>
                            <button type="button" class="btn btn-outline-primary" 
                                    onclick="constructionTool.moveLayer(${layer.id}, 'down')"
                                    ${index === this.builderLayers.length - 1 ? 'disabled' : ''}>
                                <i class="fas fa-arrow-down"></i>
                            </button>
                            <button type="button" class="btn btn-outline-danger" 
                                    onclick="constructionTool.removeLayer(${layer.id})">
                                <i class="fas fa-trash"></i>
                            </button>
                        </div>
                    </div>
                </div>
                <div class="layer-position">Layer ${index + 1}</div>
            </div>
        `).join('');
        
        container.innerHTML = layersHTML;
    }

    updateDescriptionPreview() {
        const preview = document.getElementById('descriptionPreview');
        const useBtn = document.getElementById('useDescriptionBtn');
        const saveBtn = document.getElementById('saveConstructionBtn');
        
        if (this.builderLayers.length === 0) {
            preview.innerHTML = '<em class="text-muted">Add layers to see generated description...</em>';
            useBtn.disabled = true;
            saveBtn.disabled = true;
            return;
        }
        
        // Generate description in numbered format (1. 2. 3...)
        const layerDescriptions = this.builderLayers.map((layer, index) => 
            `${index + 1}. ${layer.thickness}mm ${layer.material.name}`
        );
        
        const description = layerDescriptions.join('\n');
        
        preview.textContent = description;
        useBtn.disabled = false;
        saveBtn.disabled = false;
    }

    clearAllLayers() {
        if (this.builderLayers.length === 0) return;
        
        if (confirm('Are you sure you want to remove all layers?')) {
            this.builderLayers = [];
            this.updateLayersList();
            this.updateDescriptionPreview();
        }
    }

    useGeneratedDescription() {
        if (this.builderLayers.length === 0) {
            this.showError('Please add at least one layer');
            return;
        }
        
        const preview = document.getElementById('descriptionPreview');
        const description = preview.textContent;
        
        // Set the description in the main form
        document.getElementById('description').value = description;
        
        // Close the modal
        const modal = bootstrap.Modal.getInstance(document.getElementById('layerBuilderModal'));
        if (modal) {
            modal.hide();
        }
        
        // Show success message
        const alert = document.createElement('div');
        alert.className = 'alert alert-success alert-dismissible fade show mt-2';
        alert.innerHTML = `
            <i class="fas fa-check me-2"></i>
            Construction description has been generated and added to the form!
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        const form = document.getElementById('constructionForm');
        form.insertBefore(alert, form.firstChild);
        
        // Auto-dismiss after 5 seconds
        setTimeout(() => {
            if (alert.parentNode) {
                alert.remove();
            }
        }, 5000);
    }

    async saveConstruction() {
        if (this.builderLayers.length === 0) {
            this.showError('Please add at least one layer before saving');
            return;
        }

        // Prompt for construction name
        const name = prompt('Enter a name for this construction:');
        if (!name || !name.trim()) {
            return;
        }

        const preview = document.getElementById('descriptionPreview');
        const description = preview.textContent;
        
        // Generate element name based on layers (simple logic)
        const totalThickness = this.builderLayers.reduce((sum, layer) => sum + layer.thickness, 0);
        const hasInsulation = this.builderLayers.some(layer => layer.material.type === 'insulation');
        let elementName = 'CS-01'; // Construction Saved
        
        if (hasInsulation && totalThickness > 200) {
            elementName = 'VS-USER'; // User exterior wall
        } else if (totalThickness > 150) {
            elementName = 'PL-USER'; // User floor/roof
        } else {
            elementName = 'VS-USER'; // User interior wall
        }

        try {
            const response = await fetch('/api/save_construction', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    name: name.trim(),
                    description: description,
                    element_name: elementName,
                    layers_data: this.builderLayers.map(layer => ({
                        material_name: layer.material.name,
                        thickness: layer.thickness,
                        position: layer.position
                    })),
                    add_to_examples: true
                })
            });

            const data = await response.json();

            if (data.success) {
                // Show success message
                const alert = document.createElement('div');
                alert.className = 'alert alert-success alert-dismissible fade show mt-2';
                alert.innerHTML = `
                    <i class="fas fa-check me-2"></i>
                    Construction "${name}" saved and added to examples!
                    <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
                `;
                
                const modal = document.querySelector('#layerBuilderModal .modal-body');
                modal.insertBefore(alert, modal.firstChild);
                
                // Reload examples to show the new one
                this.loadExamples();
                
                // Auto-dismiss after 5 seconds
                setTimeout(() => {
                    if (alert.parentNode) {
                        alert.remove();
                    }
                }, 5000);
            } else {
                this.showError('Failed to save construction: ' + data.error);
            }
        } catch (error) {
            console.error('Error saving construction:', error);
            this.showError('Error saving construction: ' + error.message);
        }
    }

    // =================== MATERIAL MANAGEMENT ===================
    
    async loadUserMaterials() {
        try {
            const response = await fetch('/api/user/materials');
            const data = await response.json();

            if (data.success) {
                this.displayUserMaterials(data.user_materials, data.public_materials);
            }
        } catch (error) {
            console.error('Error loading user materials:', error);
        }
    }

    displayUserMaterials(userMaterials, publicMaterials) {
        const container = document.getElementById('userMaterialsList');
        const noMaterialsMsg = document.getElementById('noUserMaterials');
        
        const allUserMaterials = [...userMaterials, ...publicMaterials];
        
        if (allUserMaterials.length === 0) {
            container.style.display = 'none';
            noMaterialsMsg.style.display = 'block';
            return;
        }
        
        container.style.display = 'grid';
        noMaterialsMsg.style.display = 'none';
        
        const materialItems = allUserMaterials.map(material => {
            const isPublic = material.is_public;
            const badgeClass = isPublic ? 'bg-success' : 'bg-info';
            const badgeText = isPublic ? 'Public' : 'Personal';
            
            return `
                <div class="material-item user-material clickable" onclick="constructionTool.showMaterialDetails('${material.name}')">
                    <div class="material-header">
                        <div class="material-name">${material.name}</div>
                        <span class="badge ${badgeClass}">${badgeText}</span>
                    </div>
                    <div class="material-type">${material.material_type}</div>
                    <div class="material-props">
                        ρ: ${material.density} kg/m³<br>
                        λ: ${material.thermal_conductivity} W/mK<br>
                        CO₂: ${material.co2_factor} kg/kg
                    </div>
                    <div class="material-actions">
                        ${!isPublic ? `<button class="btn btn-sm btn-outline-danger" onclick="event.stopPropagation(); constructionTool.deleteUserMaterial(${material.id})">
                            <i class="fas fa-trash"></i>
                        </button>` : ''}
                    </div>
                </div>
            `;
        }).join('');
        
        container.innerHTML = materialItems;
    }

    openMaterialCreator() {
        // Reset form
        document.getElementById('materialCreatorForm').reset();
        
        // Show modal
        const modal = new bootstrap.Modal(document.getElementById('materialCreatorModal'));
        modal.show();
    }

    // Alias for createMaterial function (for compatibility with HTML template)
    createUserMaterial() {
        return this.createMaterial();
    }

    async createMaterial() {
        try {
            // Get form data including Estonian construction properties
            const formData = {
                name: document.getElementById('materialName').value.trim(),
                material_type: document.getElementById('materialType').value,
                density: parseFloat(document.getElementById('materialDensity').value),
                thermal_conductivity: parseFloat(document.getElementById('materialThermalConductivity').value),
                fire_resistance_per_mm: parseFloat(document.getElementById('materialFireResistance').value) || 0,
                hatch_pattern: document.getElementById('materialHatchPattern').value,
                co2_factor: parseFloat(document.getElementById('materialCO2Factor').value) || 0,
                recyclability: document.getElementById('materialRecyclability').value,
                lifespan: parseInt(document.getElementById('materialLifespan').value) || 50,
                description: document.getElementById('materialDescription').value.trim(),
                co2_production: parseFloat(document.getElementById('materialCO2Production').value) || 0,
                co2_transport: parseFloat(document.getElementById('materialCO2Transport').value) || 0,
                co2_installation: parseFloat(document.getElementById('materialCO2Installation').value) || 0,
                co2_end_of_life: parseFloat(document.getElementById('materialCO2EndOfLife').value) || 0,
                
                // Estonian construction properties  
                function: document.getElementById('materialType').value,
                profile_width: document.getElementById('materialProfile').value.trim(),
                step: document.getElementById('materialStep').value.trim(),
                layer_descriptions: document.getElementById('materialLayerDescriptions').value.trim(),
                keskkonnaklass: document.getElementById('materialEnvironmentalClass').value,
                kvaliteediklass: document.getElementById('materialQualityClass').value,
                reinforcement: document.getElementById('materialReinforcement').value.trim(),
                example_product: document.getElementById('materialExampleProduct').value.trim(),
                sd_value: parseFloat(document.getElementById('materialSDValue').value) || null
            };

            // Validation
            if (!formData.name || !formData.material_type || !formData.density || !formData.thermal_conductivity) {
                this.showError('Please fill in all required fields (marked with *)');
                return;
            }

            const response = await fetch('/api/material/create/enhanced', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(formData)
            });

            const data = await response.json();

            if (data.success) {
                // Close modal
                const modal = bootstrap.Modal.getInstance(document.getElementById('materialCreatorModal'));
                modal.hide();
                
                // Reload materials
                this.loadUserMaterials();
                this.loadMaterials(); // Refresh main materials list too
                
                // Show success message
                this.showSuccess({ message: data.message });
            } else {
                this.showError(data.error || 'Failed to create material');
            }

        } catch (error) {
            console.error('Error creating material:', error);
            this.showError('Failed to create material: ' + error.message);
        }
    }

    async loadFunctionDefaults() {
        const materialTypeSelect = document.getElementById('materialType');
        const selectedType = materialTypeSelect.value;
        
        if (!selectedType) {
            this.resetFormFields();
            return;
        }

        // Show/hide fields based on material type
        this.updateFieldVisibility(selectedType);

        try {
            const response = await fetch(`/api/material/defaults/${selectedType}`);
            const data = await response.json();

            if (data && data.success && data.defaults) {
                const defaults = data.defaults;
                
                // Auto-populate fields based on defaults
                if (defaults.profile_width) {
                    document.getElementById('materialProfile').value = defaults.profile_width;
                }
                if (defaults.step) {
                    document.getElementById('materialStep').value = defaults.step;
                }
                if (defaults.keskkonnaklass) {
                    document.getElementById('materialEnvironmentalClass').value = defaults.keskkonnaklass;
                }
                if (defaults.kvaliteediklass) {
                    document.getElementById('materialQualityClass').value = defaults.kvaliteediklass;
                }
                if (defaults.reinforcement) {
                    document.getElementById('materialReinforcement').value = defaults.reinforcement;
                }
                if (defaults.example_product) {
                    document.getElementById('materialExampleProduct').value = defaults.example_product;
                }
                if (defaults.layer_descriptions) {
                    document.getElementById('materialLayerDescriptions').value = defaults.layer_descriptions;
                }
                if (defaults.sd_value !== null && defaults.sd_value !== undefined) {
                    document.getElementById('materialSDValue').value = defaults.sd_value;
                }
                
                // Auto-populate basic material properties
                if (defaults.density) {
                    document.getElementById('materialDensity').value = defaults.density;
                }
                if (defaults.thermal_conductivity) {
                    document.getElementById('materialThermalConductivity').value = defaults.thermal_conductivity;
                }
                if (defaults.co2_factor) {
                    document.getElementById('materialCO2Factor').value = defaults.co2_factor;
                }
                if (defaults.fire_resistance_per_mm) {
                    document.getElementById('materialFireResistance').value = defaults.fire_resistance_per_mm;
                }
                
                // Show notification
                this.showSuccess({ message: `Default values loaded for ${selectedType}` });
            }
        } catch (error) {
            console.error('Error loading function defaults:', error);
            this.showError('Failed to load material defaults');
        }
    }

    updateFieldVisibility(materialType) {
        // Get all field containers
        const environmentalClassRow = document.getElementById('materialEnvironmentalClass').closest('.mb-3');
        const qualityClassRow = document.getElementById('materialQualityClass').closest('.mb-3');
        const reinforcementRow = document.getElementById('materialReinforcement').closest('.mb-3');
        const sdValueRow = document.getElementById('materialSDValue').closest('.mb-3');
        const thermalConductivityRow = document.getElementById('materialThermalConductivity').closest('.mb-3');
        
        // Reset all to hidden
        [environmentalClassRow, qualityClassRow, reinforcementRow, sdValueRow].forEach(row => {
            if (row) row.style.display = 'none';
        });
        
        // Show thermal conductivity for insulation
        if (thermalConductivityRow) {
            thermalConductivityRow.style.display = materialType === 'insulation' ? 'block' : 'none';
        }
        
        // Show specific fields based on material type
        switch (materialType) {
            case 'concrete':
                if (environmentalClassRow) environmentalClassRow.style.display = 'block';
                if (qualityClassRow) {
                    qualityClassRow.style.display = 'block';
                    // Update quality class options for concrete
                    this.updateQualityClassOptions('concrete');
                }
                if (reinforcementRow) reinforcementRow.style.display = 'block';
                break;
                
            case 'steel':
                if (environmentalClassRow) {
                    environmentalClassRow.style.display = 'block';
                    // Update environmental class options for steel
                    this.updateEnvironmentalClassOptions('steel');
                }
                if (qualityClassRow) {
                    qualityClassRow.style.display = 'block';
                    // Update quality class options for steel
                    this.updateQualityClassOptions('steel');
                }
                break;
                
            case 'vapour_barrier':
            case 'waterproofing':
                if (sdValueRow) sdValueRow.style.display = 'block';
                break;
                
            case 'insulation':
                if (thermalConductivityRow) thermalConductivityRow.style.display = 'block';
                break;
                
            case 'masonry':
                if (environmentalClassRow) environmentalClassRow.style.display = 'block';
                break;
        }
    }

    updateQualityClassOptions(materialType) {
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
                <option value="C45/55">C45/55</option>
                <option value="C50/60">C50/60</option>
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

    updateEnvironmentalClassOptions(materialType) {
        const select = document.getElementById('materialEnvironmentalClass');
        if (!select) return;
        
        if (materialType === 'steel') {
            select.innerHTML = `
                <option value="">Select class...</option>
                <option value="C1">C1 - Very low</option>
                <option value="C2">C2 - Low</option>
                <option value="C3">C3 - Medium</option>
                <option value="C4">C4 - High</option>
                <option value="C5">C5 - Very high</option>
            `;
        } else {
            // Default concrete environmental classes
            select.innerHTML = `
                <option value="">Select class...</option>
                <option value="XC1">XC1 - Dry or permanently wet</option>
                <option value="XC2">XC2 - Wet, rarely dry</option>
                <option value="XC3">XC3 - Moderate humidity</option>
                <option value="XC4">XC4 - Cyclic wet and dry</option>
                <option value="XD1">XD1 - Moderate humidity</option>
                <option value="XD2">XD2 - Wet, rarely dry</option>
                <option value="XD3">XD3 - Cyclic wet and dry</option>
                <option value="XF1">XF1 - Moderate water saturation</option>
                <option value="XF2">XF2 - Moderate water saturation with de-icing</option>
                <option value="XF3">XF3 - High water saturation</option>
                <option value="XF4">XF4 - High water saturation with de-icing</option>
            `;
        }
    }

    resetFormFields() {
        // Reset all form fields to default state
        document.getElementById('materialProfile').value = '';
        document.getElementById('materialStep').value = '';
        document.getElementById('materialEnvironmentalClass').value = '';
        document.getElementById('materialQualityClass').value = '';
        document.getElementById('materialReinforcement').value = '';
        document.getElementById('materialExampleProduct').value = '';
        document.getElementById('materialLayerDescriptions').value = '';
        document.getElementById('materialSDValue').value = '';
        document.getElementById('materialDensity').value = '';
        document.getElementById('materialThermalConductivity').value = '';
        document.getElementById('materialCO2Factor').value = '';
        document.getElementById('materialFireResistance').value = '';
        
        // Show all fields by default
        const allRows = [
            document.getElementById('materialEnvironmentalClass').closest('.mb-3'),
            document.getElementById('materialQualityClass').closest('.mb-3'),
            document.getElementById('materialReinforcement').closest('.mb-3'),
            document.getElementById('materialSDValue').closest('.mb-3'),
            document.getElementById('materialThermalConductivity').closest('.mb-3')
        ];
        
        allRows.forEach(row => {
            if (row) row.style.display = 'block';
        });
    }

    async deleteUserMaterial(materialId) {
        if (!confirm('Are you sure you want to delete this material? This action cannot be undone.')) {
            return;
        }

        try {
            const response = await fetch(`/api/user/materials/${materialId}`, {
                method: 'DELETE'
            });

            const data = await response.json();

            if (data.success) {
                // Reload materials
                this.loadUserMaterials();
                this.loadMaterials();
                
                // Show success message
                this.showSuccess({ message: data.message });
            } else {
                this.showError(data.error || 'Failed to delete material');
            }

        } catch (error) {
            console.error('Error deleting material:', error);
            this.showError('Failed to delete material: ' + error.message);
        }
    }
}

// Initialize the application when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.constructionTool = new ConstructionTool();
});

// Add some utility functions for enhanced user experience
document.addEventListener('DOMContentLoaded', () => {
    // Auto-resize textarea
    const textarea = document.getElementById('description');
    if (textarea) {
        textarea.addEventListener('input', function() {
            this.style.height = 'auto';
            this.style.height = (this.scrollHeight) + 'px';
        });
    }
    
    // Add tooltips to form elements
    const tooltips = [
        {
            selector: '#elementName',
            title: 'Element naming convention: VS (exterior wall), PL (floor), KA (roof) + number'
        },
        {
            selector: '#area',
            title: 'Total construction area in square meters for CO₂ impact calculations'
        },
        {
            selector: '#description',
            title: 'Describe layers from inside to outside with materials and thicknesses in mm'
        }
    ];
    
    tooltips.forEach(tooltip => {
        const element = document.querySelector(tooltip.selector);
        if (element) {
            element.setAttribute('title', tooltip.title);
            element.setAttribute('data-bs-toggle', 'tooltip');
        }
    });
    
    // Initialize Bootstrap tooltips
    if (typeof bootstrap !== 'undefined') {
        const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
        const tooltipList = tooltipTriggerList.map(function (tooltipTriggerEl) {
            return new bootstrap.Tooltip(tooltipTriggerEl);
        });
    }
});
