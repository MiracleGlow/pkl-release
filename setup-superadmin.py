import mysql.connector
from werkzeug.security import generate_password_hash
from dotenv import load_dotenv
import os

# Load environment variables dari file .env
load_dotenv()

def get_db_connection():
    """Membuat koneksi ke database"""
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASS", ""),
        database=os.getenv("DB_NAME", "ozify")
    )

def init_db():
    """Fungsi untuk inisialisasi tabel jika belum ada"""
    try:
        db = get_db_connection()
        cursor = db.cursor()
        
        print("--- Memeriksa & Menyiapkan Database ---")

        # 1. Buat Tabel Teams terlebih dahulu (karena users punya FK ke teams)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS teams (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB;
        """)
        print("✓ Tabel 'teams' siap.")

        # 2. Buat Tabel Users dengan struktur lengkap
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(100) UNIQUE NOT NULL,
            password VARCHAR(255) NOT NULL,
            role ENUM(
                'superadmin',
                'main_leader',
                'secretary',
                'finance',
                'team_leader',
                'member'
            ) NOT NULL DEFAULT 'member',
            avatar VARCHAR(255) DEFAULT 'https://ui-avatars.com/api/?background=random&name=User',
            team_id INT DEFAULT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT fk_team FOREIGN KEY (team_id) REFERENCES teams(id) ON DELETE SET NULL
        ) ENGINE=InnoDB;
        """)
        print("✓ Tabel 'users' siap.")

        db.commit()
        cursor.close()
        db.close()
        return True

    except mysql.connector.Error as err:
        print(f"❌ Error Database: {err}")
        print("Pastikan database 'ozify' sudah dibuat di phpMyAdmin/MySQL.")
        return False

def create_superadmin():
    # Jalankan inisialisasi tabel dulu
    if not init_db():
        return

    db = get_db_connection()
    cursor = db.cursor()

    print("\n--- Setup Superadmin ---")
    username = input("Masukkan Username Superadmin: ")
    password = input("Masukkan Password Superadmin: ")
    
    hashed = generate_password_hash(password)

    try:
        # Cek apakah username sudah ada
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            print(f"⚠️  Warning: Username '{username}' sudah digunakan!")
        else:
            cursor.execute(
                "INSERT INTO users (username, password, role, avatar) VALUES (%s, %s, 'superadmin', 'https://ui-avatars.com/api/?background=0D8ABC&color=fff&name=SA')",
                (username, hashed)
            )
            db.commit()
            print(f"✅ Sukses! Superadmin '{username}' telah dibuat.")
            print("Silakan jalankan 'python app.py' dan login.")

    except mysql.connector.Error as err:
        print(f"❌ Gagal membuat user: {err}")
    finally:
        cursor.close()
        db.close()

if __name__ == "__main__":
    create_superadmin()