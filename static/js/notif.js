/* --- NOTIFICATION PAGE SCRIPT --- */
let currentCard = null;
let currentNotifId = null; // Menyimpan ID notif yang sedang dibuka

document.addEventListener('DOMContentLoaded', () => {

    // 1. Tab Switching
    const mainTabBtns = document.querySelectorAll('.main-tab-btn');
    const tabPanes = document.querySelectorAll('.tab-pane');

    mainTabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            mainTabBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            tabPanes.forEach(pane => pane.classList.remove('active'));

            const targetId = btn.getAttribute('data-tab');
            const targetPane = document.getElementById(targetId);
            if (targetPane) targetPane.classList.add('active');
        });
    });

    // 2. Filter Logic (Visual Frontend Filtering)
    window.filterNotif = function (type) {
        const cards = document.querySelectorAll('#tab-inbox .notif-card-new');
        const chips = document.querySelectorAll('.filter-chip');

        // Update Active Chip
        chips.forEach(c => c.classList.remove('active'));
        event.target.classList.add('active');

        cards.forEach(card => {
            const cardType = card.getAttribute('data-type');
            const isUnread = card.getAttribute('data-unread') === 'true';

            if (type === 'all') {
                card.style.display = 'flex';
            } else if (type === 'unread') {
                card.style.display = isUnread ? 'flex' : 'none';
            } else {
                card.style.display = (cardType === type) ? 'flex' : 'none';
            }
        });
    }

    // 3. Close Modal Overlay
    const modalOverlay = document.getElementById('notifModal');
    if (modalOverlay) {
        modalOverlay.addEventListener('click', function (e) {
            if (e.target === this) closeNotif();
        });
    }

    // Event delegation for delete button removed (moved to inline onclick)
});

/* --- MODAL LOGIC --- */

function openNotif(cardElement) {
    currentCard = cardElement;
    currentNotifId = cardElement.getAttribute('data-id');

    const modal = document.getElementById('notifModal');
    const body = document.body;

    const categoryEl = cardElement.querySelector('.status-text');
    const timeEl = cardElement.querySelector('.time-text');
    const titleEl = cardElement.querySelector('.notif-title');
    const contentEl = cardElement.querySelector('.notif-raw-content');
    const notifType = cardElement.getAttribute('data-type');
    const isUnread = cardElement.getAttribute('data-unread') === 'true';
    const hasBeenEdited = cardElement.getAttribute('data-updated-at') === 'true';
    const deadlineIso = cardElement.getAttribute('data-deadline');
    const deadlineStr = cardElement.getAttribute('data-deadline-str');

    const modalCategory = document.getElementById('modalCategory');
    modalCategory.className = categoryEl.className;
    modalCategory.textContent = categoryEl.textContent;

    document.getElementById('modalTime').textContent = timeEl.textContent;
    document.getElementById('modalTitle').textContent = titleEl.textContent;

    // --- MODAL BODY CONTENT ---
    document.getElementById('modalBody').innerHTML = contentEl.innerHTML;

    const modalEditedStatus = document.getElementById('modalEditedStatus');
    modalEditedStatus.textContent = hasBeenEdited ? '(diedit)' : '';

    // Deadline Logic - Simplified Display
    let isExpired = false;
    const deadlineContainer = document.getElementById('modalDeadlineContainer');
    const deadlineLabel = document.getElementById('modalDeadlineLabel');
    const deadlineSubtitle = document.getElementById('modalDeadlineSubtitle');

    if (deadlineIso && deadlineIso !== "") {
        deadlineContainer.style.display = 'inline-flex';
        const deadlineDate = new Date(deadlineIso);
        const now = new Date();

        if (now > deadlineDate) {
            isExpired = true;
            deadlineContainer.classList.add('expired');
            deadlineLabel.textContent = 'Batas waktu telah lewat';
            deadlineSubtitle.textContent = '';
        } else {
            deadlineContainer.classList.remove('expired');
            deadlineLabel.textContent = 'Batas waktu';
            deadlineSubtitle.textContent = deadlineStr;
        }
    } else {
        deadlineContainer.style.display = 'none';
        deadlineContainer.classList.remove('expired');
    }

    const parentTab = cardElement.closest('.tab-pane').id;
    const hasResponded = cardElement.getAttribute('data-response-type') && cardElement.getAttribute('data-response-type') !== '';
    if (parentTab === 'tab-inbox') {
        renderFooterActions(notifType, isExpired, hasResponded);

        if (isUnread) {
            markAsReadInDb(currentNotifId);
            cardElement.classList.remove('unread');
            cardElement.setAttribute('data-unread', 'false');
            const dot = cardElement.querySelector('.unread-dot');
            if (dot) dot.remove();

            const badge = document.querySelector('.badge-pill');
            if (badge) {
                let count = parseInt(badge.innerText);
                if (count > 1) badge.innerText = count - 1;
                else badge.remove();
            }
        }
    } else {
        document.getElementById('modalFooter').innerHTML = `<button class="btn-action btn-outline w-100" onclick="closeNotif()">Tutup</button>`;
    }

    modal.classList.add('show');
    body.style.overflow = 'hidden';
}

async function markAsReadInDb(notifId) {
    try {
        await fetch('/api/notif/respond', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ notif_id: notifId, type: 'read' })
        });
    } catch (e) { console.error(e); }
}

function renderFooterActions(type, isExpired = false, hasResponded = false) {
    const footer = document.getElementById('modalFooter');

    if (isExpired) {
        footer.innerHTML = `
            <div class="action-buttons">
                <button class="btn-action w-100" style="background-color: #f1f5f9; color: #64748b; cursor: not-allowed;">
                    <i class="ri-timer-flash-line"></i> Batas Waktu Menanggapi Telah Habis
                </button>
                <button class="btn-action btn-outline" onclick="closeNotif()">Tutup</button>
            </div>
        `;
        return;
    }

    let html = '';

    switch (type) {
            case 'pengingat':
                html = `<div class="action-buttons"><button class="btn-action btn-neutral w-100" onclick="closeNotif()"><i class="ri-check-line"></i> Tutup</button></div>`;
                break;
            case 'peringatan':
                if (hasResponded) {
                    html = `
                        <div class="action-buttons">
                            <button class="btn-action btn-responded w-100" disabled>
                                <i class="ri-check-double-line"></i> Sudah Ditanggapi
                            </button>
                            <button class="btn-action btn-outline" onclick="closeNotif()">Tutup</button>
                        </div>`;
                } else {
                    html = `
                        <div class="footer-input-container">
                            <textarea id="actionInput" class="footer-textarea" rows="2" placeholder="Tulis tanggapan (opsional)..."></textarea>
                            <div class="footer-form-actions">
                                <button class="btn-action btn-outline" onclick="closeNotif()">Tutup</button>
                                <button class="btn-action btn-primary" onclick="submitFormAction('tanggapi', false)"><i class="ri-send-plane-line"></i> Kirim Tanggapan</button>
                            </div>
                        </div>`;
                }
                break;
            default:
                html = `<div class="action-buttons"><button class="btn-action btn-neutral w-100" onclick="closeNotif()"><i class="ri-check-line"></i> Tutup</button></div>`;
                break;
    }
    footer.innerHTML = html;
}

function showInputForm(actionType, isRequired) {
    const footer = document.getElementById('modalFooter');
    let placeholder = "", btnText = "Kirim", title = "";

    if (actionType === 'izin') {
        title = "Alasan Izin (Wajib)";
        placeholder = "Contoh: Sakit, ada urusan keluarga...";
        footer.innerHTML = `
            <div class="footer-input-container">
                <label class="footer-input-label">${title}</label>
                <textarea id="actionInput" class="footer-textarea" rows="2" placeholder="${placeholder}"></textarea>
                
                <label class="footer-input-label mt-2">Lampiran Bukti (Opsional)</label>
                <input type="file" id="actionFile" class="form-control mb-2" style="font-size: 0.9rem;">
                
                <div class="footer-form-actions">
                    <button class="btn-action btn-outline" onclick="renderFooterActions(currentCard.getAttribute('data-type'))">Batal</button>
                    <button class="btn-action btn-primary" onclick="submitFormAction('${actionType}', ${isRequired})">${btnText}</button>
                </div>
            </div>`;
        return;
    }
    else if (actionType === 'tanggapi') { title = "Tanggapan Anda"; placeholder = "Tulis tanggapan singkat..."; }

    footer.innerHTML = `
        <div class="footer-input-container">
            <label class="footer-input-label">${title}</label>
            <textarea id="actionInput" class="footer-textarea" rows="2" placeholder="${placeholder}"></textarea>
            <div class="footer-form-actions">
                <button class="btn-action btn-outline" onclick="renderFooterActions(currentCard.getAttribute('data-type'))">Batal</button>
                <button class="btn-action btn-primary" onclick="submitFormAction('${actionType}', ${isRequired})">${btnText}</button>
            </div>
        </div>
    `;
    setTimeout(() => document.getElementById('actionInput').focus(), 100);
}

function submitAction(actionType) {
    fetch('/api/notif/respond', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notif_id: currentNotifId, type: actionType })
    }).then(res => res.json()).then(data => {
        if (data.status === 'success') {
            showToast(`Berhasil: Status ${actionType.toUpperCase()} tercatat.`, 'success');
            closeNotif();
        }
        else { showToast("Gagal mengirim respons.", 'error'); }
    });
}

function submitFormAction(actionType, isRequired) {
    const inputVal = document.getElementById('actionInput').value.trim();
    if (isRequired && inputVal === "") {
        showToast("Harap isi keterangan terlebih dahulu!", 'warning');
        document.getElementById('actionInput').focus();
        return;
    }

    // Check for file input (specifically for 'izin' now, but generic enough)
    const fileInput = document.getElementById('actionFile');

    let body;
    let headers = {};

    if (fileInput && fileInput.files.length > 0) {
        const formData = new FormData();
        formData.append('notif_id', currentNotifId);
        formData.append('type', actionType);
        formData.append('text', inputVal);
        formData.append('file', fileInput.files[0]);
        body = formData;
        // Do NOT set Content-Type header for FormData, browser sets it with boundary
    } else {
        headers['Content-Type'] = 'application/json';
        body = JSON.stringify({ notif_id: currentNotifId, type: actionType, text: inputVal });
    }

    fetch('/api/notif/respond', {
        method: 'POST',
        headers: headers,
        body: body
    }).then(res => res.json()).then(data => {
        if (data.status === 'success') {
            showToast(`Terkirim! Status: ${actionType.toUpperCase()}`, 'success');
            closeNotif();
        }
        else { showToast("Gagal mengirim respons: " + (data.message || 'Error'), 'error'); }
    });
}

function closeNotif() {
    document.getElementById('notifModal').classList.remove('show');
    document.body.style.overflow = '';
}

async function handleDeleteNotification(button) {
    const notifId = button.dataset.id;
    const card = button.closest('.notif-card-new');
    if (!confirm('Anda yakin ingin menghapus notifikasi ini secara permanen? Aksi ini tidak dapat dibatalkan.')) return;
    try {
        const response = await fetch('/api/notif/delete', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ notif_id: notifId })
        });
        const result = await response.json();
        if (response.ok && result.status === 'success') {
            showToast('Notifikasi dihapus', 'success');
            card.style.transition = 'opacity 0.3s, transform 0.3s, max-height 0.4s, padding 0.4s, margin 0.4s';
            card.style.opacity = '0';
            card.style.transform = 'translateX(20px)';
            card.style.maxHeight = '0px';
            card.style.padding = '0';
            card.style.margin = '0';
            card.addEventListener('transitionend', () => card.remove());
        } else {
            showToast(`Gagal menghapus notifikasi: ${result.message || 'Terjadi kesalahan pada server.'}`, 'error');
        }
    } catch (error) {
        console.error('Error:', error);
        showToast('Tidak dapat terhubung ke server untuk menghapus notifikasi.', 'error');
    }
}

function openResponseOverview(notifId) {
    // 1. Trigger Status Check (Lazy Update)
    const dataScript = document.getElementById(`resp-data-${notifId}`);
    if (!dataScript) return;
    const data = JSON.parse(dataScript.textContent);

    // Only check status if category is undangan
    if (data.length > 0 && data[0].category === 'undangan') {
        fetch(`/api/notif/check_status/${notifId}`, { method: 'POST' })
            .then(res => res.json())
            .then(statusData => {
                if (statusData.status === 'updated') {
                    location.reload();
                    return;
                }
            });
    }

    const title = document.getElementById(`resp-title-${notifId}`).textContent;

    // Reuse Notif Modal
    const modal = document.getElementById('notifModal');
    const modalTitle = document.getElementById('modalTitle');
    const modalBody = document.getElementById('modalBody');
    const modalFooter = document.getElementById('modalFooter');

    // Repurpose Metadata Header to show "Dikirim X waktu lalu"
    const metaHeader = document.getElementById('modalMetaHeader');
    const modalCategory = document.getElementById('modalCategory');
    const modalTime = document.getElementById('modalTime');
    const modalEditedStatus = document.getElementById('modalEditedStatus');
    if (metaHeader) {
        // Find the parent card to get relative time
        const parentCard = document.querySelector(`.notif-card-new[data-id="${notifId}"]`);
        const relativeTime = parentCard ? parentCard.querySelector('.relative-time')?.textContent?.trim() : '';

        // Show a single "Dikirim ..." line, hide category badge
        modalCategory.style.display = 'none';
        modalTime.textContent = relativeTime ? `Dikirim ${relativeTime}` : '';
        modalTime.style.fontSize = '0.85rem';
        modalTime.style.color = '#64748b';
        if (modalEditedStatus) modalEditedStatus.textContent = '';
    }
    // Hide deadline container in response overview
    const deadlineContainer = document.getElementById('modalDeadlineContainer');
    if (deadlineContainer) deadlineContainer.style.display = 'none';
    // Set title for recap
    modalTitle.innerText = title;

    const isUndangan = data.length > 0 && data[0].category === 'undangan';

    // --- CALCULATE STATS ---
    let stats = { hadir: 0, izin: 0, read: 0, pending: 0, total: data.length };
    data.forEach(item => {
        // Hanya hitung hadir/izin jika sudah dikonfirmasi (approved)
        if (item.type === 'hadir' && item.confirmation_status === 'approved') stats.hadir++;
        else if (item.type === 'izin' && item.confirmation_status === 'approved') stats.izin++;
        else if (item.type === 'read') stats.read++;
        else stats.pending++;
    });

    // --- BUILD CONTENT ---
    let contentHtml = '';

    // Summary Stats (only for undangan)
    if (isUndangan) {
        contentHtml += `
            <div class="response-summary-container">
                <div class="summary-header">
                    <span class="summary-title">Rekapitulasi Kehadiran</span>
                    <div class="summary-actions">
                        <button class="btn-refresh-rekap" onclick="refreshRekapData(${notifId})" title="Refresh data">
                            <i class="ri-refresh-line"></i> Refresh
                        </button>
                        <a href="/api/notif/${notifId}/export_response_excel" target="_blank" class="btn-export-excel">
                            <i class="ri-file-excel-2-line"></i> Export
                        </a>
                    </div>
                </div>
                <div class="summary-stats-grid" style="grid-template-columns: repeat(4, 1fr);">
                    <div class="stat-item present">
                        <div class="stat-value">${stats.hadir}</div>
                        <div class="stat-label">Hadir</div>
                    </div>
                    <div class="stat-item permit">
                        <div class="stat-value">${stats.izin}</div>
                        <div class="stat-label">Izin</div>
                    </div>
                    <div class="stat-item read">
                        <div class="stat-value">${stats.read}</div>
                        <div class="stat-label">Sudah Dilihat</div>
                    </div>
                    <div class="stat-item unknown">
                        <div class="stat-value">${stats.pending}</div>
                        <div class="stat-label">Belum Merespon</div>
                    </div>
                </div>

                <!-- === ADVANCE TOOLS === -->
                <div class="advance-tools-section">
                    <button class="advance-tools-toggle" onclick="toggleAdvanceTools(this)">
                        <i class="ri-tools-line"></i> Advance Tools
                        <i class="ri-arrow-down-s-line toggle-arrow"></i>
                    </button>
                    <div class="advance-tools-panel" style="display: none;">
                        <!-- Quick Actions -->
                        <div class="advance-tools-group">
                            <label class="advance-tools-label"><i class="ri-flashlight-line"></i> Aksi Cepat</label>
                            <div class="advance-tools-actions">
                                <button class="adv-btn adv-btn-hadir" onclick="bulkUpdateStatus(${notifId}, 'mark_all_hadir', true)">
                                    <i class="ri-check-double-line"></i> Tandai Semua Hadir
                                </button>
                                <button class="adv-btn adv-btn-pending-hadir" onclick="bulkUpdateStatus(${notifId}, 'mark_pending_hadir', true)">
                                    <i class="ri-user-follow-line"></i> Pending → Hadir
                                </button>
                                <button class="adv-btn adv-btn-pending-izin" onclick="bulkUpdateStatus(${notifId}, 'mark_pending_izin', true)">
                                    <i class="ri-user-unfollow-line"></i> Pending → Izin
                                </button>
                            </div>
                        </div>

                        <!-- Manual Status Change -->
                        <div class="advance-tools-group">
                            <label class="advance-tools-label"><i class="ri-edit-line"></i> Ubah Status Manual</label>
                            <p class="advance-tools-hint">Pilih pengguna, tentukan status, dan tambahkan catatan opsional.</p>
                            <div class="manual-status-form">
                                <div class="manual-status-row">
                                    <select id="manualUserSelect_${notifId}" class="adv-select">
                                        <option value="">-- Pilih Pengguna --</option>
                                        ${data.map(item => `<option value="${item.id || ''}" data-user-id="${item.user_id || ''}">${item.name} (${item.type === 'hadir' ? 'Hadir' : item.type === 'izin' ? 'Izin' : item.type === 'read' ? 'Sudah Dilihat' : 'Pending'})</option>`).join('')}
                                    </select>
                                    <select id="manualStatusSelect_${notifId}" class="adv-select adv-select-status">
                                        <option value="hadir">✅ Hadir</option>
                                        <option value="izin">❌ Izin</option>
                                    </select>
                                </div>
                                <div class="manual-status-row">
                                    <input type="text" id="manualNote_${notifId}" class="adv-input" placeholder="Catatan (opsional, contoh: Hadir mewakili, Izin sakit...)">
                                    <button class="adv-btn adv-btn-apply" onclick="manualSetStatus(${notifId})">
                                        <i class="ri-save-line"></i> Terapkan
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;
    }

    // --- FILTER BAR ---
    if (isUndangan) {
        contentHtml += `
            <div class="response-filter-bar">
                <button class="filter-chip active" data-filter="all" onclick="filterResponses('all', this)">Semua (${stats.total})</button>
                <button class="filter-chip" data-filter="hadir" onclick="filterResponses('hadir', this)">Hadir (${stats.hadir})</button>
                <button class="filter-chip" data-filter="izin" onclick="filterResponses('izin', this)">Izin (${stats.izin})</button>
                <button class="filter-chip" data-filter="pending" onclick="filterResponses('pending', this)">Pending (${stats.pending + stats.read})</button>
            </div>
        `;
    }

    // --- RESPONSE CARDS (Mobile) & TABLE (Desktop) ---
    let cardsHtml = '<div class="response-cards-container">';
    let tableHtml = `
        <div class="response-table-container">
            <table class="table table-striped" style="width: 100%; font-size: 0.9rem;">
                <thead>
                    <tr>
                        <th>Nama</th>
                        <th>Respon</th>
                        ${isUndangan ? '<th>Status</th>' : ''}
                        <th>Waktu</th>
                        <th>Catatan</th>
                        ${isUndangan ? '<th>Aksi</th>' : ''}
                    </tr>
                </thead>
                <tbody>
    `;

    if (data.length === 0) {
        cardsHtml += '<div class="empty-state text-center py-4"><i class="ri-inbox-line" style="font-size: 2rem; color: #cbd5e1;"></i><p class="text-muted mt-2">Belum ada respon.</p></div>';
        tableHtml += `<tr><td colspan="${isUndangan ? 6 : 4}" class="text-center">Belum ada respon.</td></tr>`;
    } else {
        data.forEach(item => {
            // Determine filter type for data attribute
            let filterType = item.type;
            if (item.type === 'read' || item.type === 'pending') filterType = 'pending';

            // Badge styling
            let badgeClass = 'badge-gray';
            let badgeText = item.type.replace('_', ' ').toUpperCase();
            let cardBgClass = '';

            if (item.type === 'hadir') {
                badgeClass = 'badge-green';
                badgeText = 'HADIR';
                cardBgClass = 'card-hadir';
            }
            else if (item.type === 'izin') {
                badgeClass = 'badge-red';
                badgeText = 'IZIN';
                cardBgClass = 'card-izin';
            }
            else if (item.type === 'tanggapi') {
                badgeClass = 'badge-green';
                badgeText = 'SUDAH DITANGGAPI';
                cardBgClass = 'card-hadir';
            }
            else if (item.type === 'read') {
                badgeClass = 'badge-orange';
                badgeText = 'SUDAH DILIHAT';
                cardBgClass = 'card-read';
            }
            else {
                badgeClass = 'badge-gray';
                badgeText = 'BELUM MERESPON';
                cardBgClass = 'card-pending';
            }

            // Status badge for undangan
            let statusHtml = '';
            if (isUndangan) {
                if (item.confirmation_status === 'approved')
                    statusHtml = '<span class="status-badge approved"><i class="ri-check-double-line"></i> Disetujui</span>';
                else if (item.confirmation_status === 'rejected')
                    statusHtml = '<span class="status-badge rejected"><i class="ri-close-line"></i> Ditolak</span>';
                else if (item.type !== 'read' && item.type !== 'pending')
                    statusHtml = '<span class="status-badge pending"><i class="ri-time-line"></i> Menunggu</span>';
            }

            // Note/catatan
            let noteHtml = item.text || '-';
            if (item.type === 'izin' && item.attachments && item.attachments.length > 0) {
                noteHtml += `<div class="mt-1"><a href="${item.attachments[0].path}" target="_blank" class="text-blue small"><i class="ri-file-text-line"></i> Bukti Izin</a></div>`;
            }

            // Action buttons for undangan
            let actionHtml = '-';
            if (isUndangan && item.confirmation_status === 'pending' && item.type !== 'tanpa_keterangan' && item.type !== 'read' && item.type !== 'pending') {
                actionHtml = `
                    <div class="action-btns">
                        <button onclick="confirmInvitationResponse(${notifId}, ${item.id || 0}, 'approve')" class="btn-confirm approve"><i class="ri-check-line"></i></button>
                        <button onclick="confirmInvitationResponse(${notifId}, ${item.id || 0}, 'reject')" class="btn-confirm reject"><i class="ri-close-line"></i></button>
                    </div>
                `;
            }

            // --- CARD VIEW (Mobile) ---
            cardsHtml += `
                <div class="response-card-mobile ${cardBgClass}" data-filter-type="${filterType}">
                    <div class="card-header-row">
                        <div class="responder-info">
                            <img src="${item.avatar}" class="responder-avatar" alt="">
                            <div>
                                <span class="responder-name">${item.name}</span>
                                <span class="response-time">${item.time}</span>
                            </div>
                        </div>
                        <span class="response-badge-mobile ${badgeClass}">${badgeText}</span>
                    </div>
                    ${statusHtml ? `<div class="card-status-row">${statusHtml}</div>` : ''}
                    ${item.text ? `<div class="card-note-row"><i class="ri-chat-quote-line"></i> ${item.text}</div>` : ''}
                    ${item.type === 'izin' && item.attachments && item.attachments.length > 0 ?
                    `<div class="card-attachment-row"><a href="${item.attachments[0].path}" target="_blank"><i class="ri-attachment-line"></i> Bukti Izin</a></div>` : ''}
                    ${isUndangan && item.confirmation_status === 'pending' && item.type !== 'read' && item.type !== 'pending' ?
                    `<div class="card-action-row">
                            <button onclick="confirmInvitationResponse(${notifId}, ${item.id || 0}, 'approve')" class="btn-card-action approve"><i class="ri-check-line"></i> Setujui</button>
                            <button onclick="confirmInvitationResponse(${notifId}, ${item.id || 0}, 'reject')" class="btn-card-action reject"><i class="ri-close-line"></i> Tolak</button>
                        </div>` : ''}
                </div>
            `;

            // --- TABLE VIEW (Desktop) ---
            tableHtml += `
                <tr data-filter-type="${filterType}">
                    <td style="white-space: nowrap;">
                        <div style="display: flex; align-items: center; gap: 8px;">
                            <img src="${item.avatar}" style="width: 24px; height: 24px; border-radius: 50%; object-fit: cover;">
                            <span>${item.name}</span>
                        </div>
                    </td>
                    <td><span class="response-badge ${badgeClass}">${badgeText}</span></td>
                    ${isUndangan ? `<td>${statusHtml}</td>` : ''}
                    <td style="white-space: nowrap; color: #64748b; font-size: 0.8rem;">${item.time}</td>
                    <td>${noteHtml}</td>
                    ${isUndangan ? `<td>${actionHtml}</td>` : ''}
                </tr>
            `;
        });
    }

    cardsHtml += '</div>';
    tableHtml += '</tbody></table></div>';

    // Combine cards (mobile) and table (desktop)
    contentHtml += cardsHtml + tableHtml;

    modalBody.innerHTML = contentHtml;

    // Hide footer close button for fullscreen mode (use header X button instead)
    modalFooter.innerHTML = '';

    // Reset header visibility when closed
    const originalClose = window.closeNotif;
    window.closeNotif = function () {
        document.getElementById('notifModal').classList.remove('show');
        document.body.style.overflow = '';
        setTimeout(() => {
            // Restore meta header to normal state
            const metaHeader = document.getElementById('modalMetaHeader');
            const modalCategory = document.getElementById('modalCategory');
            const modalTime = document.getElementById('modalTime');
            if (metaHeader) {
                metaHeader.style.display = 'flex';
                metaHeader.style.visibility = 'visible';
                metaHeader.style.height = '';
                metaHeader.style.overflow = '';
            }
            if (modalCategory) {
                modalCategory.style.display = '';
            }
            if (modalTime) {
                modalTime.style.fontSize = '';
                modalTime.style.color = '';
            }
            // Restore deadline container visibility
            const deadline = document.getElementById('modalDeadlineContainer');
            if (deadline) deadline.style.display = '';
        }, 300);
    };

    modal.classList.add('show');
    document.body.style.overflow = 'hidden';
}

// Refresh recap data without page reload
function refreshRekapData(notifId) {
    const refreshBtn = document.querySelector('.btn-refresh-rekap');
    if (refreshBtn) {
        refreshBtn.classList.add('refreshing');
        refreshBtn.disabled = true;
    }

    fetch(`/api/notif/${notifId}/refresh_responses`)
        .then(res => res.json())
        .then(result => {
            if (result.status === 'success') {
                // Update the inline data script so openResponseOverview uses fresh data
                const dataScript = document.getElementById(`resp-data-${notifId}`);
                if (dataScript) {
                    dataScript.textContent = JSON.stringify(result.data);
                }
                // Re-open the modal with fresh data
                openResponseOverview(notifId);
            } else {
                alert('Gagal memuat data: ' + (result.message || 'Unknown error'));
            }
        })
        .catch(err => {
            console.error('Refresh error:', err);
            alert('Terjadi kesalahan saat memuat data');
        })
        .finally(() => {
            if (refreshBtn) {
                refreshBtn.classList.remove('refreshing');
                refreshBtn.disabled = false;
            }
        });
}

// Filter function for response overview
function filterResponses(type, btn) {
    // Update active chip
    document.querySelectorAll('.response-filter-bar .filter-chip').forEach(c => c.classList.remove('active'));
    btn.classList.add('active');

    // Filter cards
    document.querySelectorAll('.response-card-mobile').forEach(card => {
        const cardType = card.getAttribute('data-filter-type');
        if (type === 'all' || cardType === type) {
            card.style.display = '';
        } else {
            card.style.display = 'none';
        }
    });

    // Filter table rows
    document.querySelectorAll('.response-table-container tbody tr').forEach(row => {
        const rowType = row.getAttribute('data-filter-type');
        if (type === 'all' || rowType === type) {
            row.style.display = '';
        } else {
            row.style.display = 'none';
        }
    });
}

function confirmInvitationResponse(notifId, responseId, action) {
    if (!confirm(`Anda yakin ingin ${action === 'approve' ? 'menyetujui' : 'menolak'} respon ini?`)) return;

    // Note: responseId in frontend comes from item.id if we added it effectively in JSON.
    // But wait, the previous python JSON loop didn't explicitly include response_id.

    fetch('/api/notif/confirm_response', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ response_id: responseId, action: action })
    }).then(res => res.json()).then(data => {
        if (data.status === 'success') {
            showToast('Berhasil memproses respon!', 'success');
            // Close and reopen to refresh data (since data is static JSON, we need full page reload or ajax refetch)
            // Simple way: Reload page
            setTimeout(() => location.reload(), 1000);
        } else {
            showToast('Gagal memproses.', 'error');
        }
    });
}

// === ADVANCE TOOLS FUNCTIONS ===

function toggleAdvanceTools(btn) {
    const panel = btn.nextElementSibling;
    const arrow = btn.querySelector('.toggle-arrow');
    if (panel.style.display === 'none') {
        panel.style.display = 'block';
        arrow.style.transform = 'rotate(180deg)';
        btn.classList.add('active');
    } else {
        panel.style.display = 'none';
        arrow.style.transform = 'rotate(0deg)';
        btn.classList.remove('active');
    }
}

function bulkUpdateStatus(notifId, action, autoApprove) {
    let actionLabel = '';
    switch (action) {
        case 'mark_all_hadir': actionLabel = 'menandai SEMUA sebagai Hadir'; break;
        case 'mark_pending_hadir': actionLabel = 'menandai yang belum merespon sebagai Hadir'; break;
        case 'mark_pending_izin': actionLabel = 'menandai yang belum merespon sebagai Izin'; break;
        case 'mark_all_izin': actionLabel = 'menandai SEMUA sebagai Izin'; break;
        default: actionLabel = action;
    }

    if (!confirm(`Anda yakin ingin ${actionLabel}?\n\nAksi ini akan mengubah status secara massal${autoApprove ? ' dan langsung disetujui' : ''}.`)) return;

    // Show loading state
    const btns = document.querySelectorAll('.advance-tools-actions .adv-btn');
    btns.forEach(b => { b.disabled = true; b.style.opacity = '0.6'; });

    fetch('/api/notif/bulk_update_status', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            notif_id: notifId,
            action: action,
            auto_approve: autoApprove
        })
    }).then(res => res.json()).then(data => {
        if (data.status === 'success') {
            showToast(`Berhasil! ${data.updated} pengguna diperbarui.`, 'success');
            setTimeout(() => location.reload(), 1200);
        } else {
            showToast('Gagal: ' + (data.message || 'Terjadi kesalahan'), 'error');
            btns.forEach(b => { b.disabled = false; b.style.opacity = '1'; });
        }
    }).catch(err => {
        showToast('Koneksi gagal', 'error');
        btns.forEach(b => { b.disabled = false; b.style.opacity = '1'; });
    });
}

function manualSetStatus(notifId) {
    const userSelect = document.getElementById(`manualUserSelect_${notifId}`);
    const statusSelect = document.getElementById(`manualStatusSelect_${notifId}`);
    const noteInput = document.getElementById(`manualNote_${notifId}`);

    if (!userSelect || !statusSelect) {
        showToast('Elemen form tidak ditemukan', 'error');
        return;
    }

    const selectedOption = userSelect.options[userSelect.selectedIndex];
    const responseId = userSelect.value; // response_id (could be empty for pending users)
    const userId = selectedOption.getAttribute('data-user-id'); // user_id
    const newStatus = statusSelect.value;
    const note = noteInput ? noteInput.value.trim() : '';

    if (!responseId && !userId) {
        showToast('Pilih pengguna terlebih dahulu!', 'warning');
        return;
    }

    const userName = selectedOption.text;
    const statusLabel = newStatus === 'hadir' ? 'Hadir' : 'Izin';

    if (!confirm(`Ubah status ${userName} menjadi "${statusLabel}"${note ? ` dengan catatan: "${note}"` : ''}?`)) return;

    // Disable apply button
    const applyBtn = document.querySelector(`#manualNote_${notifId}`).nextElementSibling;
    if (applyBtn) { applyBtn.disabled = true; applyBtn.style.opacity = '0.6'; }

    const payload = {
        notif_id: notifId,
        new_status: newStatus,
        note: note,
        auto_approve: true
    };

    // Use response_id if available, otherwise fall back to user_id
    if (responseId) {
        payload.response_id = parseInt(responseId);
    } else if (userId) {
        payload.user_id = parseInt(userId);
    }

    fetch('/api/notif/manual_set_status', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
    }).then(res => res.json()).then(data => {
        if (data.status === 'success') {
            showToast(`Status ${userName} berhasil diubah ke ${statusLabel}!`, 'success');
            setTimeout(() => location.reload(), 1200);
        } else {
            showToast('Gagal: ' + (data.message || 'Terjadi kesalahan'), 'error');
            if (applyBtn) { applyBtn.disabled = false; applyBtn.style.opacity = '1'; }
        }
    }).catch(err => {
        showToast('Koneksi gagal', 'error');
        if (applyBtn) { applyBtn.disabled = false; applyBtn.style.opacity = '1'; }
    });
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return; // Should allow fail gracefully if not present

    const toast = document.createElement('div');
    toast.className = `toast-notification ${type}`;

    let iconClass = 'ri-information-line';
    if (type === 'success') iconClass = 'ri-checkbox-circle-line';
    else if (type === 'error') iconClass = 'ri-error-warning-line';
    else if (type === 'warning') iconClass = 'ri-alert-line';

    toast.innerHTML = `
        <i class="${iconClass} toast-icon"></i>
        <span>${message}</span>
    `;

    container.appendChild(toast);

    // Trigger reflow
    void toast.offsetWidth;

    toast.classList.add('show');

    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}