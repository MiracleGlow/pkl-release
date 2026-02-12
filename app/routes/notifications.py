from flask import Blueprint, render_template, request, redirect, url_for, session, jsonify
from app.database import get_db
from app.decorators import login_required
from app.helpers import allowed_file, format_time_label, time_ago, format_indo_date
from app.config import Config
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import os
import mysql.connector
from collections import OrderedDict
import re
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.drawing.image import Image as XlImage
from io import BytesIO
from flask import send_file
import json
from pywebpush import webpush, WebPushException
from app.ai_helper import generate_content as ai_generate

notifications_bp = Blueprint('notifications', __name__)

@notifications_bp.route('/notif')
@login_required
def notif():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    username = session["username"]
    cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
    current_user = cursor.fetchone()
    
    user_id = current_user['id']
    user_role = current_user['role']
    team_id = current_user['team_id']
    division_id = current_user.get('division_id')
    
    core_roles = ['superadmin', 'ketua', 'sekretaris', 'bendahara']
    show_sent_tab = (user_role in core_roles) or (user_role == 'ketua_divisi') or (user_role == 'ketua_bidang')
    
    is_core_int = 1 if user_role in core_roles else 0
    not_superadmin_int = 1 if user_role != 'superadmin' else 0
    team_id_val = team_id if team_id else -1
    division_id_val = division_id if division_id else -1

    core_logic_sql = "1"
    core_params = []
    if user_role == 'superadmin':
        core_logic_sql = "1"
    elif user_role in core_roles:
        core_logic_sql = "(n.target_role IS NULL OR n.target_role = %s)"
        core_params.append(user_role)
    
    query_inbox = f"""
    SELECT n.*, u.username as sender_username, u.full_name as sender_full_name, u.role as sender_role, u.avatar as sender_avatar,
           nread.read_at as read_at, 
           nr.response_type,nr.response_text, nr.confirmation_status,
           n.updated_at as updated_at
    FROM notifications n
    LEFT JOIN users u ON n.sender_id = u.id
    LEFT JOIN notification_reads nread ON n.id = nread.notification_id AND nread.user_id = %s
    LEFT JOIN notification_responses nr ON n.id = nr.notification_id AND nr.user_id = %s AND nr.response_type != 'read'
    WHERE 
       n.category != 'undangan' AND (
       (n.target_type = 'all' AND %s = 1) OR
       (n.target_type = 'core' AND %s = 1 AND {core_logic_sql}) OR
       (n.target_type = 'team' AND n.target_id IN (%s, %s)) OR
       (n.target_type = 'user' AND n.target_id = %s)
       )
    ORDER BY n.created_at DESC
"""
    
    params = [
        user_id, 
        user_id, 
        not_superadmin_int,
        is_core_int
    ]
    params.extend(core_params)
    params.extend([team_id_val, division_id_val, user_id])

    cursor.execute(query_inbox, tuple(params))
    raw_inbox = cursor.fetchall()
    
    inbox_grouped = {}
    unread_count = 0
    
    notifications_list = []

    # Helper cache for team/user names to avoid frequent DB hits in loop
    team_cache = {}
    user_cache = {}
    
    for item in raw_inbox:
        # Unread if no read record AND no response record
        item['is_unread'] = True if not item['read_at'] and not item['response_type'] else False 
        if item['is_unread']: unread_count += 1
        item['time_str'] = item['created_at'].strftime("%H:%M")
        
        # Clean Content
        clean_regex = re.compile('<.*?>')
        clean_text = re.sub(clean_regex, '', item['content'])
        item['clean_content'] = (clean_text[:75] + '...') if len(clean_text) > 75 else clean_text
        
        # NEW: Resolve Sender Display (Full Name + Role)
        s_name = item['sender_full_name'] if item['sender_full_name'] else item['sender_username']
        s_role = item['sender_role'] if item['sender_role'] else 'Member'
        item['sender_display'] = f"{s_name} ({s_role})"

        # NEW: Resolve Target Display
        t_type = item['target_type']
        t_id = item['target_id']
        t_display = "Unknown"
        
        if t_type == 'all':
            t_display = "Semua Anggota"
        elif t_type == 'core':
            t_display = "Core Management"
        elif t_type == 'team':
            if t_id not in team_cache:
                cursor.execute("SELECT name FROM teams WHERE id=%s", (t_id,))
                res = cursor.fetchone()
                team_cache[t_id] = res['name'] if res else "Unknown Team"
            t_display = f"Tim {team_cache[t_id]}"
        elif t_type == 'user':
            if t_id == user_id: # If it's me
                t_display = "Anda"
            else:
                if t_id not in user_cache:
                    cursor.execute("SELECT username, full_name FROM users WHERE id=%s", (t_id,))
                    res = cursor.fetchone()
                    name = res['full_name'] if res and res['full_name'] else (res['username'] if res else "Unknown User")
                    user_cache[t_id] = name
                t_display = user_cache[t_id]
        
        item['target_display'] = t_display

        # New UI Fields
        item['relative_time'] = time_ago(item['created_at'])
        
        # Defaults
        item['ui_icon'] = 'ri-notification-3-line'
        item['ui_color'] = 'blue'
        item['ui_meta'] = None
        item['ui_meta_icon'] = None
        item['ui_bg_class'] = 'bg-blue-100 text-blue-600'
        item['ui_meta_class'] = '' 
        
        cat = item['category']
        if cat == 'pengumuman':
            item['ui_icon'] = 'ri-information-line'
            item['ui_color'] = 'blue'
            item['type_label'] = 'Pengumuman'
            item['ui_bg_class'] = 'bg-blue-500' # Icon BG
            
        elif cat == 'undangan':
            item['ui_icon'] = 'ri-calendar-event-line'
            item['ui_color'] = 'green'
            item['type_label'] = 'Undangan'
            item['ui_bg_class'] = 'bg-green-500'
            if item.get('event_time'):
                # Format: 2 Jan 2026 • 08:00 WIB
                item['ui_meta'] = item['event_time'].strftime("%d %b %Y • %H:%M WIB")
                item['ui_meta_icon'] = 'ri-time-line'
                item['ui_meta_class'] = 'text-green'
                
        elif cat == 'tagihan':
            item['ui_icon'] = 'ri-bank-card-line'
            item['ui_color'] = 'yellow'
            item['type_label'] = 'Tagihan Kas'
            item['ui_bg_class'] = 'bg-yellow-500'
            if item.get('deadline'):
                item['ui_meta'] = "Jatuh tempo: " + item['deadline'].strftime("%d %b %Y")
                item['ui_meta_icon'] = 'ri-wallet-3-line'
                item['ui_meta_class'] = "text-yellow"
                
        elif cat == 'peringatan':
             item['ui_icon'] = 'ri-alarm-warning-line'
             item['ui_color'] = 'red'
             item['type_label'] = 'Peringatan'
             item['ui_bg_class'] = 'bg-red-500'
             if item.get('response_type'):
                 item['ui_meta'] = "Sudah ditanggapi"
                 item['ui_meta_icon'] = 'ri-check-double-line'
                 item['ui_meta_class'] = "text-green"
             else:
                 item['ui_meta'] = "Tindakan diperlukan segera"
                 item['ui_meta_icon'] = 'ri-error-warning-fill'
                 item['ui_meta_class'] = "text-red"

        elif cat == 'pengingat':
             item['ui_icon'] = 'ri-notification-3-line'
             item['ui_color'] = 'purple'
             item['type_label'] = 'Pengingat'
             item['ui_bg_class'] = 'bg-purple-500'
             if item.get('event_time'):
                 item['ui_meta'] = item['event_time'].strftime("%d %b %Y • %H:%M WIB")
                 item['ui_meta_icon'] = 'ri-time-line'
                 item['ui_meta_class'] = 'text-purple'
             else:
                 item['ui_meta'] = "Pengingat kegiatan"
                 item['ui_meta_icon'] = 'ri-calendar-check-line'
                 item['ui_meta_class'] = 'text-purple'
             
        # Format Dates needed for UI
        if item.get('event_time'):
             item['event_time_str'] = item['event_time'].strftime("%d %B %Y, %H:%M")
             item['event_day_str'] = format_indo_date(item['event_time'])
             item['event_clock_str'] = item['event_time'].strftime("%H.%M WIB")
             item['event_time_iso'] = item['event_time'].strftime('%Y-%m-%dT%H:%M')
        else:
             item['event_time_str'] = ''
             item['event_day_str'] = ''
             item['event_clock_str'] = ''
             item['event_time_iso'] = ''
             
        if item['deadline']:
            item['deadline_iso'] = item['deadline'].isoformat()
            item['deadline_str'] = item['deadline'].strftime("%d %B %Y, %H:%M")
        else:
            item['deadline_iso'] = ''
            item['deadline_str'] = ''
            
        group_label = format_time_label(item['created_at'])
        if group_label not in inbox_grouped:
            inbox_grouped[group_label] = []
        inbox_grouped[group_label].append(item)
        notifications_list.append(item)

    sent_notifs = []
    responses_grouped = OrderedDict() 
    
    if show_sent_tab:
        cursor.execute("""
            SELECT n.*, n.created_at, n.updated_at
            FROM notifications n 
            WHERE n.sender_id = %s AND n.category != 'undangan'
            ORDER BY n.created_at DESC
        """, (user_id,))
        raw_sent = cursor.fetchall()
        
        for item in raw_sent:
            item['time_str'] = item['created_at'].strftime("%H:%M")
            item['group_label'] = format_time_label(item['created_at'])
            
            # 1. Resolve Target Display
            t_type = item['target_type']
            t_id = item['target_id']
            t_display = "Unknown"
            
            if t_type == 'all':
                t_display = "Semua Anggota"
            elif t_type == 'core':
                t_display = "Core Management"
            elif t_type == 'team':
                if t_id not in team_cache:
                    cursor.execute("SELECT name FROM teams WHERE id=%s", (t_id,))
                    res = cursor.fetchone()
                    team_cache[t_id] = res['name'] if res else "Unknown Team"
                t_display = f"Tim {team_cache[t_id]}"
            elif t_type == 'user':
                if t_id == user_id:
                    t_display = "Anda"
                else:
                    if t_id not in user_cache:
                        cursor.execute("SELECT username, full_name FROM users WHERE id=%s", (t_id,))
                        res = cursor.fetchone()
                        name = res['full_name'] if res and res['full_name'] else (res['username'] if res else "Unknown User")
                        user_cache[t_id] = name
                    t_display = user_cache[t_id]
            
            item['target_display'] = t_display
            
            # 2. Sender Display (It is me)
            u_name = current_user['full_name'] if current_user['full_name'] else current_user['username']
            item['sender_display'] = f"{u_name} ({current_user['role']})"

            # 3. Format Dates
            if item.get('event_time'):
                 item['event_time_str'] = item['event_time'].strftime("%d %B %Y, %H:%M")
                 item['event_day_str'] = format_indo_date(item['event_time'])
                 item['event_clock_str'] = item['event_time'].strftime("%H.%M WIB")
                 item['event_time_iso'] = item['event_time'].strftime('%Y-%m-%dT%H:%M')
            else:
                 item['event_time_str'] = ''
                 item['event_day_str'] = ''
                 item['event_clock_str'] = ''
                 item['event_time_iso'] = ''
                 
            if item['deadline']:
                item['deadline_iso'] = item['deadline'].isoformat()
                item['deadline_str'] = item['deadline'].strftime("%d %B %Y, %H:%M")
            else:
                item['deadline_iso'] = ''
                item['deadline_str'] = ''

            # 4. Content Cleaning (Optional but good for UI consistency)
            clean_regex = re.compile('<.*?>')
            clean_text = re.sub(clean_regex, '', item['content'])
            item['clean_content'] = (clean_text[:75] + '...') if len(clean_text) > 75 else clean_text

            sent_notifs.append(item)
            
        query_responses = """
            SELECT 
                n.id as notification_id,
                n.title as notification_title,
                n.category as notification_category,
                n.confirmation_deadline,
                r.id as response_id,
                r.response_type,
                r.response_text,
                r.confirmation_status,
                r.created_at as response_time,
                u.username as responder_name,
                u.avatar as responder_avatar,
                u.id as responder_id
            FROM notification_responses r
            JOIN notifications n ON r.notification_id = n.id
            JOIN users u ON r.user_id = u.id
            WHERE n.sender_id = %s
            ORDER BY n.created_at DESC, r.created_at DESC
        """
        cursor.execute(query_responses, (user_id,))
        raw_responses = cursor.fetchall()
        
        # Helper to get attachments
        def get_attachments(entity_type, entity_id):
            cursor.execute("SELECT file_path, file_name, is_external_link FROM task_attachments WHERE entity_type=%s AND entity_id=%s", (entity_type, entity_id))
            return cursor.fetchall()

        # Helper to get target users
        def get_target_users(notif):
            t_type = notif['target_type']
            t_id = notif['target_id']
            if t_type == 'user':
                cursor.execute("SELECT id, username, avatar FROM users WHERE id=%s", (t_id,))
                return cursor.fetchall()
            elif t_type == 'team':
                cursor.execute("SELECT id, username, avatar FROM users WHERE team_id=%s", (t_id,))
                return cursor.fetchall()
            elif t_type == 'core':
                cursor.execute("SELECT id, username, avatar FROM users WHERE role IN ('superadmin','ketua','sekretaris','bendahara')")
                return cursor.fetchall()
            elif t_type == 'all':
                cursor.execute("SELECT id, username, avatar FROM users WHERE role != 'superadmin'")
                return cursor.fetchall()
            return []

        # Helper to get read statuses for a notification
        def get_read_statuses(notif_id):
            cursor.execute("SELECT user_id, read_at FROM notification_reads WHERE notification_id=%s", (notif_id,))
            return {row['user_id']: row['read_at'] for row in cursor.fetchall()}

        # Pre-process actual responses to a map
        actual_responses_map = {}
        for res in raw_responses:
            notif_id = res['notification_id']
            if notif_id not in actual_responses_map:
                actual_responses_map[notif_id] = []
            
            # Formatting time
            res['response_time_str'] = res['response_time'].strftime('%d %b, %H:%M')
            
            # Logic specific for 'undangan'
            res['attachments'] = []
            
            if res['notification_category'] == 'undangan':
                # IF Izin, get attachment
                if res['response_type'] == 'izin':
                     res['attachments'] = get_attachments('response', res['response_id'])
            
            actual_responses_map[notif_id].append(res)

        # Build responses_grouped iterating sent_notifs (Main Logic)
        for notif in sent_notifs:
            nid = notif['id']
            # Only add to list if it has responses OR is 'undangan'
            has_responses = nid in actual_responses_map
            is_invitation = (notif['category'] == 'undangan')
            
            if has_responses or is_invitation:
                responses_grouped[nid] = {
                    'title': notif['title'],
                    'category': notif['category'],
                    'confirmation_deadline': notif['confirmation_deadline'].isoformat() if notif['confirmation_deadline'] else None,
                    'responses': []
                }
                
                # Add existing responses
                if nid in actual_responses_map:
                    responses_grouped[nid]['responses'].extend(actual_responses_map[nid])
                
                # If Undangan, fill gaps and check for READ status
                if is_invitation:
                    current_responders = {r['responder_id'] for r in responses_grouped[nid]['responses']}
                    targets = get_target_users(notif)
                    read_statuses = get_read_statuses(nid) # Map: user_id -> read_at
                    
                    # Check confirmation deadline status
                    deadline_passed = False
                    if notif['confirmation_deadline'] and datetime.now() > notif['confirmation_deadline']:
                        deadline_passed = True

                    for t in targets:
                        if t['id'] not in current_responders:
                             
                             # Default Dummy
                             dummy_type = 'pending'
                             dummy_text = 'Belum menanggapi'
                             dummy_time = '-'
                             
                             # CHECK READ STATUS
                             # Logic: Show READ only if deadline NOT passed.
                             if t['id'] in read_statuses:
                                 if not deadline_passed:
                                     dummy_type = 'read'
                                     dummy_text = 'Sudah dilihat'
                                     dummy_time = read_statuses[t['id']].strftime('%d %b, %H:%M')
                                 # If deadline passed, it stays as 'pending' (or whatever default) 
                                 # essentially hiding the 'read' status as requested.

                             dummy = {
                                 'notification_id': nid,
                                 'response_id': None,
                                 'response_type': dummy_type, 
                                 'response_text': dummy_text,
                                 'confirmation_status': None,
                                 'response_time_str': dummy_time,
                                 'responder_name': t['username'],
                                 'responder_avatar': t['avatar'],
                                 'responder_id': t['id'],
                                 'attachments': [],
                                 'progress': None
                             }
                             responses_grouped[nid]['responses'].append(dummy)
        
        # Calculate response stats for each sent notification
        for notif in sent_notifs:
            nid = notif['id']
            if nid in responses_grouped:
                responses = responses_grouped[nid]['responses']
                notif['response_count'] = len(responses)
                notif['hadir_count'] = sum(1 for r in responses if r['response_type'] == 'hadir' and r.get('confirmation_status') == 'approved')
                notif['izin_count'] = sum(1 for r in responses if r['response_type'] == 'izin' and r.get('confirmation_status') == 'approved')
                notif['pending_count'] = sum(1 for r in responses if r['response_type'] in ('pending', 'read'))
                notif['terima_count'] = sum(1 for r in responses if r['response_type'] == 'terima')
                notif['tolak_count'] = sum(1 for r in responses if r['response_type'] == 'tolak')
                notif['has_responses'] = True
            else:
                notif['response_count'] = 0
                notif['hadir_count'] = 0
                notif['izin_count'] = 0
                notif['pending_count'] = 0
                notif['terima_count'] = 0
                notif['tolak_count'] = 0
                notif['has_responses'] = False
            
    context = {
        'page_title': 'Notifikasi',
        'active_page': 'notif',
        'inbox_grouped': inbox_grouped,
        'unread_count': unread_count,
        'notifications_list': notifications_list,
        'sent_notifs': sent_notifs,
        'show_sent_tab': show_sent_tab,
        'responses_grouped': responses_grouped
    }
    
    return render_template("notif.html", username=session["username"], **context)


@notifications_bp.route('/undangan')
@login_required
def undangan():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    username = session["username"]
    cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
    current_user = cursor.fetchone()
    
    user_id = current_user['id']
    user_role = current_user['role']
    team_id = current_user['team_id']
    division_id = current_user.get('division_id')
    
    core_roles = ['superadmin', 'ketua', 'sekretaris', 'bendahara']
    show_sent_tab = (user_role in core_roles) or (user_role == 'ketua_divisi') or (user_role == 'ketua_bidang')
    
    is_core_int = 1 if user_role in core_roles else 0
    not_superadmin_int = 1 if user_role != 'superadmin' else 0
    team_id_val = team_id if team_id else -1
    division_id_val = division_id if division_id else -1

    core_logic_sql = "1"
    core_params = []
    if user_role == 'superadmin':
        core_logic_sql = "1"
    elif user_role in core_roles:
        core_logic_sql = "(n.target_role IS NULL OR n.target_role = %s)"
        core_params.append(user_role)
    
    query_inbox = f"""
    SELECT n.*, u.username as sender_username, u.full_name as sender_full_name, u.role as sender_role, u.avatar as sender_avatar,
           nread.read_at as read_at, 
           nr.response_type, nr.response_text, nr.confirmation_status,
           n.updated_at as updated_at
    FROM notifications n
    LEFT JOIN users u ON n.sender_id = u.id
    LEFT JOIN notification_reads nread ON n.id = nread.notification_id AND nread.user_id = %s
    LEFT JOIN notification_responses nr ON n.id = nr.notification_id AND nr.user_id = %s AND nr.response_type != 'read'
    WHERE n.category = 'undangan' AND (
       (n.target_type = 'all' AND %s = 1) OR
       (n.target_type = 'core' AND %s = 1 AND {core_logic_sql}) OR
       (n.target_type = 'team' AND n.target_id IN (%s, %s)) OR
       (n.target_type = 'user' AND n.target_id = %s)
    )
    ORDER BY n.created_at DESC
    """
    
    params = [user_id, user_id, not_superadmin_int, is_core_int]
    params.extend(core_params)
    params.extend([team_id_val, division_id_val, user_id])

    cursor.execute(query_inbox, tuple(params))
    raw_inbox = cursor.fetchall()
    
    unread_count = 0
    notifications_list = []
    team_cache = {}
    user_cache = {}
    
    for item in raw_inbox:
        item['is_unread'] = True if not item['read_at'] and not item['response_type'] else False 
        if item['is_unread']:
            unread_count += 1
        item['time_str'] = item['created_at'].strftime("%H:%M")
        
        clean_regex = re.compile('<.*?>')
        clean_text = re.sub(clean_regex, '', item['content'])
        item['clean_content'] = (clean_text[:75] + '...') if len(clean_text) > 75 else clean_text
        
        s_name = item['sender_full_name'] if item['sender_full_name'] else item['sender_username']
        s_role = item['sender_role'] if item['sender_role'] else 'Member'
        item['sender_display'] = f"{s_name} ({s_role})"

        t_type = item['target_type']
        t_id = item['target_id']
        if t_type == 'all':
            t_display = "Semua Anggota"
        elif t_type == 'core':
            t_display = "Core Management"
        elif t_type == 'team':
            if t_id not in team_cache:
                cursor.execute("SELECT name FROM teams WHERE id=%s", (t_id,))
                res = cursor.fetchone()
                team_cache[t_id] = res['name'] if res else "Unknown Team"
            t_display = f"Tim {team_cache[t_id]}"
        elif t_type == 'user':
            if t_id == user_id:
                t_display = "Anda"
            else:
                if t_id not in user_cache:
                    cursor.execute("SELECT username, full_name FROM users WHERE id=%s", (t_id,))
                    res = cursor.fetchone()
                    name = res['full_name'] if res and res['full_name'] else (res['username'] if res else "Unknown User")
                    user_cache[t_id] = name
                t_display = user_cache[t_id]
        else:
            t_display = "Unknown"
        item['target_display'] = t_display

        item['relative_time'] = time_ago(item['created_at'])
        
        # Undangan-specific UI
        item['ui_icon'] = 'ri-calendar-event-line'
        item['ui_bg_class'] = 'bg-green-500'
        
        if item.get('event_time'):
            item['event_time_str'] = item['event_time'].strftime("%d %B %Y, %H:%M")
            item['event_day_str'] = format_indo_date(item['event_time'])
            item['event_clock_str'] = item['event_time'].strftime("%H.%M WIB")
            item['event_time_iso'] = item['event_time'].strftime('%Y-%m-%dT%H:%M')
            item['ui_meta'] = item['event_time'].strftime("%d %b %Y • %H:%M WIB")
            item['ui_meta_icon'] = 'ri-time-line'
            item['ui_meta_class'] = 'text-green'
        else:
            item['event_time_str'] = ''
            item['event_day_str'] = ''
            item['event_clock_str'] = ''
            item['event_time_iso'] = ''
            item['ui_meta'] = ''
            item['ui_meta_icon'] = ''
            item['ui_meta_class'] = ''
             
        if item['deadline']:
            item['deadline_iso'] = item['deadline'].isoformat()
            item['deadline_str'] = item['deadline'].strftime("%d %B %Y, %H:%M")
        else:
            item['deadline_iso'] = ''
            item['deadline_str'] = ''

        notifications_list.append(item)

    # === SENT TAB ===
    sent_notifs = []
    responses_grouped = OrderedDict()
    
    if show_sent_tab:
        cursor.execute("""
            SELECT n.*, n.created_at, n.updated_at
            FROM notifications n 
            WHERE n.sender_id = %s AND n.category = 'undangan'
            ORDER BY n.created_at DESC
        """, (user_id,))
        raw_sent = cursor.fetchall()
        
        for item in raw_sent:
            item['time_str'] = item['created_at'].strftime("%H:%M")
            item['group_label'] = format_time_label(item['created_at'])
            
            t_type = item['target_type']
            t_id = item['target_id']
            if t_type == 'all':
                t_display = "Semua Anggota"
            elif t_type == 'core':
                t_display = "Core Management"
            elif t_type == 'team':
                if t_id not in team_cache:
                    cursor.execute("SELECT name FROM teams WHERE id=%s", (t_id,))
                    res = cursor.fetchone()
                    team_cache[t_id] = res['name'] if res else "Unknown Team"
                t_display = f"Tim {team_cache[t_id]}"
            elif t_type == 'user':
                if t_id == user_id:
                    t_display = "Anda"
                else:
                    if t_id not in user_cache:
                        cursor.execute("SELECT username, full_name FROM users WHERE id=%s", (t_id,))
                        res = cursor.fetchone()
                        name = res['full_name'] if res and res['full_name'] else (res['username'] if res else "Unknown User")
                        user_cache[t_id] = name
                    t_display = user_cache[t_id]
            else:
                t_display = "Unknown"
            item['target_display'] = t_display
            
            u_name = current_user['full_name'] if current_user['full_name'] else current_user['username']
            item['sender_display'] = f"{u_name} ({current_user['role']})"

            if item.get('event_time'):
                item['event_time_str'] = item['event_time'].strftime("%d %B %Y, %H:%M")
                item['event_day_str'] = format_indo_date(item['event_time'])
                item['event_clock_str'] = item['event_time'].strftime("%H.%M WIB")
                item['event_time_iso'] = item['event_time'].strftime('%Y-%m-%dT%H:%M')
            else:
                item['event_time_str'] = ''
                item['event_day_str'] = ''
                item['event_clock_str'] = ''
                item['event_time_iso'] = ''
                 
            if item['deadline']:
                item['deadline_iso'] = item['deadline'].isoformat()
                item['deadline_str'] = item['deadline'].strftime("%d %B %Y, %H:%M")
            else:
                item['deadline_iso'] = ''
                item['deadline_str'] = ''

            clean_regex = re.compile('<.*?>')
            clean_text = re.sub(clean_regex, '', item['content'])
            item['clean_content'] = (clean_text[:75] + '...') if len(clean_text) > 75 else clean_text

            sent_notifs.append(item)
            
        # Response data (same logic as notif route)
        query_responses = """
            SELECT 
                n.id as notification_id,
                n.title as notification_title,
                n.category as notification_category,
                n.confirmation_deadline,
                r.id as response_id,
                r.response_type,
                r.response_text,
                r.confirmation_status,
                r.created_at as response_time,
                u.username as responder_name,
                u.avatar as responder_avatar,
                u.id as responder_id
            FROM notification_responses r
            JOIN notifications n ON r.notification_id = n.id
            JOIN users u ON r.user_id = u.id
            WHERE n.sender_id = %s AND n.category = 'undangan'
            ORDER BY n.created_at DESC, r.created_at DESC
        """
        cursor.execute(query_responses, (user_id,))
        raw_responses = cursor.fetchall()
        
        def get_attachments(entity_type, entity_id):
            cursor.execute("SELECT file_path, file_name, is_external_link FROM task_attachments WHERE entity_type=%s AND entity_id=%s", (entity_type, entity_id))
            return cursor.fetchall()

        def get_target_users(notif):
            t_type = notif['target_type']
            t_id = notif['target_id']
            if t_type == 'user':
                cursor.execute("SELECT id, username, avatar FROM users WHERE id=%s", (t_id,))
                return cursor.fetchall()
            elif t_type == 'team':
                cursor.execute("SELECT id, username, avatar FROM users WHERE team_id=%s", (t_id,))
                return cursor.fetchall()
            elif t_type == 'core':
                cursor.execute("SELECT id, username, avatar FROM users WHERE role IN ('superadmin','ketua','sekretaris','bendahara')")
                return cursor.fetchall()
            elif t_type == 'all':
                cursor.execute("SELECT id, username, avatar FROM users WHERE role != 'superadmin'")
                return cursor.fetchall()
            return []

        def get_read_statuses(notif_id):
            cursor.execute("SELECT user_id, read_at FROM notification_reads WHERE notification_id=%s", (notif_id,))
            return {row['user_id']: row['read_at'] for row in cursor.fetchall()}

        actual_responses_map = {}
        for res in raw_responses:
            notif_id = res['notification_id']
            if notif_id not in actual_responses_map:
                actual_responses_map[notif_id] = []
            res['response_time_str'] = res['response_time'].strftime('%d %b, %H:%M')
            res['attachments'] = []
            if res['response_type'] == 'izin':
                res['attachments'] = get_attachments('response', res['response_id'])
            actual_responses_map[notif_id].append(res)

        for notif in sent_notifs:
            nid = notif['id']
            has_responses = nid in actual_responses_map
            
            responses_grouped[nid] = {
                'title': notif['title'],
                'category': 'undangan',
                'confirmation_deadline': notif['confirmation_deadline'].isoformat() if notif.get('confirmation_deadline') else None,
                'responses': []
            }
            
            if nid in actual_responses_map:
                responses_grouped[nid]['responses'].extend(actual_responses_map[nid])
            
            current_responders = {r['responder_id'] for r in responses_grouped[nid]['responses']}
            targets = get_target_users(notif)
            read_statuses = get_read_statuses(nid)
            
            deadline_passed = False
            if notif.get('confirmation_deadline') and datetime.now() > notif['confirmation_deadline']:
                deadline_passed = True

            for t in targets:
                if t['id'] not in current_responders:
                    dummy_type = 'pending'
                    dummy_text = 'Belum menanggapi'
                    dummy_time = '-'
                    
                    if t['id'] in read_statuses:
                        if not deadline_passed:
                            dummy_type = 'read'
                            dummy_text = 'Sudah dilihat'
                            dummy_time = read_statuses[t['id']].strftime('%d %b, %H:%M')

                    dummy = {
                        'notification_id': nid,
                        'response_id': None,
                        'response_type': dummy_type, 
                        'response_text': dummy_text,
                        'confirmation_status': None,
                        'response_time_str': dummy_time,
                        'responder_name': t['username'],
                        'responder_avatar': t['avatar'],
                        'responder_id': t['id'],
                        'attachments': [],
                        'progress': None
                    }
                    responses_grouped[nid]['responses'].append(dummy)
        
        for notif in sent_notifs:
            nid = notif['id']
            if nid in responses_grouped:
                responses = responses_grouped[nid]['responses']
                notif['response_count'] = len(responses)
                notif['hadir_count'] = sum(1 for r in responses if r['response_type'] == 'hadir' and r.get('confirmation_status') == 'approved')
                notif['izin_count'] = sum(1 for r in responses if r['response_type'] == 'izin' and r.get('confirmation_status') == 'approved')
                notif['pending_count'] = sum(1 for r in responses if r['response_type'] in ('pending', 'read'))
                notif['has_responses'] = True
            else:
                notif['response_count'] = 0
                notif['hadir_count'] = 0
                notif['izin_count'] = 0
                notif['pending_count'] = 0
                notif['has_responses'] = False
            
    context = {
        'page_title': 'Undangan',
        'active_page': 'undangan',
        'unread_count': unread_count,
        'notifications_list': notifications_list,
        'sent_notifs': sent_notifs,
        'show_sent_tab': show_sent_tab,
        'responses_grouped': responses_grouped
    }
    
    return render_template("undangan.html", username=session["username"], **context)


@notifications_bp.route('/api/upload_notif_image', methods=['POST'])
@login_required
def upload_notif_image():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file'}), 400

    if file:
        timestamp = int(datetime.now().timestamp()) 
        filename = secure_filename(f"{timestamp}_{file.filename}")
        
        if not os.path.exists(Config.UPLOAD_FOLDER):
            os.makedirs(Config.UPLOAD_FOLDER)

        filepath = os.path.join(Config.UPLOAD_FOLDER, filename)
        file.save(filepath)
        
        url = url_for('static', filename=f'uploads/notifications/images/{filename}')
        return jsonify({'url': url})

@notifications_bp.route('/api/generate_notif_content', methods=['POST'])
@login_required
def generate_notif_content():
    """Generate notification content using Gemini AI based on context."""
    data = request.get_json()
    
    title = data.get('title', '')
    category = data.get('category', 'pengumuman')
    event_time = data.get('event_time', '')
    location = data.get('location', '')
    purpose = data.get('purpose', '')
    target = data.get('target', '')
    
    # Build prompt based on category
    if category == 'undangan':
        prompt = f"""Buatkan isi pesan undangan resmi organisasi dengan format HTML sederhana (gunakan tag <p>, <b>, <br> saja, jangan gunakan heading).

Konteks undangan:
- Judul: {title}
- Waktu Acara: {event_time}
- Lokasi: {location}
- Keperluan/Agenda: {purpose}
- Ditujukan kepada: {target}

Instruksi:
1. Buat pembukaan yang sopan dan formal
2. Sampaikan informasi inti undangan dengan jelas  
3. Cantumkan detail waktu dan tempat
4. Tutup dengan harapan kehadiran
5. Gunakan bahasa Indonesia yang baku dan sopan
6. Jangan sertakan salam penutup karena akan ditambahkan otomatis oleh sistem
7. Maksimal 3-4 paragraf pendek"""
    
    elif category == 'peringatan':
        prompt = f"""Buatkan isi pesan peringatan resmi organisasi dengan format HTML sederhana (gunakan tag <p>, <b>, <br> saja).

Konteks:
- Judul: {title}
- Ditujukan kepada: {target}

Instruksi:
1. Sampaikan peringatan dengan tegas namun tetap sopan
2. Jelaskan hal yang perlu diperhatikan
3. Berikan arahan atau tindakan yang diharapkan
4. Gunakan bahasa Indonesia yang baku
5. Maksimal 2-3 paragraf"""
    
    else:  # pengumuman
        prompt = f"""Buatkan isi pengumuman resmi organisasi dengan format HTML sederhana (gunakan tag <p>, <b>, <br> saja).

Konteks:
- Judul: {title}
- Ditujukan kepada: {target}

Instruksi:
1. Buat pembukaan yang menarik perhatian
2. Sampaikan informasi pengumuman dengan jelas
3. Tutup dengan ajakan atau harapan
4. Gunakan bahasa Indonesia yang baku dan komunikatif
5. Maksimal 2-3 paragraf"""

    system_instruction = os.environ.get(
        "GEMINI_NOTIF_INSTRUCTION", 
        "Kamu adalah asisten penulisan profesional untuk organisasi. Hasilkan konten yang sopan, formal, dan sesuai konteks. Output langsung HTML tanpa markdown code block."
    )
    
    result = ai_generate(
        prompt=prompt,
        system_instruction=system_instruction
    )
    
    if result['success']:
        return jsonify({'content': result['content']})
    else:
        return jsonify({'error': result['error']}), 200

@notifications_bp.route('/tambahnotif', methods=['GET', 'POST'])
@login_required
def tambahnotif():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    username = session["username"]
    cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
    current_user = cursor.fetchone()
    user_role = current_user['role']

    core_roles = ['superadmin', 'ketua', 'sekretaris', 'bendahara']
    is_core = current_user['role'] in core_roles
    is_tl = current_user['role'] == 'ketua_divisi'

    is_kb = current_user['role'] == 'ketua_bidang'

    if not (is_core or is_tl or is_kb):
         return render_template("403.html", message="Anda tidak memiliki akses."), 403

    if request.method == 'POST':
        title = request.form['title']
        category = request.form['category'] 
        raw_targets = request.form['target_audiens']
        content = request.form['content']
        event_time_str = request.form.get('event_time')
        
        targets = raw_targets.split(',') if raw_targets else []
        # user_role defined at top scope now

        # --- PERMISSION VALIDATION ---
        # 1. Category Validation
        allowed_cats = []
        if user_role in ['bendahara', 'superadmin']:
            allowed_cats = ['pengumuman', 'undangan', 'tagihan', 'peringatan']
        elif user_role in ['ketua', 'sekretaris', 'ketua_bidang', 'ketua_divisi']:
            allowed_cats = ['pengumuman', 'undangan', 'peringatan']
        
        if category not in allowed_cats:
             return "Anda tidak memiliki izin untuk kategori ini.", 403

        # 2. Target Validation (Scope)
        my_field_id = None
        if user_role == 'ketua_bidang':
             cursor.execute("SELECT id FROM fields WHERE leader_id = %s", (current_user['id'],))
             f = cursor.fetchone()
             if f: my_field_id = f['id']
        
        my_div_id = current_user.get('division_id')

        valid_targets = []
        
        for target in targets:
            # Parse target
            t_type = 'unknown'
            t_id = 0
            t_role = None
            
            if target == 'all': 
                t_type = 'all'
            elif target == 'core': 
                t_type = 'core'
            elif target.startswith('role_'):
                t_type = 'core'
                t_role = target.split('_')[1]
            elif target.startswith('team_'):
                t_type = 'team'
                t_id = int(target.split('_')[1])
            elif target.startswith('user_'):
                t_type = 'user'
                t_id = int(target.split('_')[1])
            
            # Check Permission
            is_valid = False
            
            if is_core:
                is_valid = True # Core can send to anything
                
            elif user_role == 'ketua_bidang' and my_field_id:
                # Target: Ketua Divisi (in field), Divisi (in field), Core
                if t_type == 'core': 
                    is_valid = True
                elif t_type == 'team':
                    # Check if team is division in my field
                    cursor.execute("SELECT id FROM teams WHERE id=%s AND field_id=%s AND type='division'", (t_id, my_field_id))
                    if cursor.fetchone(): is_valid = True
                elif t_type == 'user':
                    # Check if user is Ketua Divisi in my field
                    cursor.execute("""
                        SELECT u.id FROM users u 
                        JOIN teams t ON u.division_id = t.id 
                        WHERE u.id=%s AND u.role='ketua_divisi' AND t.field_id=%s
                    """, (t_id, my_field_id))
                    if cursor.fetchone(): is_valid = True
            
            elif is_tl and my_div_id: # Ketua Divisi
                # Target: Anggota divisi, Core
                
                if t_type == 'core':
                     is_valid = True
                elif t_type == 'team':
                     # Only my division
                     if t_id == my_div_id: is_valid = True
                elif t_type == 'user':
                     # Only my members
                     cursor.execute("SELECT id FROM users WHERE id=%s AND division_id=%s", (t_id, my_div_id))
                     if cursor.fetchone(): is_valid = True
            
            if is_valid:
                valid_targets.append(target)
            else:
                 print(f"Skipping invalid target {target} for role {user_role}")

        if not valid_targets:
             return "Target audiens tidak valid atau tidak ada yang diizinkan.", 403
             
        # Use valid_targets for processing loop
        targets = valid_targets
        event_time = event_time_str if event_time_str else None
        
        completion_deadline = request.form.get('deadline') if request.form.get('deadline') else None
        confirm_deadline_str = request.form.get('confirmation_deadline')
        confirm_deadline = confirm_deadline_str if confirm_deadline_str else None

        # Logic for Default Confirmation Deadline (Event Time + 24h)
        if category == 'undangan' and event_time and not confirm_deadline:
             try:
                 et = datetime.fromisoformat(event_time)
                 cd = et + timedelta(hours=24)
                 confirm_deadline = cd.strftime('%Y-%m-%dT%H:%M')
             except ValueError:
                 pass # failed to parse, ignore default logic

        # targets = raw_targets.split(',') # REMOVED: Do not reset targets, use valid_targets
        
        location = request.form.get('location')
        purpose = request.form.get('purpose')
        
        try:
            all_recipient_ids = set()
            for target in targets:
                target_type = None
                target_id = None
                target_role = None # New variable for role-based core targets
                
                if target == 'all':
                    if is_core: target_type = 'all'
                    else: continue 

                elif target == 'core':
                    target_type = 'core'
                    # target_role remains None implies All Core
                
                elif target.startswith('role_'):
                     # Handle role_ketua, role_sekretaris, role_bendahara
                     role_name = target.split('_')[1]
                     if is_core or is_tl: # TL allows reporting to Core
                         target_type = 'core'
                         target_role = role_name
                         
                elif target.startswith('team_'):
                    tid = int(target.split('_')[1])
                    # Allow if Core OR (TL and tid matches division_id)
                    # Note: TL might want to send to Regular team if they are part of it? 
                    # Usually TL sends to their Division.
                    if is_core:
                         target_type = 'team'
                         target_id = tid
                    elif is_tl:
                         # Check if tid matches division_id OR team_id
                         allowed_ids = []
                         if current_user.get('division_id'): allowed_ids.append(current_user['division_id'])
                         if current_user.get('team_id'): allowed_ids.append(current_user['team_id'])
                         
                         if tid in allowed_ids:
                             target_type = 'team'
                             target_id = tid
                
                elif target.startswith('user_'):
                    uid = int(target.split('_')[1])
                    target_type = 'user'
                    target_id = uid

                if target_type:
                    cursor.execute("""
                        INSERT INTO notifications (sender_id, title, category, content, target_type, target_id, target_role, deadline, confirmation_deadline, event_time, location, purpose)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (current_user['id'], title, category, content, target_type, target_id, target_role, completion_deadline, confirm_deadline, event_time, location, purpose))
            
                    if target_type == 'user':
                        all_recipient_ids.add(target_id)
                    elif target_type == 'team':
                         # Fetch members from BOTH division_id and team_id matching target
                         cursor.execute("SELECT id FROM users WHERE team_id=%s OR division_id=%s", (target_id, target_id))
                         for r in cursor.fetchall(): all_recipient_ids.add(r['id'])
                    elif target_type == 'core':
                         if target_role:
                             # Specific Role in Core
                             # Note: Superadmin should probably always get it too? 
                             # User said: "user yang memiliki role sama akan menerima". 
                             # We'll stick to role match + superadmin for safety/monitoring usually, but let's stick to strict match first.
                             # Actually, let's include superadmin in all core messages?
                             # Let's target specific role.
                             cursor.execute("SELECT id FROM users WHERE role = %s OR role = 'superadmin'", (target_role,))
                         else:
                             # All Core
                             cursor.execute("SELECT id FROM users WHERE role IN ('superadmin','ketua','sekretaris','bendahara')")
                         
                         for r in cursor.fetchall(): all_recipient_ids.add(r['id'])
                    elif target_type == 'all':
                         cursor.execute("SELECT id FROM users WHERE role != 'superadmin'")
                         for r in cursor.fetchall(): all_recipient_ids.add(r['id'])
            
            db.commit()

            try:
                for pid in all_recipient_ids:
                    if pid != current_user['id']:
                        send_push_notification(pid, title, (content[:100] + '...') if len(content) > 100 else content, category=category)
            except Exception as e:
                print(f"Error sending push batch: {e}")

            return redirect(url_for('notifications.notif'))
        except Exception as e:
            db.rollback()
            print(f"Error: {e}")

    # --- PERMISSION & OPTIONS LOGIC ---
    audience_options = []
    allowed_categories = []
    
    # 1. Categories
    # "Tagihan hanya bisa dibuat/diedit oleh bendahara" (and Superadmin for safety)
    if user_role in ['bendahara', 'superadmin']:
        allowed_categories = ['pengumuman', 'undangan', 'tagihan', 'peringatan']
    elif user_role in ['ketua', 'sekretaris', 'ketua_bidang', 'ketua_divisi']:
        allowed_categories = ['pengumuman', 'undangan', 'peringatan']
    else:
        # Anggota Divisi / Member -> Cannot send
        return render_template("403.html", message="Anda tidak memiliki izin untuk mengirim notifikasi."), 403

    # 2. Audience Options
    
    # helper to add valid core options (common for many)
    def add_core_targets(options, label_prefix="🛡️"):
        options.append({'value': 'role_ketua', 'label': f'{label_prefix} Kirim ke Ketua'})
        options.append({'value': 'role_sekretaris', 'label': f'{label_prefix} Kirim ke Sekretaris'})
        options.append({'value': 'role_bendahara', 'label': f'{label_prefix} Kirim ke Bendahara'})

    if is_core:
        # 🔴 Core (Superadmin, Ketua, Sekretaris, Bendahara)
        # Target: Semua, Tipe: Semua
        audience_options.append({'value': 'all', 'label': '📢 SEMUA ANGGOTA (Broadcast)'})
        add_core_targets(audience_options) # Core to Core

        # All Teams (Divisions & Regular)
        cursor.execute("SELECT id, name, type FROM teams ORDER BY name ASC")
        all_teams_db = cursor.fetchall()
        for team in all_teams_db:
             if team['type'] == 'division':
                 audience_options.append({'value': f"team_{team['id']}", 'label': f"🏢 Seluruh Divisi - {team['name']}"})
             else:
                 audience_options.append({'value': f"team_{team['id']}", 'label': f"👥 Seluruh Tim - {team['name']}"})

        # All Users (Labeled)
        cursor.execute("""
            SELECT users.id, users.username, users.full_name, users.role, 
                   t_div.name as division_name
            FROM users 
            LEFT JOIN teams t_div ON users.division_id = t_div.id 
            ORDER BY users.username ASC
        """)
        all_users = cursor.fetchall()
        for u in all_users:
            label = ""
            name_display = u['full_name'] if u['full_name'] else u['username']
            if u['role'] in ['superadmin', 'ketua', 'sekretaris', 'bendahara']:
                 label = f"🛡️ {name_display} - {u['role'].capitalize()}"
            elif u['role'] == 'ketua_bidang':
                 label = f"👤 {name_display} - Ketua Bidang"
            elif u['role'] == 'ketua_divisi':
                 div_name = u['division_name'] if u['division_name'] else "Unknown"
                 label = f"👤 {name_display} - Ketua Divisi - {div_name}"
            else:
                 div_name = u['division_name'] if u['division_name'] else "Unknown"
                 label = f"👤 {name_display} - Anggota Divisi - {div_name}" if u['division_name'] else f"👤 {name_display} - Anggota"
            audience_options.append({'value': f"user_{u['id']}", 'label': label})

    elif user_role == 'ketua_bidang':
        # 🟠 Ketua Bidang
        # Target: Ketua Divisi (in field), Divisi (in field), Core
        # Scope: Bidangnya sendiri
        
        # 1. Find Field ID
        cursor.execute("SELECT id, name FROM fields WHERE leader_id = %s", (current_user['id'],))
        my_field = cursor.fetchone()
        
        if my_field:
            # Core
            add_core_targets(audience_options, "🛡️")

            # Divisions in Field
            cursor.execute("SELECT id, name FROM teams WHERE field_id = %s AND type='division'", (my_field['id'],))
            my_divisions = cursor.fetchall()
            for div in my_divisions:
                audience_options.append({'value': f"team_{div['id']}", 'label': f"🏢 Seluruh Divisi - {div['name']}"})
            
            # Ketua Divisi in Field
            # Users who are ketua_divisi AND their division_id is in my_divisions
            div_ids = [d['id'] for d in my_divisions]
            if div_ids:
                format_strings = ','.join(['%s'] * len(div_ids))
                cursor.execute(f"""
                    SELECT u.id, u.username, u.full_name, t.name as div_name 
                    FROM users u 
                    JOIN teams t ON u.division_id = t.id
                    WHERE u.role = 'ketua_divisi' AND u.division_id IN ({format_strings})
                """, tuple(div_ids))
                k_divs = cursor.fetchall()
                for k in k_divs:
                    n = k['full_name'] if k['full_name'] else k['username']
                    audience_options.append({'value': f"user_{k['id']}", 'label': f"👤 {n} - Ketua Divisi - {k['div_name']}"})

    elif is_tl: # Ketua Divisi
        # 🟡 Ketua Divisi
        # Target: Anggota divisi, Core
        # Scope: Divisinya sendiri
        
        add_core_targets(audience_options, "🛡️")
        
        if current_user.get('division_id'):
            # Anggota Divisi (Individual)
            # Prompt says "Anggota divisi" (plural/group?) -> "Target: Anggota divisi" usually means the individuals OR the whole team?
            # Usually TL sends to their whole division (Team target) OR specific members.
            # Let's allow both "Seluruh Divisi Saya" and individual members.
            
            d_id = current_user['division_id']
            cursor.execute("SELECT name FROM teams WHERE id=%s", (d_id,))
            d_info = cursor.fetchone()
            d_name = d_info['name'] if d_info else "Unknown"

            # Allow sending to whole division? Prompt says "Target: Anggota divisi". 
            # Usually implies distinct members, but broadcast to division is useful.
            # Let's include "Seluruh Divisi Saya" for convenience unless restricted.
            audience_options.append({'value': f"team_{d_id}", 'label': f"🏢 Seluruh Divisi - {d_name}"})

            # Members
            cursor.execute("""
                SELECT id, username, full_name, role 
                FROM users 
                WHERE division_id = %s AND id != %s
                ORDER BY username ASC
            """, (d_id, current_user['id'])) 
            my_members = cursor.fetchall()
            for m in my_members:
                n = m['full_name'] if m['full_name'] else m['username']
                audience_options.append({'value': f"user_{m['id']}", 'label': f"👤 {n} - Anggota Divisi - {d_name}"})

    context = {
        'page_title': 'Tambahkan Notifikasi',
        'active_page': 'tambahnotif',
        'audience_options': audience_options,
        'allowed_categories': allowed_categories,
        'fullscreen_mode': False,
        'show_header': True,
        'show_nav': True
    }
    return render_template("tambah-notif.html", username=session["username"], **context)

@notifications_bp.route('/editnotif/<int:notif_id>', methods=['GET', 'POST'])
@login_required
def edit_notif(notif_id):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    user_id = session['user_id']

    cursor.execute("SELECT * FROM notifications WHERE id = %s", (notif_id,))
    notif = cursor.fetchone()

    if not notif:
        return "Notifikasi tidak ditemukan", 404
    if notif['sender_id'] != user_id:
        return render_template("403.html", message="Anda tidak memiliki izin untuk mengedit notifikasi ini."), 403

    if request.method == 'POST':
        title = request.form['title']
        content = request.form['content']
        category = request.form['category']
        
        # Handle Deadlines & Times
        deadline_str = request.form.get('deadline')
        deadline = deadline_str if deadline_str else None
        
        event_time_str = request.form.get('event_time')
        event_time = event_time_str if event_time_str else None
        
        confirm_deadline_str = request.form.get('confirmation_deadline')
        confirm_deadline = confirm_deadline_str if confirm_deadline_str else None

        purpose = request.form.get('purpose')
        location = request.form.get('location')

        # Logic: If category is undangan, and event_time is set but confirm_deadline is missing, default to +24h
        if category == 'undangan' and event_time and not confirm_deadline:
             try:
                 et = datetime.fromisoformat(event_time)
                 cd = et + timedelta(hours=24)
                 confirm_deadline = cd.strftime('%Y-%m-%dT%H:%M')
             except ValueError:
                 pass

        try:
            cursor.execute("""
                UPDATE notifications 
                SET title = %s, content = %s, category = %s, 
                    deadline = %s, event_time = %s, confirmation_deadline = %s,
                    purpose = %s, location = %s,
                    updated_at = NOW()
                WHERE id = %s AND sender_id = %s
            """, (title, content, category, deadline, event_time, confirm_deadline, purpose, location, notif_id, user_id))
            db.commit()
            return redirect(url_for('notifications.notif'))
        except Exception as e:
            db.rollback()
            return f"Terjadi error saat menyimpan: {e}"

    # Prepare data for rendering
    # Fetch target name for display
    target_name = "Unknown"
    if notif['target_type'] == 'all':
        target_name = "📢 SEMUA ANGGOTA (Broadcast)"
    elif notif['target_type'] == 'core':
        target_name = "🛡️ Core Management Only"
    elif notif['target_type'] == 'team':
        cursor.execute("SELECT name FROM teams WHERE id=%s", (notif['target_id'],))
        t = cursor.fetchone()
        if t: target_name = f"👥 Tim {t['name']}"
    elif notif['target_type'] == 'user':
        cursor.execute("SELECT username FROM users WHERE id=%s", (notif['target_id'],))
        u = cursor.fetchone()
        if u: target_name = f"👤 {u['username']}"

    # Format dates for input[type="datetime-local"] (YYYY-MM-DDTHH:MM)
    if notif['deadline']:
        notif['deadline_iso'] = notif['deadline'].strftime('%Y-%m-%dT%H:%M')
    if notif['event_time']:
        notif['event_time_iso'] = notif['event_time'].strftime('%Y-%m-%dT%H:%M')
    if notif['confirmation_deadline']:
        notif['confirmation_deadline_iso'] = notif['confirmation_deadline'].strftime('%Y-%m-%dT%H:%M')

    context = {
        'page_title': 'Edit Notifikasi',
        'notif': notif,
        'target_name': target_name,
        # Pass audience_options as empty since we don't allow changing audience yet, 
        # but needed if we were to re-enable it. For now we use target_name.
        'audience_options': [] 
    }
    return render_template("edit-notif.html", **context)

@notifications_bp.route('/api/notif/respond', methods=['POST'])
@login_required
def api_notif_respond():
    # Handle standard responses (Read, Tanggapi, Izin, Hadir, Bayar, Pahami)
    # Note: For strict forms like 'izin', we might receive FormData now.
    
    if request.content_type.startswith('multipart/form-data'):
         data = request.form
         file = request.files.get('file')
    else:
         data = request.json
         file = None

    notif_id = data.get('notif_id')
    response_type = data.get('type') 
    response_text = data.get('text', '')
    
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    cursor.execute("SELECT id FROM users WHERE username=%s", (session['username'],))
    user_id = cursor.fetchone()['id']
    
    # 1. Handle READ status (Awareness only)
    if response_type == 'read':
        try:
            cursor.execute("""
                INSERT INTO notification_reads (notification_id, user_id, read_at)
                VALUES (%s, %s, NOW())
                ON DUPLICATE KEY UPDATE read_at=read_at
            """, (notif_id, user_id))
            db.commit()
            return jsonify({'status': 'success'})
        except Exception as e:
            db.rollback()
            return jsonify({'status': 'error', 'message': str(e)}), 500

    try:
        # Check Notification Metadata
        cursor.execute("SELECT category, deadline FROM notifications WHERE id=%s", (notif_id,))
        notif_meta = cursor.fetchone()
        
        # 1. Deadline Check
        if notif_meta and notif_meta['deadline']:
             if datetime.now() > notif_meta['deadline']:
                  return jsonify({'status': 'error', 'message': 'Masa waktu respon telah habis.'}), 400

        # 2. Validation for 'Undangan'
        if notif_meta and notif_meta['category'] == 'undangan':
             if response_type == 'izin' and not response_text:
                  return jsonify({'status': 'error', 'message': 'Alasan izin wajib diisi.'}), 400

        cursor.execute("SELECT * FROM notification_responses WHERE notification_id=%s AND user_id=%s", (notif_id, user_id))
        existing = cursor.fetchone()
        
        response_data_id = None

        if existing:
            # If already confirmed, lock it. 
            # Note: We don't need to check for 'read' here anymore because we filter it out 
            # in SQL view and we don't write 'read' to this table anymore.
            # But legacy 'read' might exist if not cleaned. 
            # If it is 'read', we ALLOW overwrite.
            if existing.get('confirmation_status') == 'approved' and existing.get('response_type') != 'read':
                 return jsonify({'status': 'error', 'message': 'Respon Anda sudah disahkan, tidak bisa diubah.'}), 400

            cursor.execute("""
                UPDATE notification_responses 
                SET response_type=%s, response_text=%s, created_at=NOW(), confirmation_status='pending'
                WHERE id=%s
            """, (response_type, response_text, existing['id']))
            response_data_id = existing['id']
        else:
            cursor.execute("""
                INSERT INTO notification_responses (notification_id, user_id, response_type, response_text, confirmation_status)
                VALUES (%s, %s, %s, %s, 'pending')
            """, (notif_id, user_id, response_type, response_text))
            response_data_id = cursor.lastrowid
            
        db.commit()

        # 3. Handle Attachment for Izin
        if response_type == 'izin' and file:
             save_attachment(file, 'response', response_data_id)
             
        return jsonify({'status': 'success'})
        
    except Exception as e:
        db.rollback()
        return jsonify({'status': 'error', 'message': str(e)}), 500

def save_attachment(file, entity_type, entity_id):
    if not file or file.filename == '':
        return None
    
    ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else ''
    if ext not in Config.ALLOWED_ATTACHMENT_EXTENSIONS:
        raise Exception("Extension file tidak diizinkan. Gunakan PDF, DOCX, Excel, Zip, atau Gambar.")

    timestamp = int(datetime.now().timestamp())
    secure_name = secure_filename(f"{timestamp}_{file.filename}")
    folder = Config.RESPONSE_UPLOAD_FOLDER
    
    if not os.path.exists(folder):
        os.makedirs(folder)
        
    file_path = os.path.join(folder, secure_name)
    file.save(file_path)
    
    # URL generated should match the static folder structure
    # static/uploads/notifications/response -> url_for static filename='uploads/notifications/response/...'
    relative_path = url_for('static', filename=f'uploads/notifications/response/{secure_name}')
    
    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        INSERT INTO task_attachments (entity_type, entity_id, file_path, file_name)
        VALUES (%s, %s, %s, %s)
    """, (entity_type, entity_id, relative_path, file.filename))
    db.commit()
    return relative_path

@notifications_bp.route('/api/notif/mark_all_read', methods=['POST'])
@login_required
def api_mark_all_read():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    cursor.execute("SELECT id FROM users WHERE username=%s", (session['username'],))
    user_id = cursor.fetchone()['id']
    
    try:
        return jsonify({'status': 'success', 'message': 'Fitur ini perlu query kompleks, untuk saat ini klik manual'})
    except:
        return jsonify({'status': 'error'}), 500

@notifications_bp.route('/api/notif/delete', methods=['POST'])
@login_required
def api_delete_notification():
    data = request.json
    notif_id = data.get('notif_id')
    if not notif_id:
        return jsonify({'status': 'error', 'message': 'ID Notifikasi tidak ada'}), 400

    db = get_db()
    cursor = db.cursor()
    
    user_id = session['user_id']
    
    try:
        cursor.execute("SELECT sender_id FROM notifications WHERE id = %s", (notif_id,))
        notif = cursor.fetchone()
        
        if not notif:
            return jsonify({'status': 'error', 'message': 'Notifikasi tidak ditemukan'}), 404
            
        if notif[0] != user_id:
            return jsonify({'status': 'error', 'message': 'Anda tidak punya izin untuk menghapus notifikasi ini'}), 403

        cursor.execute("DELETE FROM notification_responses WHERE notification_id = %s", (notif_id,))
        cursor.execute("DELETE FROM notifications WHERE id = %s AND sender_id = %s", (notif_id, user_id))
        
        db.commit()
        
        if cursor.rowcount > 0:
            return jsonify({'status': 'success', 'message': 'Notifikasi berhasil dihapus'})
        else:
            return jsonify({'status': 'error', 'message': 'Gagal menghapus notifikasi atau notifikasi tidak ditemukan'}), 500

    except mysql.connector.Error as err:
        db.rollback()
        return jsonify({'status': 'error', 'message': f'Database error: {err}'}), 500

@notifications_bp.route('/api/notif/check_status/<int:notif_id>', methods=['POST'])
@login_required
def check_status(notif_id):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    # Get Notif Details
    cursor.execute("SELECT * FROM notifications WHERE id=%s", (notif_id,))
    notif = cursor.fetchone()
    
    if not notif or notif['category'] != 'undangan':
        return jsonify({'status': 'ignored'})

    now = datetime.now()
    updates_made = False

    # 1. Auto-Confirm if Confirmation Deadline Passed
    if notif['confirmation_deadline'] and now > notif['confirmation_deadline']:
        cursor.execute("""
            UPDATE notification_responses 
            SET confirmation_status='approved', confirmed_by='system', confirmed_at=NOW()
            WHERE notification_id=%s AND confirmation_status='pending'
        """, (notif_id,))
        if cursor.rowcount > 0: updates_made = True

    # 2. Auto-Absent if Response Deadline Passed
    if notif['deadline'] and now > notif['deadline']:
        # Find who hasn't responded
        # Complex query depending on target_type
        target_type = notif['target_type']
        target_id = notif['target_id']
        
        target_users_query = ""
        params = []
        
        if target_type == 'user':
            target_users_query = "SELECT id FROM users WHERE id=%s"
            params = [target_id]
        elif target_type == 'team':
            target_users_query = "SELECT id FROM users WHERE team_id=%s"
            params = [target_id]
        elif target_type == 'core':
             # core roles
             target_users_query = "SELECT id FROM users WHERE role IN ('superadmin','ketua','sekretaris','bendahara')"
        elif target_type == 'all':
             target_users_query = "SELECT id FROM users WHERE role != 'superadmin'"

        if target_users_query:
            # Execute logic to find missing users without complex subqueries with params
            
            # 1. Get All Targets
            if params:
                 cursor.execute(target_users_query, tuple(params))
            else:
                 cursor.execute(target_users_query)
                 
            all_targets = [r['id'] for r in cursor.fetchall()]
            
            # 2. Get Responders
            cursor.execute("SELECT user_id FROM notification_responses WHERE notification_id=%s", (notif_id,))
            responded = {r['user_id'] for r in cursor.fetchall()}
            
            missing_ids = [uid for uid in all_targets if uid not in responded]
            
            for uid in missing_ids:
                cursor.execute("""
                    INSERT INTO notification_responses (notification_id, user_id, response_type, response_text, confirmation_status)
                    VALUES (%s, %s, 'tanpa_keterangan', 'Belum memberikan konfirmasi kehadiran', 'rejected')
                """, (notif_id, uid))
                updates_made = True
                
    if updates_made:
        db.commit()
        return jsonify({'status': 'updated'})
    
    return jsonify({'status': 'no_change'})

@notifications_bp.route('/api/notif/confirm_response', methods=['POST'])
@login_required
def confirm_response():
    data = request.json
    response_id = data.get('response_id')
    action = data.get('action') # 'approve' or 'reject'
    
    if action not in ['approve', 'reject']:
        return jsonify({'status': 'error'}), 400
        
    status = 'approved' if action == 'approve' else 'rejected'
    
    try:
        db = get_db()
        cursor = db.cursor()
        cursor.execute("""
            UPDATE notification_responses 
            SET confirmation_status=%s, confirmed_by=%s, confirmed_at=NOW()
            WHERE id=%s
        """, (status, session['username'], response_id))
        db.commit()
        
        if cursor.rowcount == 0:
             return jsonify({'status': 'error', 'message': 'Update failed, ID not found'}), 404

        return jsonify({'status': 'success'})
    except Exception as e:
        db.rollback()
        return jsonify({'status': 'error', 'message': str(e)}), 500


@notifications_bp.route('/api/notif/bulk_update_status', methods=['POST'])
@login_required
def bulk_update_status():
    """
    Advanced tool: Bulk update response status for an undangan notification.
    Supports: mark all as hadir, mark all as izin, or mark all pending as a specific status.
    """
    data = request.json
    notif_id = data.get('notif_id')
    action = data.get('action')  # 'mark_all_hadir', 'mark_all_izin', 'mark_pending_hadir', 'mark_pending_izin'
    auto_approve = data.get('auto_approve', False)  # Whether to auto-approve too

    if not notif_id or not action:
        return jsonify({'status': 'error', 'message': 'Parameter tidak lengkap'}), 400

    db = get_db()
    cursor = db.cursor(dictionary=True)

    try:
        # Verify ownership
        cursor.execute("SELECT * FROM notifications WHERE id=%s AND sender_id=%s",
                        (notif_id, session['user_id']))
        notif = cursor.fetchone()
        if not notif:
            return jsonify({'status': 'error', 'message': 'Notifikasi tidak ditemukan atau bukan milik Anda'}), 403

        if notif['category'] != 'undangan':
            return jsonify({'status': 'error', 'message': 'Hanya berlaku untuk undangan'}), 400

        # Get target users
        target_type = notif['target_type']
        target_id = notif['target_id']

        if target_type == 'user':
            cursor.execute("SELECT id FROM users WHERE id=%s", (target_id,))
        elif target_type == 'team':
            cursor.execute("SELECT id FROM users WHERE team_id=%s", (target_id,))
        elif target_type == 'core':
            cursor.execute("SELECT id FROM users WHERE role IN ('superadmin','ketua','sekretaris','bendahara')")
        elif target_type == 'all':
            cursor.execute("SELECT id FROM users WHERE role != 'superadmin'")
        else:
            return jsonify({'status': 'error', 'message': 'Target type tidak dikenali'}), 400

        all_target_ids = [r['id'] for r in cursor.fetchall()]

        # Get existing responses
        cursor.execute("SELECT user_id, id, response_type, confirmation_status FROM notification_responses WHERE notification_id=%s", (notif_id,))
        existing_map = {r['user_id']: r for r in cursor.fetchall()}

        confirm_status = 'approved' if auto_approve else 'pending'
        confirmed_by = session['username'] if auto_approve else None
        updated = 0

        # Determine new type
        if action in ('mark_all_hadir', 'mark_pending_hadir'):
            new_type = 'hadir'
        elif action in ('mark_all_izin', 'mark_pending_izin'):
            new_type = 'izin'
        else:
            return jsonify({'status': 'error', 'message': 'Aksi tidak dikenali'}), 400

        only_pending = action.startswith('mark_pending_')

        # Build descriptive message based on status
        if new_type == 'hadir':
            bulk_msg = f'Ditandai hadir secara massal oleh {session["username"]}'
        elif new_type == 'izin':
            bulk_msg = f'Ditandai izin secara massal oleh {session["username"]}'
        else:
            bulk_msg = f'Status diubah secara massal oleh {session["username"]}'

        for uid in all_target_ids:
            existing = existing_map.get(uid)

            if existing:
                # Skip if already approved and we only want pending
                if only_pending and existing['confirmation_status'] == 'approved':
                    continue
                # Skip if already the same type and approved
                if existing['response_type'] == new_type and existing['confirmation_status'] == 'approved':
                    continue

                cursor.execute("""
                    UPDATE notification_responses 
                    SET response_type=%s, response_text=%s, confirmation_status=%s, 
                        confirmed_by=%s, confirmed_at=IF(%s='approved', NOW(), confirmed_at), created_at=NOW()
                    WHERE id=%s
                """, (new_type, bulk_msg, confirm_status,
                      confirmed_by, confirm_status, existing['id']))
                updated += 1
            else:
                # Insert new response
                cursor.execute("""
                    INSERT INTO notification_responses 
                    (notification_id, user_id, response_type, response_text, confirmation_status, confirmed_by, confirmed_at)
                    VALUES (%s, %s, %s, %s, %s, %s, IF(%s='approved', NOW(), NULL))
                """, (notif_id, uid, new_type, bulk_msg,
                      confirm_status, confirmed_by, confirm_status))
                updated += 1

        db.commit()
        return jsonify({'status': 'success', 'updated': updated})

    except Exception as e:
        db.rollback()
        return jsonify({'status': 'error', 'message': str(e)}), 500


@notifications_bp.route('/api/notif/manual_set_status', methods=['POST'])
@login_required
def manual_set_status():
    """
    Advanced tool: Manually set a specific user's response status.
    Allows admin/sender to override with hadir/izin + optional note.
    """
    data = request.json
    notif_id = data.get('notif_id')
    response_id = data.get('response_id')
    user_id = data.get('user_id')
    new_status = data.get('new_status')  # 'hadir' or 'izin'
    note = data.get('note', '')
    auto_approve = data.get('auto_approve', True)

    if not notif_id or not new_status:
        return jsonify({'status': 'error', 'message': 'Parameter tidak lengkap'}), 400

    if new_status not in ('hadir', 'izin'):
        return jsonify({'status': 'error', 'message': 'Status harus hadir atau izin'}), 400

    db = get_db()
    cursor = db.cursor(dictionary=True)

    try:
        # Verify ownership
        cursor.execute("SELECT * FROM notifications WHERE id=%s AND sender_id=%s",
                        (notif_id, session['user_id']))
        notif = cursor.fetchone()
        if not notif:
            return jsonify({'status': 'error', 'message': 'Notifikasi tidak ditemukan atau bukan milik Anda'}), 403

        confirm_status = 'approved' if auto_approve else 'pending'
        confirmed_by = session['username'] if auto_approve else None
        if note:
            response_text = note
        elif new_status == 'hadir':
            response_text = f'Ditandai hadir secara manual oleh {session["username"]}'
        elif new_status == 'izin':
            response_text = f'Ditandai izin secara manual oleh {session["username"]}'
        else:
            response_text = f'Status diubah manual oleh {session["username"]}'

        if response_id:
            # Update existing response
            cursor.execute("""
                UPDATE notification_responses 
                SET response_type=%s, response_text=%s, confirmation_status=%s,
                    confirmed_by=%s, confirmed_at=IF(%s='approved', NOW(), confirmed_at)
                WHERE id=%s AND notification_id=%s
            """, (new_status, response_text, confirm_status,
                  confirmed_by, confirm_status, response_id, notif_id))
        elif user_id:
            # Check if response exists for this user
            cursor.execute("SELECT id FROM notification_responses WHERE notification_id=%s AND user_id=%s",
                            (notif_id, user_id))
            existing = cursor.fetchone()

            if existing:
                cursor.execute("""
                    UPDATE notification_responses 
                    SET response_type=%s, response_text=%s, confirmation_status=%s,
                        confirmed_by=%s, confirmed_at=IF(%s='approved', NOW(), confirmed_at)
                    WHERE id=%s
                """, (new_status, response_text, confirm_status,
                      confirmed_by, confirm_status, existing['id']))
            else:
                cursor.execute("""
                    INSERT INTO notification_responses 
                    (notification_id, user_id, response_type, response_text, confirmation_status, confirmed_by, confirmed_at)
                    VALUES (%s, %s, %s, %s, %s, %s, IF(%s='approved', NOW(), NULL))
                """, (notif_id, user_id, new_status, response_text,
                      confirm_status, confirmed_by, confirm_status))
        else:
            return jsonify({'status': 'error', 'message': 'response_id atau user_id diperlukan'}), 400

        db.commit()
        return jsonify({'status': 'success'})

    except Exception as e:
        db.rollback()
        return jsonify({'status': 'error', 'message': str(e)}), 500


@notifications_bp.route('/api/notif/<int:notif_id>/refresh_responses')
@login_required
def refresh_responses(notif_id):
    """API endpoint to fetch fresh response data for the recap modal without page reload."""
    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        user_id = session['user_id']

        # Fetch notification & verify ownership
        cursor.execute("SELECT * FROM notifications WHERE id=%s", (notif_id,))
        notif = cursor.fetchone()
        if not notif:
            return jsonify({'status': 'error', 'message': 'Notifikasi tidak ditemukan'}), 404
        if notif['sender_id'] != user_id:
            return jsonify({'status': 'error', 'message': 'Akses ditolak'}), 403

        # Get target users
        t_type = notif['target_type']
        t_id = notif['target_id']
        target_users = []
        if t_type == 'user':
            cursor.execute("SELECT id, username, full_name, avatar FROM users WHERE id=%s", (t_id,))
            target_users = cursor.fetchall()
        elif t_type == 'team':
            cursor.execute("SELECT id, username, full_name, avatar FROM users WHERE team_id=%s", (t_id,))
            target_users = cursor.fetchall()
        elif t_type == 'core':
            cursor.execute("SELECT id, username, full_name, avatar FROM users WHERE role IN ('superadmin','ketua','sekretaris','bendahara')")
            target_users = cursor.fetchall()
        elif t_type == 'all':
            cursor.execute("SELECT id, username, full_name, avatar FROM users WHERE role != 'superadmin'")
            target_users = cursor.fetchall()

        # Get responses (latest per user)
        cursor.execute("""
            SELECT nr.id as response_id, nr.user_id as responder_id, nr.response_type, 
                   nr.response_text, nr.confirmation_status, nr.created_at as response_time,
                   u.username as responder_name, u.full_name as responder_full_name, u.avatar as responder_avatar
            FROM notification_responses nr
            LEFT JOIN users u ON nr.user_id = u.id
            WHERE nr.notification_id=%s
            ORDER BY nr.created_at DESC
        """, (notif_id,))
        all_responses = cursor.fetchall()
        
        # Keep only latest response per user
        responses_map = {}
        for r in all_responses:
            if r['responder_id'] not in responses_map:
                responses_map[r['responder_id']] = r

        # Get read statuses
        cursor.execute("SELECT user_id, read_at FROM notification_reads WHERE notification_id=%s", (notif_id,))
        read_map = {r['user_id']: r['read_at'] for r in cursor.fetchall()}

        # Check deadline
        deadline_passed = False
        if notif['confirmation_deadline'] and datetime.now() > notif['confirmation_deadline']:
            deadline_passed = True

        # Build response list
        result = []
        for t in target_users:
            uid = t['id']
            name = t['full_name'] if t.get('full_name') else t['username']
            avatar = t.get('avatar')

            if uid in responses_map:
                resp = responses_map[uid]
                r_name = resp['responder_full_name'] if resp['responder_full_name'] else resp['responder_name']
                
                # Handle tanpa_keterangan
                if resp['response_type'] == 'tanpa_keterangan':
                    resp_type = 'pending'
                else:
                    resp_type = resp['response_type']
                
                result.append({
                    'id': resp['response_id'],
                    'user_id': uid,
                    'avatar': resp['responder_avatar'],
                    'name': r_name,
                    'time': resp['response_time'].strftime('%d %b, %H:%M') if resp['response_time'] else '-',
                    'type': resp_type,
                    'text': resp['response_text'],
                    'category': notif['category'],
                    'confirmation_status': resp['confirmation_status'],
                    'progress': {'status': None},
                    'attachments': []
                })
            elif uid in read_map:
                if not deadline_passed:
                    result.append({
                        'id': None, 'user_id': uid, 'avatar': avatar,
                        'name': name,
                        'time': read_map[uid].strftime('%d %b, %H:%M'),
                        'type': 'read', 'text': 'Sudah dilihat',
                        'category': notif['category'], 'confirmation_status': None,
                        'progress': {'status': None}, 'attachments': []
                    })
                else:
                    result.append({
                        'id': None, 'user_id': uid, 'avatar': avatar,
                        'name': name, 'time': '-',
                        'type': 'pending', 'text': 'Belum menanggapi',
                        'category': notif['category'], 'confirmation_status': None,
                        'progress': {'status': None}, 'attachments': []
                    })
            else:
                result.append({
                    'id': None, 'user_id': uid, 'avatar': avatar,
                    'name': name, 'time': '-',
                    'type': 'pending', 'text': 'Belum menanggapi',
                    'category': notif['category'], 'confirmation_status': None,
                    'progress': {'status': None}, 'attachments': []
                })

        return jsonify({'status': 'success', 'data': result, 'title': notif['title']})

    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@notifications_bp.route('/api/notif/<int:notif_id>/export_response_excel')
@login_required
def export_response_excel(notif_id):
    BULAN_INDO = {
        1: 'Januari', 2: 'Februari', 3: 'Maret', 4: 'April',
        5: 'Mei', 6: 'Juni', 7: 'Juli', 8: 'Agustus',
        9: 'September', 10: 'Oktober', 11: 'November', 12: 'Desember'
    }

    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        user_id = session['user_id']
        
        # 1. Fetch Notif & Verify Ownership
        cursor.execute("SELECT * FROM notifications WHERE id=%s", (notif_id,))
        notif = cursor.fetchone()
        if not notif:
            return "Notifikasi tidak ditemukan", 404
            
        if notif['sender_id'] != user_id:
            return "Akses ditolak", 403

        # 2. Get Targets (consistent with get_target_users in UI)
        t_type = notif['target_type']
        t_id = notif['target_id']
        
        target_users = []
        if t_type == 'user':
            cursor.execute("SELECT id, username, full_name, role FROM users WHERE id=%s", (t_id,))
            target_users = cursor.fetchall()
        elif t_type == 'team':
            cursor.execute("SELECT id, username, full_name, role FROM users WHERE team_id=%s", (t_id,))
            target_users = cursor.fetchall()
        elif t_type == 'core':
            cursor.execute("SELECT id, username, full_name, role FROM users WHERE role IN ('superadmin','ketua','sekretaris','bendahara')")
            target_users = cursor.fetchall()
        elif t_type == 'all':
            cursor.execute("SELECT id, username, full_name, role FROM users WHERE role != 'superadmin'")
            target_users = cursor.fetchall()

        # 3. Get Responses and Reads (ORDER BY created_at DESC to get latest response per user)
        cursor.execute("""
            SELECT response_type, response_text, confirmation_status, created_at, user_id 
            FROM notification_responses 
            WHERE notification_id=%s
            ORDER BY created_at DESC
        """, (notif_id,))
        # Build map keeping only the latest response per user (first encountered = latest due to DESC)
        responses_map = {}
        for r in cursor.fetchall():
            if r['user_id'] not in responses_map:
                responses_map[r['user_id']] = r

        cursor.execute("SELECT user_id, read_at FROM notification_reads WHERE notification_id=%s", (notif_id,))
        read_map = {r['user_id']: r['read_at'] for r in cursor.fetchall()}

        # Fetch org settings
        cursor.execute("SELECT org_name, org_logo FROM organization_settings LIMIT 1")
        org_row = cursor.fetchone()
        org_name = org_row['org_name'] if org_row else 'OZIFY'
        org_logo_file = org_row['org_logo'] if org_row else 'default_logo.png'

        # Fetch sender info
        cursor.execute("SELECT full_name, username, role FROM users WHERE id=%s", (notif['sender_id'],))
        sender = cursor.fetchone()
        sender_name = sender['full_name'] if sender and sender['full_name'] else (sender['username'] if sender else 'Unknown')
        sender_role = sender['role'].replace('_', ' ').title() if sender else ''
        sender_display = f"{sender_name} ({sender_role})" if sender_role else sender_name

        # 4. Workbook Setup
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Rekap Respon"

        thin_border = Border(left=Side(style='thin'), 
                             right=Side(style='thin'), 
                             top=Side(style='thin'), 
                             bottom=Side(style='thin'))
        thick_bottom = Border(bottom=Side(style='medium', color='1F4E78'))
        detail_label_font = Font(size=10, bold=True, color="1F4E78")
        detail_value_font = Font(size=10, color="333333")

        # Column widths
        ws.column_dimensions['A'].width = 6
        ws.column_dimensions['B'].width = 30
        ws.column_dimensions['C'].width = 25
        ws.column_dimensions['D'].width = 20
        ws.column_dimensions['E'].width = 40

        # =============================================
        # KOP / HEADER SECTION (Rows 1-9)
        # =============================================

        # --- Row 1-3: Logo Org (kiri) + Nama Organisasi (tengah) + Logo Ozify (kanan) ---
        ws.row_dimensions[1].height = 22
        ws.row_dimensions[2].height = 22
        ws.row_dimensions[3].height = 14

        ws.merge_cells('B1:D1')
        org_name_cell = ws['B1']
        org_name_cell.value = org_name.upper()
        org_name_cell.font = Font(size=14, bold=True, color="1F4E78")
        org_name_cell.alignment = Alignment(horizontal='center', vertical='center')

        ws.merge_cells('B2:D2')
        subtitle_cell = ws['B2']
        subtitle_cell.value = 'REKAP KEHADIRAN UNDANGAN'
        subtitle_cell.font = Font(size=10, bold=True, color="4472C4")
        subtitle_cell.alignment = Alignment(horizontal='center', vertical='center')

        ws.merge_cells('B3:D3')
        ozify_text_cell = ws['B3']
        ozify_text_cell.value = 'OZIFY - Sistem Manajemen Organisasi'
        ozify_text_cell.font = Font(size=8, italic=True, color="888888")
        ozify_text_cell.alignment = Alignment(horizontal='center', vertical='center')

        # Insert logo organisasi (kiri - cell A1, spanning rows 1-2)
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        org_logo_path = os.path.join(base_dir, 'static', 'uploads', 'system', 'images', org_logo_file)
        try:
            if os.path.exists(org_logo_path):
                from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, TwoCellAnchor
                from openpyxl.utils.units import cm_to_EMU

                org_img = XlImage(org_logo_path)
                org_img.width = 42
                org_img.height = 42
                ws.add_image(org_img, 'A1')
        except Exception:
            pass

        # Insert logo Ozify (kanan - cell E1, spanning rows 1-2)
        ozify_logo_path = os.path.join(base_dir, 'static', 'icons', 'icon-192.png')
        try:
            if os.path.exists(ozify_logo_path):
                ozify_img = XlImage(ozify_logo_path)
                ozify_img.width = 42
                ozify_img.height = 42
                ws.add_image(ozify_img, 'E1')
        except Exception:
            pass

        # --- Row 4: Separator line ---
        ws.row_dimensions[4].height = 5
        sep_border = Border(bottom=Side(style='medium', color='1F4E78'))
        for col in range(1, 6):
            ws.cell(row=4, column=col).border = sep_border

        # --- Row 5: Judul Undangan ---
        ws.row_dimensions[5].height = 20
        ws.merge_cells('A5:B5')
        lbl_judul = ws['A5']
        lbl_judul.value = 'Judul'
        lbl_judul.font = detail_label_font
        lbl_judul.alignment = Alignment(vertical='center')
        ws.merge_cells('C5:E5')
        val_judul = ws['C5']
        val_judul.value = f": {notif['title']}"
        val_judul.font = detail_value_font
        val_judul.alignment = Alignment(vertical='center')

        # --- Row 6: Pengirim ---
        ws.row_dimensions[6].height = 20
        ws.merge_cells('A6:B6')
        lbl_pengirim = ws['A6']
        lbl_pengirim.value = 'Pengirim'
        lbl_pengirim.font = detail_label_font
        lbl_pengirim.alignment = Alignment(vertical='center')
        ws.merge_cells('C6:E6')
        val_pengirim = ws['C6']
        val_pengirim.value = f": {sender_display}"
        val_pengirim.font = detail_value_font
        val_pengirim.alignment = Alignment(vertical='center')

        # --- Row 7: Tanggal Acara & Lokasi ---
        ws.row_dimensions[7].height = 20
        ws.merge_cells('A7:B7')
        lbl_event = ws['A7']
        lbl_event.value = 'Tanggal Acara'
        lbl_event.font = detail_label_font
        lbl_event.alignment = Alignment(vertical='center')
        ws.merge_cells('C7:E7')
        val_event = ws['C7']
        if notif.get('event_time'):
            et = notif['event_time']
            event_str = f"{et.strftime('%d')} {BULAN_INDO[et.month]} {et.strftime('%Y')}, {et.strftime('%H.%M')} WIB"
        else:
            event_str = '-'
        loc_str = notif.get('location', '-') or '-'
        val_event.value = f": {event_str}  |  Lokasi: {loc_str}"
        val_event.font = detail_value_font
        val_event.alignment = Alignment(vertical='center')

        # --- Row 8: Tujuan & Dibuat pada ---
        ws.row_dimensions[8].height = 20
        ws.merge_cells('A8:B8')
        lbl_purpose = ws['A8']
        lbl_purpose.value = 'Tujuan'
        lbl_purpose.font = detail_label_font
        lbl_purpose.alignment = Alignment(vertical='center')
        ws.merge_cells('C8:E8')
        val_purpose = ws['C8']
        purpose_str = notif.get('purpose', '-') or '-'
        created = notif['created_at']
        created_str = f"{created.strftime('%d')} {BULAN_INDO[created.month]} {created.strftime('%Y, %H:%M')}"
        val_purpose.value = f": {purpose_str}  |  Dibuat: {created_str}"
        val_purpose.font = detail_value_font
        val_purpose.alignment = Alignment(vertical='center')

        # --- Row 9: Tanggal Export ---
        ws.row_dimensions[9].height = 16
        now = datetime.now()
        export_date = f"{now.day} {BULAN_INDO[now.month]} {now.year}"
        ws.merge_cells('A9:E9')
        export_cell = ws['A9']
        export_cell.value = f"Diekspor pada: {export_date}, {now.strftime('%H:%M')} WIB"
        export_cell.font = Font(size=8, italic=True, color="888888")
        export_cell.alignment = Alignment(horizontal='right', vertical='center')

        # --- Row 10: Spacer ---
        ws.row_dimensions[10].height = 6

        # =============================================
        # TABLE HEADER (Row 11)
        # =============================================
        header_row_num = 11
        headers = ['No', 'Nama Lengkap', 'Kehadiran', 'Waktu Respon', 'Catatan']
        for col_num, header_val in enumerate(headers, 1):
            cell = ws.cell(row=header_row_num, column=col_num, value=header_val)

        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        
        for cell in ws[header_row_num]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = thin_border

        has_deadline_passed = False
        if notif['confirmation_deadline'] and datetime.now() > notif['confirmation_deadline']:
             has_deadline_passed = True

        response_deadline_passed = False
        if notif['deadline'] and datetime.now() > notif['deadline']:
             response_deadline_passed = True

        # Counters for summary
        count_hadir = 0
        count_izin = 0
        count_dilihat = 0
        count_pending = 0
        count_ditolak = 0
        count_tanpa_keterangan = 0

        row_idx = header_row_num + 1  # Data starts at row 11
        for idx, user in enumerate(target_users, 1):
            uid = user['id']
            name = user['full_name'] if user['full_name'] else user['username']
            
            status = 'BELUM MENANGGAPI'
            note = '-'
            waktu_respon = '-'
            
            if uid in responses_map:
                resp = responses_map[uid]
                
                # Handle tanpa_keterangan dari check_status auto-insert
                if resp['response_type'] == 'tanpa_keterangan':
                    status = 'TANPA KETERANGAN'
                    note = resp['response_text'] if resp['response_text'] else 'Belum memberikan konfirmasi kehadiran'
                    count_tanpa_keterangan += 1
                elif resp['confirmation_status'] == 'rejected':
                    status = 'DITOLAK'
                    note = f"Respon sebelumnya ({resp['response_type'].upper()}) ditolak. Perlu konfirmasi ulang."
                    count_ditolak += 1
                elif resp['confirmation_status'] == 'approved':
                    status = resp['response_type'].replace('_', ' ').upper()
                    note = resp['response_text'] if resp['response_text'] else '-'
                    if resp['response_type'] == 'hadir':
                        count_hadir += 1
                    elif resp['response_type'] == 'izin':
                        count_izin += 1
                else:
                    # pending confirmation — show as MENUNGGU VERIFIKASI
                    status = f"{resp['response_type'].replace('_', ' ').upper()} (MENUNGGU VERIFIKASI)"
                    note = resp['response_text'] if resp['response_text'] else '-'
                    count_pending += 1
                
                # Format waktu respon
                if resp['created_at']:
                    rt = resp['created_at']
                    waktu_respon = f"{rt.strftime('%d')} {BULAN_INDO[rt.month]} {rt.strftime('%Y, %H:%M')}"
            elif uid in read_map:
                if not has_deadline_passed and not response_deadline_passed:
                    status = 'SUDAH DILIHAT'
                    rt = read_map[uid]
                    waktu_respon = f"{rt.strftime('%d')} {BULAN_INDO[rt.month]} {rt.strftime('%Y, %H:%M')}"
                    count_dilihat += 1
                else:
                    # Deadline sudah lewat tapi hanya dilihat, belum merespon
                    status = 'TANPA KETERANGAN'
                    note = 'Belum memberikan konfirmasi kehadiran'
                    count_tanpa_keterangan += 1
            else:
                if response_deadline_passed:
                    status = 'TANPA KETERANGAN'
                    note = 'Belum memberikan konfirmasi kehadiran'
                    count_tanpa_keterangan += 1
                else:
                    count_pending += 1
            
            # Color specific statuses
            font_color = "000000"
            bg_color = None
            is_bold = False
            
            if status == 'HADIR':
                font_color = "006100"
                bg_color = "C6EFCE"
                is_bold = True
            elif status == 'IZIN':
                font_color = "9C0006"
                bg_color = "FFC7CE"
                is_bold = True
            elif status == 'DITOLAK':
                font_color = "9C0006"
                bg_color = "FFC7CE"
                is_bold = True
            elif status == 'SUDAH DILIHAT':
                font_color = "9C5700"
                bg_color = "FFEB9C"
                is_bold = True
            elif status == 'TANPA KETERANGAN':
                font_color = "7C2D12"
                bg_color = "FED7AA"
                is_bold = True
                
            for col_num_d, val in enumerate([idx, name, status, waktu_respon, note], 1):
                ws.cell(row=row_idx, column=col_num_d, value=val)
            
            for col_num in range(1, 6):
                cell = ws.cell(row=row_idx, column=col_num)
                cell.border = thin_border
                cell.alignment = Alignment(vertical='center')
                
                if col_num == 1:
                     cell.alignment = Alignment(horizontal='center', vertical='center')
                
                if col_num == 3:
                     cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                     if bg_color:
                         cell.fill = PatternFill(start_color=bg_color, end_color=bg_color, fill_type="solid")
                         cell.font = Font(color=font_color, bold=is_bold)
                
                if col_num == 4:
                     cell.alignment = Alignment(horizontal='center', vertical='center')
                
                if col_num == 5:
                     cell.alignment = Alignment(vertical='center', wrap_text=True)

            row_idx += 1

        # --- SUMMARY ROW ---
        summary_row = row_idx + 1
        ws.merge_cells(f'A{summary_row}:E{summary_row}')
        summary_title = ws.cell(row=summary_row, column=1)
        summary_title.value = 'RINGKASAN'
        summary_title.font = Font(size=11, bold=True, color="1F4E78")
        summary_title.alignment = Alignment(horizontal='center', vertical='center')
        summary_title.fill = PatternFill(start_color="E7F3FC", end_color="E7F3FC", fill_type="solid")
        summary_title.border = thin_border
        for c in range(2, 6):
            ws.cell(row=summary_row, column=c).border = thin_border
            ws.cell(row=summary_row, column=c).fill = PatternFill(start_color="E7F3FC", end_color="E7F3FC", fill_type="solid")

        summary_items = [
            ('Hadir', count_hadir, "C6EFCE", "006100"),
            ('Izin', count_izin, "FFC7CE", "9C0006"),
            ('Sudah Dilihat', count_dilihat, "FFEB9C", "9C5700"),
            ('Tanpa Keterangan', count_tanpa_keterangan, "FED7AA", "7C2D12"),
            ('Belum Menanggapi / Pending', count_pending, None, "64748B"),
            ('Ditolak', count_ditolak, "FFC7CE", "9C0006"),
        ]

        for i, (label, count, bg, fc) in enumerate(summary_items):
            r = summary_row + 1 + i
            ws.cell(row=r, column=1).border = thin_border
            
            label_cell = ws.cell(row=r, column=2, value=label)
            label_cell.font = Font(bold=True, color=fc)
            label_cell.border = thin_border
            if bg:
                label_cell.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
            
            count_cell = ws.cell(row=r, column=3, value=count)
            count_cell.alignment = Alignment(horizontal='center', vertical='center')
            count_cell.font = Font(bold=True, color=fc)
            count_cell.border = thin_border
            if bg:
                count_cell.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
            
            for c in [4, 5]:
                ws.cell(row=r, column=c).border = thin_border

        # Total row
        total_row = summary_row + 1 + len(summary_items)
        ws.cell(row=total_row, column=1).border = thin_border
        total_label = ws.cell(row=total_row, column=2, value='TOTAL')
        total_label.font = Font(bold=True, color="1F4E78")
        total_label.border = thin_border
        total_label.fill = PatternFill(start_color="E7F3FC", end_color="E7F3FC", fill_type="solid")
        total_count = ws.cell(row=total_row, column=3, value=len(target_users))
        total_count.alignment = Alignment(horizontal='center', vertical='center')
        total_count.font = Font(bold=True, color="1F4E78")
        total_count.border = thin_border
        total_count.fill = PatternFill(start_color="E7F3FC", end_color="E7F3FC", fill_type="solid")
        for c in [4, 5]:
            ws.cell(row=total_row, column=c).border = thin_border

        output = BytesIO()
        wb.save(output)
        output.seek(0)
        
        safe_title = re.sub(r'[\\/*?:"<>|]', "", notif['title']).strip()
        
        if notif['event_time']:
            et = notif['event_time']
            event_date = f"{et.strftime('%d')}-{et.strftime('%m')}-{et.strftime('%Y')}"
        else:
            event_date = datetime.now().strftime("%d-%m-%Y")
            
        filename = f"Rekap Kehadiran {safe_title} {event_date}.xlsx"
        
        return send_file(output, 
                         download_name=filename, 
                         as_attachment=True, 
                         mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    
    except Exception as e:
        print(f"Error exporting excel: {e}")
        return f"Terjadi kesalahan saat mengekspor data: {str(e)}", 500

# PUSH NOTIFICATION ROUTES
@notifications_bp.route('/api/push_key')
def get_push_key():
    return jsonify({'publicKey': Config.VAPID_PUBLIC_KEY})

@notifications_bp.route('/api/subscribe', methods=['POST'])
@login_required
def subscribe():
    data = request.json
    subscription_info = data.get('subscription_info')
    
    if not subscription_info:
        return jsonify({'status': 'error', 'message': 'No subscription info provided'}), 400

    db = get_db()
    cursor = db.cursor()
    
    endpoint = subscription_info.get('endpoint')
    keys = subscription_info.get('keys', {})
    auth = keys.get('auth')
    p256dh = keys.get('p256dh')
    
    cursor.execute("SELECT id FROM push_subscriptions WHERE endpoint=%s", (endpoint,))
    exists = cursor.fetchone()
    
    if not exists:
        try:
            # Safe way to get user_id even if session format varies
            user_id = session.get('user_id') 
            if not user_id and session.get('username'):
                 cursor.execute("SELECT id FROM users WHERE username=%s", (session['username'],))
                 res = cursor.fetchone()
                 if res: user_id = res[0]
            
            if user_id:
                cursor.execute("""
                    INSERT INTO push_subscriptions (user_id, endpoint, auth, p256dh)
                    VALUES (%s, %s, %s, %s)
                """, (user_id, endpoint, auth, p256dh))
                db.commit()
            return jsonify({'status': 'success', 'message': 'Subscribed successfully'})
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500
    else:
         return jsonify({'status': 'success', 'message': 'Already subscribed'})

def send_push_notification(user_id, title, body, url=None, category='info'):
    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        cursor.execute("SELECT * FROM push_subscriptions WHERE user_id=%s", (user_id,))
        subscriptions = cursor.fetchall()

        if not subscriptions:
            return
        
        icon = "/static/icons/icon-192.png"
        
        payload = json.dumps({
            "title": title,
            "body": body,
            "url": url or "/notif",
            "icon": icon
        })

        for sub in subscriptions:
            try:
                webpush(
                    subscription_info={
                        "endpoint": sub['endpoint'],
                        "keys": {
                            "p256dh": sub['p256dh'],
                            "auth": sub['auth']
                        }
                    },
                    data=payload,
                    vapid_private_key=Config.VAPID_PRIVATE_KEY,
                    vapid_claims={
                        "sub": Config.VAPID_CLAIM_EMAIL
                    }
                )
            except WebPushException as ex:
                if ex.response and ex.response.status_code == 410:
                    cursor.execute("DELETE FROM push_subscriptions WHERE id=%s", (sub['id'],))
                    db.commit()
            except Exception as e:
                print(f"Error sending push: {e}")
                
    except Exception as e:
        print(f"General Push Error: {e}")


# ============================================================
# NOTIFICATION TEMPLATES API
# ============================================================

def ensure_templates_table():
    """Create templates table if not exists"""
    db = get_db()
    cursor = db.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notification_templates (
            id INT NOT NULL AUTO_INCREMENT,
            category ENUM('pengumuman','undangan','tagihan','peringatan','pengingat') NOT NULL,
            name VARCHAR(100) NOT NULL,
            content TEXT NOT NULL,
            created_by INT NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (id),
            KEY category (category),
            KEY created_by (created_by)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
    """)
    db.commit()


@notifications_bp.route('/api/templates', methods=['GET'])
@login_required
def get_templates():
    """Get all templates, optionally filtered by category"""
    ensure_templates_table()
    
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    category = request.args.get('category')
    
    if category:
        cursor.execute("""
            SELECT t.*, u.full_name as creator_name 
            FROM notification_templates t
            LEFT JOIN users u ON t.created_by = u.id
            WHERE t.category = %s
            ORDER BY t.created_at DESC
        """, (category,))
    else:
        cursor.execute("""
            SELECT t.*, u.full_name as creator_name 
            FROM notification_templates t
            LEFT JOIN users u ON t.created_by = u.id
            ORDER BY t.category, t.created_at DESC
        """)
    
    templates = cursor.fetchall()
    return jsonify({'success': True, 'templates': templates})


@notifications_bp.route('/api/templates', methods=['POST'])
@login_required
def create_template():
    """Create a new template"""
    ensure_templates_table()
    
    db = get_db()
    cursor = db.cursor()
    
    data = request.get_json()
    category = data.get('category')
    name = data.get('name')
    content = data.get('content')
    
    if not all([category, name, content]):
        return jsonify({'success': False, 'message': 'Kategori, nama, dan konten wajib diisi'}), 400
    
    # Get current user id
    username = session.get('username')
    cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
    user = cursor.fetchone()
    
    if not user:
        return jsonify({'success': False, 'message': 'User tidak ditemukan'}), 401
    
    user_id = user[0]
    
    try:
        cursor.execute("""
            INSERT INTO notification_templates (category, name, content, created_by)
            VALUES (%s, %s, %s, %s)
        """, (category, name, content, user_id))
        db.commit()
        
        return jsonify({
            'success': True, 
            'message': 'Template berhasil disimpan',
            'template_id': cursor.lastrowid
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


@notifications_bp.route('/api/templates/<int:template_id>', methods=['DELETE'])
@login_required
def delete_template(template_id):
    """Delete a template"""
    ensure_templates_table()
    
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    # Check if template exists
    cursor.execute("SELECT * FROM notification_templates WHERE id = %s", (template_id,))
    template = cursor.fetchone()
    
    if not template:
        return jsonify({'success': False, 'message': 'Template tidak ditemukan'}), 404
    
    try:
        cursor.execute("DELETE FROM notification_templates WHERE id = %s", (template_id,))
        db.commit()
        return jsonify({'success': True, 'message': 'Template berhasil dihapus'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500
