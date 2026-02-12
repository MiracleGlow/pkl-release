from flask import Flask, session
from app.config import Config
from app.database import close_db, get_db
import os

def create_app(config_class=Config):
    app = Flask(__name__, template_folder='../templates', static_folder='../static')
    app.config.from_object(config_class)

    # Ensure upload folders exist
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['USER_UPLOAD_FOLDER'], exist_ok=True)

    # Register Database Teardown
    app.teardown_appcontext(close_db)

    # Context Processor
    @app.context_processor
    def inject_context():
        context = {
            'is_debug': app.config.get('DEBUG', False)
        }
        
        if "user_id" not in session:
            return context
            
        db = get_db()
        cursor = db.cursor(dictionary=True)
        try:
            cursor.execute("SELECT username, role, avatar, email FROM users WHERE id = %s", (session['user_id'],))
            user_data = cursor.fetchone()
            
            if user_data:
                context.update({
                    'username': user_data['username'],
                    'role': user_data['role'],
                    'avatar': user_data['avatar'],
                    'email': user_data['email']
                })
                
                # Nav badge counts
                try:
                    user_id = session['user_id']
                    user_role = user_data['role']
                    
                    # Get team_id and division_id for visibility filtering
                    cursor2 = db.cursor(dictionary=True)
                    cursor2.execute("SELECT team_id, division_id FROM users WHERE id=%s", (user_id,))
                    u_info = cursor2.fetchone()
                    team_id_val = u_info['team_id'] if u_info and u_info['team_id'] else -1
                    division_id_val = u_info['division_id'] if u_info and u_info.get('division_id') else -1
                    cursor2.close()
                    
                    core_roles = ['superadmin', 'ketua', 'sekretaris', 'bendahara', 'ketua_bidang']
                    is_core_int = 1 if user_role in core_roles else 0
                    not_superadmin_int = 1 if user_role != 'superadmin' else 0
                    
                    core_logic_sql = "1"
                    core_params = []
                    if user_role == 'superadmin':
                        core_logic_sql = "1"
                    elif user_role in core_roles:
                        core_logic_sql = "(n.target_role IS NULL OR n.target_role = %s)"
                        core_params.append(user_role)
                    
                    # Undangan belum ditanggapi
                    q_undangan = f"""
                        SELECT COUNT(*) as total FROM notifications n
                        LEFT JOIN notification_responses nr ON n.id = nr.notification_id AND nr.user_id = %s AND nr.response_type IN ('hadir', 'izin')
                        WHERE n.category = 'undangan' AND nr.id IS NULL
                        AND (
                            (n.target_type = 'all' AND %s = 1) OR
                            (n.target_type = 'core' AND %s = 1 AND {core_logic_sql}) OR
                            (n.target_type = 'team' AND n.target_id IN (%s, %s)) OR
                            (n.target_type = 'user' AND n.target_id = %s)
                        )
                    """
                    p_und = [user_id, not_superadmin_int, is_core_int] + core_params + [team_id_val, division_id_val, user_id]
                    cursor3 = db.cursor(dictionary=True)
                    cursor3.execute(q_undangan, tuple(p_und))
                    context['nav_undangan_count'] = cursor3.fetchone()['total']
                    cursor3.close()
                    
                    # Notif belum dibaca (exclude undangan)
                    # Pengumuman & Pengingat: cukup dibaca (read) = selesai
                    # Peringatan: perlu respon selain read
                    q_notif = f"""
                        SELECT COUNT(*) as total FROM notifications n
                        LEFT JOIN notification_responses nr ON n.id = nr.notification_id AND nr.user_id = %s
                        LEFT JOIN notification_reads nread ON n.id = nread.notification_id AND nread.user_id = %s
                        WHERE n.category NOT IN ('undangan')
                        AND nr.created_at IS NULL
                        AND nread.read_at IS NULL
                        AND (
                            (n.target_type = 'all' AND %s = 1) OR
                            (n.target_type = 'core' AND %s = 1 AND {core_logic_sql}) OR
                            (n.target_type = 'team' AND n.target_id IN (%s, %s)) OR
                            (n.target_type = 'user' AND n.target_id = %s)
                        )
                    """
                    p_notif = [user_id, user_id, not_superadmin_int, is_core_int] + core_params + [team_id_val, division_id_val, user_id]
                    cursor4 = db.cursor(dictionary=True)
                    cursor4.execute(q_notif, tuple(p_notif))
                    context['nav_notif_count'] = cursor4.fetchone()['total']
                    cursor4.close()
                except Exception as e:
                    print(f"Error fetching nav badge counts: {e}")
                    context['nav_undangan_count'] = 0
                    context['nav_notif_count'] = 0
        except Exception as e:
            print(f"Error in context processor: {e}")
        finally:
             cursor.close()
            
        return context

    # Register Blueprints
    from app.routes.auth import auth_bp
    from app.routes.main import main_bp
    from app.routes.notifications import notifications_bp
    from app.routes.structure import structure_bp
    from app.routes.calendar import calendar_bp
    from app.routes.admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(structure_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(admin_bp)

    return app
