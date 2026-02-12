from flask import Blueprint, render_template, request, redirect, url_for, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
import re
from app.database import get_db
from app.config import Config

auth_bp = Blueprint('auth', __name__)

# --- Helper: Email Validation ---
def is_valid_email(email):
    """Basic email format validation."""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

# --- Helper: Get Org Settings ---
def get_org_settings():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT org_name, org_logo FROM organization_settings LIMIT 1")
    settings = cursor.fetchone()
    if not settings:
        return {'org_name': 'OZIFY', 'org_logo': 'default_logo.png'}
    return settings

# --- API: Validate Invitation Code (Step 1) ---
@auth_bp.route('/api/validate-invitation', methods=['POST'])
def validate_invitation():
    """
    Validates full_name, email, and invitation_code.
    Returns JSON response for AJAX handling.
    """
    data = request.get_json()
    
    full_name = data.get('full_name', '').strip()
    email = data.get('email', '').strip().lower()
    invitation_code = data.get('invitation_code', '').strip()
    
    # --- Validation ---
    if not full_name or len(full_name) < 3:
        return jsonify({'success': False, 'message': 'Nama lengkap minimal 3 karakter.'}), 400
    
    if not email or not is_valid_email(email):
        return jsonify({'success': False, 'message': 'Format email tidak valid.'}), 400
    
    if not invitation_code:
        return jsonify({'success': False, 'message': 'Kode undangan wajib diisi.'}), 400
    
    # --- Check if email already exists ---
    db = get_db()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
    existing_user = cursor.fetchone()
    
    if existing_user:
        return jsonify({'success': False, 'message': 'Email sudah terdaftar. Gunakan email lain.'}), 400
    
    # --- Validate Invitation Code ---
    if invitation_code != Config.ADMIN_SECRET:
        return jsonify({'success': False, 'message': 'Kode undangan tidak valid.'}), 400
    
    # --- Success: Code is valid ---
    return jsonify({'success': True, 'message': 'Kode undangan valid. Silakan lanjutkan.'}), 200


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if "username" in session:
        return redirect(url_for("main.home"))

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
        user = cursor.fetchone()

        if user and check_password_hash(user["password"], password):
            session["username"] = user["username"]
            session["role"] = user["role"]
            session["user_id"] = user["id"]
            
            if request.form.get("remember"):
                session.permanent = True

            return redirect(url_for("main.home"))
        else:
            return render_template("login.html", error="Username atau password salah!", org_settings=get_org_settings())

    return render_template("login.html", org_settings=get_org_settings())


@auth_bp.route('/daftar', methods=['GET', 'POST'])
def daftar():
    if "username" in session:
        return redirect(url_for("main.home"))

    if request.method == "POST":
        # --- Get all form data (from 2-step process) ---
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        token = request.form.get("token", "").strip()
        
        # --- Server-side re-validation (Security Best Practice) ---
        errors = []
        
        if not full_name or len(full_name) < 3:
            errors.append("Nama lengkap minimal 3 karakter.")
        
        if not email or not is_valid_email(email):
            errors.append("Format email tidak valid.")
        
        if not username or len(username) < 3:
            errors.append("Username minimal 3 karakter.")
        
        if not password or len(password) < 6:
            errors.append("Password minimal 6 karakter.")
        
        if token != Config.ADMIN_SECRET:
            errors.append("Kode undangan tidak valid.")
        
        if errors:
            return render_template("daftar.html", error=" ".join(errors), org_settings=get_org_settings())
        
        # --- Check for existing email/username ---
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            return render_template("daftar.html", error="Email sudah terdaftar.", org_settings=get_org_settings())
        
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            return render_template("daftar.html", error="Username sudah digunakan.", org_settings=get_org_settings())
        
        # --- Create User ---
        hashed = generate_password_hash(password)
        role = "member"
        avatar = f"https://ui-avatars.com/api/?background=random&name={username}"

        try:
            cursor.execute(
                "INSERT INTO users (username, password, full_name, email, role, avatar) VALUES (%s, %s, %s, %s, %s, %s)",
                (username, hashed, full_name, email, role, avatar)
            )
            db.commit()
            return redirect(url_for("auth.login"))
        except mysql.connector.Error as err:
            return render_template("daftar.html", error=f"Gagal mendaftar: {err}", org_settings=get_org_settings())

    return render_template("daftar.html", org_settings=get_org_settings())


@auth_bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login'))


@auth_bp.route('/lupa')
def lupa():
    return render_template("lupa-password.html", org_settings=get_org_settings())
