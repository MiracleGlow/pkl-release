import os
from datetime import datetime, timedelta
import re
from app.database import get_db
from app.config import Config

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in Config.ALLOWED_EXTENSIONS

def format_time_label(dt):
    now = datetime.now()
    if dt.date() == now.date():
        return "HARI INI"
    elif dt.date() == (now - timedelta(days=1)).date():
        return "KEMARIN"
    else:
        return dt.strftime("%d %B %Y")

def time_ago(dt):
    now = datetime.now()
    diff = now - dt
    
    seconds = diff.total_seconds()
    
    if seconds < 60:
        return f"{int(seconds)} detik yang lalu"
    elif seconds < 3600:
        return f"{int(seconds // 60)} menit yang lalu"
    elif seconds < 86400:
        return f"{int(seconds // 3600)} jam yang lalu"
    elif seconds < 604800:
        return f"{int(seconds // 86400)} hari yang lalu"
    else:
        weeks = int(seconds // 604800)
        if weeks < 4:
            return f"{weeks} minggu yang lalu"
        else:
             # Fallback for older
            return dt.strftime("%d %b %Y")

def get_user_notifications(user_id, user_role, team_id, limit=5, exclude_category=None):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    core_roles = ['superadmin', 'ketua', 'sekretaris', 'bendahara', 'ketua_bidang']
    is_core_int = 1 if user_role in core_roles else 0
    not_superadmin_int = 1 if user_role != 'superadmin' else 0
    team_id_val = team_id if team_id else -1
    
    # Core Logic
    core_logic_sql = "1"
    core_params = []
    if user_role == 'superadmin':
        core_logic_sql = "1"
    elif user_role in core_roles:
        core_logic_sql = "(n.target_role IS NULL OR n.target_role = %s)"
        core_params.append(user_role)
    
    exclude_sql = ""
    exclude_params = []
    if exclude_category:
        exclude_sql = "AND n.category != %s"
        exclude_params = [exclude_category]
    
    query = f"""
        SELECT n.*, u.username as sender_username, u.full_name as sender_full_name, u.role as sender_role,
               nr.created_at as read_at
        FROM notifications n
        LEFT JOIN users u ON n.sender_id = u.id
        LEFT JOIN notification_responses nr ON n.id = nr.notification_id AND nr.user_id = %s
        WHERE 
           ((n.target_type = 'all' AND %s = 1) OR
           (n.target_type = 'core' AND %s = 1 AND {core_logic_sql}) OR
           (n.target_type = 'team' AND n.target_id = %s) OR
           (n.target_type = 'user' AND n.target_id = %s))
           {exclude_sql}
        ORDER BY n.created_at DESC
        LIMIT %s
    """
    
    params = [user_id, not_superadmin_int, is_core_int]
    params.extend(core_params)
    params.extend([team_id_val, user_id])
    params.extend(exclude_params)
    params.append(limit)
    
    cursor.execute(query, tuple(params))
    notifs = cursor.fetchall()
    
    count_query = f"""
        SELECT COUNT(*) as total
        FROM notifications n
        LEFT JOIN notification_responses nr ON n.id = nr.notification_id AND nr.user_id = %s
        WHERE 
           ((n.target_type = 'all' AND %s = 1) OR
           (n.target_type = 'core' AND %s = 1 AND {core_logic_sql}) OR
           (n.target_type = 'team' AND n.target_id = %s) OR
           (n.target_type = 'user' AND n.target_id = %s))
           {exclude_sql}
           AND nr.created_at IS NULL
    """
    
    count_params = [user_id, not_superadmin_int, is_core_int]
    count_params.extend(core_params)
    count_params.extend([team_id_val, user_id])
    count_params.extend(exclude_params)

    cursor.execute(count_query, tuple(count_params))
    unread_count = cursor.fetchone()['total']
    
    clean = re.compile('<.*?>')
    for item in notifs:
        item['is_unread'] = True if not item['read_at'] else False
        item['time_str'] = item['created_at'].strftime("%d %b, %H:%M")
        
        clean_text = re.sub(clean, '', item['content'])
        item['clean_content'] = (clean_text[:60] + '...') if len(clean_text) > 60 else clean_text

        # Resolve Sender Display
        s_name = item['sender_full_name'] if item['sender_full_name'] else item['sender_username']
        s_role = item['sender_role'] if item['sender_role'] else 'Member'
        item['sender_display'] = f"{s_name} ({s_role})"

        # UI Fields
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
            item['type_label'] = 'Pengumuman'
            item['ui_bg_class'] = 'bg-blue-500' # Icon BG
            
        elif cat == 'undangan':
            item['ui_icon'] = 'ri-calendar-event-line'
            item['type_label'] = 'Undangan'
            item['ui_bg_class'] = 'bg-green-500'
            if item.get('event_time'):
                item['ui_meta'] = item['event_time'].strftime("%d %b %Y • %H:%M WIB")
                item['ui_meta_icon'] = 'ri-time-line'
                item['ui_meta_class'] = 'text-green'
                
        elif cat == 'tagihan':
            item['ui_icon'] = 'ri-bank-card-line'
            item['type_label'] = 'Tagihan Kas'
            item['ui_bg_class'] = 'bg-yellow-500'
            if item.get('deadline'):
                item['ui_meta'] = "Jatuh tempo: " + item['deadline'].strftime("%d %b %Y")
                item['ui_meta_icon'] = 'ri-wallet-3-line'
                item['ui_meta_class'] = "text-yellow"
                
        elif cat == 'peringatan':
             item['ui_icon'] = 'ri-alarm-warning-line'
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
        
    return notifs, unread_count

def format_indo_date(dt):
    if not dt: return ""
    days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu', 'Minggu']
    months = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']
    
    day_name = days[dt.weekday()]
    month_name = months[dt.month - 1]
    
    return f"{day_name}, {dt.day} {month_name} {dt.year}"
