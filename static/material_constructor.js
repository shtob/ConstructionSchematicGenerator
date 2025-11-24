class MaterialConstructor {
    constructor() {
        this.materials = {};
        this.constructionLayers = [];
        this.selectedMaterial = null;
        this.lastGeneratedConstruction = null;
        this.editingMaterialInfo = null; // { original_name, is_user_material, user_owned, id }
    // Building Configurator state: array of { name, u_value, co2_per_sqm, area, exterior }
    this.buildingItems = [];
    // Mode: 'heat' (U-based, only exterior in totals) or 'co2' (all items in totals)
    this.buildingMode = 'heat';
        this.loadMaterials();
        this.loadPresets();
        // New UI wiring for Library top section
        this.initLibraryUI();
    }

    // New UI: Library list, preview and modals
    initLibraryUI() {
        // Buttons
        const btnLib = document.getElementById('btnMyLibrary');
        if (btnLib) btnLib.addEventListener('click', () => this.openLibraryModal());
        // Setup source dropdown (Default + Projects)
        this.initSourceDropdown();
        // Load defaults initially
        this.loadDefaultsList();
    }

    async initSourceDropdown() {
        const sel = document.getElementById('librarySourceSelect');
        if (!sel) return;
        sel.innerHTML = '<option value="">Loading…</option>';
        try {
            // Fetch projects
            const resp = await fetch('/api/projects');
            const data = await resp.json();
            const projects = (data && data.success && Array.isArray(data.projects)) ? data.projects : [];
            // Build options: Default, separator, projects
            sel.innerHTML = '';
            const optAll = document.createElement('option'); optAll.value = 'all'; optAll.textContent = 'All'; sel.appendChild(optAll);
            const optDef = document.createElement('option'); optDef.value = 'default'; optDef.textContent = 'Default'; sel.appendChild(optDef);
            // Visual separator
            const optSep = document.createElement('option'); optSep.disabled = true; optSep.textContent = '──────────'; sel.appendChild(optSep);
            if (!projects.length) {
                const optNone = document.createElement('option'); optNone.disabled = true; optNone.textContent = 'No projects'; sel.appendChild(optNone);
            } else {
                projects.forEach(p => {
                    const opt = document.createElement('option');
                    opt.value = `project:${p.id}`;
                    opt.textContent = p.name;
                    sel.appendChild(opt);
                });
            }
            sel.value = 'default';
            sel.onchange = () => this.reloadLibraryListForSource(sel.value);
        } catch (e) {
            sel.innerHTML = '<option value="default">Default</option>';
        }
    }

    async reloadLibraryListForSource(sourceVal) {
        if (!sourceVal || sourceVal === 'default') {
            await this.loadDefaultsList();
            // No selection yet -> show Create in builder mode
            this._clearSelectionAndShowCreate();
            return;
        }
        if (sourceVal === 'all') {
            await this.loadAllList();
            this._clearSelectionAndShowCreate();
            return;
        }
        // Project mode
        const m = /^project:(\d+)$/.exec(sourceVal);
        if (!m) { await this.loadDefaultsList(); this._clearSelectionAndShowCreate(); return; }
        const projectId = parseInt(m[1], 10);
        const listEl = document.getElementById('constructionExamplesTop');
        if (!listEl) return;
        listEl.innerHTML = '<div class="text-muted p-2">Loading…</div>';
        try {
            const resp = await fetch(`/api/project/${projectId}/constructions`);
            const data = await resp.json();
            if (!data.success) throw new Error(data.error || 'Failed');
            const items = data.constructions || [];
            if (!items.length) {
                listEl.innerHTML = '<div class="list-group-item text-muted">No constructions in this project yet</div>';
                this._showPreviewEmptyMessage();
                this._setBuilderButtonForCreate(projectId);
                this._selectedExampleKey = null;
                return;
            }
            const frag = document.createDocumentFragment();
            items.forEach(it => {
                const div = document.createElement('div');
                div.className = 'preset-item';
                div.setAttribute('data-key', `saved:${it.id}`);
                const uTxt = (typeof it.u_value === 'number') ? `U=${it.u_value.toFixed(3)} W/m²K` : '';
                const layCnt = (typeof it.layers_count === 'number') ? it.layers_count : null;
                const thk = (typeof it.total_thickness === 'number') ? it.total_thickness : null;
                const label = (it.description || '').trim();
                div.innerHTML = `
                    <div class="preset-name"><span class="marker">${it.name}</span>${label ? `<span class=\"name text-muted ms-2\">${label}</span>` : ''}</div>
                    <div class="preset-stats">
                        ${layCnt !== null ? `<span class="stat"><i class="fas fa-layer-group"></i> ${layCnt} layers</span>` : ''}
                        ${thk !== null ? `<span class="stat"><i class="fas fa-ruler"></i> ${Math.round(thk)}mm</span>` : ''}
                        ${uTxt ? `<span class="stat"><i class="fas fa-thermometer-half"></i> ${uTxt}</span>` : ''}
                    </div>
                    <button type="button" class="preset-delete" title="Delete this construction"><i class="fas fa-trash"></i></button>`;
                div.addEventListener('click', () => { this.showSavedPreview(it); this.updateExampleSelection(`saved:${it.id}`); });
                // Wire delete button
                const del = div.querySelector('.preset-delete');
                if (del) {
                    del.addEventListener('click', async (ev) => {
                        ev.stopPropagation();
                        const ok = window.confirm(`Delete \"${it.name}\" from this project?`);
                        if (!ok) return;
                        try {
                            const resp = await fetch(`/api/saved-construction/${it.id}`, { method: 'DELETE' });
                            const resj = await resp.json();
                            if (!resp.ok || !resj.success) throw new Error(resj.error || 'Delete failed');
                            // Refresh list
                            await this.reloadLibraryListForSource(`project:${projectId}`);
                            // If deleted item was selected, clear preview
                            if (this._selectedExampleKey === `saved:${it.id}`) {
                                const preview = document.getElementById('construction-preview');
                                const meta = document.getElementById('preview-meta');
                                if (preview) preview.innerHTML = '<div class="text-muted">Select a construction to preview</div>';
                                if (meta) meta.textContent = '';
                                this.previewContext = null;
                            }
                        } catch (e) {
                            alert('Failed to delete construction');
                        }
                    });
                }
                frag.appendChild(div);
            });
            listEl.innerHTML = '';
            listEl.appendChild(frag);
            // No selection yet -> default to Create button
            this._showPreviewSelectHint();
            this._setBuilderButtonForCreate(projectId);
            this._selectedExampleKey = null;
        } catch (e) {
            console.error('Load project constructions failed', e);
            listEl.innerHTML = '<div class="list-group-item text-danger">Failed to load project constructions</div>';
        }
    }

    async loadAllList() {
        const listEl = document.getElementById('constructionExamplesTop');
        if (!listEl) return;
        listEl.innerHTML = '<div class="text-muted p-2">Loading…</div>';
        try {
            // Fetch defaults
            const [defsResp, proResp] = await Promise.all([
                fetch('/api/construction-defaults'),
                fetch('/api/projects')
            ]);
            const defsData = await defsResp.json();
            const proData = await proResp.json();
            const defaults = (defsData && defsData.success && Array.isArray(defsData.defaults)) ? defsData.defaults : [];
            const projects = (proData && proData.success && Array.isArray(proData.projects)) ? proData.projects : [];
            const projNameById = new Map(projects.map(p => [p.id, p.name]));
            // Fetch constructions per project
            const projLists = await Promise.all(projects.map(p => fetch(`/api/project/${p.id}/constructions`).then(r => r.json()).catch(()=>({success:false, constructions:[]}))));
            const savedItems = [];
            projLists.forEach((res, idx) => {
                if (res && res.success && Array.isArray(res.constructions)) {
                    const pname = projects[idx].name;
                    res.constructions.forEach(c => savedItems.push({ ...c, _projectName: pname }));
                }
            });

            const frag = document.createDocumentFragment();
            // Render defaults with blue style (compact header)
            defaults.forEach(it => {
                const div = document.createElement('div');
                div.className = 'preset-item';
                div.setAttribute('data-key', `default:${it.id}`);
                const uTxt = (typeof it.u_value === 'number') ? `U=${it.u_value.toFixed(3)} W/m²K` : '';
                const layCnt = (typeof it.layers_count === 'number') ? it.layers_count : null;
                const thk = (typeof it.total_thickness === 'number') ? it.total_thickness : null;
                const label = (it.description || '').trim();
                div.innerHTML = `
                    <div class="preset-name"><span class="marker">${it.name}</span>${label ? `<span class=\"name text-muted ms-2\">${label}</span>` : ''}</div>
                    <div class="preset-stats">
                        ${layCnt !== null ? `<span class="stat"><i class="fas fa-layer-group"></i> ${layCnt} layers</span>` : ''}
                        ${thk !== null ? `<span class="stat"><i class="fas fa-ruler"></i> ${Math.round(thk)}mm</span>` : ''}
                        ${uTxt ? `<span class="stat"><i class="fas fa-thermometer-half"></i> ${uTxt}</span>` : ''}
                    </div>`;
                div.addEventListener('click', () => { this.showDefaultPreview(it); this.updateExampleSelection(`default:${it.id}`); });
                frag.appendChild(div);
            });
            // Render project items with project name in parentheses using compact header
            savedItems.forEach(it => {
                const div = document.createElement('div');
                div.className = 'preset-item';
                div.setAttribute('data-key', `saved:${it.id}`);
                const title = `${it.name} (${it._projectName || ''})`;
                const uTxt = (typeof it.u_value === 'number') ? `U=${it.u_value.toFixed(3)} W/m²K` : '';
                const layCnt = (typeof it.layers_count === 'number') ? it.layers_count : null;
                const thk = (typeof it.total_thickness === 'number') ? it.total_thickness : null;
                const label = (it.description || '').trim();
                div.innerHTML = `
                    <div class="preset-name"><span class="marker">${title}</span>${label ? `<span class=\"name text-muted ms-2\">${label}</span>` : ''}</div>
                    <div class="preset-stats">
                        ${layCnt !== null ? `<span class="stat"><i class="fas fa-layer-group"></i> ${layCnt} layers</span>` : ''}
                        ${thk !== null ? `<span class="stat"><i class="fas fa-ruler"></i> ${Math.round(thk)}mm</span>` : ''}
                        ${uTxt ? `<span class="stat"><i class="fas fa-thermometer-half"></i> ${uTxt}</span>` : ''}
                    </div>
                    <button type="button" class="preset-delete" title="Delete this construction"><i class="fas fa-trash"></i></button>`;
                div.addEventListener('click', () => { this.showSavedPreview(it); this.updateExampleSelection(`saved:${it.id}`); });
                // Wire delete button (All view): after delete, reload All
                const del = div.querySelector('.preset-delete');
                if (del) {
                    del.addEventListener('click', async (ev) => {
                        ev.stopPropagation();
                        const ok = window.confirm(`Delete \"${it.name}\" from project \"${it._projectName || ''}\"?`);
                        if (!ok) return;
                        try {
                            const resp = await fetch(`/api/saved-construction/${it.id}`, { method: 'DELETE' });
                            const resj = await resp.json();
                            if (!resp.ok || !resj.success) throw new Error(resj.error || 'Delete failed');
                            await this.loadAllList();
                            if (this._selectedExampleKey === `saved:${it.id}`) {
                                const preview = document.getElementById('construction-preview');
                                const meta = document.getElementById('preview-meta');
                                if (preview) preview.innerHTML = '<div class="text-muted">Select a construction to preview</div>';
                                if (meta) meta.textContent = '';
                                this.previewContext = null;
                            }
                        } catch (e) {
                            alert('Failed to delete construction');
                        }
                    });
                }
                frag.appendChild(div);
            });

            listEl.innerHTML = '';
            listEl.appendChild(frag);
            // No selection yet -> show Create mode
            this._showPreviewSelectHint();
            this._setBuilderButtonForCreate();
            this._selectedExampleKey = null;
        } catch (e) {
            console.error('Load all constructions failed', e);
            listEl.innerHTML = '<div class="list-group-item text-danger">Failed to load list</div>';
        }
    }

    async showSavedPreview(item) {
        const meta = document.getElementById('preview-meta');
        if (meta) meta.textContent = `${item.name} ${item.u_value ? '· U=' + (item.u_value).toFixed(3) + ' W/m²K' : ''}`;
        const loadBtn = document.getElementById('btnLoadIntoBuilder');
        if (loadBtn) {
            loadBtn.disabled = false;
            loadBtn.textContent = 'Open in Construction builder';
            loadBtn.title = 'Open this construction in the builder';
            loadBtn.onclick = () => this.loadSavedIntoBuilder(item.id);
        }
        const preview = document.getElementById('construction-preview');
        if (preview) preview.innerHTML = '<div class="py-5 text-muted">Loading preview…</div>';
        try {
            const resp = await fetch(item.preview_url || `/api/saved-construction/${item.id}/preview.svg`);
            if (resp.ok) {
                const svg = await resp.text();
                // Fetch legend/layers to build legend block
                const data = await fetch(`/api/saved-construction/${item.id}`).then(r=>r.json());
                const layers = (data && data.success) ? (data.layers || []) : [];
                const legendLines = layers.map((layer, idx) => {
                    const custom = (layer && typeof layer.description === 'string' && layer.description.trim()) ? layer.description.trim() : null;
                    if (custom) return `${idx+1}. ${custom}`;
                    const base = (layer?.assembly?.infill_material_name || layer.material_name);
                    const th = layer.thickness;
                    // If assembly present and no custom text, add concise studs note
                    if (layer.assembly && layer.assembly.member_width && layer.assembly.spacing) {
                        return `${idx+1}. ${base} – ${th} mm; ${layer.assembly.member_material_name || 'member'} ${layer.assembly.member_width}×${th} @ ${layer.assembly.spacing} mm`;
                    }
                    return `${idx+1}. ${base} – ${th} mm`;
                });
                    const legend = this._legendBlock(legendLines.join('\n'));
                    const html = svg + legend;
                    if (preview) preview.innerHTML = html;
                    this.previewContext = { type: 'saved', id: item.id, name: item.name, layers };
                    // Immediately inject CO2 into freshly rendered SVG
                    this.updatePreviewCO2FromBackend(layers, item.name);
                this.updateExampleSelection(`saved:${item.id}`);
                return;
            }
            if (preview) preview.innerHTML = '<div class="alert alert-warning">No preview available</div>';
                this.previewContext = { type: 'saved', id: item.id, name: item.name, layers: [] };
        } catch (e) {
            if (preview) preview.innerHTML = '<div class="alert alert-warning">No preview available</div>';
                this.previewContext = { type: 'saved', id: item.id, name: item.name, layers: [] };
        }
    }

    async loadSavedIntoBuilder(savedId) {
        try {
            const data = await fetch(`/api/saved-construction/${savedId}`).then(r=>r.json());
            if (!data || !data.success) { alert(data?.error || 'Failed to load'); return; }
            await this.openCreateModal();
            // Set builder editing context
            this._builderContext = { mode: 'saved', savedId: data.id, originalMarker: data.name, projectId: data.project_id };
            try {
                const sel = document.getElementById('projectSelect');
                if (sel && data.project_id) sel.value = String(data.project_id);
            } catch(_) {}
            // Allow Update mode by default for saved items
            try {
                const chk = document.getElementById('chkSaveAsCopy');
                if (chk) { chk.checked = false; chk.disabled = false; }
            } catch(_) {}
            this.constructionLayers = [];
            try {
                document.getElementById('markerField').value = data.name || '';
                document.getElementById('labelField').value = (data.description || '') || '';
            } catch(_) {}
            (data.layers || []).forEach((layer, index) => {
                const material = this.findMaterialByName(layer.material_name);
                if (material) {
                    const obj = {
                        material: material,
                        thickness: layer.thickness,
                        position: index + 1,
                        assembly: null
                    };
                    if (layer.assembly) {
                        obj.assembly = {
                            member_material_name: layer.assembly.member_material_name,
                            member_width: layer.assembly.member_width,
                            spacing: layer.assembly.spacing,
                            infill_material_name: layer.assembly.infill_material_name,
                            rotate90: !!layer.assembly.rotate90
                        };
                    }
                    if (typeof layer.description === 'string' && layer.description.trim()) {
                        obj.description = layer.description;
                        obj.description_auto = false;
                    }
                    this.constructionLayers.push(obj);
                }
            });
            this.updateConstructionDisplay();
            this.updateGenerateButton();
            // Re-validate availability now that context, project, and marker are set
            try { await this.validateMarkerAvailability(); } catch(_) {}
        } catch (e) {
            console.error('Load saved into builder failed', e);
            alert('Failed to load into builder');
        }
    }

    async loadDefaultsList() {
        const listEl = document.getElementById('constructionExamplesTop');
        if (!listEl) return;
        listEl.innerHTML = '<div class="list-group-item text-muted">Loading…</div>';
        try {
            const resp = await fetch('/api/construction-defaults', { method: 'GET' });
            const data = await resp.json();
            if (!data.success) throw new Error(data.error || 'Failed to load defaults');
            const items = data.defaults || [];
            if (!items.length) {
                listEl.innerHTML = '<div class="list-group-item text-muted">No defaults available</div>';
                return;
            }
            const frag = document.createDocumentFragment();
            items.forEach(it => {
                const div = document.createElement('div');
                div.className = 'preset-item';
                div.setAttribute('data-key', `default:${it.id}`);
                const uTxt = (typeof it.u_value === 'number') ? `U=${it.u_value.toFixed(3)} W/m²K` : '';
                const layCnt = (typeof it.layers_count === 'number') ? it.layers_count : null;
                const thk = (typeof it.total_thickness === 'number') ? it.total_thickness : null;
                const label = (it.description || '').trim();
                div.innerHTML = `
                    <div class="preset-name"><span class="marker">${it.name}</span>${label ? `<span class=\"name text-muted ms-2\">${label}</span>` : ''}</div>
                    <div class="preset-stats">
                        ${layCnt !== null ? `<span class="stat"><i class="fas fa-layer-group"></i> ${layCnt} layers</span>` : ''}
                        ${thk !== null ? `<span class="stat"><i class="fas fa-ruler"></i> ${Math.round(thk)}mm</span>` : ''}
                        ${uTxt ? `<span class="stat"><i class="fas fa-thermometer-half"></i> ${uTxt}</span>` : ''}
                    </div>`;
                div.addEventListener('click', () => { this.showDefaultPreview(it); this.updateExampleSelection(`default:${it.id}`); });
                frag.appendChild(div);
            });
            listEl.innerHTML = '';
            listEl.appendChild(frag);
        } catch (e) {
            console.error('Load defaults failed', e);
            listEl.innerHTML = '<div class="list-group-item text-danger">Failed to load defaults</div>';
        }
    }

    async showDefaultPreview(item) {
        const meta = document.getElementById('preview-meta');
        if (meta) {
            meta.textContent = `${item.name} ${item.u_value ? '· U=' + (item.u_value).toFixed(3) + ' W/m²K' : ''}`;
        }
        // Enable Load into builder button
        const loadBtn = document.getElementById('btnLoadIntoBuilder');
        if (loadBtn) {
            loadBtn.disabled = false;
            loadBtn.textContent = 'Open in Construction builder';
            loadBtn.title = 'Open this construction in the builder';
            loadBtn.onclick = () => this.loadDefaultIntoBuilder(item);
        }
        const preview = document.getElementById('construction-preview');
        if (preview) preview.innerHTML = '<div class="py-5 text-muted">Loading preview…</div>';
        try {
            // Try dedicated preview.svg first (SVG only, no layers info yet)
            if (item.id) {
                const resp = await fetch(item.preview_url || `/api/construction/${item.id}/preview.svg`);
                if (resp.ok) {
                    const svg = await resp.text();
                    // Also try to fetch legend + layers so we can draw CO₂
                    const preset = await fetch('/api/load-preset', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ preset_name: item.name })
                    }).then(r=>r.json()).catch(() => null);

                    let legendHtml = '';
                    let layers = [];
                    if (preset && preset.success) {
                        try {
                            const pv = await fetch('/api/preview-from-layers', {
                                method: 'POST',
                                headers: { 'Content-Type': 'application/json' },
                                body: JSON.stringify({ element_name: preset.marker || item.name, element_type: 'wall', layers: preset.layers || [] })
                            }).then(r=>r.json());
                            if (pv && pv.success) {
                                legendHtml = this._legendBlock(pv.legend_text);
                                layers = preset.layers || [];
                                if (meta && typeof pv.u_value === 'number') meta.textContent = `${item.name} · U=${pv.u_value.toFixed(3)} W/m²K`;
                            }
                        } catch(_) {}
                    }

                    if (preview) preview.innerHTML = svg + legendHtml;
                    this.previewContext = { type: 'default', name: item.name, layers };
                    if (layers && layers.length) {
                        this.updatePreviewCO2FromBackend(layers, item.name);
                    }
                    this.updateExampleSelection(`default:${item.id}`);
                    return;
                }
            }
            // Fallback: get layers by name and ask backend to render svg+legend (and CO₂)
            const preset = await fetch('/api/load-preset', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ preset_name: item.name }) }).then(r=>r.json());
            if (preset && preset.success) {
                const pv = await fetch('/api/preview-from-layers', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ element_name: preset.marker || item.name, element_type: 'wall', layers: preset.layers || [] }) }).then(r=>r.json());
                if (pv && pv.success) {
                    const html = pv.svg_content + this._legendBlock(pv.legend_text);
                    // Also update meta with U-value if provided
                    if (meta && typeof pv.u_value === 'number') meta.textContent = `${item.name} · U=${pv.u_value.toFixed(3)} W/m²K`;
                    if (preview) preview.innerHTML = html;
                    const layers = preset.layers || [];
                    this.previewContext = { type: 'default', name: item.name, layers };
                    // Immediately inject CO2 into freshly rendered SVG
                    this.updatePreviewCO2FromBackend(layers, item.name);
                    this.updateExampleSelection(`default:${item.id || item.name}`);
                    return;
                }
            }
            if (preview) preview.innerHTML = '<div class="alert alert-warning">No preview available</div>';
            this.previewContext = { type: 'default', name: item.name, layers: [] };
        } catch (e) {
            console.warn('Preview load failed', e);
            if (preview) preview.innerHTML = '<div class="alert alert-warning">No preview available</div>';
            this.previewContext = { type: 'default', name: item.name, layers: [] };
        }
    }

    // Viewer was a modal; now we use the right preview pane. Keep stub for backward compatibility.
    openViewer({ html, context, onEdit }) {
        // Set context for exports in preview mode
        this.previewContext = context || null;
        // If HTML provided, render into preview pane
        try {
            const preview = document.getElementById('construction-preview');
            if (preview && html) preview.innerHTML = html;
        } catch(_) {}
        try {
            const ctx = context || this.previewContext;
            if (ctx && Array.isArray(ctx.layers) && ctx.layers.length) {
                this.updatePreviewCO2FromBackend(ctx.layers, ctx.name || ctx.marker || 'Preview');
            }
        } catch(_) {}
        // Editing now handled by the 'Edit this construction' button in the preview header
    }

    _legendBlock(text) {
        if (!text) return '';
        const safe = String(text).replace(/</g,'&lt;').replace(/>/g,'&gt;');
        return `\n<div class="text-start mt-3 p-2 border rounded small" style="max-height:200px; overflow:auto;">
<div class="fw-semibold mb-1">Legend</div>
<pre style="margin:0; white-space:pre-wrap;">${safe}</pre>
</div>`;
    }

    updateExampleSelection(key) {
        try {
            this._selectedExampleKey = key;
            const list = document.getElementById('constructionExamplesTop');
            if (!list) return;
            list.querySelectorAll('.preset-item').forEach(el => {
                if (el.getAttribute('data-key') === key) el.classList.add('selected');
                else el.classList.remove('selected');
            });
            // Ensure the newly selected card is visible
            const selected = list.querySelector(`.preset-item[data-key="${CSS.escape(key)}"]`);
            if (selected && typeof selected.scrollIntoView === 'function') {
                selected.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
            }
        } catch(_) {}
    }

    async _renderLegendForName(name) {
        try {
            const preset = await fetch('/api/load-preset', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ preset_name: name }) }).then(r=>r.json());
            if (preset && preset.success) {
                // Ask server to generate legend from layers, honoring per-layer custom descriptions
                const pv = await fetch('/api/preview-from-layers', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ element_name: preset.marker || name, element_type: 'wall', layers: preset.layers || [] })
                }).then(r=>r.json());
                if (pv && pv.success && typeof pv.legend_text === 'string') {
                    return this._legendBlock(pv.legend_text);
                }
                // Fallback: local simple legend if server not available
                const lines = (preset.layers || []).map((layer, idx) => {
                    const custom = (layer && typeof layer.description === 'string' && layer.description.trim()) ? layer.description.trim() : null;
                    if (custom) return `${idx+1}. ${custom}`;
                    const nm = layer?.assembly?.infill_material_name || layer.material_name;
                    const th = layer.thickness;
                    if (layer.assembly && layer.assembly.member_width && layer.assembly.spacing) {
                        return `${idx+1}. ${nm} – ${th} mm; ${layer.assembly.member_material_name || 'member'} ${layer.assembly.member_width}×${th} @ ${layer.assembly.spacing} mm`;
                    }
                    return `${idx+1}. ${nm} – ${th} mm`;
                });
                return this._legendBlock(lines.join('\n'));
            }
        } catch(_) {}
        return '';
    }

    async loadDefaultIntoBuilder(item) {
        try {
            // Reuse existing preset loader by name to get normalized layers
            const resp = await fetch('/api/load-preset', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ preset_name: item.name })
            });
            const data = await resp.json();
            if (!data.success) { alert(data.error || 'Failed to load'); return; }
            // Open builder modal (edit mode, not auto-saving)
            await this.openCreateModal();
            // Set builder editing context as default → force copy
            this._builderContext = { mode: 'default' };
            try {
                const chk = document.getElementById('chkSaveAsCopy');
                if (chk) { chk.checked = true; chk.disabled = true; }
            } catch(_) {}
            // Populate layers into this instance (we already cloned the UI; we keep model state in this object)
            this.constructionLayers = [];
            // Fill marker/label
            try {
                document.getElementById('markerField').value = data.marker || item.name || '';
                document.getElementById('labelField').value = (data.label || data.description || '') || '';
            } catch(_) {}
            // Map layers
            (data.layers || []).forEach((layer, index) => {
                const material = this.findMaterialByName(layer.material_name);
                if (material) {
                    const obj = {
                        material: material,
                        thickness: layer.thickness,
                        position: index + 1,
                        assembly: null
                    };
                    if (layer.assembly) {
                        obj.assembly = {
                            member_material_name: layer.assembly.member_material_name,
                            member_width: layer.assembly.member_width,
                            spacing: layer.assembly.spacing,
                            infill_material_name: layer.assembly.infill_material_name,
                            rotate90: !!layer.assembly.rotate90
                        };
                    }
                    if (typeof layer.description === 'string' && layer.description.trim()) {
                        obj.description = layer.description;
                        obj.description_auto = false;
                    }
                    this.constructionLayers.push(obj);
                }
            });
            this.updateConstructionDisplay();
            this.updateGenerateButton();
        } catch (e) {
            console.error('Load into builder failed', e);
            alert('Failed to load into builder');
        }
    }

    async openCreateModal() {
        // Move the builderRow into builderEmbed to reuse existing UI without duplicating IDs
        const row = document.getElementById('builderRow');
        const embed = document.getElementById('builderEmbed');
        if (row && embed) {
            // If row is already inside embed, skip
            if (row.parentElement !== embed) {
                embed.innerHTML = '';
                embed.appendChild(row);
            }
            // Ensure it's visible inside modal (we control visibility via modal now)
            row.classList.remove('d-none');
        }
        // Populate project select (for explicit save action only)
        await this.refreshProjectsSelect();
        // Wire inline project create and save (explicit)
        const btnNewProj = document.getElementById('btnNewProjectInline');
        if (btnNewProj) btnNewProj.onclick = () => this.createProjectInline();
    const btnSaveAndLoad = document.getElementById('btnSaveAndLoadPreview');
    if (btnSaveAndLoad) btnSaveAndLoad.onclick = () => this.saveToSelectedProject(true);
        // Show modal
        const modal = new bootstrap.Modal(document.getElementById('constructionCreateModal'));
        modal.show();
        // Wire marker availability checks
        try {
            const marker = document.getElementById('markerField');
            const projectSel = document.getElementById('projectSelect');
            const chkCopy = document.getElementById('chkSaveAsCopy');
            const validate = () => this.validateMarkerAvailability();
            marker?.addEventListener('input', validate);
            projectSel?.addEventListener('change', validate);
            chkCopy?.addEventListener('change', validate);
            // Initial validation
            this.validateMarkerAvailability();
        } catch(_) {}
    }

    _setBuilderButtonForCreate(projectId) {
        const btn = document.getElementById('btnLoadIntoBuilder');
        if (!btn) return;
        btn.disabled = false;
        btn.textContent = 'Create in Construction builder';
        btn.title = 'Open the builder to create a new construction';
        btn.onclick = () => this.openEmptyBuilder(projectId);
    }

    _clearSelectionAndShowCreate() {
        this._selectedExampleKey = null;
        this._showPreviewSelectHint();
        this._setBuilderButtonForCreate();
    }

    _showPreviewEmptyMessage() {
        const preview = document.getElementById('construction-preview');
        const meta = document.getElementById('preview-meta');
        if (meta) meta.textContent = '';
        if (preview) preview.innerHTML = '<div class="py-5 text-muted">No constructions yet in this project. Click "Create in Construction builder" to start.</div>';
        this.previewContext = null;
    }

    _showPreviewSelectHint() {
        const preview = document.getElementById('construction-preview');
        const meta = document.getElementById('preview-meta');
        if (meta) meta.textContent = '';
        if (preview) preview.innerHTML = '<div class="py-5 text-muted">Select a construction on the left to preview, or click "Create in Construction builder" to start from empty.</div>';
        this.previewContext = null;
    }

    async openEmptyBuilder(projectId) {
        await this.openCreateModal();
        // Set context to new/unsaved
        this._builderContext = { mode: 'new', projectId: projectId ? parseInt(projectId, 10) : undefined };
        // Clear layers and fields
        this.constructionLayers = [];
        try {
            const marker = document.getElementById('markerField');
            const label = document.getElementById('labelField');
            if (marker) marker.value = '';
            if (label) label.value = '';
            // Set project in modal if provided
            const sel = document.getElementById('projectSelect');
            if (sel && projectId) sel.value = String(projectId);
            // Ensure Save-as-copy is unchecked and enabled for new
            const chk = document.getElementById('chkSaveAsCopy');
            if (chk) { chk.checked = false; chk.disabled = false; }
        } catch(_) {}
        this.updateConstructionDisplay();
        this.updateGenerateButton();
        try { await this.validateMarkerAvailability(); } catch(_) {}
    }

    async refreshProjectsSelect() {
        const sel = document.getElementById('projectSelect');
        if (!sel) return;
        sel.innerHTML = '<option value="">Loading projects…</option>';
        try {
            const resp = await fetch('/api/projects');
            const data = await resp.json();
            const projects = (data && data.success && Array.isArray(data.projects)) ? data.projects : [];
            sel.innerHTML = '';
            if (!projects.length) {
                const opt = document.createElement('option');
                opt.value = '';
                opt.textContent = 'No projects yet — create one';
                sel.appendChild(opt);
                return;
            }
            projects.forEach(p => {
                const opt = document.createElement('option');
                opt.value = p.id;
                opt.textContent = p.name;
                sel.appendChild(opt);
            });
        } catch (e) {
            sel.innerHTML = '<option value="">Failed to load</option>';
        }
    }

    async createProjectInline() {
        const name = prompt('Project name');
        if (!name) return;
        try {
            const resp = await fetch('/api/projects', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }) });
            const data = await resp.json();
            if (data && data.success) {
                await this.refreshProjectsSelect();
                const sel = document.getElementById('projectSelect');
                if (sel) sel.value = data.project.id;
                // Also refresh the Source dropdown so the new project appears there immediately
                try {
                    await this.initSourceDropdown();
                    const libSel = document.getElementById('librarySourceSelect');
                    if (libSel) libSel.value = `project:${data.project.id}`;
                    // Reload examples list for this project and show create mode
                    await this.reloadLibraryListForSource(`project:${data.project.id}`);
                    this._showPreviewEmptyMessage();
                    this._setBuilderButtonForCreate(data.project.id);
                } catch(_) {}
            } else {
                alert(data?.error || 'Failed to create project');
            }
        } catch (e) {
            alert('Error creating project');
        }
    }

    async saveToSelectedProject(loadPreviewAfter = false) {
        const sel = document.getElementById('projectSelect');
        const projectId = sel ? sel.value : '';
        if (!projectId) { alert('Please select a project first.'); return; }
        // Use the same save flow, but include project_id
        try {
            const marker = document.getElementById('markerField')?.value?.trim();
            const label = document.getElementById('labelField')?.value?.trim();
            if (!marker || !label) { alert('Please enter Marker and Label before saving.'); return; }
            const chk = document.getElementById('chkSaveAsCopy');
            const ctx = this._builderContext || {};
            const saveMode = (ctx.mode === 'default') ? 'copy' : (chk && chk.checked ? 'copy' : 'update');
            const payload = {
                name: marker,
                element_type: 'wall',
                description: label,
                project_id: parseInt(projectId, 10),
                save_mode: saveMode,
                saved_id: (saveMode === 'update' ? (ctx.savedId || null) : null),
                    layers: this.constructionLayers.map(l => ({
                    material_name: l.material.name,
                    thickness: l.thickness,
                        assembly: l.assembly || undefined,
                        description: (typeof l.description === 'string' && l.description.trim() ? l.description : undefined)
                }))
            };
            const resp = await fetch('/api/save-construction', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
            const data = await resp.json();
            if (data && data.success) {
                // Close modal and refresh presets list for U updates
                try { await this.loadPresets(); } catch(_) {}
                const modalEl = document.getElementById('constructionCreateModal');
                const modal = bootstrap.Modal.getInstance(modalEl);
                if (modal && !loadPreviewAfter) modal.hide();
                // If we just updated an item, update builder context savedId and marker
                if (saveMode === 'update') {
                    this._builderContext.savedId = data.id;
                    this._builderContext.originalMarker = data.name;
                } else {
                    // Copy created -> switch context to saved with new id
                    this._builderContext = { mode: 'saved', savedId: data.id, originalMarker: data.name, projectId: parseInt(projectId, 10) };
                }
            } else {
                alert(data?.error || 'Save failed');
                return;
            }
        } catch (e) {
            console.error('Save to project error', e);
            alert('Error saving');
            return;
        }
        if (loadPreviewAfter) {
            try {
                // Ensure the Source dropdown includes the (possibly newly created) project, then select it
                await this.initSourceDropdown();
                const srcSel = document.getElementById('librarySourceSelect');
                if (srcSel) srcSel.value = `project:${parseInt(projectId,10)}`;
                await this.reloadLibraryListForSource(`project:${parseInt(projectId,10)}`);
                await this.showSavedPreview({ id: this._builderContext.savedId, name: document.getElementById('markerField').value });
                const modalEl = document.getElementById('constructionCreateModal');
                const modal = bootstrap.Modal.getInstance(modalEl);
                if (modal) modal.hide();
            } catch(_) {}
        }
    }

    async openLibraryModal() {
        // Load projects and saved constructions; render as simple rows with delete and duplicate project actions
        const container = document.getElementById('libraryProjects');
        if (container) container.innerHTML = '<div class="text-muted">Loading…</div>';
        try {
            const libResp = await fetch('/api/my-library');
            const data = await libResp.json();
            if (!data.success) throw new Error(data.error || 'Failed to load');
            const list = data.library || [];
            if (!container) return;
            if (!list.length) {
                container.innerHTML = '<div class="alert alert-info">No projects yet. Create one to organize your constructions.</div>';
            } else {
                const htmlParts = [];
                list.forEach(grp => {
                    const items = (grp.constructions || []).slice().sort((a,b)=>String(a.name).localeCompare(String(b.name)));
                    const rows = items.map(c => {
                        const label = (c.description || '').trim();
                        const display = label ? `${c.name} ${label}` : c.name;
                        return `
                        <div class="list-group-item d-flex justify-content-between align-items-center" data-saved-id="${c.id}" data-project-id="${grp.project.id}" title="${display}">
                            <div class="text-truncate">${display}</div>
                            <button class="btn btn-sm btn-outline-danger btn-del-ct" title="Delete construction"><i class="fas fa-trash"></i></button>
                        </div>`;
                    }).join('') || '<div class="small text-muted px-2">No constructions</div>';
                    htmlParts.push(`
                        <div class="mb-3 border rounded">
                            <div class="d-flex align-items-center justify-content-between py-2 px-2 border-bottom bg-light">
                                <div class="fw-semibold">${grp.project.name}</div>
                                <div class="d-flex gap-2">
                                    <button class="btn btn-sm btn-outline-secondary btn-dup-project" data-project-id="${grp.project.id}"><i class="fas fa-copy"></i> Duplicate project</button>
                                    <button class="btn btn-sm btn-outline-danger btn-del-project" data-project-id="${grp.project.id}"><i class="fas fa-trash"></i> Delete project</button>
                                </div>
                            </div>
                            <div class="list-group list-group-flush">${rows}</div>
                        </div>
                    `);
                });
                container.innerHTML = htmlParts.join('');
                // Wire row click to open preview, excluding delete click
                container.querySelectorAll('.list-group-item[data-saved-id]')?.forEach(row => {
                    const savedId = parseInt(row.getAttribute('data-saved-id'), 10);
                    row.addEventListener('click', async (ev) => {
                        if (ev.target.closest('button')) return;
                        const text = row.querySelector('.text-truncate')?.textContent || '';
                        // Switch Source dropdown to this project's list and reload
                        const projectId = parseInt(row.getAttribute('data-project-id'), 10);
                        try {
                            const srcSel = document.getElementById('librarySourceSelect');
                            const targetVal = `project:${projectId}`;
                            if (!srcSel || !Array.from(srcSel.options).some(o => o.value === targetVal)) {
                                await this.initSourceDropdown();
                            }
                            const srcSel2 = document.getElementById('librarySourceSelect');
                            if (srcSel2) srcSel2.value = targetVal;
                            await this.reloadLibraryListForSource(targetVal);
                        } catch(_) {}
                        // Now open preview and highlight
                        await this.showSavedPreview({ id: savedId, name: text });
                        const modalEl = document.getElementById('myLibraryModal');
                        const modal = bootstrap.Modal.getInstance(modalEl);
                        if (modal) modal.hide();
                    });
                });
                // Wire delete construction buttons
                container.querySelectorAll('.btn-del-ct')?.forEach(btn => {
                    btn.addEventListener('click', async (ev) => {
                        ev.stopPropagation();
                        const row = btn.closest('.list-group-item');
                        const savedId = parseInt(row.getAttribute('data-saved-id'), 10);
                        const ok = window.confirm('Delete this construction?');
                        if (!ok) return;
                        try {
                            const resp = await fetch(`/api/saved-construction/${savedId}`, { method: 'DELETE' });
                            const resj = await resp.json();
                            if (!resp.ok || !resj.success) throw new Error(resj.error || 'Delete failed');
                            await this.openLibraryModal();
                        } catch (e) {
                            alert('Failed to delete construction');
                        }
                    });
                });
                // Wire delete project buttons
                container.querySelectorAll('.btn-del-project')?.forEach(btn => {
                    btn.addEventListener('click', async () => {
                        const pid = parseInt(btn.getAttribute('data-project-id'), 10);
                        const ok = window.confirm('Delete this project and all its constructions?');
                        if (!ok) return;
                        try {
                            const resp = await fetch(`/api/project/${pid}`, { method: 'DELETE' });
                            const resj = await resp.json();
                            if (!resp.ok || !resj.success) throw new Error(resj.error || 'Delete failed');
                            await this.openLibraryModal();
                            await this.initSourceDropdown();
                        } catch (e) {
                            alert('Failed to delete project');
                        }
                    });
                });
                // Wire duplicate project buttons
                container.querySelectorAll('.btn-dup-project')?.forEach(btn => {
                    btn.addEventListener('click', async () => {
                        const sourceId = parseInt(btn.getAttribute('data-project-id'), 10);
                        const name = prompt('New project name');
                        if (!name) return;
                        try {
                            // Create new project
                            const cr = await fetch('/api/projects', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }) });
                            const cj = await cr.json();
                            if (!cr.ok || !cj.success) throw new Error(cj.error || 'Create project failed');
                            const targetId = cj.project.id;
                            // Load all constructions from source
                            const lr = await fetch(`/api/project/${sourceId}/constructions`);
                            const lj = await lr.json();
                            if (!lj.success) throw new Error(lj.error || 'Load source constructions failed');
                            const cons = Array.isArray(lj.constructions) ? lj.constructions : [];
                            // Sequentially copy each construction (ensures order, avoids server overload)
                            for (const c of cons) {
                                try {
                                    const meta = await fetch(`/api/saved-construction/${c.id}`).then(r=>r.json());
                                    if (!meta || !meta.success) continue;
                                    const payload = {
                                        name: meta.name,
                                        description: meta.description || '',
                                        element_type: meta.element_type || 'wall',
                                        project_id: targetId,
                                        save_mode: 'copy',
                                        layers: meta.layers || []
                                    };
                                    const sr = await fetch('/api/save-construction', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
                                    const sj = await sr.json();
                                    if (!sr.ok || !sj.success) {
                                        console.warn('Copy failed for', meta.name, sj?.error);
                                    }
                                } catch (e) {
                                    console.warn('Error copying item', c.id, e);
                                }
                            }
                            // Refresh UI, source dropdown to include new project
                            await this.openLibraryModal();
                            await this.initSourceDropdown();
                        } catch (e) {
                            alert('Failed to duplicate project');
                        }
                    });
                });
            }
        } catch (e) {
            if (container) container.innerHTML = '<div class="text-danger">Failed to load library</div>';
        }
        // Wire Create Project button
        const btn = document.getElementById('btnCreateProject');
        if (btn) btn.onclick = async () => { await this.createProjectInline(); await this.openLibraryModal(); };
        // Show modal once; avoid stacking multiple backdrops
        const modalEl = document.getElementById('myLibraryModal');
        let modal = bootstrap.Modal.getInstance(modalEl);
        if (!modal) {
            modal = new bootstrap.Modal(modalEl);
            // Clean up any orphan backdrops when hidden (safety against stacked backdrops)
            modalEl.addEventListener('hidden.bs.modal', () => {
                try {
                    document.body.classList.remove('modal-open');
                    document.body.style.removeProperty('padding-right');
                    document.querySelectorAll('.modal-backdrop').forEach(b => b.remove());
                } catch(_) {}
            });
        }
        if (!modalEl.classList.contains('show')) {
            modal.show();
        }
    }

    _getAdminHeader() {
        try {
            const key = localStorage.getItem('adminKey');
            if (!key) return null;
            return { 'X-Admin-Key': key };
        } catch(_) { return null; }
    }

    async promoteToDefault(savedId) {
        const headers = this._getAdminHeader();
        if (!headers) { alert('Set admin key first (Admin panel).'); return; }
        try {
            const resp = await fetch(`/admin/promote-to-default/${savedId}`, { method: 'POST', headers });
            const data = await resp.json();
            if (!data.success) { alert(data.error || 'Promote failed'); return; }
            alert('Promoted to default');
            // Refresh defaults list to include newly promoted
            await this.loadDefaultsList();
        } catch (e) {
            alert('Error promoting to default');
        }
    }

    async computeLiveUValue() {
        if (this.constructionLayers.length === 0) return;
        try {
            const payload = {
                element_type: 'wall',
                layers: this.constructionLayers.map(l => ({
                    material_name: l.material.name,
                    thickness: l.thickness,
                    assembly: l.assembly || undefined,
                    overrides: l.overrides || undefined
                }))
            };
            const resp = await fetch('/api/compute-u-value', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await resp.json();
            if (data.success && typeof data.u_value === 'number') {
                // Do not overwrite stored preset value if exists; just display live
                const uSpan = document.getElementById('uValue');
                if (uSpan) uSpan.textContent = data.u_value.toFixed(3);
            }
        } catch (e) {
            // Silent fail; keep previous display
            console.warn('Live U-value compute failed', e);
        }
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

    async loadPresets() {
        try {
            const response = await fetch('/api/construction-presets');
            const data = await response.json();
            
            if (data.success) {
                this.displayPresets(data.presets);
            }
        } catch (error) {
            console.error('Error loading presets:', error);
        }
    }

    displayPresets(presets) {
        // Only update the builder panel list, not the top library
        const container = document.getElementById('constructionExamples');
        if (!container) return;

        const presetHtml = presets.map(preset => {
            const marker = (preset.marker || preset.name || '').trim();
            const label = (preset.label || preset.description || '').trim();
            const displayName = label ? `${marker} ${label}` : marker;
            const deleteBtn = preset.is_user_saved ? `
                <button class="btn btn-sm btn-outline-danger ms-2" title="Delete this construction" onclick="event.stopPropagation(); materialConstructor.deleteUserPreset(${preset.id});">
                    <i class="fas fa-trash"></i>
                </button>` : '';
            return `
            <div class="preset-item d-flex flex-column" onclick="materialConstructor.onPresetClicked('${marker}')">
                <div class="preset-name">${displayName}</div>
                <div class="preset-description">${label}</div>
                <div class="preset-stats">
                    <span class="stat">
                        <i class="fas fa-layer-group"></i> ${preset.layers.length} layers
                    </span>
                    <span class="stat">
                        <i class="fas fa-ruler"></i> ${preset.total_thickness}mm
                    </span>
                    <span class="stat">
                        <i class="fas fa-thermometer-half"></i> U=${preset.u_value} W/m²K
                    </span>
                    <span class="ms-auto d-flex align-items-center">${deleteBtn}</span>
                </div>
            </div>`;
        }).join('');

        container.innerHTML = presetHtml;
    }

    async onPresetClicked(marker) {
        // Clicking a preset should render full preview (SVG + legend) on the right
        const meta = document.getElementById('preview-meta');
        const preview = document.getElementById('construction-preview');
        if (meta) meta.textContent = marker;
        if (preview) preview.innerHTML = '<div class="py-5 text-muted">Loading preview…</div>';
        // Enable Load into builder for this marker
        const loadBtn = document.getElementById('btnLoadIntoBuilder');
        if (loadBtn) {
            loadBtn.disabled = false;
            loadBtn.onclick = () => this.loadDefaultIntoBuilder({ name: marker });
        }
        try {
            const preset = await fetch('/api/load-preset', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ preset_name: marker }) }).then(r=>r.json());
            if (!(preset && preset.success)) {
                if (preview) preview.innerHTML = '<div class="alert alert-warning">Could not load preset</div>';
                return;
            }
            const pv = await fetch('/api/preview-from-layers', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ element_name: preset.marker || marker, element_type: 'wall', layers: preset.layers || [] }) }).then(r=>r.json());
            if (pv && pv.success) {
                if (preview) preview.innerHTML = pv.svg_content + this._legendBlock(pv.legend_text);
                if (meta && typeof pv.u_value === 'number') meta.textContent = `${marker} · U=${pv.u_value.toFixed(3)} W/m²K`;
                const layers = preset.layers || [];
                this.previewContext = { type: 'default', name: marker, layers };
                this.updatePreviewCO2FromBackend(layers, marker);
            } else {
                if (preview) preview.innerHTML = '<div class="alert alert-warning">Preview not available</div>';
            }
        } catch (e) {
            if (preview) preview.innerHTML = '<div class="alert alert-warning">Preview failed</div>';
        }
    }

    async deleteUserPreset(id) {
        if (!id) return;
        const ok = confirm('Delete this construction from your session?');
        if (!ok) return;
        try {
            const resp = await fetch(`/api/delete_construction/${id}`, { method: 'DELETE' });
            const data = await resp.json();
            if (data && data.success) {
                // Refresh presets list
                await this.loadPresets();
            } else {
                alert(data?.error || 'Failed to delete construction');
            }
        } catch (e) {
            console.error('Delete failed', e);
            alert('Error deleting construction');
        }
    }

    async loadPreset(presetName) {
        try {
            const response = await fetch('/api/load-preset', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ preset_name: presetName })
            });
            
            const data = await response.json();
            
            if (data.success && data.layers) {
                this.constructionLayers = [];
                this.loadedPresetName = data.name;
                this.loadedPresetUValue = data.u_value;
                // Reflect preset into Marker (short code) and Label (long description)
                try {
                    const markerEl = document.getElementById('markerField');
                    const labelEl = document.getElementById('labelField');
                    const marker = (data.marker || data.name || '').trim();
                    const label = (data.label || data.description || '').trim();
                    if (markerEl) markerEl.value = marker;
                    if (labelEl) labelEl.value = label;
                } catch (_) { /* ignore */ }
                
                data.layers.forEach((layer, index) => {
                    const material = this.findMaterialByName(layer.material_name);
                    if (material) {
                        const layerObj = {
                            material: material,
                            thickness: layer.thickness,
                            position: index + 1,
                            assembly: null
                        };
                        // Map assembly if provided in preset
                        if (layer.assembly) {
                            layerObj.assembly = {
                                member_material_name: layer.assembly.member_material_name,
                                member_width: layer.assembly.member_width,
                                spacing: layer.assembly.spacing,
                                infill_material_name: layer.assembly.infill_material_name,
                                rotate90: !!layer.assembly.rotate90
                            };
                        }
                        this.constructionLayers.push(layerObj);
                    } else {
                        console.warn(`Material not found: ${layer.material_name}`);
                    }
                });
                
                this.updateConstructionDisplay();
                this.updateGenerateButton();
                this.updateStoredUValueDisplay();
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
        if (Math.abs(value) < 0.001) {
            return value.toFixed(4).replace(/\.?0+$/, '');
        }
        let formatted = value.toFixed(3).replace(/\.?0+$/, '');
        if (value > 0 && value < 10 && !formatted.includes('.')) {
            formatted += '.0';
        }
        return formatted;
    }

    displayMaterials(materials) {
        const container = document.getElementById('materialsList');

        
        const materialItems = materials.map(material => {
            const encodedName = encodeURIComponent(material.name);
            return `
            <div class="material-card-wrapper">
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
                            <span class="property-label">${material.type === 'membrane' ? 'Sd:' : 'λ:'}</span>
                            <span class="property-value">${material.type === 'membrane' ? (material.vapor_resistance || 'high') : material.thermal_conductivity + ' W/mK'}</span>
                        </div>
                        <div class="property">
                            <span class="property-label">CO₂:</span>
                            <span class="property-value">${this.formatCO2(material.co2_factor || 0)} kg/kg</span>
                        </div>
                    </div>
                </div>
                <div class="button-container">
                    <button class="add-btn" onclick="materialConstructor.selectMaterial('${material.name}')" title="Add to construction">
                        + Add
                    </button>
                    <button class="edit-btn" onclick="materialConstructor.editMaterial('${encodedName}')" title="Edit material properties">
                        ✏ Edit
                    </button>
                </div>
            </div>`
        }).join('');

        container.innerHTML = materialItems;
    }

    populateAssemblyInfillOptions(selectEl) {
        const sel = selectEl;
        if (!sel) return;
        const placeholder = document.createElement('option');
        placeholder.value = '';
        placeholder.textContent = 'Select material...';
        sel.innerHTML = '';
        sel.appendChild(placeholder);

        const allMaterials = Object.values(this.materials || {});
        // Prefer insulation materials first, then the rest alphabetically
        const insulation = allMaterials.filter(m => (m.type || '').toLowerCase() === 'insulation');
        const others = allMaterials.filter(m => (m.type || '').toLowerCase() !== 'insulation');
        insulation.sort((a,b)=>a.name.localeCompare(b.name));
        others.sort((a,b)=>a.name.localeCompare(b.name));
        const ordered = [...insulation, ...others];

        for (const m of ordered) {
            const opt = document.createElement('option');
            opt.value = m.name;
            opt.textContent = `${m.name} ${m.type ? '('+m.type+')' : ''}`.trim();
            sel.appendChild(opt);
        }
    }

    populateLayerMaterialOptions(selectEl) {
        const sel = selectEl;
        if (!sel) return;
        const placeholder = document.createElement('option');
        placeholder.value = '';
        placeholder.textContent = 'Select material...';
        sel.innerHTML = '';
        sel.appendChild(placeholder);

        const allMaterials = Object.values(this.materials || {});
        // Order by type group (insulation first), then alphabetical
        const priorityTypes = new Map([
            ['insulation', 0], ['membrane', 1], ['finish', 2], ['timber', 3], ['masonry', 4], ['concrete', 5], ['steel', 6], ['air', 7]
        ]);
        const ordered = allMaterials.slice().sort((a, b) => {
            const at = (a.type || '').toLowerCase();
            const bt = (b.type || '').toLowerCase();
            const pa = priorityTypes.has(at) ? priorityTypes.get(at) : 99;
            const pb = priorityTypes.has(bt) ? priorityTypes.get(bt) : 99;
            if (pa !== pb) return pa - pb;
            return String(a.name).localeCompare(String(b.name));
        });

        for (const m of ordered) {
            const opt = document.createElement('option');
            opt.value = m.name;
            opt.textContent = `${m.name} ${m.type ? '('+m.type+')' : ''}`.trim();
            sel.appendChild(opt);
        }
    }

    selectMaterial(materialName) {
        // Case-insensitive lookup since material keys are stored lowercased
        const key = materialName.toLowerCase();
        this.selectedMaterial = this.materials[key] || this.findMaterialByName(materialName);
        if (!this.selectedMaterial) {
            console.warn('Material not found for selection:', materialName);
            return;
        }

        document.getElementById('selectedMaterialName').textContent = this.selectedMaterial.name;
        document.getElementById('selectedMaterialDescription').textContent = this.selectedMaterial.description;
        
        // Prefer API-provided default_thickness parsed from name; fallback to type defaults.
        let defaultThickness = this.selectedMaterial.default_thickness;
        if (!(defaultThickness > 0)) {
            // Fallback: try to parse from name (legacy safety)
            try {
                const m = /\b(\d{1,3}(?:[\.,]\d{1,2})?)\s*mm\b/i.exec(this.selectedMaterial.name || '');
                if (m) defaultThickness = parseFloat(m[1].replace(',', '.'));
            } catch (_) {}
        }
        if (!(defaultThickness > 0)) {
            defaultThickness = this.getDefaultThickness(this.selectedMaterial.type);
        }
        const thicknessInput = document.getElementById('materialThickness');
        if (thicknessInput) {
            thicknessInput.value = defaultThickness;
        }

        // No concrete-specific UI here anymore; thickness modal shows only thickness.

        const modal = new bootstrap.Modal(document.getElementById('thicknessModal'));
        modal.show();
    }

    getDefaultThickness(materialType) {
        const defaults = {
            concrete: 200,
            insulation: 100,
            steel: 10,
            finish: 20,
            membrane: 0
        };
        return defaults[materialType] || 50;
    }

    addMaterialToConstruction() {
        if (!this.selectedMaterial) return;

        const thickness = parseFloat(document.getElementById('materialThickness').value) || 0;
        // Material layers now use material's own properties (reinforcement handled at material definition time)
        let layerMaterial = this.selectedMaterial;
        let overrides = undefined;

        this.constructionLayers.push({
            material: layerMaterial,
            thickness: thickness,
            position: this.constructionLayers.length + 1,
            assembly: null,
            overrides
        });

        this.updateConstructionDisplay();
        this.updateGenerateButton();

        const modal = bootstrap.Modal.getInstance(document.getElementById('thicknessModal'));
        if (modal) modal.hide();

        this.selectedMaterial = null;
    }

    updateConstructionDisplay() {
        const container = document.getElementById('constructionLayers');
        if (!container) return;

        if (this.constructionLayers.length === 0) {
            container.innerHTML = '<div class="text-center text-muted py-4">No layers added yet</div>';
            this.updateAnalysisResults();
            return;
        }

        const layersHtml = this.constructionLayers.map((layer, index) => `
            <div class="construction-layer" data-index="${index}">
                <div class="layer-info w-100">
                    <div class="layer-details w-100">
                        <div class="layer-row d-flex align-items-start flex-wrap">
                            <div class="layer-col-number"><div class="layer-number">${index + 1}</div></div>
                            <div class="layer-col-material">
                                <select id="layerMaterial-${index}" class="form-select form-select-sm" style="max-height: 240px; overflow-y: auto;" aria-label="Layer material"></select>
                                ${(() => {
                                    const desc = layer.description && String(layer.description).trim().length ? layer.description : materialConstructor.generateDefaultLayerDescription(layer);
                                    return layer._descEditing
                                        ? `<div class=\"mt-1\"><textarea id=\"layerDescEdit-${index}\" class=\"form-control form-control-sm\" rows=\"3\">${(desc || '').replace(/"/g,'&quot;')}</textarea></div>`
                                        : `<div class=\"text-muted small mt-1\">${(desc || '').replace(/</g,'&lt;').replace(/>/g,'&gt;')}</div>`;
                                })()}
                            </div>
                            <div class="layer-col-thickness">
                                <div class="thickness-inline d-flex align-items-center" role="group" aria-label="Thickness in millimeters">
                                    <input type="number" id="layerThickness-${index}" class="form-control form-control-sm" min="0" step="1" value="${layer.thickness}" placeholder="mm" style="min-width: 65px;">
                                    <span class="mm-inline-label text-muted small" style="white-space: nowrap; margin-left: 6px;">mm</span>
                                </div>
                            </div>
                            <div class="layer-col-actions d-flex justify-content-end gap-2">
                                <div class="action-stack d-flex flex-column gap-2">
                                    <button class="btn ${layer.assembly ? 'btn-primary' : 'btn-outline-primary'} btn-compact btn-sm" title="Toggle repetitive assembly (stud + infill)" onclick="materialConstructor.toggleAssemblyEditor(${index})" aria-label="Toggle assembly editor">
                                        <svg class="icon-truss-plus" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                                            <rect x="4" y="6" width="12" height="12" rx="1.5" class="icon-truss-rect" />
                                            <rect x="6" y="8" width="8" height="8" rx="1" class="icon-truss-cutout" />
                                            <path d="M18 5 v6 M15 8 h6" class="icon-plus-shadow" />
                                            <path d="M18 5 v6 M15 8 h6" class="icon-plus" />
                                        </svg>
                                    </button>
                                    ${layer._descEditing ? `
                                    <button class="btn btn-warning btn-compact btn-sm" title="Save description" onclick="materialConstructor.saveLayerDescription(${index})" aria-label="Save description">
                                        <i class="fas fa-save"></i>
                                    </button>` : `
                                    <button class="btn btn-warning btn-compact btn-sm" title="Modify description" onclick="materialConstructor.editLayerDescription(${index})" aria-label="Modify description">
                                        <i class="fas fa-pen"></i>
                                    </button>`}
                                </div>
                                <div class="action-row d-flex gap-2">
                                    <button class="btn btn-outline-secondary btn-compact btn-sm" onclick="materialConstructor.moveLayerUp(${index})" ${index === 0 ? 'disabled' : ''}>
                                        <i class="fas fa-arrow-up"></i>
                                    </button>
                                    <button class="btn btn-outline-secondary btn-compact btn-sm" onclick="materialConstructor.moveLayerDown(${index})" ${index === this.constructionLayers.length - 1 ? 'disabled' : ''}>
                                        <i class="fas fa-arrow-down"></i>
                                    </button>
                                    <button class="btn btn-outline-danger btn-compact btn-sm" onclick="materialConstructor.removeLayer(${index})">
                                        <i class="fas fa-trash"></i>
                                    </button>
                                </div>
                            </div>
                            
                        </div>
                    </div>
                </div>
            </div>
            <div class="assembly-editor-row" id="assemblyEditor-${index}" style="display:${layer.assembly ? 'block' : 'none'};">
                <div class="assembly-grid d-flex flex-wrap align-items-start">
                    <div class="asm-col asm-col-size">
                        <label class="form-label asm-label">Member (b×h mm)</label>
                        <div class="input-group input-group-sm">
                            <input type="number" class="form-control form-control-sm" id="assemblyMemberWidth-${index}" placeholder="45" value="${layer.assembly?.member_width ?? 45}">
                            <span class="input-group-text">×</span>
                            <input type="number" class="form-control form-control-sm" id="assemblyMemberDepth-${index}" placeholder="${layer.thickness}" value="${layer.thickness}" disabled>
                        </div>
                    </div>
                    <div class="asm-col asm-col-spacing">
                        <label class="form-label asm-label">Spacing c/c (mm)</label>
                        <div class="d-flex gap-2 align-items-center">
                            <input type="number" class="form-control form-control-sm" id="assemblySpacing-${index}" placeholder="400" value="${layer.assembly?.spacing ?? 400}">
                        </div>
                    </div>
                    <div class="asm-col asm-col-member">
                        <label class="form-label asm-label">Member material</label>
                        <select id="assemblyMember-${index}" class="form-select form-select-sm"></select>
                    </div>
                    <div class="asm-col asm-col-rotate d-flex align-items-end">
                        <div class="form-check">
                            <input class="form-check-input" type="checkbox" id="assemblyRotate-${index}" ${layer.assembly?.rotate90 ? 'checked' : ''}>
                            <label class="form-check-label small" for="assemblyRotate-${index}">Rotate 90°</label>
                        </div>
                    </div>
                </div>
            </div>
        `).join('');

        container.innerHTML = layersHtml;
    // initialize per-layer material selects, member selects, and wire events
        this.constructionLayers.forEach((layer, idx) => {
            // Material select
            const matSel = document.getElementById(`layerMaterial-${idx}`);
            if (matSel) {
                this.populateLayerMaterialOptions(matSel);
                matSel.value = layer.material.name;
                matSel.onchange = (ev) => {
                    const selName = matSel.value;
                    const m = this.findMaterialByName(selName);
                    if (m) {
                        this.constructionLayers[idx].material = m;
                        // Autofill thickness only if current value is 0
                        const currentTh = parseFloat(this.constructionLayers[idx].thickness) || 0;
                        if (!(currentTh > 0)) {
                            let defaultThickness = m.default_thickness;
                            if (!(defaultThickness > 0)) {
                                try {
                                    const mm = /\b(\d{1,3}(?:[\.,]\d{1,2})?)\s*mm\b/i.exec(m.name || '');
                                    if (mm) defaultThickness = parseFloat(mm[1].replace(',', '.'));
                                } catch(_) {}
                            }
                            if (!(defaultThickness > 0)) {
                                defaultThickness = this.getDefaultThickness(m.type);
                            }
                            this.constructionLayers[idx].thickness = defaultThickness || 0;
                        }
                        // Refresh view to reflect new λ and any dependent UI
                        this.updateConstructionDisplay();
                    }
                };
            }
            // Thickness input
            const thInput = document.getElementById(`layerThickness-${idx}`);
            if (thInput) {
                thInput.onchange = () => {
                    const v = parseFloat(thInput.value) || 0;
                    this.constructionLayers[idx].thickness = v;
                    // If not custom-edited, refresh default description text live
                    if (!this.constructionLayers[idx].description || this.constructionLayers[idx].description_auto) {
                        this.constructionLayers[idx].description = this.generateDefaultLayerDescription(this.constructionLayers[idx]);
                        this.constructionLayers[idx].description_auto = true;
                    }
                    this.updateConstructionDisplay();
                };
            }
            const memberSel = document.getElementById(`assemblyMember-${idx}`);
            if (memberSel) {
                this.populateAssemblyMemberOptions(memberSel);
                memberSel.value = layer.assembly?.member_material_name || layer.material.name;
                memberSel.onchange = () => this.updateAssemblyFromInputs(idx);
            }
            const widthEl = document.getElementById(`assemblyMemberWidth-${idx}`);
            if (widthEl) widthEl.oninput = () => this.updateAssemblyFromInputs(idx);
            const spacingEl = document.getElementById(`assemblySpacing-${idx}`);
            if (spacingEl) spacingEl.oninput = () => this.updateAssemblyFromInputs(idx);
            const rotEl = document.getElementById(`assemblyRotate-${idx}`);
            if (rotEl) rotEl.onchange = () => this.updateAssemblyFromInputs(idx);
        });
        this.updateAnalysisResults();
    }

    // Reorder and removal helpers for layers
    moveLayerUp(index) {
        if (index <= 0 || index >= this.constructionLayers.length) return;
        const tmp = this.constructionLayers[index - 1];
        this.constructionLayers[index - 1] = this.constructionLayers[index];
        this.constructionLayers[index] = tmp;
        // Renumber positions
        this.constructionLayers.forEach((l, i) => l.position = i + 1);
        this.updateConstructionDisplay();
        this.updateGenerateButton();
    }

    moveLayerDown(index) {
        if (index < 0 || index >= this.constructionLayers.length - 1) return;
        const tmp = this.constructionLayers[index + 1];
        this.constructionLayers[index + 1] = this.constructionLayers[index];
        this.constructionLayers[index] = tmp;
        // Renumber positions
        this.constructionLayers.forEach((l, i) => l.position = i + 1);
        this.updateConstructionDisplay();
        this.updateGenerateButton();
    }

    removeLayer(index) {
        if (index < 0 || index >= this.constructionLayers.length) return;
        this.constructionLayers.splice(index, 1);
        // Renumber positions
        this.constructionLayers.forEach((l, i) => l.position = i + 1);
        this.updateConstructionDisplay();
        this.updateGenerateButton();
    }

    generateDefaultLayerDescription(layer) {
        try {
            if (!layer || !layer.material) return '';
            const baseName = layer?.assembly?.infill_material_name || layer.material.name;
            const th = typeof layer.thickness === 'number' ? Math.round(layer.thickness) : layer.thickness;
            let txt = `${baseName} – ${th} mm`;
            if (layer.assembly) {
                const mw = layer.assembly.member_width;
                const cc = layer.assembly.spacing;
                const mmName = layer.assembly.member_material_name || 'member';
                txt += `; ${mmName} ${mw}×${th} @ ${cc} mm`;
            }
            return txt;
        } catch(_) { return ''; }
    }

    editLayerDescription(index) {
        const layer = this.constructionLayers[index];
        if (!layer) return;
        if (!layer.description || !String(layer.description).trim()) {
            layer.description = this.generateDefaultLayerDescription(layer);
            layer.description_auto = true;
        } else {
            layer.description_auto = false;
        }
        layer._descEditing = true;
        this.updateConstructionDisplay();
    }

    saveLayerDescription(index) {
        const layer = this.constructionLayers[index];
        if (!layer) return;
        const ta = document.getElementById(`layerDescEdit-${index}`);
        const val = (ta && typeof ta.value === 'string') ? ta.value.trim() : '';
        if (val) {
            layer.description = val;
            layer.description_auto = false;
        }
        layer._descEditing = false;
        this.updateConstructionDisplay();
    }

    updateAssemblyFromInputs(index) {
        const layer = this.constructionLayers[index];
        if (!layer) return;
        if (!layer.assembly) {
            // Initialize if toggled on programmatically
            layer.assembly = {
                member_material_name: layer.material?.name || '',
                member_width: 45,
                spacing: 600,
                rotate90: false
            };
        }
        const width = parseFloat(document.getElementById(`assemblyMemberWidth-${index}`)?.value || '0') || 0;
        const spacing = parseFloat(document.getElementById(`assemblySpacing-${index}`)?.value || '0') || 0;
        const member = document.getElementById(`assemblyMember-${index}`)?.value || layer.material.name;
        const rotate = !!(document.getElementById(`assemblyRotate-${index}`)?.checked);
        // Apply with basic guards
        if (width >= 0) layer.assembly.member_width = width;
        if (spacing >= 0) layer.assembly.spacing = spacing;
        layer.assembly.member_material_name = member || layer.material.name;
        layer.assembly.rotate90 = rotate;
        // Update analysis (U-value) live
        this.updateAnalysisResults();
    }

    toggleAssemblyEditor(index) {
        const layer = this.constructionLayers[index];
        if (!layer) return;
        // Toggle mode: if assembly exists -> disable and hide; if none -> enable with defaults and show
        if (layer.assembly) {
            layer.assembly = null;
            const el = document.getElementById(`assemblyEditor-${index}`);
            if (el) el.style.display = 'none';
        } else {
            // Enable with defaults
            const defaultWidth = 45;
            const defaultSpacing = 600;
            layer.assembly = {
                member_material_name: layer.material?.name || '',
                member_width: defaultWidth,
                spacing: defaultSpacing,
                rotate90: false
            };
            const el = document.getElementById(`assemblyEditor-${index}`);
            if (el) el.style.display = 'block';
        }
        // Re-render to refresh button style and editor contents
        this.updateConstructionDisplay();
    }

    saveAssembly(index) {
        const layer = this.constructionLayers[index];
        const width = parseFloat(document.getElementById(`assemblyMemberWidth-${index}`).value) || 0;
        const spacing = parseFloat(document.getElementById(`assemblySpacing-${index}`).value) || 0;
        let infill = document.getElementById(`assemblyInfill-${index}`).value;
        if (!infill || infill.trim() === '') {
            infill = layer.material.name;
        }
        let memberMaterial = (document.getElementById(`assemblyMember-${index}`)?.value);
        if (!memberMaterial || memberMaterial.trim() === '') {
            memberMaterial = layer.material.name;
        }
        const rotateEl = document.getElementById(`assemblyRotate-${index}`);
        const rotate90 = !!(rotateEl && rotateEl.checked);
        if (!(width > 0 && spacing > 0 && infill)) {
            alert('Please fill all assembly fields (member width, spacing, and infill).');
            return;
        }
        layer.assembly = {
            member_material_name: memberMaterial,
            member_width: width,
            spacing: spacing,
            infill_material_name: infill,
            rotate90: rotate90
        };
        const editor = document.getElementById(`assemblyEditor-${index}`);
        if (editor) editor.style.display = 'none';
        this.updateConstructionDisplay();
    }

    cancelAssembly(index) {
        const editor = document.getElementById(`assemblyEditor-${index}`);
        if (editor) editor.style.display = 'none';
    }

    populateAssemblyMemberOptions(selectEl) {
        const sel = selectEl;
        if (!sel) return;
        const placeholder = document.createElement('option');
        placeholder.value = '';
        placeholder.textContent = 'Select member material...';
        sel.innerHTML = '';
        sel.appendChild(placeholder);

        const allMaterials = Object.values(this.materials || {});
        const preferredTypes = new Set(['timber', 'steel', 'masonry']);
        const preferred = allMaterials.filter(m => preferredTypes.has((m.type || '').toLowerCase()));
        const others = allMaterials.filter(m => !preferredTypes.has((m.type || '').toLowerCase()));
        preferred.sort((a,b)=>a.name.localeCompare(b.name));
        others.sort((a,b)=>a.name.localeCompare(b.name));
        const ordered = [...preferred, ...others];

        for (const m of ordered) {
            const opt = document.createElement('option');
            opt.value = m.name;
            opt.textContent = `${m.name} ${m.type ? '('+m.type+')' : ''}`.trim();
            sel.appendChild(opt);
        }
    }

    clearAssembly(index) {
        const layer = this.constructionLayers[index];
        layer.assembly = null;
        const editor = document.getElementById(`assemblyEditor-${index}`);
        if (editor) editor.style.display = 'none';
        this.updateConstructionDisplay();
    }

    updateAnalysisResults() {
        if (this.constructionLayers.length === 0) {
            const tt = document.getElementById('totalThickness'); if (tt) tt.textContent = '0';
            const tw = document.getElementById('totalWeight'); if (tw) tw.textContent = '0';
            const uv = document.getElementById('uValue'); if (uv) uv.textContent = (this.loadedPresetUValue !== undefined && this.loadedPresetUValue !== null) ? this.loadedPresetUValue.toFixed(3) : 'N/A';
            const tc = document.getElementById('totalCO2'); if (tc) tc.textContent = '0';
            const fr = document.getElementById('fireResistance'); if (fr) fr.textContent = '0';
            return;
        }

        const totalThickness = this.constructionLayers.reduce((sum, layer) => sum + layer.thickness, 0);
        const totalWeight = this.constructionLayers.reduce((sum, layer) => 
            sum + (layer.material.density * layer.thickness / 1000), 0);
        
        let totalResistance = 0.04 + 0.13; // Internal and external surface resistances
        this.constructionLayers.forEach(layer => {
            if (layer.thickness > 0) {
                totalResistance += layer.thickness / 1000 / layer.material.thermal_conductivity;
            }
        });
    // Live compute U-value (advanced) via backend when layers exist
    const uSpan = document.getElementById('uValue');
    if (uSpan) uSpan.textContent = (this.loadedPresetUValue !== undefined && this.loadedPresetUValue !== null) ? this.loadedPresetUValue.toFixed(3) : '...';
    // Fire async compute; will not block other updates
    this.computeLiveUValue();

        const fireResistance = this.constructionLayers.reduce((sum, layer) => 
            sum + (layer.material.fire_resistance_per_mm || 0) * layer.thickness, 0);

        const el_tt = document.getElementById('totalThickness'); if (el_tt) el_tt.textContent = totalThickness.toString();
        const el_tw = document.getElementById('totalWeight'); if (el_tw) el_tw.textContent = totalWeight.toFixed(1);
        // U-value text will be updated asynchronously once computeLiveUValue returns.
        const el_fr = document.getElementById('fireResistance'); if (el_fr) el_fr.textContent = fireResistance.toFixed(0);
    }

    async updatePreviewCO2FromBackend(layers, nameHint) {
        const preview = document.getElementById('construction-preview');
        if (!preview) return;

        try {
            // Basic debug hook: show that we entered this function
            console.debug('updatePreviewCO2FromBackend called', { nameHint, layersCount: Array.isArray(layers) ? layers.length : 0 });
        } catch(_) {}

        // Find the SVG we rendered and work inside it
        const svgEl = preview.querySelector('svg');
        if (!svgEl) return;

        if (!layers || !layers.length) {
            // Nothing to draw; remove any previous CO2 group
            const old = svgEl.querySelector('#co2-preview-group');
            if (old && old.parentNode) old.parentNode.removeChild(old);
            return;
        }

        try {
            // Normalize layers into the payload shape expected by /api/preview-co2
            const normLayers = layers.map(l => {
                if (l && typeof l.material_name === 'string') {
                    // Already API-shaped
                    return l;
                }
                const out = {
                    material_name: l.material_name || (l.material && l.material.name) || l.material || '',
                    thickness: typeof l.thickness === 'number' ? l.thickness : parseFloat(l.thickness) || 0
                };
                if (l.assembly) out.assembly = l.assembly;
                if (l.description) out.description = l.description;
                return out;
            });

            const payload = {
                element_name: nameHint || 'Preview',
                element_type: 'wall',
                layers: normLayers
            };
            try { console.debug('preview-co2 payload', payload); } catch(_) {}
            const resp = await fetch('/api/preview-co2', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await resp.json();
            if (!data.success) throw new Error(data.error || 'Failed');

            const total = typeof data.total_co2_per_sqm === 'number' ? data.total_co2_per_sqm : null;
            const perLayer = Array.isArray(data.layers) ? data.layers : [];

            // Remove previous CO₂ overlay if any
            const existing = svgEl.querySelector('#co2-preview-group');
            if (existing && existing.parentNode) existing.parentNode.removeChild(existing);

            // Determine placement: below the title rectangle at x≈550, y≈200
            const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
            g.setAttribute('id', 'co2-preview-group');

            const baseX = 560; // aligned with text left margin
            const baseY = 210; // ~10px below the title block
            const lineHeight = 14;

            const titleText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
            titleText.setAttribute('x', String(baseX));
            titleText.setAttribute('y', String(baseY));
            titleText.setAttribute('font-family', 'Arial, sans-serif');
            titleText.setAttribute('font-size', '12');
            titleText.setAttribute('font-weight', 'bold');
            titleText.setAttribute('fill', '#333');
            titleText.textContent = `CO₂: ${total !== null ? this.formatCO2(total) : '–'} kg CO₂ eq/m²`;
            g.appendChild(titleText);

            const maxVal = perLayer.length ? Math.max(...perLayer.map(l => Math.max(l.co2_per_sqm || 0, 0))) || 1 : 1;
            perLayer.forEach((layer, idx) => {
                const label = layer.description || `${idx + 1}. ${layer.material_name} – ${Math.round(layer.thickness)} mm`;
                const val = Math.max(layer.co2_per_sqm || 0, 0);
                const widthPx = 120 * (val / maxVal || 0);
                const y = baseY + (idx + 1) * lineHeight;

                const barBg = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
                barBg.setAttribute('x', String(baseX));
                barBg.setAttribute('y', String(y - 10));
                barBg.setAttribute('width', '120');
                barBg.setAttribute('height', '8');
                barBg.setAttribute('fill', '#eee');
                g.appendChild(barBg);

                const bar = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
                bar.setAttribute('x', String(baseX));
                bar.setAttribute('y', String(y - 10));
                bar.setAttribute('width', String(Math.max(4, widthPx)));
                bar.setAttribute('height', '8');
                bar.setAttribute('fill', '#4caf50');
                g.appendChild(bar);

                const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
                txt.setAttribute('x', String(baseX + 130));
                txt.setAttribute('y', String(y - 2));
                txt.setAttribute('font-family', 'Arial, sans-serif');
                txt.setAttribute('font-size', '9');
                txt.setAttribute('fill', '#333');
                txt.textContent = `${this.formatCO2(val)} kg/m²`;
                g.appendChild(txt);
            });

            svgEl.appendChild(g);
        } catch (e) {
            console.warn('preview-co2 backend call failed', e);
            const existing = svgEl.querySelector('#co2-preview-group');
            if (existing && existing.parentNode) existing.parentNode.removeChild(existing);
        }
    }

    // Building Configurator methods
    setBuildingMode(mode) {
        this.buildingMode = (mode === 'co2') ? 'co2' : 'heat';
        // Update buttons
        try {
            const heatBtn = document.getElementById('bcModeHeatBtn');
            const co2Btn = document.getElementById('bcModeCO2Btn');
            if (heatBtn && co2Btn) {
                if (this.buildingMode === 'heat') {
                    heatBtn.classList.add('btn-primary');
                    heatBtn.classList.remove('btn-outline-primary');
                    co2Btn.classList.add('btn-outline-primary');
                    co2Btn.classList.remove('btn-primary');
                } else {
                    co2Btn.classList.add('btn-primary');
                    co2Btn.classList.remove('btn-outline-primary');
                    heatBtn.classList.add('btn-outline-primary');
                    heatBtn.classList.remove('btn-primary');
                }
            }
        } catch(_) {}
        // Toggle column visibility
        document.querySelectorAll('.col-heat').forEach(el => el.style.display = (this.buildingMode === 'heat') ? '' : 'none');
        document.querySelectorAll('.col-co2').forEach(el => el.style.display = (this.buildingMode === 'co2') ? '' : 'none');
        this.renderBuildingConfig();
    }
    addPresetToBuilding(marker, uValueMaybe, layersCount) {
        // If marker not loaded, we still allow adding based on preset U; CO2 per sqm unknown -> compute on demand if current matches
        const areaInput = document.getElementById('bcAddArea');
        const area = parseFloat(areaInput?.value) || 0;
        if (area <= 0) { alert('Area must be greater than 0.'); return; }
        let u = null;
        if (typeof uValueMaybe === 'number' && !isNaN(uValueMaybe)) u = uValueMaybe;
        // Try to compute CO2/m² if current loaded preset matches marker
        let co2 = null;
        if ((this.loadedPresetName || '').trim() === (marker || '').trim()) {
            const co2sqm = this.constructionLayers.reduce((sum, layer) => sum + (layer.material.co2_factor || 0) * (layer.material.density * layer.thickness / 1000), 0);
            co2 = co2sqm;
        }
        // New rows default to exterior=true, user can toggle per row
        this.buildingItems.push({ name: marker, area, u_value: u, co2_per_sqm: co2, exterior: true });
        this.renderBuildingConfig();
    }

    addCurrentToBuilding() {
        if (!this.constructionLayers.length) { alert('No current construction to add.'); return; }
        const areaInput = document.getElementById('bcAddArea');
        const area = parseFloat(areaInput?.value) || 0;
        if (area <= 0) { alert('Area must be greater than 0.'); return; }
        // U-value preference: live computed if available else stored
        let u = null;
        if (typeof this.loadedPresetUValue === 'number') u = this.loadedPresetUValue;
        const co2sqm = this.constructionLayers.reduce((sum, layer) => sum + (layer.material.co2_factor || 0) * (layer.material.density * layer.thickness / 1000), 0);
        const name = (document.getElementById('markerField')?.value || this.loadedPresetName || 'Construction').trim();
        this.buildingItems.push({ name, area, u_value: u, co2_per_sqm: co2sqm, exterior: true });
        this.renderBuildingConfig();
    }

    removeBuildingItem(index) {
        this.buildingItems.splice(index, 1);
        this.renderBuildingConfig();
    }

    renderBuildingConfig() {
        const body = document.getElementById('buildingConfigBody');
        const empty = document.getElementById('bcEmptyRow');
        if (!body) return;
        if (!this.buildingItems.length) {
            if (empty) empty.style.display = '';
            body.querySelectorAll('tr.bcRow').forEach(tr => tr.remove());
            this.updateBuildingTotals();
            return;
        }
        if (empty) empty.style.display = 'none';
        // Clear all bc rows
        body.querySelectorAll('tr.bcRow').forEach(tr => tr.remove());
        this.buildingItems.forEach((it, idx) => {
            const u = (typeof it.u_value === 'number' && !isNaN(it.u_value)) ? it.u_value : null;
            const co2 = (typeof it.co2_per_sqm === 'number' && !isNaN(it.co2_per_sqm)) ? it.co2_per_sqm : null;
            const UA = u ? (u * it.area) : null;
            const co2Tot = co2 ? (co2 * it.area) : null;
            const tr = document.createElement('tr');
            tr.className = 'bcRow';
            tr.innerHTML = `
                <td>${it.name}</td>
                <td class="text-center">
                    <input type="checkbox" ${it.exterior ? 'checked' : ''} onchange="materialConstructor.toggleExterior(${idx}, this.checked)" title="Exterior element (included in Heat loss totals)">
                </td>
                <td class="text-end">${(it.area || 0).toFixed(2)}</td>
                <td class="text-end col-heat">${u !== null ? u.toFixed(3) : '<span class=\"text-muted\">n/a</span>'}</td>
                <td class="text-end col-heat">${UA !== null ? UA.toFixed(2) : '<span class=\"text-muted\">n/a</span>'}</td>
                <td class="text-end col-co2">${co2 !== null ? this.formatCO2(co2) : '<span class=\"text-muted\">n/a</span>'}</td>
                <td class="text-end col-co2">${co2Tot !== null ? this.formatCO2(co2Tot) : '<span class=\"text-muted\">n/a</span>'}</td>
                <td class="text-end"><button class="btn btn-sm btn-outline-danger" title="Remove" onclick="materialConstructor.removeBuildingItem(${idx})"><i class="fas fa-times"></i></button></td>
            `;
            body.appendChild(tr);
        });
        this.updateBuildingTotals();
    }

    updateBuildingTotals() {
        let totalArea = 0, totalUA = 0, totalCO2 = 0, areaForUAvg = 0;
        this.buildingItems.forEach(it => {
            const A = parseFloat(it.area) || 0;
            // Always count area in totals row
            totalArea += A;
            // Heat loss mode includes only exterior items for UA and Uavg
            const includeForHeat = (this.buildingMode === 'heat') ? !!it.exterior : true;
            if (includeForHeat && typeof it.u_value === 'number') {
                totalUA += (it.u_value * A);
                areaForUAvg += A;
            }
            // CO2 totals always include all rows
            if (typeof it.co2_per_sqm === 'number') totalCO2 += (it.co2_per_sqm * A);
        });
        const tA = document.getElementById('bcTotalArea'); if (tA) tA.textContent = totalArea.toFixed(2);
        const tUA = document.getElementById('bcTotalUA'); if (tUA) tUA.textContent = totalUA.toFixed(2);
        const tUavg = document.getElementById('bcTotalUAvg'); if (tUavg) tUavg.textContent = (areaForUAvg > 0 ? (totalUA / areaForUAvg).toFixed(3) : '');
        const tCO2 = document.getElementById('bcTotalCO2'); if (tCO2) tCO2.textContent = this.formatCO2(totalCO2);
        // Apply column visibility based on mode
        document.querySelectorAll('.col-heat').forEach(el => el.style.display = (this.buildingMode === 'heat') ? '' : 'none');
        document.querySelectorAll('.col-co2').forEach(el => el.style.display = (this.buildingMode === 'co2') ? '' : 'none');
    }

    toggleExterior(index, checked) {
        const it = this.buildingItems[index];
        if (!it) return;
        it.exterior = !!checked;
        this.updateBuildingTotals();
    }

    async saveCurrentConstruction() {
        try {
            const marker = document.getElementById('markerField')?.value?.trim();
            const label = document.getElementById('labelField')?.value?.trim();

            // Enforce required fields for save
            if (!marker) {
                alert('Please enter a Marker (short code like VS-01).');
                document.getElementById('markerField')?.focus();
                return;
            }
            if (!label) {
                alert('Please enter a Label (short description).');
                document.getElementById('labelField')?.focus();
                return;
            }

            // Use Marker as the construction name
            const name = marker;
            const payload = {
                name: name,
                element_type: 'wall',
                description: label,
                layers: this.constructionLayers.map(l => ({
                    material_name: l.material.name,
                    thickness: l.thickness,
                    assembly: l.assembly || undefined,
                    description: (typeof l.description === 'string' && l.description.trim() ? l.description : undefined)
                }))
            };
            const resp = await fetch('/api/save-construction', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await resp.json();
            if (data.success) {
                this.loadedPresetName = data.name;
                this.loadedPresetUValue = data.u_value;
                this.updateStoredUValueDisplay();
                // Update session-based override for the default preset (if applicable)
                try {
                    const targetName = this.loadedPresetName || data.name;
                    if (targetName) {
                        await fetch('/api/preset-override', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ name: targetName, u_value: data.u_value })
                        });
                    }
                } catch (e) { /* non-blocking */ }
                // Refresh presets to reflect new U-value immediately without page reload
                try {
                    await this.loadPresets();
                } catch (e) { /* non-blocking */ }
                // Success: silently update UI (no confirmation dialog)
            } else {
                alert('Save failed: ' + (data.error || 'Unknown error'));
            }
        } catch (e) {
            console.error('Save error', e);
            alert('Error saving construction');
        }
    }

    updateStoredUValueDisplay() {
        if (this.loadedPresetUValue) {
            const uEl = document.getElementById('uValue');
            if (uEl) uEl.textContent = this.loadedPresetUValue.toFixed(3);
        }
    }

    updateGenerateButton() {
        // Generate button removed. Keep method for compatibility; nothing to toggle here.
    }

    saveAssembly(index) {
        const layer = this.constructionLayers[index];
        const width = parseFloat(document.getElementById(`assemblyMemberWidth-${index}`).value) || 0;
        const spacing = parseFloat(document.getElementById(`assemblySpacing-${index}`).value) || 0;
        let memberMaterial = (document.getElementById(`assemblyMember-${index}`)?.value);
        if (!memberMaterial || memberMaterial.trim() === '') {
            memberMaterial = layer.material.name;
        }
        const rotateEl = document.getElementById(`assemblyRotate-${index}`);
        const rotate90 = !!(rotateEl && rotateEl.checked);
        if (!(width > 0 && spacing > 0)) {
            alert('Please fill member width and spacing.');
            return;
        }
        layer.assembly = {
            member_material_name: memberMaterial,
            member_width: width,
            spacing: spacing,
            // infill omitted -> treated as main layer material
            rotate90: rotate90
        };
        const editor = document.getElementById(`assemblyEditor-${index}`);
        if (editor) editor.style.display = 'block';
        this.updateConstructionDisplay();
    }

    async generateConstruction() {
        if (this.constructionLayers.length === 0) {
            alert('Please add at least one layer to generate the construction.');
            return;
        }

        try {
            const elementName = (document.getElementById('markerField')?.value || document.getElementById('elementName')?.value || 'VS-01').trim();
            const area = parseFloat(document.getElementById('area')?.value) || 100;
            const response = await fetch('/api/generate-from-materials', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    element_name: elementName,
                    area: area,
                    layers: this.constructionLayers.map(layer => ({
                        material_name: layer.material.name,
                        thickness: layer.thickness,
                        description: (typeof layer.description === 'string' && layer.description.trim()) ? layer.description.trim() : undefined,
                        assembly: layer.assembly || undefined,
                        overrides: layer.overrides || undefined
                    }))
                })
            });

            const result = await response.json();
            
            // If backend supplied an authoritative U-value, display it (without marking as saved)
            if (typeof result.u_value === 'number') {
                this.loadedPresetUValue = result.u_value; // treat as current calc for preview
                // Also update session override and refresh presets so the panel reflects latest U
                try {
                    const name = this.loadedPresetName || (document.getElementById('elementName')?.value || '').trim();
                    if (name) {
                        await fetch('/api/preset-override', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ name, u_value: result.u_value })
                        });
                        await this.loadPresets();
                    }
                } catch (e) { /* non-blocking */ }
            }
            this.updateAnalysisResults();

            if (result.success) {
                this.lastGeneratedConstruction = result;
                
                // Show the SVG in a modal
                if (result.svg_content) {
                    let legendHtml = '';
                    const desc = result?.legend_text || result?.construction?.description;
                    if (desc && typeof desc === 'string') {
                        const lines = desc.split('\n').map(l => l.replace(/</g,'&lt;').replace(/>/g,'&gt;'));
                        legendHtml = `\n<div class="text-start mt-3 p-2 border rounded small" style="max-height:200px; overflow:auto;">
<div class="fw-semibold mb-1">Legend</div>
<pre style="margin:0; white-space:pre-wrap;">${lines.join('\n')}</pre>
</div>`;
                    }
                    // Open viewer and ensure builder modal is hidden first
                    this.openViewer({
                        html: result.svg_content + legendHtml,
                        context: {
                            type: 'generated',
                            name: elementName,
                            layers: this.constructionLayers.map(layer => ({
                                material_name: layer.material.name,
                                thickness: layer.thickness,
                                description: (typeof layer.description === 'string' && layer.description.trim()) ? layer.description.trim() : undefined,
                                assembly: layer.assembly || undefined,
                                overrides: layer.overrides || undefined
                            }))
                        },
                        onEdit: async () => {
                            // Simply re-show builder (layers already present there)
                            const vmEl = document.getElementById('drawingModal');
                            const vmi = bootstrap.Modal.getInstance(vmEl);
                            if (vmi) vmi.hide();
                            const builderEl = document.getElementById('constructionCreateModal');
                            let bmi = bootstrap.Modal.getInstance(builderEl);
                            if (!bmi) bmi = new bootstrap.Modal(builderEl);
                            bmi.show();
                        }
                    });
                }
                
                console.log('Construction generated successfully');
            } else {
                alert('Error generating construction: ' + (result.error || 'Unknown error'));
            }
        } catch (error) {
            console.error('Error generating construction:', error);
            alert('Error generating construction: ' + error.message);
        }
    }

    async generatePdf() {
        if (!this.constructionLayers.length) {
            alert('Please add at least one layer before generating a PDF.');
            return;
        }
        try {
            const elementName = (document.getElementById('markerField')?.value || 'Construction').trim();
            const area = parseFloat(document.getElementById('area')?.value) || 100;
            const layers = this.constructionLayers.map(layer => ({
                material_name: layer.material.name,
                thickness: layer.thickness,
                description: (typeof layer.description === 'string' && layer.description.trim()) ? layer.description.trim() : undefined,
                assembly: layer.assembly || undefined,
                overrides: layer.overrides || undefined,
                ventilated: (typeof layer.ventilated === 'boolean') ? layer.ventilated : undefined
            }));
            const resp = await fetch('/api/generate-pdf', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ element_name: elementName, area, layers })
            });
            // Robust error handling: only proceed if we received a PDF
            const ctype = resp.headers.get('content-type') || '';
            if (!resp.ok || !ctype.toLowerCase().includes('application/pdf')) {
                let msg = 'PDF generation failed';
                try { const j = await resp.json(); if (j && (j.error || j.message)) msg = j.error || j.message; } catch(_) {
                    try { msg = await resp.text(); } catch(_) {}
                }
                alert(msg);
                return;
            }
            const blob = await resp.blob();
            const url = window.URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.href = url;
            link.download = `${elementName}_construction_report.pdf`;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            window.URL.revokeObjectURL(url);
        } catch (e) {
            console.error('PDF generation error', e);
            alert('Error generating PDF.');
        }
    }

    // Material creation and editing methods
    openMaterialCreator() {
        const form = document.getElementById('materialCreatorForm');
        if (form) form.reset();
        this.editingMaterialInfo = null;
        // Set modal to Create mode (title + button)
        try {
            const titleEl = document.querySelector('#materialCreatorModal .modal-title');
            if (titleEl) titleEl.innerHTML = '<i class="fas fa-plus-circle me-2"></i>Create New Material';
            const saveBtn = document.getElementById('materialSaveBtn');
            if (saveBtn) {
                saveBtn.textContent = 'Create Material';
                saveBtn.onclick = (e) => { e.preventDefault(); this.createMaterial(); };
            }
        } catch (_) { /* ignore */ }
        
        this.updateFieldVisibility('');
        // Bind auto-calc on reinforcement/class change for the creator modal
        try {
            const densityField = document.getElementById('materialDensity');
            const thermalField = document.getElementById('materialThermalConductivity');
            const qualityClassField = document.getElementById('materialQualityClass');
            const reinforcementField = document.getElementById('materialReinforcement');
            const applyCalc = () => {
                const type = document.getElementById('materialType')?.value || '';
                if (type !== 'concrete') return;
                const sc = qualityClassField?.value || 'C30/37';
                const rho = parseFloat(reinforcementField?.value || '0') || 0;
                const { density_eff, lambda_eff } = this._computeConcreteDerived(sc, rho, 200);
                if (densityField) densityField.value = density_eff.toFixed(0);
                if (thermalField) thermalField.value = lambda_eff.toFixed(2);
            };
            if (qualityClassField) qualityClassField.onchange = applyCalc;
            if (reinforcementField) reinforcementField.onchange = applyCalc;
            const typeSel = document.getElementById('materialType');
            if (typeSel) typeSel.onchange = () => setTimeout(applyCalc, 0);
        } catch (_) { /* non-fatal */ }
        
        const modalElement = document.getElementById('materialCreatorModal');
        if (modalElement) {
            const modal = new bootstrap.Modal(modalElement);
            modal.show();
        }
    }

    editMaterial(materialName) {
        try {
            if (typeof materialName === 'string' && /%[0-9A-Fa-f]{2}/.test(materialName)) {
                materialName = decodeURIComponent(materialName);
            }
        } catch (_) {}
        // Materials dictionary keys may be lowercase (core) or original case (DB). Resolve robustly.
        const key = (materialName || '').toLowerCase();
        const material = this.materials[key] || this.materials[materialName] || this.findMaterialByName(materialName);
        if (!material) {
            console.warn('Material not found for edit:', materialName);
            return;
        }
        // Set edit mode info (for save semantics)
        this.editingMaterialInfo = {
            original_name: material.name,
            is_user_material: !!material.is_user_material,
            user_owned: !!material.user_owned,
            id: material.id || null
        };
        // Update modal to Edit mode
        try {
            const titleEl = document.querySelector('#materialCreatorModal .modal-title');
            if (titleEl) titleEl.innerHTML = '<i class="fas fa-edit me-2"></i>Edit Material';
            const saveBtn = document.getElementById('materialSaveBtn');
            if (saveBtn) {
                saveBtn.textContent = 'Save';
                saveBtn.onclick = (e) => { e.preventDefault(); this.saveEditedMaterial(); };
            }
        } catch (_) { /* ignore */ }
        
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
        if (material.reinforcement !== undefined && material.reinforcement !== null) {
            const val = typeof material.reinforcement === 'number' ? String(material.reinforcement) : String(material.reinforcement).trim();
            const rf = document.getElementById('materialReinforcement');
            if (rf) rf.value = val;
        }
        
        const modalElement = document.getElementById('materialCreatorModal');
        if (modalElement) {
            const modal = new bootstrap.Modal(modalElement);
            modal.show();
        }
    }

    updateFieldVisibility(materialType) {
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
                
            case 'timber':
                if (qualityClassRow) {
                    qualityClassRow.style.display = 'block';
                    this.updateQualityClassOptions('timber');
                }
                break;
        }
    }
    
    updateQualityClassOptions(materialType) {
        const select = document.getElementById('materialQualityClass');
        if (!select) return;
        
        if (materialType === 'concrete') {
            select.innerHTML = `
                <option value="">Select class...</option>
                <option value="C25/30">C25/30</option>
                <option value="C30/37">C30/37</option>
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
        } else if (materialType === 'timber') {
            select.innerHTML = `
                <option value="">Select class...</option>
                <option value="C24">C24 - Structural grade</option>
                <option value="C30">C30 - High strength</option>
                <option value="GLT">GLT - Glued laminated timber</option>
                <option value="CLT">CLT - Cross laminated timber</option>
                <option value="LVL">LVL - Laminated veneer lumber</option>
            `;
        }
    }
    
    updateEnvironmentalClassOptions(materialType) {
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
    
    loadFunctionDefaults(materialType) {
        const densityField = document.getElementById('materialDensity');
        const thermalField = document.getElementById('materialThermalConductivity');
        const lifespanField = document.getElementById('materialLifespan');
        const recyclabilityField = document.getElementById('materialRecyclability');
        const descriptionField = document.getElementById('materialDescription');
        const qualityClassField = document.getElementById('materialQualityClass');
        const environmentalClassField = document.getElementById('materialEnvironmentalClass');
    const reinforcementField = document.getElementById('materialReinforcement');
        
        switch (materialType) {
            case 'concrete':
                if (densityField) densityField.value = 2400;
                if (thermalField) thermalField.value = 1.8;
                if (lifespanField) lifespanField.value = 100;
                if (recyclabilityField) recyclabilityField.value = 'High';
                if (descriptionField) descriptionField.value = 'High-strength reinforced concrete for structural elements';
                if (qualityClassField) qualityClassField.value = 'C30/37';
                if (environmentalClassField) environmentalClassField.value = 'XC1';
                if (reinforcementField) reinforcementField.value = '0';
                break;
                
            case 'insulation':
                if (densityField) densityField.value = 40;
                if (thermalField) thermalField.value = 0.035;
                if (lifespanField) lifespanField.value = 50;
                if (recyclabilityField) recyclabilityField.value = 'Medium';
                if (descriptionField) descriptionField.value = 'Mineral wool insulation board - Rockwool RWA45 or similar';
                break;
                
            case 'steel':
                if (densityField) densityField.value = 7850;
                if (thermalField) thermalField.value = 50;
                if (lifespanField) lifespanField.value = 75;
                if (recyclabilityField) recyclabilityField.value = 'High';
                if (descriptionField) descriptionField.value = 'Structural steel profile - hot-rolled sections';
                if (qualityClassField) qualityClassField.value = 'S355';
                if (environmentalClassField) environmentalClassField.value = 'C3';
                break;
                
            case 'finish':
                if (densityField) densityField.value = 1800;
                if (thermalField) thermalField.value = 0.8;
                if (lifespanField) lifespanField.value = 30;
                if (recyclabilityField) recyclabilityField.value = 'Medium';
                if (descriptionField) descriptionField.value = 'Gypsum-based interior plaster - Knauf MP75 or similar';
                break;
                
            case 'membrane':
                if (densityField) densityField.value = 900;
                if (thermalField) thermalField.value = 0.2;
                if (lifespanField) lifespanField.value = 20;
                if (recyclabilityField) recyclabilityField.value = 'Low';
                if (descriptionField) descriptionField.value = 'Vapor barrier membrane - Delta Reflex or Tyvek Solid';
                break;
                
            case 'timber':
                if (densityField) densityField.value = 500;
                if (thermalField) thermalField.value = 0.13;
                if (lifespanField) lifespanField.value = 80;
                if (recyclabilityField) recyclabilityField.value = 'High';
                if (descriptionField) descriptionField.value = 'Cross-laminated timber panel - CLT or glulam beam';
                if (qualityClassField) qualityClassField.value = 'C24';
                break;
        }
    }

    async createMaterial() {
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
            const reinforcement = parseFloat(document.getElementById('materialReinforcement').value || '0');
            
            if (qualityClass) formData.strength_class = qualityClass;
            if (envClass) formData.exposure_class = envClass;
            if (!isNaN(reinforcement)) formData.reinforcement = reinforcement;
            // If concrete, auto-calc density and lambda based on class + reinforcement selection
            if (formData.type === 'concrete' && qualityClass) {
                const { density_eff, lambda_eff } = this._computeConcreteDerived(qualityClass, reinforcement || 0, 200);
                formData.density = density_eff;
                formData.thermal_conductivity = lambda_eff;
                formData.strength_class = qualityClass;
                formData.exposure_class = envClass || undefined;
            }
            
            formData.co2_factor = formData.co2_production + formData.co2_transport + formData.co2_installation + formData.co2_end_of_life;
            
            // Add to local materials
            this.materials[formData.name] = formData;
            this.displayMaterials(Object.values(this.materials));
            // refresh any open per-layer infill selects
            this.constructionLayers.forEach((_, idx) => {
                const sel = document.getElementById(`assemblyInfill-${idx}`);
                if (sel) this.populateAssemblyInfillOptions(sel);
            });
            // refresh layer material dropdowns as well
            this.updateConstructionDisplay();
            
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
    }

    async saveEditedMaterial() {
        try {
            if (!this.editingMaterialInfo) {
                // Fallback to create if no editing context
                return this.createMaterial();
            }
            const fields = {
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
                co2_end_of_life: parseFloat(document.getElementById('materialCO2EndOfLife').value) || 0,
            };
            const qualityClass = document.getElementById('materialQualityClass').value;
            const envClass = document.getElementById('materialEnvironmentalClass').value;
            const reinforcement = document.getElementById('materialReinforcement').value;
            if (qualityClass) fields.strength_class = qualityClass;
            if (envClass) fields.exposure_class = envClass;
            if (reinforcement !== undefined) fields.reinforcement = reinforcement;
            // If concrete, auto-calc density/lambda for convenience (keeps user's edits otherwise)
            if (fields.type === 'concrete' && qualityClass) {
                const { density_eff, lambda_eff } = this._computeConcreteDerived(qualityClass, parseFloat(reinforcement || '0') || 0, 200);
                fields.density = density_eff;
                fields.thermal_conductivity = lambda_eff;
            }

            const payload = {
                original_name: this.editingMaterialInfo.original_name,
                is_user_material: !!this.editingMaterialInfo.is_user_material,
                user_owned: !!this.editingMaterialInfo.user_owned,
                id: this.editingMaterialInfo.id,
                fields
            };
            const resp = await fetch('/api/materials/edit-save', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await resp.json();
            if (!data || !data.success) {
                alert('Save failed: ' + (data?.error || 'Unknown error'));
                return;
            }
            // Hide modal
            const modalElement = document.getElementById('materialCreatorModal');
            if (modalElement) {
                const modal = bootstrap.Modal.getInstance(modalElement);
                if (modal) modal.hide();
            }
            // Refresh materials and update any layers with same name
            const editedName = fields.name || this.editingMaterialInfo.original_name;
            await this.loadMaterials();
            // Replace layer material objects to ensure updated properties apply
            this.constructionLayers = this.constructionLayers.map(layer => {
                if (layer.material && layer.material.name === editedName) {
                    const updated = this.findMaterialByName(editedName);
                    if (updated) {
                        return { ...layer, material: updated };
                    }
                }
                return layer;
            });
            this.updateConstructionDisplay();
            // Reset edit context
            this.editingMaterialInfo = null;
        } catch (error) {
            console.error('Error saving material edits:', error);
            alert('Error saving material edits.');
        }
    }
}

// Global functions
function selectMaterial(materialName) {
    materialConstructor.selectMaterial(materialName);
}

function addMaterialToConstruction() {
    materialConstructor.addMaterialToConstruction();
}

function loadPreset(presetName) {
    materialConstructor.loadPreset(presetName);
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

async function downloadDwg() {
    // If we don't have a generated file, but we do have a preview context with layers, generate first
    if (!materialConstructor.lastGeneratedConstruction || !materialConstructor.lastGeneratedConstruction.download_path) {
        const ctx = materialConstructor.previewContext;
        if (ctx && Array.isArray(ctx.layers) && ctx.layers.length > 0) {
            try {
                const elementName = (ctx.name || 'VS-01');
                const area = parseFloat(document.getElementById('area')?.value) || 100;
                const resp = await fetch('/api/generate-from-materials', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ element_name: elementName, area, layers: ctx.layers })
                });
                const gen = await resp.json();
                if (gen && gen.success) {
                    materialConstructor.lastGeneratedConstruction = gen;
                } else {
                    alert('Unable to generate DWG for this construction');
                    return;
                }
            } catch (e) {
                console.error('Generate for DWG failed', e);
                alert('Unable to generate DWG for this construction');
                return;
            }
        } else {
            alert('No DWG file available for download');
            return;
        }
    }

    try {
        const dlResp = await fetch('/api/download', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ file_path: materialConstructor.lastGeneratedConstruction.download_path })
        });
        const blob = await dlResp.blob();
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        const defaultName = (materialConstructor?.lastGeneratedConstruction?.name || materialConstructor?.previewContext?.name || 'construction') + '.dxf';
        link.download = defaultName;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
    } catch (error) {
        console.error('Error downloading DXF:', error);
        alert('Error downloading DXF file');
    }
}

async function downloadPdf() {
    const ctx = materialConstructor.previewContext;
    const elementName = (ctx?.name || document.getElementById('markerField')?.value || document.getElementById('elementName')?.value || 'VS-01').trim();
    const area = parseFloat(document.getElementById('area')?.value) || 100;

    // Prefer preview context layers if present; otherwise fall back to current builder layers
    const layers = (ctx && Array.isArray(ctx.layers) && ctx.layers.length > 0)
        ? ctx.layers
        : materialConstructor.constructionLayers.map(layer => ({
            material_name: layer.material.name,
            thickness: layer.thickness,
            position: layer.position,
            // Ensure custom legend text is preserved in PDFs
            description: (typeof layer.description === 'string' && layer.description.trim()) ? layer.description.trim() : undefined,
            overrides: layer.overrides || undefined,
            assembly: layer.assembly ? {
                member_material_name: layer.assembly.member_material_name || layer.material.name,
                member_width: layer.assembly.member_width,
                spacing: layer.assembly.spacing,
                infill_material_name: layer.assembly.infill_material_name,
                rotate90: !!layer.assembly.rotate90
            } : undefined
        }));

    try {
        const response = await fetch('/api/generate-pdf', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ element_name: elementName, area, layers })
        });

        // If backend returned an error, try to read and show it instead of downloading garbage
        const contentType = response.headers.get('Content-Type') || '';
        if (!response.ok) {
            let msg = `PDF generation failed (${response.status})`;
            try {
                const err = await response.json();
                if (err && err.error) msg = err.error;
            } catch(_) {
                try { msg = await response.text(); } catch(_) {}
            }
            alert(msg);
            return;
        }
        if (!contentType.toLowerCase().includes('application/pdf')) {
            // Most likely a JSON error body that slipped through
            try {
                const maybeJson = await response.clone().json();
                const msg = (maybeJson && maybeJson.error) ? maybeJson.error : 'Server did not return a PDF.';
                alert(msg);
                return;
            } catch(_) {
                const txt = await response.text();
                alert(txt || 'Server did not return a PDF.');
                return;
            }
        }

        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `${elementName}_construction_report.pdf`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
    } catch (error) {
        console.error('Error generating PDF:', error);
        alert('Error generating PDF file');
    }
}

// Global function for preset loading (called from HTML onclick)
function loadPreset(presetName) {
    if (window.materialConstructor) {
        window.materialConstructor.loadPreset(presetName);
    } else {
        console.error('Material constructor not initialized');
    }
}

// Initialize the material constructor when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    window.materialConstructor = new MaterialConstructor();
    // Initialize Building Configurator mode UI
    try {
        window.materialConstructor.setBuildingMode(window.materialConstructor.buildingMode || 'heat');
    } catch(_) {}
});

// Note: Save-and-Load button is wired when opening the builder modal (openCreateModal)
// to avoid duplicate event handlers that can cause double-saving.

MaterialConstructor.prototype.validateMarkerAvailability = async function() {
    try {
        const marker = document.getElementById('markerField')?.value?.trim();
        const projSel = document.getElementById('projectSelect');
        const projectId = projSel ? parseInt(projSel.value || '0', 10) : 0;
        const chk = document.getElementById('chkSaveAsCopy');
        const markerErr = document.getElementById('markerError');
        const btnSave = document.getElementById('btnSaveToProject');
        const btnSaveLoad = document.getElementById('btnSaveAndLoadPreview');
        const ctx = this._builderContext || {};
        if (!marker || !projectId) {
            if (markerErr) markerErr.style.display = 'none';
            if (btnSave) btnSave.disabled = false;
            if (btnSaveLoad) btnSaveLoad.disabled = false;
            return;
        }
        const intendCopy = (ctx.mode === 'default') ? true : (!!chk && chk.checked);
        // Update mode: allow original marker without check only if still in original project
        if (!intendCopy && ctx.mode === 'saved') {
            const originalProjectId = ctx.projectId ? parseInt(ctx.projectId, 10) : null;
            if (marker === ctx.originalMarker && (originalProjectId === projectId)) {
                if (markerErr) markerErr.style.display = 'none';
                if (btnSave) btnSave.disabled = false;
                if (btnSaveLoad) btnSaveLoad.disabled = false;
                return;
            }
        }
        // Check availability
        const url = `/api/marker-available?project_id=${projectId}&name=${encodeURIComponent(marker)}`;
        const resp = await fetch(url);
        const data = await resp.json();
        const available = !!(data && data.success && data.available);
        const conflict = !available;
        if (conflict) { if (markerErr) markerErr.style.display = ''; } else { if (markerErr) markerErr.style.display = 'none'; }
        // Disable saving only if conflict would cause overwrite (copy mode or renaming update)
        const disable = conflict;
        if (btnSave) btnSave.disabled = disable;
        if (btnSaveLoad) btnSaveLoad.disabled = disable;
    } catch(_) {}
};