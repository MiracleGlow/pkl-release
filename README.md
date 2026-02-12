# ![OZIFY Logo](https://github.com/MiracleGlow/asset/blob/master/icon/ozify.png) OZIFY

 **Sistem Manajemen Organisasi - PWA · SPA · Monolitik**

---

## ✨ Pengertian, Fungsi, dan Tujuan

**OZIFY** adalah aplikasi sistem manajemen organisasi yang dirancang untuk membantu tim, UKM, organisasi siswa, dan komunitas dalam menjalankan kegiatan organisasi secara terpusat dan efisien. Aplikasi ini mencakup modul-modul inti seperti penjadwalan aktivitas, manajemen keuangan, pengumuman internal, dan pengelolaan izin (cuti/izin anggota).

Tujuan utama OZIFY:

* Memudahkan koordinasi antar anggota dan divisi.
* Menyederhanakan pencatatan keuangan organisasi dan pelaporan.
* Menyediakan pusat informasi (pengumuman) yang mudah diakses.
* Menyederhanakan proses pengajuan dan persetujuan izin.
* Menyediakan pengalaman modern (PWA/SPA) agar akses cepat melalui web dan perangkat mobile.

Fungsi inti OZIFY meliputi:

* Penjadwalan kegiatan (kalender, pengingat, sinkronisasi acara).
* Modul keuangan (pemasukan, pengeluaran, anggaran, laporan cepat).
* Pengumuman dan berita internal (publikasi dengan hak akses berdasarkan role).
* Sistem pengajuan izin dan approval workflow.
* Manajemen anggota dan role-based access control.

---

## 🚀 Fitur Utama

* **Dashboard ringkasan**: statistik kegiatan, saldo kas, pengumuman terbaru.
* **Kalender & Agenda**: buat, edit, dan bagikan event organisasi.
* **Keuangan terpusat**: catat transaksi, buat kategori, dan ekspor laporan.
* **Pengumuman bertarget**: kirim pengumuman ke seluruh anggota atau kelompok tertentu.
* **Izin & Persetujuan**: alur pengajuan izin online dengan notifikasi ke pemimpin.
* **Pencatatan aktivitas**: histori perubahan dan audit trail sederhana.
* **Responsif & Offline-capable**: sebagai PWA, aplikasi tetap bisa menampilkan konten dasar saat offline.

---

## 🛠️ Arsitektur & Pendekatan Teknis

OZIFY dibangun sebagai aplikasi **monolitik** dengan pendekatan **Single Page Application (SPA)** dan dukungan **Progressive Web App (PWA)**. Artinya kode backend dan frontend berada dalam satu proyek yang terintegrasi, memudahkan deploy untuk tim kecil, sementara pengalaman pengguna dioptimalkan layaknya aplikasi native melalui SPA + cache service worker.

Keuntungan pendekatan ini:

* Deploy lebih mudah untuk tim kecil atau lingkungan sekolah/komunitas.
* Interaksi UI lebih halus tanpa reload halaman penuh (SPA).
* Kemampuan offline dan instalasi ke homescreen (PWA).

---

## 🧩 Tech Stacks & Dependencies

Berikut ringkasan teknologi dan library yang digunakan di OZIFY (ikon disertakan untuk visual cepat):

* ![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square\&logo=python\&logoColor=white) **Python** — bahasa pemrograman utama.
* ![Flask](https://img.shields.io/badge/Flask-000000?style=flat-square\&logo=flask\&logoColor=white) **Flask** — web framework ringan untuk backend dan routing.
* ![MySQL](https://img.shields.io/badge/MySQL-4479A1?style=flat-square\&logo=mysql\&logoColor=white) **MySQL (mysql-connector)** — database relasional; `mysql-connector` untuk koneksi langsung.
* ![Werkzeug](https://img.shields.io/badge/Werkzeug-4B8BBE?style=flat-square) **Werkzeug** — utilitas WSGI dan keamanan password (hashing).
* ![Jinja](https://img.shields.io/badge/Jinja2-B41717?style=flat-square\&logo=jinja\&logoColor=white) **Jinja** — template engine untuk rendering HTML.
* ![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=flat-square\&logo=html5\&logoColor=white) **HTML** — struktur halaman.
* ![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=flat-square\&logo=css3\&logoColor=white) **CSS** — styling.
* ![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=flat-square\&logo=javascript\&logoColor=black) **JavaScript** — interaktivitas frontend.
* ![Chart.js](https://img.shields.io/badge/Chart.js-FF6384?style=flat-square) **Chart.js** — visualisasi grafik (laporan keuangan, statistik).
* ![Bootstrap](https://img.shields.io/badge/Bootstrap-7952B3?style=flat-square\&logo=bootstrap\&logoColor=white) **Bootstrap 5** — komponen UI responsif.
* ![VaniceUI](https://img.shields.io/badge/VaniceUI-00C3A4?style=flat-square) **VaniceUI** — library UI/komponen By MiracleGlow

> Catatan: `mysql-connector` dipilih untuk koneksi database yang ringan tanpa ORM. Untuk proyek berskala lebih besar atau kebutuhan migrasi/abstraksi, pertimbangkan menggunakan SQLAlchemy.

---

## 🎯 Target Pengguna & Skenario Pemakaian

OZIFY cocok untuk:

* Organisasi sekolah (OSIS, ekstrakurikuler).
* Komunitas lokal dan kelompok relawan.
* Unit kegiatan mahasiswa dan kelompok project.

Contoh skenario:

1. Bendahara mencatat pemasukan sumbangan dan membuat laporan bulanan.
2. Sekretaris menjadwalkan rapat dan mengirim pengumuman otomatis.
3. Anggota mengajukan izin hadir dan mendapatkan persetujuan dari ketua.

---

## 🔐 Keamanan & Privasi (ringkas)

* Autentikasi berbasis session/secure cookies (Werkzeug helpers untuk hashing password).
* Role-based access control: setiap fitur dibatasi berdasarkan peran (superadmin, main leader, secretary, finance, team leader, member).
* Data sensitif (password) disimpan dalam bentuk hash, bukan teks jelas.

---

---

## 📁 Struktur Proyek (Refactored)

```
/ozify
├── /app
│   ├── __init__.py          # App Factory & Konfigurasi Blueprint
│   ├── config.py            # Konfigurasi Environment & App
│   ├── database.py          # Koneksi Database
│   ├── helpers.py           # Fungsi Bantuan (Time, Notification Logic)
│   ├── decorators.py        # Decorator (Login, Role Check)
│   └── /routes
│       ├── auth.py          # Login, Register, Logout
│       ├── main.py          # Dashboard, Profil, Chat, Calendar
│       ├── notifications.py # Logika & API Notifikasi
│       └── structure.py     # Logika Struktur Organisasi
├── /static                  # Assets (CSS, JS, Images, Uploads)
├── /templates               # Jinja2 Templates
├── run.py                   # Entry Point Aplikasi
├── requirements.txt         # Daftar Library
└── README.md                # Dokumentasi
```
