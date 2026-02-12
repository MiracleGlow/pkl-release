/* --- STRUKTUR.JS --- */

// Variabel Global
let allUsers = [];
let structureState = {
    core: {
        ketua: [],
        sekretaris: [],
        bendahara: []
    },
    fields: [],
    regularTeams: []
};

// Variabel Temporary Context
let currentSelectionContext = {
    type: null, // 'core', 'field_leader', 'div_leader', 'div_member', 'team_member'
    roleKey: null,
    fieldIndex: null,
    divIndex: null,
    teamIndex: null
};

// --- INITIALIZATION ---
document.addEventListener('DOMContentLoaded', () => {
    loadInitialData();
});

async function loadInitialData() {
    try {
        const userRes = await fetch('/api/users');
        allUsers = await userRes.json();

        const structRes = await fetch('/api/structure');
        structureState = await structRes.json();

        renderAll();
    } catch (error) {
        console.error("Gagal memuat data:", error);
        alert("Gagal memuat data dari server.");
    }
}

function renderAll() {
    renderCoreRole('ketua', 'slot-ketua');
    renderCoreRole('sekretaris', 'slot-sekretaris');
    renderCoreRole('bendahara', 'slot-bendahara');
    renderFields();
    renderRegularTeams();
}

// --- CORE ROLES LOGIC ---
function renderCoreRole(roleKey, containerId) {
    const container = document.getElementById(containerId);
    container.innerHTML = '';

    // Only allow max 2 for core roles for now (flexible)
    const users = structureState.core[roleKey] || [];
    // Ensure we show at least one empty slot if < 2, or just show existing + 1 empty if < 2
    // Simplify: Show 2 slots always (1 filled + 1 empty, or 2 empty)

    // Fix: Fill up to 2 slots
    const slots = [...users];
    while (slots.length < 2) slots.push(null);

    slots.forEach((user, index) => {
        const slotDiv = document.createElement('div');

        if (user) {
            slotDiv.className = 'user-slot filled';
            slotDiv.innerHTML = `
                <div class="btn-remove-slot" onclick="removeCoreUser('${roleKey}', ${index}, event)">
                    <i class="bi bi-x"></i>
                </div>
                <div class="slot-filled-state">
                    <img src="${user.avatar}" alt="${user.name}">
                    <div class="slot-name">${user.name}</div>
                    <div class="slot-role">${roleKey}</div>
                </div>
            `;
        } else {
            slotDiv.className = 'user-slot';
            slotDiv.onclick = () => openUserModal('core', { roleKey, index });
            slotDiv.innerHTML = `
                <div class="slot-empty-state">
                    <i class="bi bi-plus-circle-dotted"></i>
                    <span>Kosong</span>
                </div>
            `;
        }
        container.appendChild(slotDiv);
    });
}

function removeCoreUser(roleKey, index, event) {
    event.stopPropagation();
    structureState.core[roleKey].splice(index, 1);
    // Add null back? No, just splice is fine, render will pad
    renderCoreRole(roleKey, `slot-${roleKey}`);
}

// --- FIELDS (BIDANG) LOGIC ---
function renderFields() {
    const container = document.getElementById('fields-container');
    container.innerHTML = '';

    structureState.fields.forEach((field, fIndex) => {
        const section = document.createElement('div');
        section.className = 'bidang-section';

        // Field Leader Logic
        let leaderHtml = '';
        if (field.leader) {
            leaderHtml = `
                <div class="user-slot filled p-2 d-inline-flex" style="min-height:auto; width:auto; border:none; background: #f8f9fa;">
                    <img src="${field.leader.avatar}" style="width:30px; height:30px; border-radius:50%; margin-right:10px;">
                    <div>
                        <div class="fw-bold small">${field.leader.name}</div>
                        <div class="text-muted extra-small">Ketua Bidang</div>
                    </div>
                     <i class="bi bi-x text-danger ms-2" style="cursor:pointer" onclick="removeFieldLeader(${fIndex})"></i>
                </div>
            `;
        } else {
            leaderHtml = `
                <button class="btn btn-sm btn-outline-secondary" onclick="openUserModal('field_leader', { fieldIndex: ${fIndex} })">
                    <i class="bi bi-person-plus"></i> Set Ketua Bidang
                </button>
            `;
        }

        // Divisions HTML
        let divsHtml = '';
        field.divisions.forEach((div, dIndex) => {
            divsHtml += renderDivisionCard(div, fIndex, dIndex);
        });

        section.innerHTML = `
            <div class="bidang-header">
                <div>
                    <h5 class="m-0 fw-bold"><i class="bi bi-collection"></i> ${field.name}</h5>
                    <div class="mt-2">${leaderHtml}</div>
                </div>
                <div class="d-flex gap-2">
                    <button class="btn btn-sm btn-light text-primary" onclick="editName('field', ${fIndex})"><i class="bi bi-pencil"></i></button>
                    <button class="btn btn-sm btn-light text-danger" onclick="deleteField(${fIndex})"><i class="bi bi-trash"></i></button>
                    <button class="btn btn-sm btn-primary" onclick="createNewDivision(${fIndex})">+ Divisi</button>
                </div>
            </div>
            <div class="division-grid">
                ${divsHtml}
            </div>
        `;
        container.appendChild(section);
    });
}

function renderDivisionCard(div, fIndex, dIndex) {
    // Leader
    let leaderSection = '';
    if (div.leader) {
        leaderSection = `
            <div class="user-slot filled p-2 mb-2" style="min-height: auto; border:none; background:transparent;">
                <div class="btn-remove-slot" onclick="removeDivLeader(${fIndex}, ${dIndex})" style="top:0; right: 10px;">
                    <i class="bi bi-x"></i>
                </div>
                <div class="slot-filled-state">
                    <img src="${div.leader.avatar}" style="width:40px; height:40px;">
                    <div class="slot-name mt-1">${div.leader.name}</div>
                    <div class="text-muted extra-small">Ketua Divisi</div>
                </div>
            </div>
        `;
    } else {
        leaderSection = `
            <div class="user-slot mb-2" onclick="openUserModal('div_leader', { fieldIndex: ${fIndex}, divIndex: ${dIndex} })" style="min-height: 70px;">
                <div class="slot-empty-state">
                    <i class="bi bi-person-plus-fill"></i>
                    <span style="font-size:10px;">Ketua Divisi</span>
                </div>
            </div>
        `;
    }

    // Members
    let membersHtml = '';
    div.members.forEach((m, mIndex) => {
        membersHtml += `
            <div class="member-item">
                <img src="${m.avatar}" class="member-avatar">
                <div class="member-info">
                    <span class="member-name">${m.name}</span>
                </div>
                <i class="bi bi-x text-danger" style="cursor:pointer" onclick="removeDivMember(${fIndex}, ${dIndex}, ${mIndex})"></i>
            </div>
        `;
    });

    return `
        <div class="team-card">
            <div class="team-header">
                <div class="team-title text-truncate" title="${div.name}">${div.name}</div>
                <div class="team-actions">
                    <i class="bi bi-pencil-square" onclick="editName('division', ${fIndex}, ${dIndex})"></i>
                    <i class="bi bi-trash text-danger" onclick="deleteDivision(${fIndex}, ${dIndex})"></i>
                </div>
            </div>
            <div class="team-body">
                ${leaderSection}
                <div class="d-flex justify-content-between align-items-center mb-2">
                    <span class="text-muted small fw-bold">ANGGOTA</span>
                    <button class="btn btn-sm btn-light text-primary py-0" style="font-size:0.75rem" onclick="openUserModal('div_member', { fieldIndex: ${fIndex}, divIndex: ${dIndex} })">+ Add</button>
                </div>
                <div class="team-members-list">
                    ${membersHtml}
                </div>
            </div>
        </div>
    `;
}

// --- REGULAR TEAMS LOGIC ---
function renderRegularTeams() {
    const container = document.getElementById('regular-teams-container');
    container.innerHTML = '';

    structureState.regularTeams.forEach((team, tIndex) => {
        let membersHtml = '';
        team.members.forEach((m, mIndex) => {
            membersHtml += `
                <div class="member-item">
                    <img src="${m.avatar}" class="member-avatar">
                    <div class="member-info">
                        <span class="member-name">${m.name}</span>
                    </div>
                    <i class="bi bi-x text-danger" style="cursor:pointer" onclick="removeTeamMember(${tIndex}, ${mIndex})"></i>
                </div>
            `;
        });

        const card = document.createElement('div');
        card.className = 'team-card';
        card.innerHTML = `
            <div class="team-header">
                <div class="team-title text-truncate" title="${team.name}">${team.name}</div>
                <div class="team-actions">
                     <i class="bi bi-pencil-square" onclick="editName('regular', ${tIndex})"></i>
                    <i class="bi bi-trash text-danger" onclick="deleteRegularTeam(${tIndex})"></i>
                </div>
            </div>
            <div class="team-body">
                 <div class="alert alert-light py-1 px-2 mb-2 small text-center text-muted">Tim ini tanpa ketua</div>
                 <div class="d-flex justify-content-between align-items-center mb-2">
                    <span class="text-muted small fw-bold">ANGGOTA</span>
                    <button class="btn btn-sm btn-light text-primary py-0" style="font-size:0.75rem" onclick="openUserModal('team_member', { teamIndex: ${tIndex} })">+ Add</button>
                </div>
                <div class="team-members-list">
                    ${membersHtml}
                </div>
            </div>
        `;
        container.appendChild(card);
    });
}

// --- ACTIONS (Create/Delete) ---
function createNewField() {
    const newId = `new-field-${Date.now()}`;
    structureState.fields.push({
        id: newId,
        name: 'Bidang Baru',
        leader: null,
        divisions: []
    });
    renderFields();
}

function deleteField(fIndex) {
    if (confirm("Hapus Bidang ini? Semua divisi didalamnya akan terhapus.")) {
        structureState.fields.splice(fIndex, 1);
        renderFields();
    }
}

function createNewDivision(fIndex) {
    const newId = `new-div-${Date.now()}`;
    structureState.fields[fIndex].divisions.push({
        id: newId,
        name: 'Divisi Baru',
        leader: null,
        members: []
    });
    renderFields();
}

function deleteDivision(fIndex, dIndex) {
    if (confirm("Hapus Divisi ini?")) {
        structureState.fields[fIndex].divisions.splice(dIndex, 1);
        renderFields();
    }
}

function createRegularTeam() {
    const newId = `new-team-${Date.now()}`;
    structureState.regularTeams.push({
        id: newId,
        name: 'Tim Baru',
        members: []
    });
    renderRegularTeams();
}

function deleteRegularTeam(tIndex) {
    if (confirm("Hapus Tim ini?")) {
        structureState.regularTeams.splice(tIndex, 1);
        renderRegularTeams();
    }
}

// --- REMOVE USERS ACTIONS ---
function removeFieldLeader(fIndex) {
    structureState.fields[fIndex].leader = null;
    renderFields();
}

function removeDivLeader(fIndex, dIndex) {
    structureState.fields[fIndex].divisions[dIndex].leader = null;
    renderFields();
}

function removeDivMember(fIndex, dIndex, mIndex) {
    structureState.fields[fIndex].divisions[dIndex].members.splice(mIndex, 1);
    renderFields();
}

function removeTeamMember(tIndex, mIndex) {
    structureState.regularTeams[tIndex].members.splice(mIndex, 1);
    renderRegularTeams();
}


// --- MODAL & USER SELECTION ---
const userModal = document.getElementById('userModal');

function openUserModal(type, contextData) {
    currentSelectionContext = { type, ...contextData };
    renderUserList();
    userModal.classList.add('show');
}

function closeUserModal() {
    userModal.classList.remove('show');
}

function renderUserList(filterText = '') {
    const listContainer = document.getElementById('userListContainer');
    listContainer.innerHTML = '';

    const filtered = allUsers.filter(u => u.name.toLowerCase().includes(filterText.toLowerCase()));

    if (filtered.length === 0) {
        listContainer.innerHTML = '<div class="text-center text-muted mt-3">Tidak ada user</div>';
        return;
    }

    filtered.forEach(user => {
        const item = document.createElement('div');
        item.className = 'user-select-item';
        item.innerHTML = `
            <img src="${user.avatar}" alt="${user.name}">
            <div class="fw-medium">
                ${user.name} 
                <span class="text-muted small">(${user.role})</span>
            </div>
        `;
        item.onclick = () => selectUser(user);
        listContainer.appendChild(item);
    });
}

function filterUsers() {
    const text = document.getElementById('userSearch').value;
    renderUserList(text);
}

function selectUser(user) {
    const { type, roleKey, index, fieldIndex, divIndex, teamIndex } = currentSelectionContext;

    if (type === 'core') {
        // If moving to Core, remove from everywhere else?
        // Let's assume Core is exclusive from other roles for simplicty, OR at least remove from other core slots.
        removeUserFromCore(user.id);

        // Handle array assignment (ensure index exists or push)
        if (index < structureState.core[roleKey].length) {
            structureState.core[roleKey][index] = user;
        } else {
            structureState.core[roleKey].push(user);
        }
        renderCoreRole(roleKey, `slot-${roleKey}`);
    }
    else if (type === 'field_leader') {
        removeUserFromDivisions(user.id); // Remove from other division/field positions
        structureState.fields[fieldIndex].leader = user;
        renderFields();
    }
    else if (type === 'div_leader') {
        removeUserFromDivisions(user.id);
        structureState.fields[fieldIndex].divisions[divIndex].leader = user;
        renderFields();
    }
    else if (type === 'div_member') {
        removeUserFromDivisions(user.id);
        structureState.fields[fieldIndex].divisions[divIndex].members.push(user);
        renderFields();
    }
    else if (type === 'team_member') {
        removeUserFromRegularTeams(user.id); // Only remove from other regular teams
        structureState.regularTeams[teamIndex].members.push(user);
        renderRegularTeams();
    }

    closeUserModal();
}

function removeUserFromCore(userId) {
    ['ketua', 'sekretaris', 'bendahara'].forEach(role => {
        structureState.core[role] = structureState.core[role].filter(u => u.id != userId);
    });
}

function removeUserFromDivisions(userId) {
    structureState.fields.forEach(f => {
        if (f.leader && f.leader.id == userId) f.leader = null;
        f.divisions.forEach(d => {
            if (d.leader && d.leader.id == userId) d.leader = null;
            d.members = d.members.filter(m => m.id != userId);
        });
    });
}

function removeUserFromRegularTeams(userId) {
    structureState.regularTeams.forEach(t => {
        t.members = t.members.filter(m => m.id != userId);
    });
}

function removeUserFromStructure(userId) {
    // Deprecated or used for full reset
    removeUserFromCore(userId);
    removeUserFromDivisions(userId);
    removeUserFromRegularTeams(userId);
}

// --- NAME EDIT MODAL ---
const nameModal = document.getElementById('nameModal');
let currentNameEditContext = {};

function editName(type, fIndex, dIndex_or_tIndex = null) {
    currentNameEditContext = { type, fIndex, secondIndex: dIndex_or_tIndex };
    let currentVal = '';
    let title = '';

    if (type === 'field') {
        currentVal = structureState.fields[fIndex].name;
        title = 'Nama Bidang';
    } else if (type === 'division') {
        currentVal = structureState.fields[fIndex].divisions[dIndex_or_tIndex].name;
        title = 'Nama Divisi';
    } else if (type === 'regular') {
        currentVal = structureState.regularTeams[fIndex].name; // reused fIndex as tIndex
        title = 'Nama Tim';
    }

    document.getElementById('nameModalTitle').innerText = title;
    document.getElementById('nameInput').value = currentVal;
    nameModal.classList.add('show');
}

function closeNameModal() {
    nameModal.classList.remove('show');
}

document.getElementById('saveNameBtn').addEventListener('click', () => {
    const newVal = document.getElementById('nameInput').value;
    if (!newVal) return;

    const { type, fIndex, secondIndex } = currentNameEditContext;

    if (type === 'field') {
        structureState.fields[fIndex].name = newVal;
        renderFields();
    } else if (type === 'division') {
        structureState.fields[fIndex].divisions[secondIndex].name = newVal;
        renderFields();
    } else if (type === 'regular') {
        structureState.regularTeams[fIndex].name = newVal;
        renderRegularTeams();
    }
    closeNameModal();
});


// --- SAVE TO DATABASE ---
async function saveStructure() {
    const btn = document.querySelector('.btn-primary-soft');
    const originalText = btn.innerHTML;

    // Loading State
    btn.innerHTML = `<i class="bi bi-hourglass-split"></i> Menyimpan...`;
    btn.disabled = true;

    try {
        const response = await fetch('/api/save_structure', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(structureState)
        });

        const result = await response.json();

        if (response.ok) {
            btn.innerHTML = `<i class="bi bi-check2"></i> Tersimpan`;
            setTimeout(() => {
                loadInitialData();
                btn.innerHTML = originalText;
                btn.disabled = false;
            }, 1000);
        } else {
            alert("Error: " + result.message);
            btn.innerHTML = originalText;
            btn.disabled = false;
        }

    } catch (error) {
        console.error(error);
        alert("Terjadi kesalahan jaringan.");
        btn.innerHTML = originalText;
        btn.disabled = false;
    }
}