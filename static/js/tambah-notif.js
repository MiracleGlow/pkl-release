/* --- tambah-notif.js --- */

// ========================================
// VALIDATION SYSTEM
// ========================================

/**
 * Show validation error for a field
 * @param {string} fieldId - The ID of the input field
 * @param {string} errorId - The ID of the error message element
 * @param {string} message - Optional custom error message
 */
function showFieldError(fieldId, errorId, message = null) {
    const field = document.getElementById(fieldId);
    const errorEl = document.getElementById(errorId);

    if (!field || !errorEl) return;

    // Find the correct wrapper element to apply error state
    let wrapper = field;
    if (fieldId === 'audienceSearch') {
        wrapper = document.getElementById('multiSelectContainer');
    } else if (fieldId === 'editor') {
        wrapper = field.closest('.editor-wrapper');
    }

    wrapper?.classList.remove('is-valid');
    wrapper?.classList.add('is-invalid');

    if (message) {
        errorEl.querySelector('span').textContent = message;
    }
    errorEl.classList.add('show');
}

/**
 * Clear validation error for a field
 * @param {string} fieldId - The ID of the input field
 * @param {string} errorId - The ID of the error message element
 * @param {boolean} showValid - Whether to show valid state
 */
function clearFieldError(fieldId, errorId, showValid = false) {
    const field = document.getElementById(fieldId);
    const errorEl = document.getElementById(errorId);

    if (!field || !errorEl) return;

    // Find the correct wrapper element
    let wrapper = field;
    if (fieldId === 'audienceSearch') {
        wrapper = document.getElementById('multiSelectContainer');
    } else if (fieldId === 'editor') {
        wrapper = field.closest('.editor-wrapper');
    }

    wrapper?.classList.remove('is-invalid');
    errorEl.classList.remove('show');

    if (showValid) {
        wrapper?.classList.add('is-valid');
    } else {
        wrapper?.classList.remove('is-valid');
    }
}

/**
 * Validate a single field
 * @param {string} fieldId - The ID of the input field
 * @param {string} errorId - The ID of the error message element
 * @param {Function} validationFn - Function that returns true if valid
 * @param {string} errorMessage - Error message to show
 * @returns {boolean} - Whether the field is valid
 */
function validateField(fieldId, errorId, validationFn, errorMessage) {
    const isValid = validationFn();

    if (!isValid) {
        showFieldError(fieldId, errorId, errorMessage);
        return false;
    } else {
        clearFieldError(fieldId, errorId, true);
        return true;
    }
}

/**
 * Validate all required fields
 * @returns {object} - { isValid: boolean, firstInvalidField: HTMLElement | null }
 */
function validateAllFields() {
    let isValid = true;
    let firstInvalidField = null;

    // 1. Validate Target Audiens
    const targetsValue = document.getElementById('selectedAudienceValue')?.value || '';
    if (!validateField(
        'audienceSearch',
        'audienceError',
        () => targetsValue.trim() !== '',
        'Mohon pilih minimal satu target audiens'
    )) {
        isValid = false;
        if (!firstInvalidField) firstInvalidField = document.getElementById('multiSelectContainer');
    }

    // 2. Validate Title
    const titleValue = document.getElementById('titleInput')?.value || '';
    if (!validateField(
        'titleInput',
        'titleError',
        () => titleValue.trim() !== '',
        'Judul tidak boleh kosong'
    )) {
        isValid = false;
        if (!firstInvalidField) firstInvalidField = document.getElementById('titleInput');
    }

    // 3. Validate Event Time (for Undangan only)
    const cat = document.querySelector('[name="category"]')?.value || 'pengumuman';
    if (cat === 'undangan') {
        const eventTimeValue = document.getElementById('eventTimeInput')?.value || '';
        if (!validateField(
            'eventTimeInput',
            'eventTimeError',
            () => eventTimeValue.trim() !== '',
            'Waktu acara wajib diisi untuk undangan'
        )) {
            isValid = false;
            if (!firstInvalidField) firstInvalidField = document.getElementById('eventTimeInput');
        }
    }

    // 4. Validate Content
    const editorEl = document.getElementById('editor');
    const editorText = editorEl ? editorEl.innerText.trim() : '';
    const placeholders = ['Tulis detail pengumuman di sini...', 'Tulis detail notifikasi...'];
    if (!validateField(
        'editor',
        'contentError',
        () => editorText !== '' && !placeholders.includes(editorText),
        'Isi pesan notifikasi tidak boleh kosong'
    )) {
        isValid = false;
        if (!firstInvalidField) firstInvalidField = editorEl;
    }

    return { isValid, firstInvalidField };
}

// ========================================
// TOAST NOTIFICATION SYSTEM
// ========================================

let toastTimeout = null;

/**
 * Show a toast notification
 * @param {string} message - The message to display
 * @param {string} type - 'success', 'error', or 'info'
 * @param {number} duration - Duration in ms (default 3000)
 */
function showToast(message, type = 'info', duration = 3000) {
    const toast = document.getElementById('toastNotification');
    if (!toast) return;

    const icon = toast.querySelector('i');
    const messageEl = toast.querySelector('.toast-message');

    // Set icon based on type
    if (type === 'success') {
        icon.className = 'bi bi-check-circle-fill';
    } else if (type === 'error') {
        icon.className = 'bi bi-exclamation-circle-fill';
    } else {
        icon.className = 'bi bi-info-circle-fill';
    }

    // Set message and type class
    messageEl.textContent = message;
    toast.className = 'toast-notification ' + type;

    // Clear any existing timeout
    if (toastTimeout) clearTimeout(toastTimeout);

    // Show toast
    requestAnimationFrame(() => {
        toast.classList.add('show');
    });

    // Hide after duration
    toastTimeout = setTimeout(() => {
        toast.classList.remove('show');
    }, duration);
}

// ========================================
// AUTOSAVE / DRAFT SYSTEM
// ========================================

const DRAFT_KEY = 'ozify_notif_draft';
let saveTimeout = null;
let isDraftLoaded = false;

/**
 * Get current form data as an object
 */
function getFormData() {
    const cat = document.querySelector('[name="category"]')?.value || '';

    return {
        category: cat,
        targets: document.getElementById('selectedAudienceValue')?.value || '',
        targetLabels: Array.from(document.querySelectorAll('.selected-tag span')).map(s => s.textContent),
        title: document.getElementById('titleInput')?.value || '',
        content: document.getElementById('editor')?.innerHTML || '',
        eventTime: document.getElementById('eventTimeInput')?.value || '',
        location: document.querySelector('[name="location"]')?.value || '',
        purpose: document.querySelector('[name="purpose"]')?.value || '',
        useCustomDeadline: document.getElementById('useCustomDeadline')?.checked ?? false,
        responseLimitHours: document.getElementById('responseLimitHours')?.value || '1',
        verifyLimitHours: document.getElementById('verifyLimitHours')?.value || '24',
        savedAt: new Date().toISOString()
    };
}

/**
 * Check if form has meaningful data to save
 */
function hasFormData() {
    const data = getFormData();
    return data.targets !== '' ||
        data.title.trim() !== '' ||
        (data.content.trim() !== '' &&
            data.content !== '<p class="text-muted">Tulis detail pengumuman di sini...</p>' &&
            data.content !== 'Tulis detail notifikasi...');
}

/**
 * Save current form data to localStorage
 */
function saveDraft() {
    if (!hasFormData()) return;

    const data = getFormData();
    const indicator = document.getElementById('draftIndicator');
    const clearBtn = document.getElementById('clearDraftBtn');
    const draftTime = document.getElementById('draftTime');
    const draftText = indicator?.querySelector('.draft-text');

    // Show saving state
    if (indicator) {
        indicator.classList.add('show', 'saving');
        indicator.classList.remove('saved');
        indicator.querySelector('i').className = 'bi bi-arrow-repeat';
        if (draftText) draftText.textContent = 'Menyimpan...';
    }

    // Save to localStorage
    try {
        localStorage.setItem(DRAFT_KEY, JSON.stringify(data));

        // Show saved state after a short delay
        setTimeout(() => {
            if (indicator) {
                indicator.classList.remove('saving');
                indicator.classList.add('saved');
                indicator.querySelector('i').className = 'bi bi-cloud-check';
                if (draftText) draftText.textContent = 'Draft tersimpan';

                // Show time
                const now = new Date();
                const timeStr = now.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' });
                if (draftTime) draftTime.textContent = `• ${timeStr}`;
            }

            // Show clear button
            if (clearBtn) clearBtn.classList.add('show');
        }, 500);

    } catch (e) {
        console.error('Failed to save draft:', e);
        if (indicator) {
            indicator.classList.remove('saving', 'saved', 'show');
        }
    }
}

/**
 * Debounced save draft function
 */
function debouncedSaveDraft() {
    if (saveTimeout) clearTimeout(saveTimeout);
    saveTimeout = setTimeout(saveDraft, 1000); // Save after 1 second of inactivity
}

/**
 * Load saved draft from localStorage
 */
function loadDraft() {
    try {
        const saved = localStorage.getItem(DRAFT_KEY);
        if (!saved) return;

        const data = JSON.parse(saved);

        // Check if draft is for the same category (from URL param)
        const urlParams = new URLSearchParams(window.location.search);
        const currentCat = urlParams.get('category') || 'pengumuman';

        if (data.category && data.category !== currentCat) {
            // Different category, don't restore
            return;
        }

        // Restore title
        const titleInput = document.getElementById('titleInput');
        if (titleInput && data.title) {
            titleInput.value = data.title;
        }

        // Restore content
        const editor = document.getElementById('editor');
        if (editor && data.content &&
            data.content !== '<p class="text-muted">Tulis detail pengumuman di sini...</p>') {
            editor.innerHTML = data.content;
        }

        // Restore targets (need to simulate selection)
        if (data.targets && data.targetLabels && data.targetLabels.length > 0) {
            const targetValues = data.targets.split(',');
            targetValues.forEach((value, index) => {
                if (typeof selectedAudiences !== 'undefined' && !selectedAudiences.has(value)) {
                    selectedAudiences.add(value);
                }
            });

            // Render tags if function exists
            if (typeof renderTags === 'function') {
                renderTags();
            }
        }

        // Restore event time (for undangan)
        const eventTimeInput = document.getElementById('eventTimeInput');
        if (eventTimeInput && data.eventTime) {
            eventTimeInput.value = data.eventTime;
        }

        // Restore location
        const locationInput = document.querySelector('[name="location"]');
        if (locationInput && data.location) {
            locationInput.value = data.location;
        }

        // Restore purpose
        const purposeInput = document.querySelector('[name="purpose"]');
        if (purposeInput && data.purpose) {
            purposeInput.value = data.purpose;
        }

        // Show draft indicator
        const indicator = document.getElementById('draftIndicator');
        const clearBtn = document.getElementById('clearDraftBtn');
        const draftTime = document.getElementById('draftTime');
        const draftText = indicator?.querySelector('.draft-text');

        if (indicator && hasFormData()) {
            indicator.classList.add('show', 'saved');
            indicator.querySelector('i').className = 'bi bi-cloud-check';
            if (draftText) draftText.textContent = 'Draft dipulihkan';

            // Show when it was saved
            if (data.savedAt && draftTime) {
                const savedDate = new Date(data.savedAt);
                const timeStr = savedDate.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' });
                draftTime.textContent = `• ${timeStr}`;
            }

            if (clearBtn) clearBtn.classList.add('show');

            // Show toast notification
            showToast('Draft berhasil dipulihkan', 'success');
        }

        isDraftLoaded = true;

        // Update progress indicator
        if (typeof updateProgress === 'function') {
            updateProgress();
        }

        // Trigger date calculations if needed
        if (typeof calculateDates === 'function') {
            calculateDates();
        }

    } catch (e) {
        console.error('Failed to load draft:', e);
    }
}

/**
 * Clear saved draft from localStorage
 */
function clearDraft() {
    try {
        localStorage.removeItem(DRAFT_KEY);

        const indicator = document.getElementById('draftIndicator');
        const clearBtn = document.getElementById('clearDraftBtn');

        if (indicator) {
            indicator.classList.remove('show', 'saving', 'saved');
        }
        if (clearBtn) {
            clearBtn.classList.remove('show');
        }

        showToast('Draft dihapus', 'info', 2000);

    } catch (e) {
        console.error('Failed to clear draft:', e);
    }
}

/**
 * Setup autosave listeners on all form fields
 */
function setupAutosaveListeners() {
    // Text inputs
    const textInputs = ['titleInput', 'eventTimeInput'];
    textInputs.forEach(id => {
        const el = document.getElementById(id);
        if (el) {
            el.addEventListener('input', debouncedSaveDraft);
            el.addEventListener('change', debouncedSaveDraft);
        }
    });

    // Other inputs by name
    const namedInputs = ['location', 'purpose'];
    namedInputs.forEach(name => {
        const el = document.querySelector(`[name="${name}"]`);
        if (el) {
            el.addEventListener('input', debouncedSaveDraft);
        }
    });

    // Editor content
    const editor = document.getElementById('editor');
    if (editor) {
        editor.addEventListener('input', debouncedSaveDraft);
        editor.addEventListener('blur', debouncedSaveDraft);
    }

    // Toggle and number inputs for advanced settings
    const advancedInputs = ['useCustomDeadline', 'responseLimitHours', 'verifyLimitHours'];
    advancedInputs.forEach(id => {
        const el = document.getElementById(id);
        if (el) {
            el.addEventListener('change', debouncedSaveDraft);
            el.addEventListener('input', debouncedSaveDraft);
        }
    });

    // Clear draft button
    const clearBtn = document.getElementById('clearDraftBtn');
    if (clearBtn) {
        clearBtn.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            clearDraft();
        });
    }
}

/**
 * Setup real-time validation listeners
 */
function setupValidationListeners() {
    // Title validation on blur
    const titleInput = document.getElementById('titleInput');
    if (titleInput) {
        titleInput.addEventListener('blur', () => {
            if (titleInput.value.trim() === '') {
                // Only show error if user interacted
                if (titleInput.dataset.touched === 'true') {
                    showFieldError('titleInput', 'titleError');
                }
            } else {
                clearFieldError('titleInput', 'titleError', true);
            }
        });
        titleInput.addEventListener('input', () => {
            titleInput.dataset.touched = 'true';
            if (titleInput.value.trim() !== '') {
                clearFieldError('titleInput', 'titleError', true);
            }
        });
    }

    // Event time validation on blur (for undangan)
    const eventTimeInput = document.getElementById('eventTimeInput');
    if (eventTimeInput) {
        eventTimeInput.addEventListener('blur', () => {
            const cat = document.querySelector('[name="category"]')?.value;
            if (cat === 'undangan' && eventTimeInput.value === '') {
                if (eventTimeInput.dataset.touched === 'true') {
                    showFieldError('eventTimeInput', 'eventTimeError');
                }
            } else {
                clearFieldError('eventTimeInput', 'eventTimeError', true);
            }
        });
        eventTimeInput.addEventListener('change', () => {
            eventTimeInput.dataset.touched = 'true';
            if (eventTimeInput.value !== '') {
                clearFieldError('eventTimeInput', 'eventTimeError', true);
            }
        });
    }

    // Editor validation on blur
    const editor = document.getElementById('editor');
    if (editor) {
        editor.addEventListener('blur', () => {
            const text = editor.innerText.trim();
            const placeholders = ['Tulis detail pengumuman di sini...', 'Tulis detail notifikasi...'];
            if (text === '' || placeholders.includes(text)) {
                if (editor.dataset.touched === 'true') {
                    showFieldError('editor', 'contentError');
                }
            } else {
                clearFieldError('editor', 'contentError', true);
            }
        });
        editor.addEventListener('input', () => {
            editor.dataset.touched = 'true';
            const text = editor.innerText.trim();
            const placeholders = ['Tulis detail pengumuman di sini...', 'Tulis detail notifikasi...'];
            if (text !== '' && !placeholders.includes(text)) {
                clearFieldError('editor', 'contentError', true);
            }
        });
    }
}

// ========================================
// ORIGINAL CODE STARTS HERE
// ========================================

// --- 0. PROGRESS INDICATOR LOGIC ---
function updateProgress() {
    const steps = document.querySelectorAll('.progress-step');
    const lines = document.querySelectorAll('.progress-line');

    // Check Step 1: Target Audiens
    const hasTarget = selectedAudiences && selectedAudiences.size > 0;

    // Check Step 2: Detail (Title + category-specific fields)
    const titleInput = document.getElementById('titleInput');
    const hasTitle = titleInput && titleInput.value.trim() !== '';

    // For undangan, also check event_time
    const cat = categorySelect ? categorySelect.value : 'pengumuman';
    let hasDetail = hasTitle;
    if (cat === 'undangan') {
        const eventTime = document.getElementById('eventTimeInput');
        hasDetail = hasTitle && eventTime && eventTime.value !== '';
    }

    // Check Step 3: Konten
    const editorEl = document.getElementById('editor');
    const editorText = editorEl ? editorEl.innerText.trim() : '';
    const hasContent = editorText !== '' &&
        editorText !== 'Tulis detail pengumuman di sini...' &&
        editorText !== 'Tulis detail notifikasi...';

    // Update steps
    steps.forEach((step, index) => {
        step.classList.remove('active', 'completed');

        if (index === 0) {
            if (hasTarget) step.classList.add('completed');
            else step.classList.add('active');
        } else if (index === 1) {
            if (hasTarget && hasDetail) step.classList.add('completed');
            else if (hasTarget) step.classList.add('active');
        } else if (index === 2) {
            if (hasTarget && hasDetail && hasContent) step.classList.add('completed');
            else if (hasTarget && hasDetail) step.classList.add('active');
        }
    });

    // Update lines
    if (lines[0]) {
        lines[0].classList.toggle('completed', hasTarget);
    }
    if (lines[1]) {
        lines[1].classList.toggle('completed', hasTarget && hasDetail);
    }
}

// --- 1. DEADLINE TOGGLE LOGIC ---
const deadlineToggle = document.getElementById('deadlineToggle');
const deadlineContainer = document.getElementById('deadlineContainer');
const deadlineInput = document.getElementById('deadlineInput');

if (deadlineToggle) {
    deadlineToggle.addEventListener('change', function () {
        if (this.checked) {
            deadlineContainer.classList.add('show');
            deadlineInput.focus();
        } else {
            deadlineContainer.classList.remove('show');
            deadlineInput.value = '';
        }
    });
}

// --- 2. EDITOR LOGIC & IMAGE UPLOAD ---
const editor = document.getElementById('editor');

function formatDoc(cmd, value = null) {
    if (value) document.execCommand(cmd, false, value);
    else document.execCommand(cmd);
    editor.focus();
    checkToolbarState();
}

function checkToolbarState() {
    const buttons = document.querySelectorAll('.editor-btn[data-cmd]');
    buttons.forEach(btn => {
        const cmd = btn.getAttribute('data-cmd');
        try {
            if (document.queryCommandState(cmd)) btn.classList.add('active');
            else btn.classList.remove('active');
        } catch (e) { }
    });
}

if (editor) {
    editor.addEventListener('keyup', checkToolbarState);
    editor.addEventListener('mouseup', checkToolbarState);
    editor.addEventListener('click', checkToolbarState);
}

function addLink() {
    const url = prompt('Masukkan URL Link:', 'https://');
    if (url && url !== '' && url !== 'https://') formatDoc('createLink', url);
}

function triggerImageUpload() { document.getElementById('imageInput').click(); }

// FUNGSI UPLOAD KE SERVER
function handleImageUpload(input) {
    if (input.files && input.files[0]) {
        const file = input.files[0];

        // Show loading state cursor
        const prevCursor = document.body.style.cursor;
        document.body.style.cursor = 'wait';

        // Buat FormData
        let formData = new FormData();
        formData.append('file', file);

        // Fetch ke API Flask
        fetch('/api/upload_notif_image', {
            method: 'POST',
            body: formData
        })
            .then(response => response.json())
            .then(data => {
                document.body.style.cursor = prevCursor;
                if (data.url) {
                    editor.focus();
                    // Masukkan gambar menggunakan path dari server
                    const imgHtml = `<img src="${data.url}" style="max-width: 100%; height: auto; border-radius: 8px; margin: 10px 0;">`;
                    document.execCommand('insertHTML', false, imgHtml);
                    document.execCommand('insertHTML', false, '<br><p><br></p>');
                } else {
                    alert('Gagal mengupload gambar: ' + (data.error || 'Unknown error'));
                }
            })
            .catch(error => {
                document.body.style.cursor = prevCursor;
                console.error('Error:', error);
                alert('Terjadi kesalahan saat upload gambar.');
            });
    }
    input.value = '';
}

// --- AI GENERATE FUNCTION ---
async function generateWithAI() {
    const aiBtn = document.getElementById('aiGenerateBtn');
    const originalContent = aiBtn.innerHTML;

    // Collect context from form
    const title = document.querySelector('[name="title"]')?.value || '';
    const category = categorySelect?.value || 'pengumuman';
    const eventTime = eventTimeInput?.value || '';
    const location = document.querySelector('[name="location"]')?.value || '';
    const purpose = document.querySelector('[name="purpose"]')?.value || '';

    // Get selected audience labels
    const selectedTags = document.querySelectorAll('.selected-tag span');
    const targetLabels = Array.from(selectedTags).map(s => s.textContent).join(', ');

    // Validation: need at least title
    if (!title.trim()) {
        alert('Mohon isi judul terlebih dahulu sebelum generate dengan AI.');
        document.querySelector('[name="title"]')?.focus();
        return;
    }

    // Show loading state
    aiBtn.innerHTML = '<i class="bi bi-hourglass-split spin"></i>';
    aiBtn.disabled = true;
    aiBtn.classList.add('loading');

    try {
        const response = await fetch('/api/generate_notif_content', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                title: title,
                category: category,
                event_time: eventTime,
                location: location,
                purpose: purpose,
                target: targetLabels || 'Anggota'
            })
        });

        const data = await response.json();

        if (data.content) {
            // Insert generated content to editor
            editor.innerHTML = data.content;
            editor.focus();
            updateProgress();
        } else if (data.error) {
            alert('Gagal generate: ' + data.error);
        }
    } catch (error) {
        console.error('Error:', error);
        alert('Terjadi kesalahan saat menghubungi AI.');
    } finally {
        // Restore button
        aiBtn.innerHTML = originalContent;
        aiBtn.disabled = false;
        aiBtn.classList.remove('loading');
    }
}

// --- 3. MULTI-SELECT LOGIC ---
const selectedAudiences = new Set();
// audienceMap diambil dari script block di HTML (variable global)

const wrapper = document.getElementById('audienceWrapper');
const container = document.getElementById('multiSelectContainer');
const searchInput = document.getElementById('audienceSearch');
const optionsContainer = document.getElementById('audienceOptions');
const optionItems = document.querySelectorAll('.option-item');
const hiddenInput = document.getElementById('selectedAudienceValue');

if (container) {
    container.addEventListener('click', () => searchInput.focus());
    searchInput.addEventListener('focus', () => {
        window.requestAnimationFrame(() => optionsContainer.classList.add('show'));
        container.classList.add('active');
    });

    function renderTags() {
        container.querySelectorAll('.selected-tag').forEach(tag => tag.remove());
        selectedAudiences.forEach(value => {
            const label = audienceMap[value] || value; // Gunakan label dari map
            const tag = document.createElement('div');
            tag.className = 'selected-tag';
            tag.innerHTML = `<span>${label}</span><i class="bi bi-x" onclick="removeTag('${value}')"></i>`;
            container.insertBefore(tag, searchInput);
        });
        hiddenInput.value = Array.from(selectedAudiences).join(',');

        optionItems.forEach(item => {
            const val = item.getAttribute('data-value');
            if (selectedAudiences.has(val)) item.classList.add('active');
            else item.classList.remove('active');
        });

        // Update progress indicator
        updateProgress();

        // Clear audience validation error if targets selected
        if (selectedAudiences.size > 0) {
            clearFieldError('audienceSearch', 'audienceError', true);
        }

        // Trigger autosave
        debouncedSaveDraft();
    }

    optionItems.forEach(item => {
        item.addEventListener('click', (e) => {
            const value = item.getAttribute('data-value');
            if (selectedAudiences.has(value)) selectedAudiences.delete(value);
            else selectedAudiences.add(value);
            renderTags();
            searchInput.value = ''; searchInput.focus();
            // optionItems.forEach(opt => opt.style.display = 'flex'); // Reset filter
        });
    });

    window.removeTag = function (value) {
        selectedAudiences.delete(value);
        renderTags();
        // event.stopPropagation(); // Terkadang ini membuat dropdown nutup
    };

    searchInput.addEventListener('keyup', (e) => {
        if (e.key === 'Backspace' && searchInput.value === '' && selectedAudiences.size > 0) {
            const lastItem = Array.from(selectedAudiences).pop();
            selectedAudiences.delete(lastItem); renderTags(); return;
        }
        const filter = e.target.value.toLowerCase();
        optionItems.forEach(item => {
            const text = item.querySelector('span').textContent.toLowerCase();
            item.style.display = text.includes(filter) ? 'flex' : 'none';
        });
    });

    document.addEventListener('click', (e) => {
        if (!wrapper.contains(e.target)) optionsContainer.classList.remove('show');
    });
}

// --- 4. SUBMIT ---
const defaultText = "Tulis detail pengumuman di sini...";
if (editor) {
    editor.addEventListener('focus', function () { if (this.innerText.trim() === defaultText) this.innerHTML = ""; });
    editor.addEventListener('blur', function () { if (this.innerText.trim() === "") this.innerHTML = `<p class="text-muted">${defaultText}</p>`; });
}

// --- 5. CATEGORY & TOGGLE SETTINGS LOGIC ---
const categorySelect = document.querySelector('[name="category"]');

// Invitation Container
const invitationFields = document.getElementById('invitationFields');

// Settings Section
const settingsSection = document.getElementById('settingsSection');
const undanganSettings = document.getElementById('undanganSettings');

// Single Toggle Element (OFF = default, ON = custom)
const useCustomDeadline = document.getElementById('useCustomDeadline');
const customDeadlineInputs = document.getElementById('customDeadlineInputs');
const deadlineSettingPreview = document.getElementById('deadlineSettingPreview');

// Input Elements
const eventTimeInput = document.getElementById('eventTimeInput');
const responseLimitHours = document.getElementById('responseLimitHours');
const verifyLimitHours = document.getElementById('verifyLimitHours');

// Hidden Real Inputs
const realDeadlineInput = document.getElementById('realDeadline');
const realConfirmDeadlineInput = document.getElementById('realConfirmDeadline');

// === A. SINGLE TOGGLE UI LOGIC (ON = custom, OFF = default) ===
if (useCustomDeadline) {
    useCustomDeadline.addEventListener('change', function () {
        const isCustom = this.checked;
        if (customDeadlineInputs) {
            customDeadlineInputs.style.display = isCustom ? 'block' : 'none';
        }
        updatePreviews();
        calculateDates();
    });
}

// Update preview based on toggle state
function updatePreviews() {
    // Preview for Undangan settings
    if (deadlineSettingPreview) {
        if (useCustomDeadline?.checked) {
            // Custom mode - show custom hours
            const respHours = parseInt(responseLimitHours?.value) || 1;
            const verifyHours = parseInt(verifyLimitHours?.value) || 24;
            deadlineSettingPreview.textContent = `Respon: ${respHours}j sebelum · Konfirmasi: ${verifyHours}j setelah`;
        } else {
            // Default mode
            deadlineSettingPreview.textContent = 'Respon: sampai acara · Konfirmasi: 24 jam setelah';
        }
    }
}

// === B. CATEGORY CHANGE LOGIC ===
if (categorySelect) {
    function handleCategoryChange() {
        const cat = categorySelect.value;
        const isUndangan = (cat === 'undangan');

        // 1. Invitation Fields Visibility (Undangan Only)
        if (invitationFields) {
            invitationFields.style.display = isUndangan ? 'block' : 'none';
        }

        // 2. Settings Section Content
        if (undanganSettings) undanganSettings.style.display = isUndangan ? 'block' : 'none';

        // 3. Reset/Clear Values if hidden to avoid dirty submissions
        if (!isUndangan) {
            realDeadlineInput.value = '';
            realConfirmDeadlineInput.value = '';
        }

        calculateDates();
    }
    categorySelect.addEventListener('change', handleCategoryChange);
}


// === C. DATE CALCULATION LOGIC ===
function calculateDates() {
    const cat = categorySelect?.value;

    // UNDANGAN (Single Toggle-based Calculation)
    if (cat === 'undangan') {
        const eventVal = eventTimeInput?.value;
        if (!eventVal) {
            realDeadlineInput.value = '';
            realConfirmDeadlineInput.value = '';
            updatePreviews();
            return;
        }

        const eventDate = new Date(eventVal);
        const isCustom = useCustomDeadline?.checked ?? false;

        // 1. Calculate Response Limit (Deadline)
        let responseDeadline = new Date(eventDate);

        if (isCustom) {
            // Custom: kurangi jam dari waktu acara
            const hoursBeforeEvent = parseInt(responseLimitHours?.value) || 1;
            responseDeadline.setHours(eventDate.getHours() - hoursBeforeEvent);
        } else {
            // Default: sama dengan waktu acara
            responseDeadline = new Date(eventDate);
        }

        realDeadlineInput.value = toLocalISOString(responseDeadline);

        // 2. Calculate Verification Deadline
        let verifyDeadline = new Date(eventDate);

        if (isCustom) {
            // Custom: tambah jam custom setelah acara
            const hoursAfterEvent = parseInt(verifyLimitHours?.value) || 24;
            verifyDeadline.setHours(eventDate.getHours() + hoursAfterEvent);
        } else {
            // Default: 24 jam setelah acara
            verifyDeadline.setHours(eventDate.getHours() + 24);
        }

        realConfirmDeadlineInput.value = toLocalISOString(verifyDeadline);
        updatePreviews();
    }
}

// Helper to get YYYY-MM-DDTHH:MM from JS Date (Local Time)
function toLocalISOString(date) {
    const offset = date.getTimezoneOffset() * 60000;
    const localISOTime = (new Date(date - offset)).toISOString().slice(0, 16);
    return localISOTime;
}


// === D. EVENT LISTENERS FOR CALCULATION ===
if (eventTimeInput) {
    eventTimeInput.addEventListener('change', () => {
        calculateDates();
        updateProgress();
    });
}

if (responseLimitHours) {
    responseLimitHours.addEventListener('input', () => {
        updatePreviews();
        calculateDates();
    });
}

if (verifyLimitHours) {
    verifyLimitHours.addEventListener('input', () => {
        updatePreviews();
        calculateDates();
    });
}

// === E. PROGRESS INDICATOR EVENT LISTENERS ===
const titleInputEl = document.getElementById('titleInput');
if (titleInputEl) {
    titleInputEl.addEventListener('input', updateProgress);
}

if (editor) {
    editor.addEventListener('input', updateProgress);
    editor.addEventListener('blur', updateProgress);
}

// === F. INITIALIZATION ===
// Run logic on load
window.addEventListener('DOMContentLoaded', () => {
    if (categorySelect) handleCategoryChange();
    updateProgress();

    // Setup validation and autosave
    setupValidationListeners();
    setupAutosaveListeners();

    // Load any saved draft (after a short delay to ensure all elements are ready)
    setTimeout(loadDraft, 100);
});

function prepareSubmit(event) {
    const content = editor.innerHTML;
    document.getElementById('hiddenContent').value = content;

    // Use new inline validation system
    const { isValid, firstInvalidField } = validateAllFields();

    if (!isValid) {
        if (event) event.preventDefault();

        // Scroll to and focus first invalid field
        if (firstInvalidField) {
            firstInvalidField.scrollIntoView({ behavior: 'smooth', block: 'center' });

            // Focus after scroll animation
            setTimeout(() => {
                if (firstInvalidField.focus) {
                    firstInvalidField.focus();
                } else if (firstInvalidField.querySelector('input')) {
                    firstInvalidField.querySelector('input').focus();
                }
            }, 300);
        }

        // Show toast with error summary
        showToast('Mohon lengkapi semua field yang diperlukan', 'error');
        return;
    }

    // Clear draft on successful validation (form will submit)
    clearDraft();
}


// ============================================================
// TEMPLATE MANAGEMENT FUNCTIONS
// ============================================================

// Get current notification category
function getCurrentCategory() {
    const categoryInput = document.querySelector('input[name="category"]');
    return categoryInput ? categoryInput.value : null;
}

// Toggle template dropdown visibility
function toggleTemplateDropdown() {
    const dropdown = document.getElementById('templateDropdown');
    if (dropdown) {
        dropdown.classList.toggle('show');
        if (dropdown.classList.contains('show')) {
            loadTemplates();
        }
    }
}

// Close dropdown when clicking outside
document.addEventListener('click', function (e) {
    const wrapper = document.querySelector('.template-dropdown-wrapper');
    const dropdown = document.getElementById('templateDropdown');
    if (wrapper && dropdown && !wrapper.contains(e.target)) {
        dropdown.classList.remove('show');
    }
});

// Load templates from API
async function loadTemplates() {
    const category = getCurrentCategory();
    const templateList = document.getElementById('templateList');

    if (!templateList) return;

    templateList.innerHTML = '<div class="template-empty"><i class="bi bi-arrow-repeat spin"></i> Memuat...</div>';

    try {
        const response = await fetch(`/api/templates?category=${category}`);
        const data = await response.json();

        if (data.success && data.templates.length > 0) {
            templateList.innerHTML = data.templates.map(t => `
                <div class="template-item" onclick="applyTemplate(${t.id}, \`${escapeHtml(t.content)}\`)">
                    <div class="template-item-info">
                        <div class="template-item-name">${escapeHtml(t.name)}</div>
                        <div class="template-item-meta">${t.creator_name || 'Unknown'}</div>
                    </div>
                    <button type="button" class="template-item-delete" onclick="event.stopPropagation(); deleteTemplate(${t.id})" title="Hapus template">
                        <i class="bi bi-trash"></i>
                    </button>
                </div>
            `).join('');
        } else {
            templateList.innerHTML = '<div class="template-empty">Belum ada template untuk kategori ini</div>';
        }
    } catch (error) {
        console.error('Error loading templates:', error);
        templateList.innerHTML = '<div class="template-empty">Gagal memuat template</div>';
    }
}

// Escape HTML to prevent XSS
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML.replace(/`/g, '\\`').replace(/\$/g, '\\$');
}

// Apply template content to editor
function applyTemplate(templateId, content) {
    const editor = document.getElementById('editor');
    if (editor) {
        editor.innerHTML = content;
        // Close dropdown
        const dropdown = document.getElementById('templateDropdown');
        if (dropdown) dropdown.classList.remove('show');
        showToast('Template diterapkan', 'success');
    }
}

// Show save template modal
function showSaveTemplateModal() {
    const editor = document.getElementById('editor');
    if (!editor || !editor.innerHTML.trim()) {
        showToast('Tulis konten terlebih dahulu', 'error');
        return;
    }

    const modal = new bootstrap.Modal(document.getElementById('saveTemplateModal'));
    document.getElementById('templateNameInput').value = '';
    modal.show();
}

// Save template to API
async function saveTemplate() {
    const category = getCurrentCategory();
    const nameInput = document.getElementById('templateNameInput');
    const editor = document.getElementById('editor');

    const name = nameInput?.value.trim();
    const content = editor?.innerHTML;

    if (!name) {
        showToast('Nama template wajib diisi', 'error');
        return;
    }

    if (!content || content === '<br>' || content === '') {
        showToast('Konten tidak boleh kosong', 'error');
        return;
    }

    try {
        const response = await fetch('/api/templates', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ category, name, content })
        });

        const data = await response.json();

        if (data.success) {
            showToast('Template berhasil disimpan', 'success');
            // Close modal
            const modal = bootstrap.Modal.getInstance(document.getElementById('saveTemplateModal'));
            if (modal) modal.hide();
            // Refresh template list
            loadTemplates();
        } else {
            showToast(data.message || 'Gagal menyimpan template', 'error');
        }
    } catch (error) {
        console.error('Error saving template:', error);
        showToast('Gagal menyimpan template', 'error');
    }
}

// Delete template
async function deleteTemplate(templateId) {
    if (!confirm('Hapus template ini?')) return;

    try {
        const response = await fetch(`/api/templates/${templateId}`, {
            method: 'DELETE'
        });

        const data = await response.json();

        if (data.success) {
            showToast('Template berhasil dihapus', 'success');
            loadTemplates();
        } else {
            showToast(data.message || 'Gagal menghapus template', 'error');
        }
    } catch (error) {
        console.error('Error deleting template:', error);
        showToast('Gagal menghapus template', 'error');
    }
}