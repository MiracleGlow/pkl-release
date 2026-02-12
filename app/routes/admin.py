from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, session
from app.database import get_db
from app.decorators import login_required, superadmin_required
from app.helpers import allowed_file
from werkzeug.security import generate_password_hash
from werkzeug.utils import secure_filename
import re
import os
import uuid

admin_bp = Blueprint('admin', __name__)

@admin_bp.route('/kelola-user')
@login_required
@superadmin_required
def kelola_user():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    # Fetch all users
    cursor.execute("SELECT id, username, full_name, email, role, avatar, phone, bio FROM users ORDER BY created_at DESC")
    users = cursor.fetchall()
    
    return render_template('kelola-user.html', 
                           users=users, 
                           page_title='Kelola User', 
                           active_page='kelola-user',
                           username=session.get('username'))

@admin_bp.route('/kelola-user/add', methods=['POST'])
@login_required
@superadmin_required
def add_user():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    full_name = request.form.get('full_name', '').strip()
    username = request.form.get('username', '').strip()
    email = request.form.get('email', '').strip().lower()
    password = request.form.get('password', '')
    role = request.form.get('role', 'member')
    
    # Basic Validation
    if not full_name or not username or not email or not password:
        flash('Semua field wajib diisi!', 'danger')
        return redirect(url_for('admin.kelola_user'))
        
    # Check duplicate
    cursor.execute("SELECT id FROM users WHERE username = %s OR email = %s", (username, email))
    if cursor.fetchone():
        flash('Username atau Email sudah terdaftar!', 'danger')
        return redirect(url_for('admin.kelola_user'))
        
    hashed_password = generate_password_hash(password)
    avatar = f"https://ui-avatars.com/api/?background=random&name={username}"
    
    try:
        cursor.execute("""
            INSERT INTO users (username, full_name, email, password, role, avatar) 
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (username, full_name, email, hashed_password, role, avatar))
        db.commit()
        flash('User berhasil ditambahkan!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Gagal menambahkan user: {e}', 'danger')
        
    return redirect(url_for('admin.kelola_user'))

@admin_bp.route('/kelola-user/edit/<int:user_id>', methods=['POST'])
@login_required
@superadmin_required
def edit_user(user_id):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    full_name = request.form.get('full_name', '').strip()
    username = request.form.get('username', '').strip()
    email = request.form.get('email', '').strip().lower()
    role = request.form.get('role', 'member')
    password = request.form.get('password', '')
    
    # Check duplicate excluding self
    cursor.execute("SELECT id FROM users WHERE (username = %s OR email = %s) AND id != %s", (username, email, user_id))
    if cursor.fetchone():
        flash('Username atau Email sudah digunakan user lain!', 'danger')
        return redirect(url_for('admin.kelola_user'))
    
    try:
        if password:
            hashed_password = generate_password_hash(password)
            cursor.execute("""
                UPDATE users SET full_name=%s, username=%s, email=%s, role=%s, password=%s 
                WHERE id=%s
            """, (full_name, username, email, role, hashed_password, user_id))
        else:
            cursor.execute("""
                UPDATE users SET full_name=%s, username=%s, email=%s, role=%s 
                WHERE id=%s
            """, (full_name, username, email, role, user_id))
            
        db.commit()
        flash('User berhasil diperbarui!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Gagal memperbarui user: {e}', 'danger')
        
    return redirect(url_for('admin.kelola_user'))

@admin_bp.route('/kelola-user/delete/<int:user_id>', methods=['POST'])
@login_required
@superadmin_required
def delete_user(user_id):
    # Prevent deleting self
    if user_id == session.get('user_id'):
        flash('Anda tidak dapat menghapus akun sendiri!', 'danger')
        return redirect(url_for('admin.kelola_user'))
        
    db = get_db()
    cursor = db.cursor()
    
    try:
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        db.commit()
        flash('User berhasil dihapus!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Gagal menghapus user: {e}', 'danger')
        
    return redirect(url_for('admin.kelola_user'))


# ==========================================
# PENGATURAN ORGANISASI (Superadmin Only)
# ==========================================

SYSTEM_UPLOAD_FOLDER = os.path.join('static', 'uploads', 'system', 'images')

@admin_bp.route('/pengaturan-organisasi')
@login_required
@superadmin_required
def pengaturan_organisasi():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT id, org_name, org_logo FROM organization_settings LIMIT 1")
    settings = cursor.fetchone()
    if not settings:
        settings = {'id': None, 'org_name': 'Nama Organisasi', 'org_logo': 'default_logo.png'}
    
    return render_template('pengaturan-organisasi.html',
                           settings=settings,
                           page_title='Pengaturan Organisasi',
                           active_page='pengaturan-organisasi')


@admin_bp.route('/pengaturan-organisasi/update', methods=['POST'])
@login_required
@superadmin_required
def update_org_settings():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    org_name = request.form.get('org_name', '').strip()
    
    if not org_name:
        flash('Nama organisasi tidak boleh kosong!', 'danger')
        return redirect(url_for('admin.pengaturan_organisasi'))
    
    # Handle logo upload
    new_logo_filename = None
    if 'org_logo' in request.files:
        file = request.files['org_logo']
        if file and file.filename and allowed_file(file.filename):
            ext = file.filename.rsplit('.', 1)[1].lower()
            new_logo_filename = f"org_logo_{uuid.uuid4().hex[:8]}.{ext}"
            
            os.makedirs(SYSTEM_UPLOAD_FOLDER, exist_ok=True)
            file.save(os.path.join(SYSTEM_UPLOAD_FOLDER, new_logo_filename))
    
    try:
        cursor.execute("SELECT id, org_logo FROM organization_settings LIMIT 1")
        existing = cursor.fetchone()
        
        if existing:
            if new_logo_filename:
                old_logo = existing['org_logo']
                if old_logo and old_logo != 'default_logo.png':
                    old_path = os.path.join(SYSTEM_UPLOAD_FOLDER, old_logo)
                    if os.path.exists(old_path):
                        os.remove(old_path)
                
                cursor.execute("UPDATE organization_settings SET org_name=%s, org_logo=%s WHERE id=%s",
                               (org_name, new_logo_filename, existing['id']))
            else:
                cursor.execute("UPDATE organization_settings SET org_name=%s WHERE id=%s",
                               (org_name, existing['id']))
        else:
            logo = new_logo_filename or 'default_logo.png'
            cursor.execute("INSERT INTO organization_settings (org_name, org_logo) VALUES (%s, %s)",
                           (org_name, logo))
        
        db.commit()
        flash('Pengaturan organisasi berhasil diperbarui!', 'success')
    except Exception as e:
        db.rollback()
        flash(f'Gagal memperbarui pengaturan: {e}', 'danger')
    
    return redirect(url_for('admin.pengaturan_organisasi'))


@admin_bp.route('/pengaturan-organisasi/remove-logo', methods=['POST'])
@login_required
@superadmin_required
def remove_org_logo():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    try:
        cursor.execute("SELECT id, org_logo FROM organization_settings LIMIT 1")
        existing = cursor.fetchone()
        
        if existing and existing['org_logo'] and existing['org_logo'] != 'default_logo.png':
            old_path = os.path.join(SYSTEM_UPLOAD_FOLDER, existing['org_logo'])
            if os.path.exists(old_path):
                os.remove(old_path)
            
            cursor.execute("UPDATE organization_settings SET org_logo='default_logo.png' WHERE id=%s",
                           (existing['id'],))
            db.commit()
            flash('Logo berhasil dihapus!', 'success')
        else:
            flash('Tidak ada logo untuk dihapus.', 'info')
    except Exception as e:
        db.rollback()
        flash(f'Gagal menghapus logo: {e}', 'danger')
    
    return redirect(url_for('admin.pengaturan_organisasi'))