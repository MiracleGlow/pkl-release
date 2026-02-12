// ===== Struktur Organisasi - View (Read-Only) =====

document.addEventListener('DOMContentLoaded', () => {
    loadStructure();
});

const DEFAULT_AVATAR = 'https://ui-avatars.com/api/?background=random&name=?';

async function loadStructure() {
    const container = document.getElementById('sv-content');
    container.innerHTML = renderLoading();

    try {
        const res = await fetch('/api/structure');
        if (!res.ok) throw new Error('Gagal memuat data');
        const data = await res.json();
        renderOrgChart(container, data);
    } catch (err) {
        container.innerHTML = renderError(err.message);
    }
}

function renderOrgChart(container, data) {
    const { core, fields, regularTeams } = data;

    // Check if everything is empty
    const coreEmpty = !core.ketua.length && !core.sekretaris.length && !core.bendahara.length;
    const fieldsEmpty = !fields || !fields.length;
    const teamsEmpty = !regularTeams || !regularTeams.length;

    if (coreEmpty && fieldsEmpty && teamsEmpty) {
        container.innerHTML = renderEmptyState();
        updateStats(0, 0, 0);
        return;
    }

    let html = '';

    // Count totals for stats
    let totalMembers = 0;
    let totalDivisions = 0;

    // Count core members
    totalMembers += core.ketua.length + core.sekretaris.length + core.bendahara.length;

    // Count field members
    if (fields) {
        fields.forEach(f => {
            if (f.leader) totalMembers++;
            totalDivisions += f.divisions ? f.divisions.length : 0;
            if (f.divisions) {
                f.divisions.forEach(d => {
                    if (d.leader) totalMembers++;
                    totalMembers += d.members ? d.members.length : 0;
                });
            }
        });
    }

    // Count team members
    if (regularTeams) {
        regularTeams.forEach(t => {
            totalMembers += t.members ? t.members.length : 0;
        });
    }

    updateStats(totalMembers, fields ? fields.length : 0, (regularTeams ? regularTeams.length : 0) + totalDivisions);

    // Section: Pengurus Harian
    if (!coreEmpty) {
        html += renderCoreSection(core);
    }

    // Section: Bidang & Divisi
    if (!fieldsEmpty) {
        html += renderFieldsSection(fields);
    }

    // Section: Tim Biasa
    if (!teamsEmpty) {
        html += renderTeamsSection(regularTeams);
    }

    container.innerHTML = html;
}

// ========== Core Officers Section ==========
function renderCoreSection(core) {
    const ketua = core.ketua[0] || null;
    const sekretaris = core.sekretaris[0] || null;
    const bendahara = core.bendahara[0] || null;

    // Secondary ketua/sek/ben if multiple
    const ketua2 = core.ketua[1] || null;
    const sekretaris2 = core.sekretaris[1] || null;
    const bendahara2 = core.bendahara[1] || null;

    let html = `
    <div class="sv-section">
        <div class="sv-section-title">
            <div class="sv-section-icon blue">
                <i class="ri-shield-star-line"></i>
            </div>
            Pengurus Harian
        </div>
        <div class="org-tree">
            <!-- Ketua Row -->
            <div class="tree-top-node">
                <div style="display:flex;gap:12px;justify-content:center;flex-wrap:wrap;">
                    ${ketua ? renderPersonNode(ketua, 'Ketua') : renderEmptyNode('Ketua')}
                    ${ketua2 ? renderPersonNode(ketua2, 'Ketua') : ''}
                </div>
            </div>

            <!-- Sekretaris & Bendahara Row -->
            <div class="tree-bottom-row">
                <div class="tree-bottom-node">
                    ${sekretaris ? renderPersonNode(sekretaris, 'Sekretaris') : renderEmptyNode('Sekretaris')}
                    ${sekretaris2 ? `<div style="margin-top:8px;">${renderPersonNode(sekretaris2, 'Sekretaris')}</div>` : ''}
                </div>
                <div class="tree-bottom-node">
                    ${bendahara ? renderPersonNode(bendahara, 'Bendahara') : renderEmptyNode('Bendahara')}
                    ${bendahara2 ? `<div style="margin-top:8px;">${renderPersonNode(bendahara2, 'Bendahara')}</div>` : ''}
                </div>
            </div>
        </div>
    </div>`;

    return html;
}

// ========== Fields & Divisions Section ==========
function renderFieldsSection(fields) {
    let cardsHtml = '';
    fields.forEach(field => {
        cardsHtml += renderFieldCard(field);
    });

    return `
    <div class="sv-section">
        <div class="sv-section-title">
            <div class="sv-section-icon purple">
                <i class="ri-organization-chart"></i>
            </div>
            Bidang & Divisi
        </div>
        ${cardsHtml}
    </div>`;
}

function renderFieldCard(field) {
    const leader = field.leader;
    let divisionsHtml = '';

    if (field.divisions && field.divisions.length > 0) {
        divisionsHtml = `<div class="division-grid">`;
        field.divisions.forEach(div => {
            divisionsHtml += renderDivisionCard(div);
        });
        divisionsHtml += `</div>`;
    } else {
        divisionsHtml = `<div class="field-no-divisions">Belum ada divisi</div>`;
    }

    return `
    <div class="field-card">
        <div class="field-header">
            <div class="field-icon">
                <i class="ri-folders-line"></i>
            </div>
            <div class="field-info">
                <p class="field-name">${escapeHtml(field.name)}</p>
                <p class="field-leader-label">
                    ${leader ? `
                        <img src="${getAvatarUrl(leader.avatar, leader.name)}" alt="" onerror="this.onerror=null;this.src='${getDefaultAvatar(leader.name)}'">
                        <span class="field-leader-name">${escapeHtml(leader.name)}</span> — Ketua Bidang
                    ` : '<span style="font-style:italic">Belum ada ketua</span>'}
                </p>
            </div>
        </div>
        <div class="field-body">
            ${divisionsHtml}
        </div>
    </div>`;
}

function renderDivisionCard(div) {
    const leader = div.leader;
    let membersHtml = '';

    if (div.members && div.members.length > 0) {
        membersHtml = `
        <div class="division-members">
            <p class="division-members-title">Anggota (${div.members.length})</p>
            <div class="members-list">
                ${div.members.map(m => renderMemberChip(m)).join('')}
            </div>
        </div>`;
    } else {
        membersHtml = `<div class="division-members"><p class="no-members-text">Belum ada anggota</p></div>`;
    }

    return `
    <div class="division-card">
        <div class="division-header">
            <div class="division-icon">
                <i class="ri-team-line"></i>
            </div>
            <div class="division-info">
                <p class="division-name">${escapeHtml(div.name)}</p>
                <p class="division-leader-label">
                    ${leader ? `
                        <img src="${getAvatarUrl(leader.avatar, leader.name)}" alt="" onerror="this.onerror=null;this.src='${getDefaultAvatar(leader.name)}'">
                        <span class="division-leader-name">${escapeHtml(leader.name)}</span>
                    ` : '<span style="font-style:italic">Belum ada ketua</span>'}
                </p>
            </div>
        </div>
        ${membersHtml}
    </div>`;
}

// ========== Regular Teams Section ==========
function renderTeamsSection(teams) {
    let cardsHtml = '<div class="team-grid">';
    teams.forEach(team => {
        cardsHtml += renderTeamCard(team);
    });
    cardsHtml += '</div>';

    return `
    <div class="sv-section">
        <div class="sv-section-title">
            <div class="sv-section-icon green">
                <i class="ri-group-line"></i>
            </div>
            Tim
        </div>
        ${cardsHtml}
    </div>`;
}

function renderTeamCard(team) {
    const count = team.members ? team.members.length : 0;
    let membersHtml = '';

    if (count > 0) {
        membersHtml = `
        <div class="team-body">
            <div class="members-list">
                ${team.members.map(m => renderMemberChip(m)).join('')}
            </div>
        </div>`;
    } else {
        membersHtml = `<div class="team-body"><p class="no-members-text">Belum ada anggota</p></div>`;
    }

    return `
    <div class="team-card">
        <div class="team-header">
            <div class="team-icon">
                <i class="ri-group-2-line"></i>
            </div>
            <p class="team-name">${escapeHtml(team.name)}</p>
            <span class="team-count">${count} anggota</span>
        </div>
        ${membersHtml}
    </div>`;
}

// ========== Reusable Components ==========

function renderPersonNode(user, roleName) {
    const roleClass = getRoleClass(roleName);
    const fallback = getDefaultAvatar(user.name);
    return `
    <div class="person-node">
        <img class="person-avatar" src="${getAvatarUrl(user.avatar, user.name)}" alt="${escapeHtml(user.name)}" onerror="this.onerror=null;this.src='${fallback}'">
        <p class="person-name">${escapeHtml(user.name)}</p>
        <span class="person-role ${roleClass}">${roleName}</span>
    </div>`;
}

function renderEmptyNode(roleName) {
    return `
    <div class="person-empty">
        <div class="person-empty-icon">
            <i class="ri-user-line"></i>
        </div>
        <p class="person-empty-text">${roleName} — Belum ditentukan</p>
    </div>`;
}

function renderMemberChip(member) {
    const fallback = getDefaultAvatar(member.name);
    return `
    <div class="member-chip">
        <img src="${getAvatarUrl(member.avatar, member.name)}" alt="" onerror="this.onerror=null;this.src='${fallback}'">
        <span class="member-chip-name">${escapeHtml(member.name)}</span>
    </div>`;
}

// ========== Utilities ==========

function getAvatarUrl(avatar, name) {
    if (!avatar) return getDefaultAvatar(name);
    // Already a full path (starts with / or http)
    if (avatar.startsWith('/') || avatar.startsWith('http')) return avatar;
    // Just a filename — prepend path
    return '/static/uploads/users/profile/' + avatar;
}

function getDefaultAvatar(name) {
    const n = encodeURIComponent(name || '?');
    return `https://ui-avatars.com/api/?background=random&name=${n}`;
}

function getRoleClass(roleName) {
    const map = {
        'Ketua': 'role-ketua',
        'Sekretaris': 'role-sekretaris',
        'Bendahara': 'role-bendahara',
        'Ketua Bidang': 'role-ketua-bidang',
        'Ketua Divisi': 'role-ketua-divisi',
        'Anggota': 'role-member',
    };
    return map[roleName] || 'role-member';
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function updateStats(members, fields, units) {
    const el = (id) => document.getElementById(id);
    if (el('stat-members')) el('stat-members').textContent = members;
    if (el('stat-fields')) el('stat-fields').textContent = fields;
    if (el('stat-units')) el('stat-units').textContent = units;
}

// ========== States ==========

function renderLoading() {
    return `
    <div class="sv-loading">
        <div class="sv-spinner"></div>
        <span class="sv-loading-text">Memuat struktur organisasi...</span>
    </div>`;
}

function renderError(msg) {
    return `
    <div class="sv-empty-state">
        <div class="sv-empty-icon" style="background:rgba(239,68,68,0.12);color:#ef4444;">
            <i class="ri-error-warning-line"></i>
        </div>
        <p class="sv-empty-title">Gagal Memuat Data</p>
        <p class="sv-empty-desc">${escapeHtml(msg)}<br>Silakan coba muat ulang halaman.</p>
    </div>`;
}

function renderEmptyState() {
    return `
    <div class="sv-empty-state">
        <div class="sv-empty-icon">
            <i class="ri-organization-chart"></i>
        </div>
        <p class="sv-empty-title">Struktur Belum Diatur</p>
        <p class="sv-empty-desc">Struktur organisasi belum dikonfigurasi.<br>Hubungi admin untuk mengatur struktur.</p>
    </div>`;
}
