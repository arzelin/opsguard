# OpsGuard — Cloud Governance Portal

Prototaip portal tadbir urus *cloud outsourcing & managed services* (menyokong **SDG 12 · Target 12.2**) yang dibina menggunakan **Flask** (API + UI dalam satu fail `app.py`) dan **MySQL**. Projek ini dibangunkan bagi memenuhi keperluan kursus **BIT35103: Cloud Computing: Trends and Directions**.

## Ciri-ciri Utama

* **Dashboard:** Ringkasan bilangan operator, pematuhan SLA, skor pematuhan, kesiapsiagaan keluar (*exit readiness*), dan risiko tinggi.
* **Cloud Operators:** Tambah, kemas kini, cari, dan padam penyedia perkhidmatan awan bagi jabatan **HR**, **Finance**, dan **Procurement**.
* **SLA Monitoring:** Kira *actual uptime* dan status `MET` / `BREACHED` secara automatik.
* **Compliance & Exit Plans:** Senarai semak kawalan pematuhan dan pelan keluar operator.
* **Risk Register:** Kira *risk score* (`likelihood × impact`) dan tahap risiko (`Low`, `Medium`, `High`).
* **Export CSV:** Muat turun rekod setiap modul terus ke format `.csv` melalui butang **Export CSV**.
* **SDG 12 Sustainability:** Penerangan ringkas kaitan tadbir urus awan dengan kecekapan sumber.

## Struktur Projek

```text
opsguard/
├── app.py            # Gabungan backend Flask, sambungan MySQL, init jadual & UI HTML/CSS/JS
├── requirements.txt  # Senarai pakej Python (Flask, flask-cors, mysql-connector-python, gunicorn)
├── .env.example      # Contoh pemboleh ubah persekitaran (environment variables)
├── .gitignore        # Mengecualikan venv, __pycache__, .env, dll.
└── README.md         # Dokumentasi projek
```

## Cara Jalankan di VS Code (Lokal + XAMPP)

1. **Hidupkan MySQL di XAMPP**
   * Buka **XAMPP Control Panel** dan pastikan **MySQL** berstatus hijau (`Running`).
2. **Cipta database `opsguard`**
   * Buka `http://localhost/phpmyadmin` → tab **SQL** → jalankan:

     ```sql
     CREATE DATABASE IF NOT EXISTS opsguard;
     ```
3. **Sediakan persekitaran Python & pasang pakej**

   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS / Linux:
   source venv/bin/activate
   
   pip install -r requirements.txt
   ```
4. **Jalankan aplikasi**

   ```bash
   python app.py
   ```

   Jadual MySQL akan dijana secara automatik melalui `init_db()` jika belum wujud.
5. **Buka di browser**
   * Pergi ke `http://127.0.0.1:5000`

### Konfigurasi Environment Variables (Pilihan)

Jika MySQL anda menggunakan kata laluan atau port berbeza, rujuk `.env.example`:

* `DB_HOST` (lalai: `127.0.0.1`)
* `DB_PORT` (lalai: `3306`)
* `DB_NAME` (lalai: `opsguard`)
* `DB_USER` (lalai: `root`)
* `DB_PASSWORD` (lalai: kosong)
* `FLASK_DEBUG` (lalai: `true`)

## Cara Deploy ke AWS (EC2 + Gunicorn)

1. **Clone repositori di EC2 (Ubuntu)**

   ```bash
   sudo apt update
   sudo apt install -y python3-venv python3-pip git
   git clone https://github.com/arzelin/opsguard.git
   cd opsguard
   ```
2. **Pasang dependencies**

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```
3. **Tetapkan environment variables & jana jadual database**

   ```bash
   export DB_HOST="ENDPOINT_RDS_ATAU_127.0.0.1"
   export DB_PORT="3306"
   export DB_NAME="opsguard"
   export DB_USER="root"
   export DB_PASSWORD="PASSWORD_DB_AWAK"
   export FLASK_DEBUG="false"
   
   python3 -c "import app; app.init_db()"
   ```
4. **Jalankan aplikasi guna Gunicorn**

   ```bash
   gunicorn -w 2 -b 0.0.0.0:5000 app:app
   ```
5. **Akses melalui browser**
   * Pastikan **Port 5000** (Custom TCP) dibuka dalam *Security Group* EC2, kemudian buka: `http://<EC2_PUBLIC_IP>:5000`

## Nota

Prototaip ini bertujuan untuk pembelajaran dan demonstrasi tadbir urus awan sahaja, dan tidak mengukur penggunaan elektrik atau pelepasan karbon secara langsung.
