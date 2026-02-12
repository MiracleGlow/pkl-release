from flask import Blueprint, render_template, request, jsonify, session, current_app
from app.database import get_db
from app.decorators import login_required
from datetime import datetime, date, timedelta
import calendar as cal_mod

calendar_bp = Blueprint('calendar', __name__)

CORE_ROLES = ['superadmin', 'ketua', 'sekretaris', 'bendahara']


# ============================================================
# HELPERS
# ============================================================

def get_current_user():
    if 'user_id' not in session:
        return None
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE id = %s", (session['user_id'],))
    user = cursor.fetchone()
    cursor.close()
    return user


def is_authorized(user, action, event_type, event=None):
    """Check if user can perform action on event_type."""
    role = user['role']

    # Jadwal Kegiatan -> CRUD: core only
    if event_type == 'kegiatan':
        return role in CORE_ROLES

    # Event (stamp) -> CRUD: core only
    if event_type == 'event':
        return role in CORE_ROLES

    # Jadwal Divisi
    if event_type == 'divisi':
        db = get_db()
        cursor = db.cursor(dictionary=True)

        if action == 'create':
            # ketua_bidang can create for any division under their bidang
            if role == 'ketua_bidang':
                cursor.execute("SELECT id FROM fields WHERE leader_id = %s", (user['id'],))
                field = cursor.fetchone()
                if field:
                    cursor.execute("SELECT id FROM teams WHERE field_id = %s AND type = 'division' LIMIT 1", (field['id'],))
                    has_divisions = bool(cursor.fetchone())
                    cursor.close()
                    return has_divisions
                cursor.close()
                return False

            # ketua_divisi who leads a division
            cursor.execute("SELECT id FROM teams WHERE leader_id = %s AND type = 'division'", (user['id'],))
            user_leads_division = bool(cursor.fetchone())
            if user_leads_division:
                cursor.close()
                return True

            # member with division_id
            cursor.close()
            return bool(user.get('division_id'))

        if action in ['edit', 'delete']:
            if not event:
                cursor.close()
                return False
            # Creator can always edit/delete
            if event['created_by'] == user['id']:
                cursor.close()
                return True
            # ketua_divisi who leads the event's division
            cursor.execute("SELECT id FROM teams WHERE id = %s AND leader_id = %s", (event['team_id'], user['id']))
            is_leader = cursor.fetchone()
            if is_leader:
                cursor.close()
                return True
            # ketua_bidang whose bidang owns the event's division
            if role == 'ketua_bidang' and event.get('team_id'):
                cursor.execute("""
                    SELECT t.id FROM teams t
                    JOIN fields f ON t.field_id = f.id
                    WHERE t.id = %s AND f.leader_id = %s
                """, (event['team_id'], user['id']))
                owns = cursor.fetchone()
                cursor.close()
                return bool(owns)
            cursor.close()
            return False

    return False


def get_user_division_team_id(user):
    """Resolve the division team_id for a user."""
    db = get_db()
    cursor = db.cursor(dictionary=True)

    # Priority 1: Team they LEAD
    cursor.execute("SELECT id FROM teams WHERE leader_id = %s AND type = 'division' LIMIT 1", (user['id'],))
    led = cursor.fetchone()
    if led:
        cursor.close()
        return led['id']

    # Priority 2: division_id column
    if user.get('division_id'):
        cursor.close()
        return user['division_id']

    # Fallback: team_id if it's a division
    if user.get('team_id'):
        cursor.execute("SELECT id FROM teams WHERE id = %s AND type = 'division'", (user['team_id'],))
        t = cursor.fetchone()
        cursor.close()
        if t:
            return t['id']
    else:
        cursor.close()

    return None


def get_division_member_ids(team_id, db=None, cursor=None):
    """Get all user IDs belonging to a division (members + leader)."""
    own_db = False
    if db is None or cursor is None:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        own_db = True

    user_ids = set()

    # Division leader
    cursor.execute("SELECT leader_id FROM teams WHERE id = %s AND type = 'division'", (team_id,))
    team = cursor.fetchone()
    if team and team['leader_id']:
        user_ids.add(team['leader_id'])

    # All users with division_id = team_id
    cursor.execute("SELECT id FROM users WHERE division_id = %s", (team_id,))
    members = cursor.fetchall()
    for m in members:
        user_ids.add(m['id'])

    if own_db:
        cursor.close()

    return list(user_ids)


def get_user_divisions_list(user):
    """Get list of divisions a user can target for divisi events."""
    db = get_db()
    cursor = db.cursor(dictionary=True)
    role = user['role']

    divisions = []

    if role == 'ketua_bidang':
        # All divisions under the bidang they lead
        cursor.execute("SELECT id FROM fields WHERE leader_id = %s", (user['id'],))
        field = cursor.fetchone()
        if field:
            cursor.execute("""
                SELECT id, name FROM teams
                WHERE field_id = %s AND type = 'division'
                ORDER BY name ASC
            """, (field['id'],))
            divisions = cursor.fetchall()
    elif role == 'ketua_divisi':
        cursor.execute("SELECT id, name FROM teams WHERE leader_id = %s AND type = 'division'", (user['id'],))
        div = cursor.fetchone()
        if div:
            divisions = [div]
    else:
        # member with division_id
        if user.get('division_id'):
            cursor.execute("SELECT id, name FROM teams WHERE id = %s AND type = 'division'", (user['division_id'],))
            div = cursor.fetchone()
            if div:
                divisions = [div]

    cursor.close()
    return divisions


def generate_recurrence_instances(parent_id, db, cursor):
    """Generate recurring instances 3 months from event_date (or from last generated)."""
    cursor.execute("SELECT * FROM calendar_events WHERE id = %s", (parent_id,))
    parent = cursor.fetchone()
    if not parent or parent['recurrence_type'] == 'none':
        return

    rec_type = parent['recurrence_type']
    base_date = parent['event_date']
    base_start = parent['start_time']
    base_end = parent['end_time']

    # Calculate time delta within a day (for start/end times)
    time_start = base_start.time() if base_start else None
    time_end = base_end.time() if base_end else None

    # Determine generation window
    if parent['recurrence_end_generated']:
        gen_start = parent['recurrence_end_generated'] + timedelta(days=1)
    else:
        gen_start = base_date + timedelta(days=1)

    gen_end = base_date + timedelta(days=90)  # 3 months
    if gen_start > gen_end:
        return  # Already generated enough

    current = gen_start
    original_day = parent['recurrence_day'] or base_date.day

    while current <= gen_end:
        # Build datetime for this instance
        if time_start:
            inst_start = datetime.combine(current, time_start)
            inst_end = datetime.combine(current, time_end) if time_end else inst_start
        else:
            inst_start = None
            inst_end = None

        cursor.execute("""
            INSERT INTO calendar_events
                (title, start_time, end_time, type, description, created_by, team_id,
                 event_date, recurrence_type, recurrence_parent_id, recurrence_day,
                 reminder_minutes, is_exception, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, NOW())
        """, (
            parent['title'], inst_start, inst_end, parent['type'],
            parent['description'], parent['created_by'], parent['team_id'],
            current, rec_type, parent_id, original_day,
            parent['reminder_minutes']
        ))

        # Advance to next occurrence
        if rec_type == 'daily':
            current += timedelta(days=1)
        elif rec_type == 'weekly':
            current += timedelta(weeks=1)
        elif rec_type == 'monthly':
            # Move to next month, same day (or last day of month)
            month = current.month + 1
            year = current.year
            if month > 12:
                month = 1
                year += 1
            max_day = cal_mod.monthrange(year, month)[1]
            day = min(original_day, max_day)
            current = date(year, month, day)

    # Update parent with generation boundary
    cursor.execute("UPDATE calendar_events SET recurrence_end_generated = %s WHERE id = %s",
                   (gen_end, parent_id))


def extend_recurrence_if_needed(target_month_end, db, cursor):
    """Extend recurrence for parents whose generation window is about to be reached."""
    cursor.execute("""
        SELECT id, recurrence_end_generated, event_date, recurrence_type
        FROM calendar_events
        WHERE recurrence_parent_id IS NULL
          AND recurrence_type != 'none'
          AND (recurrence_end_generated IS NULL OR recurrence_end_generated < %s)
    """, (target_month_end,))
    parents = cursor.fetchall()

    for p in parents:
        # Re-calculate how far to extend: 3 months from the target
        rec_end = p['recurrence_end_generated'] or p['event_date']
        new_gen_end = target_month_end + timedelta(days=90)

        # Temporarily update parent's base for generation window
        old_end = p['recurrence_end_generated']
        gen_start = (rec_end + timedelta(days=1)) if rec_end else (p['event_date'] + timedelta(days=1))

        base_start_q = "SELECT start_time, end_time FROM calendar_events WHERE id = %s"
        cursor.execute(base_start_q, (p['id'],))
        base = cursor.fetchone()
        time_start = base['start_time'].time() if base['start_time'] else None
        time_end = base['end_time'].time() if base['end_time'] else None

        # Get full parent for reuse
        cursor.execute("SELECT * FROM calendar_events WHERE id = %s", (p['id'],))
        parent = cursor.fetchone()
        original_day = parent['recurrence_day'] or parent['event_date'].day
        rec_type = parent['recurrence_type']

        current = gen_start
        while current <= new_gen_end:
            if time_start:
                inst_start = datetime.combine(current, time_start)
                inst_end = datetime.combine(current, time_end) if time_end else inst_start
            else:
                inst_start = None
                inst_end = None

            # Check if instance already exists for this date
            cursor.execute("""
                SELECT id FROM calendar_events
                WHERE recurrence_parent_id = %s AND event_date = %s
            """, (p['id'], current))
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO calendar_events
                        (title, start_time, end_time, type, description, created_by, team_id,
                         event_date, recurrence_type, recurrence_parent_id, recurrence_day,
                         reminder_minutes, is_exception, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, NOW())
                """, (
                    parent['title'], inst_start, inst_end, parent['type'],
                    parent['description'], parent['created_by'], parent['team_id'],
                    current, rec_type, p['id'], original_day,
                    parent['reminder_minutes']
                ))

            if rec_type == 'daily':
                current += timedelta(days=1)
            elif rec_type == 'weekly':
                current += timedelta(weeks=1)
            elif rec_type == 'monthly':
                month = current.month + 1
                year = current.year
                if month > 12:
                    month = 1
                    year += 1
                max_day = cal_mod.monthrange(year, month)[1]
                day = min(original_day, max_day)
                current = date(year, month, day)

        cursor.execute("UPDATE calendar_events SET recurrence_end_generated = %s WHERE id = %s",
                       (new_gen_end, p['id']))

    if parents:
        db.commit()


# ============================================================
# ROUTES
# ============================================================

@calendar_bp.route('/kalender')
@login_required
def index():
    return render_template("kalender.html",
                           page_title="Jadwal dan Agenda",
                           active_page='jadwal',
                           username=session.get("username"))


@calendar_bp.route('/api/calendar', methods=['GET'])
@login_required
def get_events():
    db = get_db()
    cursor = db.cursor(dictionary=True)

    month = request.args.get('month', type=int)
    year = request.args.get('year', type=int)

    if not month or not year:
        today = date.today()
        month = today.month
        year = today.year

    first_day = date(year, month, 1)
    last_day = date(year, month, cal_mod.monthrange(year, month)[1])

    # Extend recurrence if needed
    try:
        extend_recurrence_if_needed(last_day, db, cursor)
    except Exception as e:
        print(f"Recurrence extension error: {e}")

    # Fetch events for this month
    query = """
        SELECT e.id, e.title, e.start_time, e.end_time, e.type, e.description,
               e.created_by, e.team_id, e.event_date,
               e.recurrence_type, e.recurrence_parent_id, e.reminder_minutes, e.is_exception,
               u.full_name as creator_name,
               t.name as team_name, t.type as team_type
        FROM calendar_events e
        LEFT JOIN users u ON e.created_by = u.id
        LEFT JOIN teams t ON e.team_id = t.id
        WHERE e.event_date >= %s AND e.event_date <= %s
        ORDER BY e.event_date ASC, e.start_time ASC
    """
    cursor.execute(query, (first_day, last_day))
    events = cursor.fetchall()

    # Enrich with participant data
    parent_ids = list(set(
        ev['recurrence_parent_id'] or ev['id']
        for ev in events
    ))

    # Fetch participants for all relevant parent events
    participants_map = {}
    if parent_ids:
        fmt = ','.join(['%s'] * len(parent_ids))
        cursor.execute(f"""
            SELECT p.event_id, p.user_id, u.full_name, u.avatar, u.role
            FROM calendar_event_participants p
            JOIN users u ON p.user_id = u.id
            WHERE p.event_id IN ({fmt})
        """, tuple(parent_ids))
        for row in cursor.fetchall():
            participants_map.setdefault(row['event_id'], []).append({
                'user_id': row['user_id'],
                'full_name': row['full_name'],
                'avatar': row['avatar'],
                'role': row['role']
            })

    # Format output
    result = []
    for ev in events:
        parent_key = ev['recurrence_parent_id'] or ev['id']
        entry = {
            'id': ev['id'],
            'title': ev['title'],
            'start_time': ev['start_time'].isoformat() if ev['start_time'] else None,
            'end_time': ev['end_time'].isoformat() if ev['end_time'] else None,
            'type': ev['type'],
            'description': ev['description'],
            'created_by': ev['created_by'],
            'team_id': ev['team_id'],
            'event_date': ev['event_date'].isoformat(),
            'recurrence_type': ev['recurrence_type'],
            'recurrence_parent_id': ev['recurrence_parent_id'],
            'reminder_minutes': ev['reminder_minutes'],
            'is_exception': bool(ev['is_exception']),
            'creator_name': ev['creator_name'],
            'team_name': ev['team_name'],
            'team_type': ev['team_type'],
            'participants': participants_map.get(parent_key, []),
            'participant_count': len(participants_map.get(parent_key, []))
        }
        result.append(entry)

    cursor.close()
    return jsonify(result)


@calendar_bp.route('/api/calendar', methods=['POST'])
@login_required
def create_event():
    data = request.json
    user = get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 401

    title = data.get('title', '').strip()
    event_type = data.get('type')  # kegiatan, divisi, event
    description = data.get('description', '').strip()
    event_date_str = data.get('event_date')  # YYYY-MM-DD
    start_time_str = data.get('start_time')  # HH:MM or full datetime
    end_time_str = data.get('end_time')
    recurrence_type = data.get('recurrence_type', 'none')
    reminder_minutes = data.get('reminder_minutes')  # INT or None
    participant_ids = data.get('participants', [])  # array of user_ids

    if not title or not event_type or not event_date_str:
        return jsonify({'error': 'Judul, tipe, dan tanggal wajib diisi.'}), 400

    # Event: time is optional, no recurrence, no manual participants, no reminders
    if event_type == 'event':
        recurrence_type = 'none'
        participant_ids = []
        reminder_minutes = None  # Event stamps never get reminders
        # Allow optional time — only validate if partially filled
        if bool(start_time_str) != bool(end_time_str):
            return jsonify({'error': 'Jika mengisi waktu, isi waktu mulai dan selesai.'}), 400
    else:
        if not start_time_str or not end_time_str:
            return jsonify({'error': 'Waktu mulai dan selesai wajib diisi.'}), 400

    # Permission check
    if not is_authorized(user, 'create', event_type):
        return jsonify({'error': 'Anda tidak memiliki izin untuk membuat agenda tipe ini.'}), 403

    team_id = None
    if event_type == 'divisi':
        target_division_id = data.get('target_division_id')

        if user['role'] == 'ketua_bidang':
            # ketua_bidang must specify target division
            if not target_division_id:
                return jsonify({'error': 'Pilih divisi target terlebih dahulu.'}), 400
            # Validate division belongs to their bidang
            db_check = get_db()
            cur_check = db_check.cursor(dictionary=True)
            cur_check.execute("""
                SELECT t.id FROM teams t
                JOIN fields f ON t.field_id = f.id
                WHERE t.id = %s AND t.type = 'division' AND f.leader_id = %s
            """, (int(target_division_id), user['id']))
            valid = cur_check.fetchone()
            cur_check.close()
            if not valid:
                return jsonify({'error': 'Divisi tidak valid atau bukan di bawah bidang Anda.'}), 403
            team_id = int(target_division_id)
        else:
            team_id = get_user_division_team_id(user)
            if not team_id:
                return jsonify({'error': 'Anda harus menjadi anggota atau ketua Divisi.'}), 400

    # Parse dates
    try:
        ev_date = date.fromisoformat(event_date_str)
    except ValueError:
        return jsonify({'error': 'Format tanggal tidak valid.'}), 400

    start_dt = None
    end_dt = None
    if start_time_str and end_time_str:
        try:
            if 'T' in start_time_str:
                start_dt = datetime.fromisoformat(start_time_str)
                end_dt = datetime.fromisoformat(end_time_str)
            else:
                start_dt = datetime.combine(ev_date, datetime.strptime(start_time_str, '%H:%M').time())
                end_dt = datetime.combine(ev_date, datetime.strptime(end_time_str, '%H:%M').time())
        except ValueError:
            return jsonify({'error': 'Format waktu tidak valid.'}), 400

    db = get_db()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            INSERT INTO calendar_events
                (title, start_time, end_time, type, description, created_by, team_id,
                 event_date, recurrence_type, recurrence_parent_id, recurrence_day,
                 recurrence_end_generated, reminder_minutes, is_exception, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, %s, NULL, %s, 0, NOW())
        """, (
            title, start_dt, end_dt, event_type, description,
            user['id'], team_id, ev_date, recurrence_type,
            ev_date.day if recurrence_type != 'none' else None,
            reminder_minutes
        ))
        parent_id = cursor.lastrowid

        # Generate recurrence instances
        if recurrence_type != 'none':
            generate_recurrence_instances(parent_id, db, cursor)

        # Save participants
        if event_type == 'divisi':
            # Auto-populate all division members
            member_ids = get_division_member_ids(team_id, db, cursor)
            for uid in member_ids:
                try:
                    cursor.execute("""
                        INSERT INTO calendar_event_participants (event_id, user_id)
                        VALUES (%s, %s)
                    """, (parent_id, int(uid)))
                except Exception:
                    pass
        elif participant_ids and event_type == 'kegiatan':
            for uid in participant_ids:
                try:
                    cursor.execute("""
                        INSERT INTO calendar_event_participants (event_id, user_id)
                        VALUES (%s, %s)
                    """, (parent_id, int(uid)))
                except Exception:
                    pass  # Skip duplicates

        db.commit()
        return jsonify({'message': 'Agenda berhasil dibuat', 'id': parent_id}), 201
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()


@calendar_bp.route('/api/calendar/<int:event_id>', methods=['DELETE'])
@login_required
def delete_event(event_id):
    user = get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 401

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT * FROM calendar_events WHERE id = %s", (event_id,))
    event = cursor.fetchone()

    if not event:
        cursor.close()
        return jsonify({'error': 'Event tidak ditemukan'}), 404

    # For permission check, get the parent if this is a child
    auth_event = event
    if event['recurrence_parent_id']:
        cursor.execute("SELECT * FROM calendar_events WHERE id = %s", (event['recurrence_parent_id'],))
        parent = cursor.fetchone()
        if parent:
            auth_event = parent

    if not is_authorized(user, 'delete', event['type'], auth_event):
        cursor.close()
        return jsonify({'error': 'Anda tidak memiliki izin menghapus agenda ini.'}), 403

    delete_scope = request.args.get('scope', 'single')  # 'single' or 'upcoming'

    try:
        if delete_scope == 'upcoming':
            # If this IS a parent — delete parent (CASCADE deletes all children)
            if not event['recurrence_parent_id']:
                cursor.execute("DELETE FROM calendar_events WHERE id = %s", (event_id,))
            else:
                # Delete this instance + all future siblings + parent
                parent_id = event['recurrence_parent_id']
                cursor.execute("""
                    DELETE FROM calendar_events
                    WHERE (recurrence_parent_id = %s AND event_date >= %s)
                       OR id = %s
                """, (parent_id, event['event_date'], event_id))
                # If no children left, delete parent too
                cursor.execute("SELECT COUNT(*) as cnt FROM calendar_events WHERE recurrence_parent_id = %s", (parent_id,))
                cnt = cursor.fetchone()['cnt']
                if cnt == 0:
                    cursor.execute("DELETE FROM calendar_events WHERE id = %s", (parent_id,))
        else:
            # Single delete
            if not event['recurrence_parent_id'] and event['recurrence_type'] != 'none':
                # This is a parent with children — delete ALL (parent + children)
                cursor.execute("DELETE FROM calendar_events WHERE id = %s", (event_id,))
            else:
                cursor.execute("DELETE FROM calendar_events WHERE id = %s", (event_id,))

        db.commit()
        return jsonify({'message': 'Agenda berhasil dihapus'}), 200
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()


@calendar_bp.route('/api/calendar/<int:event_id>', methods=['PUT'])
@login_required
def update_event(event_id):
    data = request.json
    user = get_current_user()
    if not user:
        return jsonify({'error': 'User not found'}), 401

    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("SELECT * FROM calendar_events WHERE id = %s", (event_id,))
    event = cursor.fetchone()

    if not event:
        cursor.close()
        return jsonify({'error': 'Event tidak ditemukan'}), 404

    auth_event = event
    if event['recurrence_parent_id']:
        cursor.execute("SELECT * FROM calendar_events WHERE id = %s", (event['recurrence_parent_id'],))
        parent = cursor.fetchone()
        if parent:
            auth_event = parent

    if not is_authorized(user, 'edit', event['type'], auth_event):
        cursor.close()
        return jsonify({'error': 'Anda tidak memiliki izin mengedit agenda ini.'}), 403

    edit_scope = data.get('edit_scope', 'single')  # 'single' or 'upcoming'

    title = data.get('title', event['title'])
    description = data.get('description', event['description'])
    event_date_str = data.get('event_date')
    start_time_str = data.get('start_time')
    end_time_str = data.get('end_time')
    reminder_minutes = data.get('reminder_minutes', event['reminder_minutes'])
    participant_ids = data.get('participants')

    # Parse new event_date if given
    ev_date = date.fromisoformat(event_date_str) if event_date_str else event['event_date']

    start_dt = event['start_time']
    end_dt = event['end_time']
    if start_time_str and end_time_str:
        try:
            if 'T' in start_time_str:
                start_dt = datetime.fromisoformat(start_time_str)
                end_dt = datetime.fromisoformat(end_time_str)
            else:
                start_dt = datetime.combine(ev_date, datetime.strptime(start_time_str, '%H:%M').time())
                end_dt = datetime.combine(ev_date, datetime.strptime(end_time_str, '%H:%M').time())
        except ValueError:
            cursor.close()
            return jsonify({'error': 'Format waktu tidak valid.'}), 400

    # Check if time or date changed (used for reminder reset)
    time_changed = (start_time_str is not None) or (event_date_str is not None)

    try:
        if edit_scope == 'single':
            # Mark as exception and update only this instance
            cursor.execute("""
                UPDATE calendar_events
                SET title=%s, description=%s, event_date=%s,
                    start_time=%s, end_time=%s, reminder_minutes=%s, is_exception=1
                WHERE id=%s
            """, (title, description, ev_date, start_dt, end_dt,
                  reminder_minutes, event_id))

            # Reset sent reminders so the new time triggers a fresh reminder
            if time_changed:
                cursor.execute("""
                    DELETE FROM calendar_reminders_sent WHERE event_id = %s
                """, (event_id,))

        elif edit_scope == 'upcoming':
            parent_id = event['recurrence_parent_id'] or event['id']

            # Update parent
            cursor.execute("""
                UPDATE calendar_events
                SET title=%s, description=%s, start_time=%s, end_time=%s, reminder_minutes=%s
                WHERE id=%s
            """, (title, description, start_dt, end_dt,
                  reminder_minutes, parent_id))

            # Update future non-exception children
            cursor.execute("""
                UPDATE calendar_events
                SET title=%s, description=%s, reminder_minutes=%s
                WHERE recurrence_parent_id=%s AND event_date >= %s AND is_exception=0
            """, (title, description, reminder_minutes,
                  parent_id, event['event_date']))

            # Update time for future non-exception children
            if start_time_str and end_time_str:
                cursor.execute("""
                    SELECT id, event_date FROM calendar_events
                    WHERE recurrence_parent_id=%s AND event_date >= %s AND is_exception=0
                """, (parent_id, event['event_date']))
                children = cursor.fetchall()
                for child in children:
                    child_start = datetime.combine(child['event_date'], start_dt.time()) if start_dt else None
                    child_end = datetime.combine(child['event_date'], end_dt.time()) if end_dt else None
                    cursor.execute("""
                        UPDATE calendar_events SET start_time=%s, end_time=%s WHERE id=%s
                    """, (child_start, child_end, child['id']))

            # Reset sent reminders for parent + future children so new time triggers fresh reminders
            if time_changed:
                cursor.execute("""
                    DELETE FROM calendar_reminders_sent
                    WHERE event_id = %s OR event_id IN (
                        SELECT id FROM calendar_events
                        WHERE recurrence_parent_id = %s AND event_date >= %s
                    )
                """, (parent_id, parent_id, event['event_date']))

            # Update participants
            if event['type'] == 'divisi':
                # Auto-repopulate from current division members
                ev_team_id = event['team_id'] or (auth_event['team_id'] if auth_event else None)
                if ev_team_id:
                    cursor.execute("DELETE FROM calendar_event_participants WHERE event_id = %s", (parent_id,))
                    member_ids = get_division_member_ids(ev_team_id, db, cursor)
                    for uid in member_ids:
                        try:
                            cursor.execute("""
                                INSERT INTO calendar_event_participants (event_id, user_id)
                                VALUES (%s, %s)
                            """, (parent_id, int(uid)))
                        except Exception:
                            pass
            elif participant_ids is not None:
                cursor.execute("DELETE FROM calendar_event_participants WHERE event_id = %s", (parent_id,))
                for uid in participant_ids:
                    try:
                        cursor.execute("""
                            INSERT INTO calendar_event_participants (event_id, user_id)
                            VALUES (%s, %s)
                        """, (parent_id, int(uid)))
                    except Exception:
                        pass

        db.commit()
        return jsonify({'message': 'Agenda berhasil diperbarui'}), 200
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()


# ============================================================
# EVENT DETAIL
# ============================================================

@calendar_bp.route('/api/calendar/<int:event_id>/detail', methods=['GET'])
@login_required
def get_event_detail(event_id):
    db = get_db()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT e.*, u.full_name as creator_name, t.name as team_name
        FROM calendar_events e
        LEFT JOIN users u ON e.created_by = u.id
        LEFT JOIN teams t ON e.team_id = t.id
        WHERE e.id = %s
    """, (event_id,))
    event = cursor.fetchone()

    if not event:
        cursor.close()
        return jsonify({'error': 'Event tidak ditemukan'}), 404

    parent_id = event['recurrence_parent_id'] or event['id']

    # Get participants
    cursor.execute("""
        SELECT p.user_id, u.full_name, u.avatar, u.role
        FROM calendar_event_participants p
        JOIN users u ON p.user_id = u.id
        WHERE p.event_id = %s
    """, (parent_id,))
    participants = cursor.fetchall()

    participant_list = []
    for p in participants:
        participant_list.append({
            'user_id': p['user_id'],
            'full_name': p['full_name'],
            'avatar': p['avatar'],
            'role': p['role']
        })

    result = {
        'id': event['id'],
        'title': event['title'],
        'start_time': event['start_time'].isoformat() if event['start_time'] else None,
        'end_time': event['end_time'].isoformat() if event['end_time'] else None,
        'type': event['type'],
        'description': event['description'],
        'event_date': event['event_date'].isoformat(),
        'created_by': event['created_by'],
        'creator_name': event['creator_name'],
        'team_id': event['team_id'],
        'team_name': event['team_name'],
        'recurrence_type': event['recurrence_type'],
        'recurrence_parent_id': event['recurrence_parent_id'],
        'reminder_minutes': event['reminder_minutes'],
        'is_exception': bool(event['is_exception']),
        'participants': participant_list,
        'participant_count': len(participant_list)
    }

    cursor.close()
    return jsonify(result)


# ============================================================
# PARTICIPANT SEARCH
# ============================================================

@calendar_bp.route('/api/calendar/participants-search', methods=['GET'])
@login_required
def search_participants():
    q = request.args.get('q', '').strip()
    db = get_db()
    cursor = db.cursor(dictionary=True)

    query = """
        SELECT u.id, u.full_name, u.avatar, u.role,
               t.name as team_name, d.name as division_name
        FROM users u
        LEFT JOIN teams t ON u.team_id = t.id
        LEFT JOIN teams d ON u.division_id = d.id
        WHERE u.role != 'superadmin'
    """
    params = []

    if q:
        query += " AND (u.full_name LIKE %s OR u.username LIKE %s)"
        params.extend([f'%{q}%', f'%{q}%'])

    query += " ORDER BY u.full_name ASC LIMIT 50"

    cursor.execute(query, tuple(params))
    users = cursor.fetchall()
    cursor.close()

    return jsonify(users)


@calendar_bp.route('/api/calendar/my-divisions', methods=['GET'])
@login_required
def my_divisions():
    """Get divisions available for current user to create divisi events."""
    user = get_current_user()
    if not user:
        return jsonify([]), 401

    divisions = get_user_divisions_list(user)
    return jsonify(divisions)
