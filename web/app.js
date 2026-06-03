// DOM Elements
const uploadDocBtn = document.getElementById('upload-doc-btn');
const documentList = document.getElementById('document-list');
const exportConllBtn = document.getElementById('export-conll-btn');
const mainContent = document.getElementById('main-content');

const progressText = document.getElementById('progress-text');
const progressFill = document.getElementById('progress-fill');
const sentenceDisplay = document.getElementById('sentence-display');
const prevSentenceDisplay = document.getElementById('prev-sentence');
const nextSentenceDisplay = document.getElementById('next-sentence');
const currentWordDisplay = document.getElementById('current-word-display');
const dynamicTagButtons = document.getElementById('dynamic-tag-buttons');
const undoBtn = document.getElementById('undo-btn');

const themeBtn = document.getElementById('theme-btn');
const settingsBtn = document.getElementById('settings-btn');
const linterBtn = document.getElementById('linter-btn');
const iaaBtn = document.getElementById('iaa-btn');
const jumpInput = document.getElementById('jump-input');
const jumpBtn = document.getElementById('jump-btn');
const reviewPanel = document.getElementById('review-panel');
const reviewContent = document.getElementById('review-content');
const userSelect = document.getElementById('user-select');

// Search DOM
const searchInput = document.getElementById('search-input');
const searchTagSelect = document.getElementById('search-tag-select');
const searchBtn = document.getElementById('search-btn');
const searchClearBtn = document.getElementById('search-clear-btn');
const semanticSearchToggle = document.getElementById('semantic-search-toggle');
const buildSemanticBtn = document.getElementById('build-semantic-btn');

// Analytics DOM
const topEntitiesList = document.getElementById('top-entities-list');

// Relations DOM
const speedModeCheckbox = document.getElementById('speed-mode-checkbox');
const linkModeBtn = document.getElementById('link-mode-btn');
const relationTypeInput = document.getElementById('relation-type-input');
const relationsList = document.getElementById('relations-list');

// Modals
const schemaModal = document.getElementById('schema-modal');
const schemaList = document.getElementById('schema-list');
const linterModal = document.getElementById('linter-modal');
const linterList = document.getElementById('linter-list');
const iaaModal = document.getElementById('iaa-modal');
const iaaResult = document.getElementById('iaa-result');

// State
let isFinished = false;
let currentSchema = [];
let currentKeyboardShortcuts = {};
let isSpeedMode = false;
let isLinkMode = false;
let linkStartIdx = -1;
let currentSentenceIdx = -1;
let chartInstance = null;
let currentTagIndex = 0; 
let currentDocumentId = null;

// Event Listeners
uploadDocBtn.addEventListener('click', handleUploadDocument);
exportConllBtn.addEventListener('click', handleExportConll);
undoBtn.addEventListener('click', handleUndo);

themeBtn.addEventListener('click', toggleTheme);
jumpBtn.addEventListener('click', handleJump);
jumpInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') handleJump();
    e.stopPropagation();
});

searchBtn.addEventListener('click', handleSearch);
searchClearBtn.addEventListener('click', () => {
    searchInput.value = '';
    searchTagSelect.value = '';
    updateReviewPanel();
});
searchInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') handleSearch();
    e.stopPropagation();
});

let semanticInterval = null;
semanticSearchToggle.addEventListener('change', async (e) => {
    if (e.target.checked) {
        buildSemanticBtn.classList.remove('hidden');
        checkSemanticStatus();
        semanticInterval = setInterval(checkSemanticStatus, 2000);
    } else {
        buildSemanticBtn.classList.add('hidden');
        if (semanticInterval) clearInterval(semanticInterval);
    }
});

buildSemanticBtn.addEventListener('click', async () => {
    buildSemanticBtn.textContent = 'Building...';
    buildSemanticBtn.disabled = true;
    await apiCall('build_semantic_index', {});
    checkSemanticStatus();
});

async function checkSemanticStatus() {
    if (!semanticSearchToggle.checked) return;
    const res = await apiGet('/api/semantic_status');
    if (res.status === 'ready') {
        buildSemanticBtn.textContent = 'Index Ready';
        buildSemanticBtn.disabled = true;
        buildSemanticBtn.style.background = 'var(--accent-color)';
        if (semanticInterval) clearInterval(semanticInterval);
    } else if (res.status === 'building') {
        buildSemanticBtn.textContent = 'Building...';
        buildSemanticBtn.disabled = true;
    } else if (res.status.startsWith('error')) {
        buildSemanticBtn.textContent = 'Error (Retry)';
        buildSemanticBtn.disabled = false;
        if (semanticInterval) clearInterval(semanticInterval);
    } else {
        buildSemanticBtn.textContent = 'Build AI Index';
        buildSemanticBtn.disabled = false;
        buildSemanticBtn.style.background = 'var(--btn-secondary)';
    }
}

userSelect.addEventListener('change', async (e) => {
    await apiCall('set_user', { user_id: parseInt(e.target.value) });
    if (!currentDocumentId) return;
    updateState();
});

speedModeCheckbox.addEventListener('change', (e) => isSpeedMode = e.target.checked);

linkModeBtn.addEventListener('click', () => {
    isLinkMode = !isLinkMode;
    linkStartIdx = -1;
    linkModeBtn.textContent = `Link Mode: ${isLinkMode ? 'ON' : 'OFF'}`;
    linkModeBtn.className = isLinkMode ? 'btn primary' : 'btn secondary';
    updateState(); 
});

// Modal Toggles
settingsBtn.addEventListener('click', () => { schemaModal.classList.remove('hidden'); renderSchemaModal(); });
linterBtn.addEventListener('click', () => { linterModal.classList.remove('hidden'); renderLinterModal(); });
iaaBtn.addEventListener('click', async () => {
    iaaModal.classList.remove('hidden');
    iaaResult.textContent = "Loading...";
    const res = await apiCall('get_agreement');
    if (res.message) iaaResult.textContent = res.message;
    else if (res.error) iaaResult.textContent = res.error;
});

document.querySelectorAll('.close-modal').forEach(btn => {
    btn.addEventListener('click', () => {
        schemaModal.classList.add('hidden');
        linterModal.classList.add('hidden');
        iaaModal.classList.add('hidden');
    });
});

// Global Keyboard Shortcuts
document.addEventListener('keydown', (e) => {
    if (document.activeElement.tagName === 'INPUT' || document.activeElement.tagName === 'SELECT') return;
    if (isFinished || !currentDocumentId) return;
    if (document.querySelector('.modal:not(.hidden)')) return;

    if (e.key.toLowerCase() === 'c') {
        handleUndo();
        return;
    }
    
    if (isSpeedMode) {
        if (e.key === 'ArrowRight' || e.key === 'Enter') {
            e.preventDefault();
            const selectedTag = currentSchema[currentTagIndex]?.name || 'O';
            submitTag(selectedTag);
            currentTagIndex = 0; 
            return;
        }
        if (e.key === 'ArrowLeft') {
            e.preventDefault();
            handleUndo();
            return;
        }
        if (e.key === 'ArrowDown') {
            e.preventDefault();
            currentTagIndex = (currentTagIndex + 1) % currentSchema.length;
            updateSpeedModePreview();
            return;
        }
        if (e.key === 'ArrowUp') {
            e.preventDefault();
            currentTagIndex = (currentTagIndex - 1 + currentSchema.length) % currentSchema.length;
            updateSpeedModePreview();
            return;
        }
    }
    
    if (currentKeyboardShortcuts[e.key]) {
        submitTag(currentKeyboardShortcuts[e.key]);
    }
});

// API Calls
async function apiCall(endpoint, data = null) {
    const options = {
        method: data ? 'POST' : 'GET',
        headers: { 'Content-Type': 'application/json' },
    };
    if (data) options.body = JSON.stringify(data);
    try {
        const res = await fetch(`/api/${endpoint}`, options);
        return await res.json();
    } catch (e) {
        return { error: 'Network error' };
    }
}

async function apiGet(url) {
    try {
        const res = await fetch(url);
        return await res.json();
    } catch (e) {
        return { error: 'Network error' };
    }
}

// Initialization
async function initApp() {
    const userRes = await apiCall('get_users');
    if (userRes.users) {
        userSelect.innerHTML = '';
        userRes.users.forEach(u => {
            const opt = document.createElement('option');
            opt.value = u.id;
            opt.textContent = u.name;
            if (u.id === userRes.current_user_id) opt.selected = true;
            userSelect.appendChild(opt);
        });
    }
    await fetchAndRenderSchema();
    await fetchAndRenderDocuments();
}

async function fetchAndRenderSchema() {
    const res = await apiCall('get_schema');
    if (res.tags) {
        currentSchema = res.tags;
        dynamicTagButtons.innerHTML = '';
        searchTagSelect.innerHTML = '<option value="">Any Tag</option>';
        currentKeyboardShortcuts = {};
        
        currentSchema.forEach(tag => {
            currentKeyboardShortcuts[tag.shortcut] = tag.name;
            
            const opt = document.createElement('option');
            opt.value = tag.name;
            opt.textContent = tag.name;
            searchTagSelect.appendChild(opt);
            
            const btn = document.createElement('button');
            btn.className = 'tag-btn';
            btn.innerHTML = `
                <div class="tag-name">${tag.name}</div>
                <div class="tag-shortcut">Key: ${tag.shortcut}</div>
            `;
            btn.onclick = () => submitTag(tag.name);
            dynamicTagButtons.appendChild(btn);
        });
        
        const customGroup = document.createElement('div');
        customGroup.className = 'custom-tag-group';
        customGroup.innerHTML = `
            <input type="text" id="custom-tag-input" placeholder="Custom Tag">
            <button id="custom-tag-btn" class="btn primary">Tag (Enter)</button>
        `;
        dynamicTagButtons.appendChild(customGroup);
        
        const cInp = customGroup.querySelector('#custom-tag-input');
        const cBtn = customGroup.querySelector('#custom-tag-btn');
        cBtn.onclick = () => {
            if(cInp.value.trim()) { submitTag(cInp.value.trim()); cInp.value = ''; }
        };
        cInp.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                if(cInp.value.trim()) { submitTag(cInp.value.trim()); cInp.value = ''; }
            }
            e.stopPropagation();
        });
    }
}

async function fetchAndRenderDocuments() {
    const res = await apiCall('get_documents');
    documentList.innerHTML = '';
    currentDocumentId = res.current_document_id;
    
    if (res.documents && res.documents.length > 0) {
        res.documents.forEach(doc => {
            const div = document.createElement('div');
            div.className = 'doc-item' + (doc.id === currentDocumentId ? ' active' : '');
            div.textContent = doc.filename;
            div.onclick = () => handleSwitchDocument(doc.id);
            documentList.appendChild(div);
        });
    } else {
        documentList.innerHTML = '<div style="color: var(--text-secondary); text-align: center; margin-top: 1rem;">No files. Import one to start.</div>';
    }
    
    if (currentDocumentId) {
        updateState();
    } else {
        document.querySelector('.left-panel').style.opacity = '0.3';
        document.querySelector('.left-panel').style.pointerEvents = 'none';
        document.querySelector('.right-panel').style.opacity = '0.3';
        document.querySelector('.right-panel').style.pointerEvents = 'none';
    }
}

async function handleSwitchDocument(docId) {
    if (docId === currentDocumentId) return;
    showToast("Switching document...");
    const result = await apiCall('switch_document', {document_id: docId});
    if (result.error) {
        showToast(result.error);
        return;
    }
    currentDocumentId = docId;
    fetchAndRenderDocuments(); // refresh list to update 'active' class
    
    document.querySelector('.left-panel').style.opacity = '1';
    document.querySelector('.left-panel').style.pointerEvents = 'auto';
    document.querySelector('.right-panel').style.opacity = '1';
    document.querySelector('.right-panel').style.pointerEvents = 'auto';
    
    checkSemanticStatus();
    
    updateState();
}

async function handleUploadDocument() {
    showToast("Selecting file...");
    const result = await apiCall('upload_document', {});
    if (result.error) {
        showToast(result.error);
        return;
    }
    if (result.success) {
        currentDocumentId = result.document_id;
        showToast("File imported successfully!");
        fetchAndRenderDocuments();
        
        document.querySelector('.left-panel').style.opacity = '1';
        document.querySelector('.left-panel').style.pointerEvents = 'auto';
        document.querySelector('.right-panel').style.opacity = '1';
        document.querySelector('.right-panel').style.pointerEvents = 'auto';
        checkSemanticStatus();
    }
}

async function updateState() {
    if (!currentDocumentId) return;
    
    const state = await apiCall('get_current_state');
    if (state.no_document) return;
    
    if (state.finished) {
        isFinished = true;
        sentenceDisplay.innerHTML = "<div style='text-align:center; padding: 2rem;'><strong>All words tagged! 🎉</strong><br>You can export or review.</div>";
        currentWordDisplay.textContent = "-";
        prevSentenceDisplay.textContent = "";
        nextSentenceDisplay.textContent = "";
        updateProgress(state.total, state.total);
        updateDashboard();
        updateReviewPanel();
        return;
    }

    isFinished = false;
    updateProgress(state.progress, state.total);
    currentWordDisplay.textContent = state.word;
    currentSentenceIdx = state.sentence_index;
    
    // Context sentences
    prevSentenceDisplay.textContent = state.prev_sentence;
    prevSentenceDisplay.classList.toggle('hidden', !state.prev_sentence);
    nextSentenceDisplay.textContent = state.next_sentence;
    nextSentenceDisplay.classList.toggle('hidden', !state.next_sentence);
    
    sentenceDisplay.innerHTML = '';
    state.sentence.forEach((w, idx) => {
        const span = document.createElement('span');
        span.className = 'word-span';
        if (idx === state.word_index_in_sentence) span.classList.add('active');
        
        if (isLinkMode && idx < state.word_index_in_sentence) {
            span.classList.add('link-target');
            if (linkStartIdx === idx) {
                span.style.background = 'var(--accent-color)';
                span.style.color = 'white';
            }
            span.onclick = () => handleLinkClick(idx, state);
        }
        
        span.textContent = w;
        sentenceDisplay.appendChild(span);
        sentenceDisplay.appendChild(document.createTextNode(' '));
    });

    renderRelations(state.relations || [], state.sentence);
    updateDashboard();
    updateReviewPanel();
    updateSpeedModePreview();
}

function updateSpeedModePreview() {
    if (!isSpeedMode || isFinished) return;
    const tag = currentSchema[currentTagIndex]?.name || 'O';
    currentWordDisplay.textContent = `${document.querySelector('.word-span.active')?.textContent} ➡️ [ ${tag} ]`;
}

function updateProgress(current, total) {
    progressText.textContent = `${current} / ${total} words tagged`;
    const percent = total > 0 ? (current / total) * 100 : 0;
    progressFill.style.width = `${percent}%`;
    jumpInput.value = current;
    jumpInput.max = total;
}

async function submitTag(tagValue) {
    if (isFinished) return;
    if (!tagValue) tagValue = "O";
    await apiCall('apply_tag', { tag: tagValue });
    updateState();
}

async function handleUndo() {
    await apiCall('undo_tag', {});
    updateState();
}

async function handleJump() {
    const val = parseInt(jumpInput.value);
    if (isNaN(val) || val < 0) return;
    await apiCall('jump_to', { index: val });
    updateState();
}

async function handleLinkClick(idx, state) {
    if (linkStartIdx === -1) {
        linkStartIdx = idx;
        updateState(); 
    } else {
        if (linkStartIdx !== idx) {
            const relType = relationTypeInput.value.trim() || 'Related_To';
            await apiCall('add_relation', {
                sentence_idx: currentSentenceIdx, 
                from_idx: linkStartIdx,
                to_idx: idx,
                relation_type: relType
            });
        }
        linkStartIdx = -1;
        updateState();
    }
}

function renderRelations(relations, sentenceWords) {
    relationsList.innerHTML = '';
    if (relations.length === 0) {
        relationsList.innerHTML = '<div style="opacity: 0.5;">No relations added to this sentence yet.</div>';
        return;
    }
    relations.forEach(r => {
        const div = document.createElement('div');
        div.className = 'relation-item';
        div.innerHTML = `
            <span><strong>${sentenceWords[r.from_idx]}</strong> ➡️ ${r.relation_type} ➡️ <strong>${sentenceWords[r.to_idx]}</strong></span>
            <button>Delete</button>
        `;
        div.querySelector('button').onclick = async () => {
            await apiCall('delete_relation', { id: r.id });
            updateState();
        };
        relationsList.appendChild(div);
    });
}


async function handleExportConll() {
    showToast("Exporting CoNLL...");
    const result = await apiCall('export_conll', {});
    if (result.success) showToast(`Exported successfully to ${result.path}`);
    else showToast(`Error: ${result.error}`);
}

function toggleTheme() {
    const root = document.documentElement;
    if (root.getAttribute('data-theme') === 'light') root.removeAttribute('data-theme');
    else root.setAttribute('data-theme', 'light');
}

// UI Renders
async function updateDashboard() {
    const stats = await apiCall('get_dashboard_stats');
    if (!stats || !stats.tag_distribution) return;
    
    // Top Entities
    topEntitiesList.innerHTML = '<h4>Top Tagged Entities</h4>';
    if (stats.top_entities.length === 0) {
        topEntitiesList.innerHTML += '<div class="top-entity-row">No entities tagged yet.</div>';
    } else {
        stats.top_entities.forEach(e => {
            const row = document.createElement('div');
            row.className = 'top-entity-row';
            row.innerHTML = `<span>${e.word}</span> <strong>${e.count}</strong>`;
            topEntitiesList.appendChild(row);
        });
    }

    // Chart.js
    const ctx = document.getElementById('tagChart').getContext('2d');
    const labels = Object.keys(stats.tag_distribution);
    const data = Object.values(stats.tag_distribution);

    if (chartInstance) {
        chartInstance.data.labels = labels;
        chartInstance.data.datasets[0].data = data;
        chartInstance.update();
    } else {
        if (typeof Chart !== 'undefined') {
            chartInstance = new Chart(ctx, {
                type: 'doughnut',
                data: {
                    labels: labels,
                    datasets: [{
                        data: data,
                        backgroundColor: [
                            '#3b82f6', '#ef4444', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899', '#6366f1'
                        ],
                        borderWidth: 0
                    }]
                },
                options: {
                    responsive: true,
                    plugins: {
                        legend: { position: 'bottom', labels: { color: '#ccc' } }
                    }
                }
            });
        }
    }
}

async function updateReviewPanel(dataOverride = null) {
    const data = dataOverride || await apiCall('get_review_data');
    if (!data.sentences || data.sentences.length === 0) {
        if (!dataOverride) reviewPanel.classList.add('hidden');
        else {
            reviewPanel.classList.remove('hidden');
            reviewContent.innerHTML = '<div>No results found.</div>';
        }
        return;
    }
    reviewPanel.classList.remove('hidden');
    reviewContent.innerHTML = '';
    const reversed = dataOverride ? data.sentences : [...data.sentences].reverse();
    reversed.forEach(sent => {
        const div = document.createElement('div');
        div.className = 'review-sentence';
        
        let simScoreHTML = '';
        if (sent[0] && sent[0].similarity !== undefined) {
            simScoreHTML = `<div style="font-size: 0.8rem; color: var(--accent-color); margin-bottom: 0.2rem; font-weight: bold;">[${sent[0].similarity}% Match]</div>`;
        }
        div.innerHTML = simScoreHTML;
        
        const wordsContainer = document.createElement('div');
        sent.forEach(item => {
            const wordSpan = document.createElement('span');
            wordSpan.className = 'review-word';
            wordSpan.innerHTML = `<span>${item.word}</span><span class="tag">${item.tag}</span>`;
            wordSpan.onclick = async () => {
                await apiCall('jump_to', { index: item.global_index });
                updateState();
            };
            wordsContainer.appendChild(wordSpan);
        });
        div.appendChild(wordsContainer);
        reviewContent.appendChild(div);
    });
}

async function handleSearch() {
    const q = searchInput.value.trim();
    const t = searchTagSelect.value;
    
    if (semanticSearchToggle.checked) {
        if (!q) {
            updateReviewPanel();
            return;
        }
        reviewContent.innerHTML = 'Loading semantic search...';
        const data = await apiGet(`/api/semantic_search?query=${encodeURIComponent(q)}`);
        if (data.error) {
            reviewContent.innerHTML = `<div style="color:red">${data.error}</div>`;
        } else {
            updateReviewPanel(data);
        }
        return;
    }

    if (!q && !t) {
        updateReviewPanel(); 
        return;
    }
    
    reviewContent.innerHTML = 'Loading search...';
    const params = new URLSearchParams();
    if (q) params.append('query', q);
    if (t) params.append('tag', t);
    
    const data = await apiGet(`/api/search_annotations?${params.toString()}`);
    updateReviewPanel(data);
}

// Modal Logics
function renderSchemaModal() {
    schemaList.innerHTML = '';
    let tempSchema = JSON.parse(JSON.stringify(currentSchema));
    
    function draw() {
        schemaList.innerHTML = '';
        tempSchema.forEach((t, idx) => {
            const div = document.createElement('div');
            div.className = 'schema-item';
            div.innerHTML = `
                <input type="text" value="${t.name}" class="sn" placeholder="Tag Name">
                <input type="text" value="${t.shortcut}" class="ss" placeholder="Shortcut">
                <button>X</button>
            `;
            div.querySelector('button').onclick = () => { tempSchema.splice(idx, 1); draw(); };
            div.querySelector('.sn').onchange = (e) => t.name = e.target.value;
            div.querySelector('.ss').onchange = (e) => t.shortcut = e.target.value;
            schemaList.appendChild(div);
        });
    }
    draw();
    
    document.getElementById('add-tag-btn').onclick = () => {
        tempSchema.push({name: 'NEW_TAG', shortcut: ''});
        draw();
    };
    
    document.getElementById('save-schema-btn').onclick = async () => {
        await apiCall('save_schema', { tags: tempSchema });
        schemaModal.classList.add('hidden');
        fetchAndRenderSchema();
    };
}

async function renderLinterModal() {
    linterList.innerHTML = 'Running linter...';
    const res = await apiCall('lint_dataset');
    linterList.innerHTML = '';
    if (res.errors && res.errors.length > 0) {
        res.errors.forEach(e => {
            const div = document.createElement('div');
            div.className = 'linter-error';
            div.innerHTML = `
                <strong>⚠️ ${e.word}</strong><br>
                ${e.error}
            `;
            div.onclick = async () => {
                await apiCall('jump_to', {index: e.global_index});
                linterModal.classList.add('hidden');
                updateState();
            };
            linterList.appendChild(div);
        });
    } else {
        linterList.innerHTML = '<div>No issues found! Your dataset looks squeaky clean. 🎉</div>';
    }
}

let toastTimeout;
function showToast(message) {
    const toast = document.getElementById('toast');
    toast.textContent = message;
    toast.classList.remove('hidden');
    clearTimeout(toastTimeout);
    toastTimeout = setTimeout(() => toast.classList.add('hidden'), 3000);
}

// Start
initApp();
