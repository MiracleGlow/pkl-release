// ============================================================
// KALENDER.JS — Sistem Kalender v2
// Jadwal Kegiatan / Jadwal Divisi / Event
// ============================================================

// --- DATA & STATE ---
let currentDate = new Date();
let selectedDateKey = null; // "YYYY-MM-DD"
let selectedType = 'kegiatan';
let activeFilter = 'all';
let eventsData = {}; // { "YYYY-MM-DD": [eventObjects] }
let selectedParticipants = []; // [{id, full_name, avatar}]
let currentDetailEvent = null; // event being viewed in detail
let pendingScopeAction = null; // {action: 'delete'|'edit', eventId, data}
let cachedDivisions = null; // [{id, name}] — fetched once from /api/calendar/my-divisions

const monthNames = ["Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember"];

const CORE_ROLES = ['superadmin', 'ketua', 'sekretaris', 'bendahara'];

// ============================================================
// API
// ============================================================

async function fetchEvents() {
    try {
        const month = currentDate.getMonth() + 1;
        const year = currentDate.getFullYear();
        const response = await fetch(`/api/calendar?month=${month}&year=${year}`);
        if (!response.ok) throw new Error('Failed to fetch events');
        const events = await response.json();
        processEvents(events);
    } catch (error) {
        console.error("Error loading events:", error);
    }
}

function processEvents(events) {
    eventsData = {};
    events.forEach(ev => {
        const key = ev.event_date; // Already YYYY-MM-DD from backend

        if (!eventsData[key]) eventsData[key] = [];

        let timeStart = '', timeEnd = '';
        if (ev.start_time) {
            const sd = new Date(ev.start_time);
            timeStart = sd.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
        }
        if (ev.end_time) {
            const ed = new Date(ev.end_time);
            timeEnd = ed.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
        }

        eventsData[key].push({
            id: ev.id,
            title: ev.title,
            timeStart,
            timeEnd,
            type: ev.type,
            note: ev.description || "",
            created_by: ev.created_by,
            team_id: ev.team_id,
            creator_name: ev.creator_name,
            team_name: ev.team_name,
            team_type: ev.team_type,
            event_date: ev.event_date,
            recurrence_type: ev.recurrence_type,
            recurrence_parent_id: ev.recurrence_parent_id,
            reminder_minutes: ev.reminder_minutes,
            is_exception: ev.is_exception,
            participants: ev.participants || [],
            participant_count: ev.participant_count || 0,
            full_start_time: ev.start_time,
            full_end_time: ev.end_time
        });
    });

    // Sort by time
    Object.keys(eventsData).forEach(key => {
        eventsData[key].sort((a, b) => a.timeStart.localeCompare(b.timeStart));
    });

    renderCalendar();
    if (selectedDateKey) {
        const day = parseInt(selectedDateKey.split('-')[2]);
        renderSummary(selectedDateKey, day);
    }
}

async function saveEvent() {
    const titleInput = document.getElementById('eventTitle');
    const timeStartInput = document.getElementById('eventTimeStart');
    const timeEndInput = document.getElementById('eventTimeEnd');
    const noteInput = document.getElementById('eventNote');
    const recurrenceInput = document.getElementById('eventRecurrence');
    const reminderToggle = document.getElementById('eventReminderToggle');
    const reminderMinutesSelect = document.getElementById('eventReminderMinutes');
    const editIdInput = document.getElementById('editEventId');
    const editScopeInput = document.getElementById('editScope');

    const title = titleInput.value.trim();
    if (!title) { alert("Mohon isi judul"); return; }
    if (!selectedDateKey) { alert("Pilih tanggal terlebih dahulu"); return; }

    const isEvent = selectedType === 'event';

    // Time is required for kegiatan/divisi, optional for event
    const hasTime = timeStartInput.value && timeEndInput.value;
    if (!isEvent && !hasTime) {
        alert("Mohon isi waktu mulai dan selesai");
        return;
    }
    if (isEvent && ((timeStartInput.value && !timeEndInput.value) || (!timeStartInput.value && timeEndInput.value))) {
        alert("Jika mengisi waktu, mohon isi waktu mulai dan selesai");
        return;
    }

    // Compute reminder_minutes: null if disabled, otherwise int value
    let reminderMinutes = null;
    if (reminderToggle.checked && (hasTime || !isEvent)) {
        reminderMinutes = parseInt(reminderMinutesSelect.value);
    }

    const payload = {
        title: title,
        type: selectedType,
        description: noteInput.value.trim(),
        event_date: selectedDateKey,
        start_time: hasTime ? timeStartInput.value : null,
        end_time: hasTime ? timeEndInput.value : null,
        recurrence_type: isEvent ? 'none' : recurrenceInput.value,
        reminder_minutes: reminderMinutes,
        participants: (isEvent || selectedType === 'divisi') ? [] : selectedParticipants.map(p => p.id)
    };

    // For divisi events, attach target_division_id
    if (selectedType === 'divisi') {
        const divSelect = document.getElementById('targetDivision');
        if (CURRENT_USER_ROLE === 'ketua_bidang') {
            if (!divSelect.value) {
                alert('Pilih divisi target terlebih dahulu');
                return;
            }
            payload.target_division_id = parseInt(divSelect.value);
        } else if (cachedDivisions && cachedDivisions.length === 1) {
            payload.target_division_id = cachedDivisions[0].id;
        }
    }

    const editId = editIdInput.value;

    try {
        let response;
        if (editId) {
            payload.edit_scope = editScopeInput.value;
            response = await fetch(`/api/calendar/${editId}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
        } else {
            response = await fetch('/api/calendar', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
        }

        const res = await response.json();
        if (!response.ok) throw new Error(res.error || 'Gagal menyimpan');

        await fetchEvents();
        resetForm();
        const day = parseInt(selectedDateKey.split('-')[2]);
        if (window.innerWidth < 992) {
            openModal(day, selectedDateKey);
        }

    } catch (error) {
        alert(error.message);
    }
}

async function deleteEvent(eventId, forceScope) {
    const ev = findEventById(eventId);
    const isRecurring = ev && (ev.recurrence_type !== 'none' || ev.recurrence_parent_id);

    if (isRecurring && !forceScope) {
        showScopeDialog('delete', eventId);
        return;
    }

    const scope = forceScope || 'single';
    if (!confirm("Apakah Anda yakin ingin menghapus agenda ini?")) return;

    try {
        const response = await fetch(`/api/calendar/${eventId}?scope=${scope}`, { method: 'DELETE' });
        const res = await response.json();
        if (!response.ok) throw new Error(res.error || "Gagal menghapus");

        closeDetailModal();
        await fetchEvents();

        if (document.getElementById('agendaSheet').classList.contains('active') && selectedDateKey) {
            const day = parseInt(selectedDateKey.split('-')[2]);
            openModal(day, selectedDateKey);
        }
    } catch (e) {
        alert(e.message);
    }
}

// ============================================================
// REMINDER TOGGLE HELPER
// ============================================================

function toggleReminderSelect() {
    const toggle = document.getElementById('eventReminderToggle');
    const row = document.getElementById('reminderSelectRow');
    row.style.display = toggle.checked ? 'block' : 'none';
}

function getReminderLabel(minutes) {
    if (!minutes) return null;
    if (minutes < 60) return `${minutes} menit sebelum`;
    if (minutes < 1440) return `${minutes / 60} jam sebelum`;
    return `${minutes / 1440} hari sebelum`;
}

// ============================================================
// PARTICIPANT SEARCH
// ============================================================

let searchTimeout = null;

function initParticipantSearch() {
    const input = document.getElementById('participantSearch');
    const dropdown = document.getElementById('participantDropdown');

    input.addEventListener('input', () => {
        clearTimeout(searchTimeout);
        const q = input.value.trim();
        if (q.length < 1) { dropdown.style.display = 'none'; return; }

        searchTimeout = setTimeout(async () => {
            try {
                const resp = await fetch(`/api/calendar/participants-search?q=${encodeURIComponent(q)}`);
                const users = await resp.json();
                renderParticipantDropdown(users);
            } catch (e) {
                console.error(e);
            }
        }, 300);
    });

    input.addEventListener('focus', () => {
        if (input.value.trim().length >= 1) input.dispatchEvent(new Event('input'));
    });

    document.addEventListener('click', (e) => {
        if (!e.target.closest('.participant-search-wrapper')) dropdown.style.display = 'none';
    });
}

function renderParticipantDropdown(users) {
    const dropdown = document.getElementById('participantDropdown');
    const selectedIds = selectedParticipants.map(p => p.id);

    if (users.length === 0) {
        dropdown.innerHTML = '<div class="participant-item no-result">Tidak ditemukan</div>';
        dropdown.style.display = 'block';
        return;
    }

    dropdown.innerHTML = users
        .filter(u => !selectedIds.includes(u.id))
        .map(u => `
            <div class="participant-item" onclick="addParticipant(${u.id}, '${escapeHtml(u.full_name || u.id)}', '${escapeHtml(u.avatar || '')}')">
                <img class="participant-avatar-sm" src="${u.avatar || '/static/materials/img/default-avatar.png'}" alt="">
                <div>
                    <div class="participant-name">${escapeHtml(u.full_name || 'User')}</div>
                    <div class="participant-role">${u.role || ''} ${u.division_name ? '• ' + u.division_name : ''}</div>
                </div>
            </div>
        `).join('');

    dropdown.style.display = 'block';
}

function addParticipant(id, name, avatar) {
    if (selectedParticipants.find(p => p.id === id)) return;
    selectedParticipants.push({ id, full_name: name, avatar });
    renderSelectedParticipants();
    document.getElementById('participantSearch').value = '';
    document.getElementById('participantDropdown').style.display = 'none';
}

function removeParticipant(id) {
    selectedParticipants = selectedParticipants.filter(p => p.id !== id);
    renderSelectedParticipants();
}

function renderSelectedParticipants() {
    const container = document.getElementById('selectedParticipants');
    if (selectedParticipants.length === 0) {
        container.innerHTML = '<span class="no-participants-hint">Belum ada peserta ditambahkan</span>';
        return;
    }
    container.innerHTML = selectedParticipants.map(p => `
        <div class="participant-chip">
            <img class="participant-chip-avatar" src="${p.avatar || '/static/materials/img/default-avatar.png'}" alt="">
            <span>${escapeHtml(p.full_name)}</span>
            <button class="participant-chip-remove" onclick="removeParticipant(${p.id})"><i class="bi bi-x"></i></button>
        </div>
    `).join('');
}

// ============================================================
// FILTER
// ============================================================

function applyFilter(filter) {
    if (activeFilter === filter) return;
    activeFilter = filter;

    document.querySelectorAll('.filter-chip').forEach(chip => {
        chip.classList.remove('active');
        if (chip.dataset.filter === filter) chip.classList.add('active');
    });

    renderCalendar();

    if (selectedDateKey) {
        const day = parseInt(selectedDateKey.split('-')[2]);
        renderSummary(selectedDateKey, day);
        if (document.getElementById('agendaSheet').classList.contains('active')) {
            openModal(day, selectedDateKey);
        }
    } else {
        resetSummaryView();
    }
}

function resetSummaryView() {
    document.getElementById('summaryDateBadge').innerText = 'Pilih Tanggal';
    document.getElementById('summaryList').innerHTML = `
        <div class="empty-state">
            <i class="bi bi-calendar-x"></i>
            <p>Klik tanggal pada kalender untuk melihat atau menambah agenda.</p>
        </div>`;
}

// ============================================================
// CALENDAR RENDERING
// ============================================================

function renderCalendar() {
    const d = new Date(currentDate);
    d.setDate(1);

    const monthDays = document.getElementById("calendarDays");
    const monthDisplay = document.getElementById("monthDisplay");

    const lastDay = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
    const prevLastDay = new Date(d.getFullYear(), d.getMonth(), 0).getDate();
    const firstDayIndex = d.getDay();
    const nextDays = 7 - new Date(d.getFullYear(), d.getMonth() + 1, 0).getDay() - 1;

    monthDisplay.innerHTML = `${monthNames[d.getMonth()]} ${d.getFullYear()}`;
    let html = "";

    for (let x = firstDayIndex; x > 0; x--) {
        html += `<div class="day" style="opacity:0.3">${prevLastDay - x + 1}</div>`;
    }

    for (let i = 1; i <= lastDay; i++) {
        const year = d.getFullYear();
        const month = String(d.getMonth() + 1).padStart(2, '0');
        const day = String(i).padStart(2, '0');
        const key = `${year}-${month}-${day}`;

        let events = eventsData[key] || [];
        if (activeFilter !== 'all') events = events.filter(ev => ev.type === activeFilter);

        let dotsHtml = events.length > 0 ? '<div class="dots">' + events.slice(0, 3).map(ev =>
            `<span class="dot" style="background: var(--event-${ev.type})"></span>`
        ).join('') + '</div>' : '';

        let extraClass = '';
        if (key === selectedDateKey) extraClass += ' selected';

        const today = new Date();
        const todayKey = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
        if (key === todayKey) extraClass += ' today';

        html += `<div class="day${extraClass}" onclick="handleDateClick(${i}, '${key}')">${i}${dotsHtml}</div>`;
    }

    for (let j = 1; j <= nextDays; j++) {
        html += `<div class="day" style="opacity:0.3">${j}</div>`;
    }

    monthDays.innerHTML = html;
}

// ============================================================
// INTERACTIONS
// ============================================================

function changeMonth(n) {
    const grid = document.querySelector('.calendar-grid');
    grid.classList.add(n > 0 ? 'fade-out-left' : 'fade-out-right');

    setTimeout(() => {
        currentDate.setMonth(currentDate.getMonth() + n);
        fetchEvents(); // Fetch new month data (triggers renderCalendar)

        grid.classList.remove('fade-out-left', 'fade-out-right');
        grid.classList.add(n > 0 ? 'fade-in-right' : 'fade-in-left');
        setTimeout(() => grid.classList.remove('fade-in-right', 'fade-in-left'), 300);
    }, 200);
}

function handleDateClick(day, key) {
    selectedDateKey = key;
    renderCalendar();
    renderSummary(key, day);

    if (window.innerWidth < 992) {
        openModal(day, key);
    }
}

function renderSummary(key, day) {
    const list = document.getElementById('summaryList');
    const badge = document.getElementById('summaryDateBadge');
    badge.innerText = `${day} ${monthNames[parseInt(key.split('-')[1]) - 1]}`;

    let events = eventsData[key] || [];
    if (activeFilter !== 'all') events = events.filter(ev => ev.type === activeFilter);

    let html = '';

    if (events.length === 0) {
        html = `<div class="empty-state"><i class="bi bi-calendar2-check"></i><p>Tidak ada agenda pada tanggal ini.</p></div>`;
    } else {
        // Group: kegiatan first, then divisi grouped by team, then events
        const kegiatan = events.filter(e => e.type === 'kegiatan');
        const divisi = events.filter(e => e.type === 'divisi');
        const eventStamps = events.filter(e => e.type === 'event');

        if (kegiatan.length > 0) {
            html += kegiatan.map(ev => renderAgendaItem(ev)).join('');
        }

        // Group divisi by team
        const divisiGroups = {};
        divisi.forEach(ev => {
            const tn = ev.team_name || "Divisi";
            if (!divisiGroups[tn]) divisiGroups[tn] = [];
            divisiGroups[tn].push(ev);
        });
        Object.keys(divisiGroups).sort().forEach(teamName => {
            html += `<h5 class="division-header">Agenda ${teamName}</h5>`;
            html += divisiGroups[teamName].map(ev => renderAgendaItem(ev)).join('');
        });

        if (eventStamps.length > 0) {
            if (kegiatan.length > 0 || divisi.length > 0) {
                html += `<h5 class="division-header">Event</h5>`;
            }
            html += eventStamps.map(ev => renderAgendaItem(ev)).join('');
        }
    }

    // Show add button if user can create anything
    const canCreate = canUserCreate();
    if (canCreate) {
        html += `<button class="btn-primary" style="margin-top:15px;width:100%;" onclick="openModal(${day}, '${key}')">Tambah Agenda</button>`;
    }

    list.innerHTML = html;
}

function renderAgendaItem(ev) {
    const typeLabel = getTypeLabel(ev.type);
    const hasTime = ev.timeStart && ev.timeEnd;
    const recIcon = ev.recurrence_type !== 'none' ? '<i class="bi bi-arrow-repeat recurrence-icon"></i>' : '';
    const participantBadge = ev.participant_count > 0
        ? `<span class="participant-count-badge"><i class="bi bi-people-fill"></i> ${ev.participant_count}</span>`
        : '';

    return `
        <div class="agenda-item type-${ev.type}" onclick="showEventDetail('${ev.event_date}', ${ev.id})">
            ${hasTime ? `
            <div class="time-box">
                <span>${ev.timeStart}</span>
                <span style="font-size:0.7em">-</span>
                <span>${ev.timeEnd}</span>
            </div>` : `
            <div class="time-box stamp-box">
                <i class="bi bi-bookmark-star-fill"></i>
            </div>`}
            <div class="info-box">
                <h4>${escapeHtml(ev.title)} ${recIcon}</h4>
                <div class="info-meta">
                    <span class="type-badge type-badge-${ev.type}">${typeLabel}</span>
                    ${participantBadge}
                </div>
                ${ev.type === 'divisi' && ev.team_name ? `<p class="team-label">${escapeHtml(ev.team_name)}</p>` : ''}
            </div>
        </div>`;
}

function getTypeLabel(type) {
    switch (type) {
        case 'kegiatan': return 'Jadwal Kegiatan';
        case 'divisi': return 'Jadwal Divisi';
        case 'event': return 'Event';
        default: return 'Agenda';
    }
}

function getRecurrenceLabel(type) {
    switch (type) {
        case 'daily': return 'Setiap Hari';
        case 'weekly': return 'Setiap Minggu';
        case 'monthly': return 'Setiap Bulan';
        default: return '';
    }
}

// ============================================================
// MODAL (Bottom Sheet)
// ============================================================

function openModal(day, key) {
    selectedDateKey = key;
    const overlay = document.getElementById('modalOverlay');
    const sheet = document.getElementById('agendaSheet');

    const dateObj = new Date(key + 'T00:00:00');
    document.getElementById('sheetDateTitle').innerText = `${day} ${monthNames[dateObj.getMonth()]} ${dateObj.getFullYear()}`;

    const sheetList = document.getElementById('sheetAgendaList');
    let events = eventsData[key] || [];
    if (activeFilter !== 'all') events = events.filter(ev => ev.type === activeFilter);

    if (events.length === 0) {
        sheetList.innerHTML = `<div class="empty-state" style="border:none;padding:10px;">Belum ada agenda.</div>`;
    } else {
        sheetList.innerHTML = events.map(ev => renderAgendaItem(ev)).join('');
    }

    // Show/hide form based on permissions
    const form = document.getElementById('addAgendaForm');
    if (canUserCreate()) {
        form.style.display = 'block';
    } else {
        form.style.display = 'none';
    }

    overlay.classList.add('active');
    sheet.classList.add('active');
}

function closeModal() {
    document.getElementById('modalOverlay').classList.remove('active');
    document.getElementById('agendaSheet').classList.remove('active');
    resetForm();
}

// ============================================================
// DETAIL MODAL
// ============================================================

async function showEventDetail(key, eventId) {
    // Fetch full detail from API
    try {
        const resp = await fetch(`/api/calendar/${eventId}/detail`);
        if (!resp.ok) throw new Error('Failed to fetch detail');
        const event = await resp.json();
        currentDetailEvent = event;

        document.getElementById('detailTitle').innerText = event.title;

        // Time
        if (event.start_time) {
            const sd = new Date(event.start_time);
            const ed = event.end_time ? new Date(event.end_time) : null;
            const ts = sd.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
            const te = ed ? ed.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false }) : '';
            document.getElementById('detailTime').innerText = te ? `${ts} - ${te}` : ts;
        } else {
            document.getElementById('detailTime').innerText = 'Sepanjang hari';
        }

        // Type badge
        let typeLabel = getTypeLabel(event.type);
        if (event.type === 'divisi' && event.team_name) typeLabel += ` — ${event.team_name}`;
        const typeBadge = document.getElementById('detailType');
        typeBadge.innerText = typeLabel;
        typeBadge.className = `detail-badge detail-badge-${event.type}`;

        // Recurrence
        const recDiv = document.getElementById('detailRecurrence');
        if (event.recurrence_type && event.recurrence_type !== 'none') {
            recDiv.style.display = 'flex';
            document.getElementById('detailRecurrenceText').innerText = getRecurrenceLabel(event.recurrence_type);
        } else {
            recDiv.style.display = 'none';
        }

        // Description
        document.getElementById('detailNote').innerText = event.description || '- Tidak ada deskripsi -';

        // Creator info
        // Participants section
        const participantsSection = document.getElementById('detailParticipantsSection');
        const participantsList = document.getElementById('detailParticipantsList');
        const countEl = document.getElementById('detailParticipantCount');

        if (event.participants && event.participants.length > 0) {
            participantsSection.style.display = 'block';
            countEl.innerText = event.participants.length;
            participantsList.innerHTML = event.participants.map(p => {
                return `
                    <div class="participant-row">
                        <img class="participant-avatar-sm" src="${p.avatar || '/static/materials/img/default-avatar.png'}" alt="">
                        <span class="participant-name-detail">${escapeHtml(p.full_name || 'User')}</span>
                    </div>`;
            }).join('');
        } else {
            participantsSection.style.display = 'none';
        }

        // Reminder info
        const reminderInfo = document.getElementById('detailReminderInfo');
        if (event.reminder_minutes) {
            reminderInfo.style.display = 'flex';
            document.getElementById('detailReminderText').innerText = getReminderLabel(event.reminder_minutes);
        } else {
            reminderInfo.style.display = 'none';
        }

        // Action buttons (edit/delete) for authorized users
        const actionsDiv = document.querySelector('.detail-actions');
        // Remove old dynamic buttons
        actionsDiv.querySelectorAll('.btn-edit-event, .btn-delete-event').forEach(b => b.remove());

        const canModify = canUserModify(event);
        if (canModify) {
            const editBtn = document.createElement('button');
            editBtn.className = 'btn-edit-event';
            editBtn.innerHTML = '<i class="bi bi-pencil-square"></i> Edit';
            editBtn.onclick = () => startEditEvent(event);
            actionsDiv.insertBefore(editBtn, actionsDiv.firstChild);

            const deleteBtn = document.createElement('button');
            deleteBtn.className = 'btn-delete-event';
            deleteBtn.innerHTML = '<i class="bi bi-trash3"></i> Hapus';
            deleteBtn.onclick = () => deleteEvent(event.id);
            actionsDiv.insertBefore(deleteBtn, actionsDiv.querySelector('.btn-primary'));
        }

        // Show modal
        document.getElementById('detailBackdrop').classList.add('active');
        document.getElementById('detailModal').classList.add('active');

    } catch (e) {
        console.error('Detail fetch error:', e);
        alert('Gagal memuat detail agenda.');
    }
}

function closeDetailModal() {
    document.getElementById('detailBackdrop').classList.remove('active');
    document.getElementById('detailModal').classList.remove('active');
    currentDetailEvent = null;
    // Clean up dynamic buttons
    const actionsDiv = document.querySelector('.detail-actions');
    if (actionsDiv) {
        actionsDiv.querySelectorAll('.btn-edit-event, .btn-delete-event').forEach(b => b.remove());
    }
}

// ============================================================
// EDIT EVENT
// ============================================================

function startEditEvent(event) {
    const isRecurring = event.recurrence_type !== 'none' || event.recurrence_parent_id;

    if (isRecurring) {
        showScopeDialog('edit', event.id, event);
        return;
    }

    populateEditForm(event, 'single');
}

function populateEditForm(event, scope) {
    closeDetailModal();

    const day = parseInt(event.event_date.split('-')[2]);
    selectedDateKey = event.event_date;

    // Open modal
    openModal(day, event.event_date);

    // Populate form
    document.getElementById('formSectionTitle').innerText = 'Edit Agenda';
    document.getElementById('editEventId').value = event.id;
    document.getElementById('editScope').value = scope;
    document.getElementById('eventTitle').value = event.title;
    document.getElementById('eventNote').value = event.description || '';

    // Select type
    selectType(null, event.type);

    if (event.start_time) {
        const sd = new Date(event.start_time);
        document.getElementById('eventTimeStart').value =
            sd.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
    }
    if (event.end_time) {
        const ed = new Date(event.end_time);
        document.getElementById('eventTimeEnd').value =
            ed.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
    }

    document.getElementById('eventRecurrence').value = event.recurrence_type || 'none';

    // Set reminder fields
    if (event.reminder_minutes) {
        document.getElementById('eventReminderToggle').checked = true;
        document.getElementById('eventReminderMinutes').value = event.reminder_minutes;
        document.getElementById('reminderSelectRow').style.display = 'block';
    } else {
        document.getElementById('eventReminderToggle').checked = false;
        document.getElementById('reminderSelectRow').style.display = 'none';
    }

    // Populate participants (not for divisi — auto-populated by backend)
    if (event.type !== 'divisi') {
        selectedParticipants = (event.participants || []).map(p => ({
            id: p.user_id,
            full_name: p.full_name,
            avatar: p.avatar
        }));
        renderSelectedParticipants();
    } else {
        selectedParticipants = [];
        renderSelectedParticipants();
        // Set target division in dropdown
        const divSelect = document.getElementById('targetDivision');
        if (event.team_id && divSelect) {
            divSelect.value = event.team_id;
        }
    }
}

// ============================================================
// SCOPE DIALOG (for recurring event edit/delete)
// ============================================================

function showScopeDialog(action, eventId, eventData) {
    pendingScopeAction = { action, eventId, data: eventData };

    const title = action === 'delete' ? 'Hapus Agenda Berulang' : 'Edit Agenda Berulang';
    document.getElementById('scopeTitle').innerText = title;

    document.getElementById('scopeSingleBtn').onclick = () => {
        closeScopeDialog();
        if (action === 'delete') deleteEvent(eventId, 'single');
        else if (action === 'edit') populateEditForm(eventData, 'single');
    };

    document.getElementById('scopeUpcomingBtn').onclick = () => {
        closeScopeDialog();
        if (action === 'delete') deleteEvent(eventId, 'upcoming');
        else if (action === 'edit') populateEditForm(eventData, 'upcoming');
    };

    document.getElementById('scopeBackdrop').classList.add('active');
    document.getElementById('scopeDialog').classList.add('active');
}

function closeScopeDialog() {
    document.getElementById('scopeBackdrop').classList.remove('active');
    document.getElementById('scopeDialog').classList.remove('active');
    pendingScopeAction = null;
}

// ============================================================
// FORM HELPERS
// ============================================================

function selectType(el, type) {
    document.querySelectorAll('.type-option').forEach(d => d.classList.remove('active'));
    if (el) {
        el.classList.add('active');
    } else {
        // Find by type
        document.querySelectorAll('.type-option').forEach(opt => {
            const indicator = opt.querySelector('.type-indicator');
            if (indicator && indicator.classList.contains(type)) opt.classList.add('active');
        });
    }
    selectedType = type;

    // Show/hide fields based on type
    const isEvent = type === 'event';
    const isDivisi = type === 'divisi';
    document.getElementById('timeGroup').style.display = 'block';
    document.getElementById('recurrenceGroup').style.display = isEvent ? 'none' : 'block';
    document.getElementById('reminderGroup').style.display = 'block';
    document.getElementById('participantGroup').style.display = (isEvent || isDivisi) ? 'none' : 'block';
    document.getElementById('divisiInfoGroup').style.display = isDivisi ? 'block' : 'none';

    // Division selector: show for divisi type (ketua_bidang always sees it)
    const divisionSelectGroup = document.getElementById('divisionSelectGroup');
    if (isDivisi) {
        loadDivisionsIfNeeded().then(() => {
            if (CURRENT_USER_ROLE === 'ketua_bidang' && cachedDivisions && cachedDivisions.length > 0) {
                divisionSelectGroup.style.display = 'block';
            } else {
                divisionSelectGroup.style.display = 'none';
            }
        });
    } else {
        divisionSelectGroup.style.display = 'none';
    }
}

async function loadDivisionsIfNeeded() {
    if (cachedDivisions !== null) return;
    try {
        const resp = await fetch('/api/calendar/my-divisions');
        if (resp.ok) {
            cachedDivisions = await resp.json();
            // Populate dropdown
            const select = document.getElementById('targetDivision');
            select.innerHTML = '<option value="">-- Pilih Divisi --</option>';
            cachedDivisions.forEach(d => {
                const opt = document.createElement('option');
                opt.value = d.id;
                opt.textContent = d.name;
                select.appendChild(opt);
            });
            // If only one division, auto-select it
            if (cachedDivisions.length === 1) {
                select.value = cachedDivisions[0].id;
            }
        } else {
            cachedDivisions = [];
        }
    } catch (e) {
        console.error('Failed to load divisions:', e);
        cachedDivisions = [];
    }
}

function resetForm() {
    document.getElementById('eventTitle').value = '';
    document.getElementById('eventNote').value = '';
    document.getElementById('eventTimeStart').value = '';
    document.getElementById('eventTimeEnd').value = '';
    document.getElementById('eventRecurrence').value = 'none';
    document.getElementById('eventReminderToggle').checked = true;
    document.getElementById('eventReminderMinutes').value = '60';
    document.getElementById('reminderSelectRow').style.display = 'block';
    document.getElementById('editEventId').value = '';
    document.getElementById('editScope').value = 'single';
    document.getElementById('formSectionTitle').innerText = 'Tambah Agenda Baru';
    document.getElementById('targetDivision').value = '';
    document.getElementById('divisionSelectGroup').style.display = 'none';
    document.getElementById('divisiInfoGroup').style.display = 'none';
    selectedParticipants = [];
    renderSelectedParticipants();
    selectType(null, 'kegiatan');
}

function canUserCreate() {
    // Core can create kegiatan + event. Division members can create divisi.
    // If user has any creation right, show the form
    return CORE_ROLES.includes(CURRENT_USER_ROLE) || true;
    // Actually, any logged-in user might be in a division, we can't check client-side.
    // Let form be visible, backend will reject unauthorized attempts.
}

function canUserModify(event) {
    // Core can always modify kegiatan/event
    if (event.type === 'kegiatan' || event.type === 'event') {
        return CORE_ROLES.includes(CURRENT_USER_ROLE);
    }
    // Divisi: creator, ketua_divisi, or ketua_bidang (backend validates actual ownership)
    if (event.type === 'divisi') {
        if (event.created_by === CURRENT_USER_ID) return true;
        if (CURRENT_USER_ROLE === 'ketua_divisi') return true;
        if (CURRENT_USER_ROLE === 'ketua_bidang') return true;
    }
    return false;
}

function selectToday() {
    const today = new Date();
    currentDate = new Date();

    const year = today.getFullYear();
    const month = String(today.getMonth() + 1).padStart(2, '0');
    const day = today.getDate();
    const key = `${year}-${month}-${String(day).padStart(2, '0')}`;

    fetchEvents();
    handleDateClick(day, key);

    if (window.innerWidth >= 992) {
        document.querySelector('.today-summary')?.scrollIntoView({ behavior: 'smooth' });
    }
}

// ============================================================
// UTILITIES
// ============================================================

function findEventById(eventId) {
    for (const key in eventsData) {
        const found = eventsData[key].find(e => e.id === eventId);
        if (found) return found;
    }
    return null;
}

function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.appendChild(document.createTextNode(str));
    return div.innerHTML;
}

// ============================================================
// INIT
// ============================================================

document.addEventListener('DOMContentLoaded', () => {
    fetchEvents();
    initParticipantSearch();
    // Set initial type visibility
    selectType(null, 'kegiatan');
});