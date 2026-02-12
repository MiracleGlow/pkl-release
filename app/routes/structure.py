from flask import Blueprint, render_template, request, jsonify, session
from app.database import get_db
from app.decorators import login_required, superadmin_required

structure_bp = Blueprint('structure', __name__)

@structure_bp.route('/kelola-struktur')
@login_required
@superadmin_required
def kelola_struktur():
    return render_template("kelola-struktur.html", username=session["username"], page_title='Kelola Struktur Organisasi', active_page='kelola-struktur')

@structure_bp.route('/struktur-organisasi')
@login_required
def struktur_organisasi():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT org_name, org_logo FROM organization_settings LIMIT 1")
    settings = cursor.fetchone()
    if not settings:
        settings = {'org_name': 'Nama Organisasi', 'org_logo': 'default_logo.png'}
    return render_template(
        "struktur-organisasi.html",
        page_title='Struktur Organisasi',
        active_page='struktur',
        org_name=settings['org_name'],
        org_logo=settings['org_logo']
    )

@structure_bp.route('/api/users')
@login_required
def api_get_users():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    # Exclude superadmin
    cursor.execute("SELECT id, username as name, role, avatar, team_id, division_id FROM users WHERE role != 'superadmin'")
    users = cursor.fetchall()
    return jsonify(users)

@structure_bp.route('/api/structure', methods=['GET'])
@login_required
def api_get_structure():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    structure = {
        "core": {
            "ketua": [],
            "sekretaris": [],
            "bendahara": []
        },
        "fields": [],
        "regularTeams": []
    }

    # 1. CORE ROLES
    def fill_core(role_name, json_key):
        cursor.execute("SELECT id, username as name, role, avatar FROM users WHERE role = %s", (role_name,))
        users = cursor.fetchall()
        structure["core"][json_key] = users

    fill_core('ketua', 'ketua')
    fill_core('sekretaris', 'sekretaris')
    fill_core('bendahara', 'bendahara')

    # 2. FIELDS (BIDANG) & DIVISIONS
    cursor.execute("SELECT * FROM fields")
    fields_db = cursor.fetchall()

    for field in fields_db:
        # Get Field Leader
        field_leader = None
        if field['leader_id']:
            cursor.execute("SELECT id, username as name, role, avatar FROM users WHERE id = %s", (field['leader_id'],))
            field_leader = cursor.fetchone()

        # Get Divisions in this field
        cursor.execute("SELECT * FROM teams WHERE type='division' AND field_id = %s", (field['id'],))
        divisions_db = cursor.fetchall()
        
        divisions_data = []
        for div in divisions_db:
            # Get Division Leader
            div_leader = None
            if div['leader_id']:
                cursor.execute("SELECT id, username as name, role, avatar FROM users WHERE id = %s", (div['leader_id'],))
                div_leader = cursor.fetchone()

            # Get Members
            # Get Members - Division uses division_id
            cursor.execute("SELECT id, username as name, role, avatar FROM users WHERE division_id = %s AND role != 'ketua_divisi' AND role != 'ketua_bidang'", (div['id'],))
            members = cursor.fetchall()

            divisions_data.append({
                "id": str(div['id']),
                "name": div['name'],
                "leader": div_leader,
                "members": members
            })

        structure["fields"].append({
            "id": str(field['id']),
            "name": field['name'],
            "leader": field_leader,
            "divisions": divisions_data
        })

    # 3. REGULAR TEAMS - Uses team_id
    cursor.execute("SELECT * FROM teams WHERE type='regular'")
    reg_teams_db = cursor.fetchall()
    for team in reg_teams_db:
        cursor.execute("SELECT id, username as name, role, avatar FROM users WHERE team_id = %s", (team['id'],))
        members = cursor.fetchall()
        
        structure["regularTeams"].append({
            "id": str(team['id']),
            "name": team['name'],
            "members": members
        })

    return jsonify(structure)


@structure_bp.route('/api/save_structure', methods=['POST'])
@login_required
@superadmin_required
def api_save_structure():
    data = request.json
    db = get_db()
    cursor = db.cursor()

    try:
        # A. RESET CURRENT ROLES (Except superadmin)
        # Strategy: Set everyone to 'member' and team_id=NULL first, then re-assign.
        # This is destructive but ensures clean state. Efficient enough for small orgs.
        # A. RESET CURRENT ROLES (Except superadmin)
        # Reset roles to member, and clear BOTH team_id and division_id.
        cursor.execute("UPDATE users SET role='member', team_id=NULL, division_id=NULL WHERE role != 'superadmin'")
        
        # B. UPDATE CORE ROLES
        core_map = {
            'ketua': 'ketua',
            'sekretaris': 'sekretaris',
            'bendahara': 'bendahara'
        }
        for key, db_role in core_map.items():
            for user in data['core'][key]:
                if user:
                     cursor.execute("UPDATE users SET role=%s WHERE id=%s", (db_role, user['id']))

        # C. PREPARE & CLEANUP TEAMS (DIVISIONS & REGULAR)
        
        # 1. Snapshot existing teams
        cursor.execute("SELECT id FROM teams")
        existing_team_ids = [str(row[0]) for row in cursor.fetchall()]
        
        # 2. Collect IDs to keep from payload
        kept_team_ids = []
        
        # From Fields (Divisions)
        for field in data['fields']:
            for div in field['divisions']:
                if not (div['id'].startswith('new-') or div['id'].startswith('team-')):
                    kept_team_ids.append(str(div['id']))
                    
        # From Regular Teams
        for rt in data['regularTeams']:
             if not (rt['id'].startswith('new-') or rt['id'].startswith('team-')):
                 kept_team_ids.append(str(rt['id']))
                 
        # 3. Delete removed teams
        for tid in existing_team_ids:
            if tid not in kept_team_ids:
                cursor.execute("DELETE FROM teams WHERE id=%s", (tid,))

        # D. UPDATE FIELDS & DIVISIONS
        
        # 1. Sync Fields (Delete removed)
        cursor.execute("SELECT id FROM fields")
        existing_field_ids = [str(row[0]) for row in cursor.fetchall()]
        incoming_field_ids = [f['id'] for f in data['fields'] if not f['id'].startswith('new-')]
        
        for fid in existing_field_ids:
            if fid not in incoming_field_ids:
                # Teams (divisions) inside this field should have been deleted above if they were removed from UI.
                # If they were just moved or orphaned, we safeguard:
                cursor.execute("UPDATE teams SET field_id=NULL WHERE field_id=%s", (fid,))
                cursor.execute("DELETE FROM fields WHERE id=%s", (fid,))

        # 2. Upsert Fields & Divisions
        for field in data['fields']:
            field_db_id = None
            leader_id = field['leader']['id'] if field['leader'] else None
            
            if field['id'].startswith('new-'):
                cursor.execute("INSERT INTO fields (name, leader_id) VALUES (%s, %s)", (field['name'], leader_id))
                field_db_id = cursor.lastrowid
            else:
                cursor.execute("UPDATE fields SET name=%s, leader_id=%s WHERE id=%s", (field['name'], leader_id, field['id']))
                field_db_id = field['id']

            # Update Field Leader Role
            if leader_id:
                cursor.execute("UPDATE users SET role='ketua_bidang' WHERE id=%s", (leader_id,))

            # Sync Divisions in this Field
            for div in field['divisions']:
                div_db_id = None
                div_leader_id = div['leader']['id'] if div['leader'] else None

                if div['id'].startswith('new-') or div['id'].startswith('team-'): 
                    cursor.execute("INSERT INTO teams (name, type, field_id, leader_id) VALUES (%s, 'division', %s, %s)", 
                                   (div['name'], field_db_id, div_leader_id))
                    div_db_id = cursor.lastrowid
                else:
                    cursor.execute("UPDATE teams SET name=%s, type='division', field_id=%s, leader_id=%s WHERE id=%s",
                                   (div['name'], field_db_id, div_leader_id, div['id']))
                    div_db_id = div['id']

                # Update Division Leader Role & Members
                if div_leader_id:
                    # Leader gets division_id and role
                    cursor.execute("UPDATE users SET role='ketua_divisi', division_id=%s WHERE id=%s", (div_db_id, div_leader_id))
                
                for member in div['members']:
                    # Members just get division_id, role stays as is (reset to member or set to core)
                    cursor.execute("UPDATE users SET division_id=%s WHERE id=%s", (div_db_id, member['id']))

        # E. UPDATE REGULAR TEAMS
        for rt in data['regularTeams']:
            rt_db_id = None
            if rt['id'].startswith('new-') or rt['id'].startswith('team-'):
                cursor.execute("INSERT INTO teams (name, type, field_id, leader_id) VALUES (%s, 'regular', NULL, NULL)", (rt['name'],))
                rt_db_id = cursor.lastrowid
            else:
                cursor.execute("UPDATE teams SET name=%s, type='regular', field_id=NULL, leader_id=NULL WHERE id=%s", (rt['name'], rt['id']))
                rt_db_id = rt['id']
            
            # Update Members - Regular Team only sets team_id
            for member in rt['members']:
                cursor.execute("UPDATE users SET team_id=%s WHERE id=%s", (rt_db_id, member['id']))

        db.commit()
        return jsonify({"status": "success", "message": "Struktur berhasil disimpan"})

    except Exception as e:
        db.rollback()
        import traceback
        traceback.print_exc()
        return jsonify({"status": "error", "message": str(e)}), 500
