# 🖥️ Mini Remote Monitoring & Management (RMM) Console

Platform manajemen dan pemantauan infrastruktur IT terpusat berbasis web yang dilengkapi dengan **AI Log Interpreter**. Dirancang untuk mensimulasikan alur kerja operasional *IT Support / Helpdesk* modern dalam memantau kesehatan perangkat klien, mengeksekusi tugas pemeliharaan jarak jauh secara aman, serta mendiagnosis kegagalan sistem secara otomatis menggunakan Google Gemini.

---

## 🎯 Latar Belakang & Arsitektur Sistem

Dalam operasional IT skala menengah hingga besar, teknisi tidak dapat memeriksa setiap komputer pengguna secara manual. Sistem RMM ini menerapkan arsitektur **Pull-Based Heartbeat** (komunikasi tarik berkala) yang ringan, di mana agen di sisi klien secara proaktif melaporkan metrik kesehatan perangkat ke server pusat tanpa memerlukan konfigurasi *port-forwarding* yang rumit pada jaringan klien.

```text
+-----------------------------------+
|      Web Management Console       |
|  (HTML5, Tailwind CSS, Vanilla JS)|
+-----------------+-----------------+
                  | HTTP / REST API (X-API-Key)
                  v
+-----------------------------------+       +---------------------------+
|        Central RMM Server         | ----> |   Google Gemini API       |
|         (Python FastAPI)          | <---- |   (gemini-2.5-flash)      |
+-----------------+-----------------+       +---------------------------+
                  |
                  v
         [ SQLite Database ]
     (devices, commands, audit_logs)
                  ^
                  | Heartbeat (10s) & Command Result (X-API-Key)
       +----------+----------+
       |                     |
+------+------+       +------+------+
|  Endpoint   |       |  Endpoint   |
|  Agent #1   |       |  Agent #2   |
| (Laptop/OS) |       | (VM/Device) |
+-------------+       +-------------+
```

---

## ✨ Daftar Fitur Lengkap

- **Auto-Enrollment & Pemantauan Telemetri Real-Time:**
  - Agen (`agent/agent.py`) mengumpulkan `hostname`, `os_info`, `ip_address` lokal, persentase penggunaan `CPU`, persentase `RAM`, dan sisa ruang penyimpanan (`disk_free_gb`) menggunakan `psutil` setiap **10 detik**.
  - Perangkat baru otomatis terdaftar saat mengirim `POST /api/heartbeat` pertama.
- **Deteksi Status Online / Offline Otomatis:**
  - Dashboard melakukan *polling* otomatis setiap **5 detik** ke `GET /api/devices` dan `GET /api/logs` tanpa memuat ulang halaman.
  - Perangkat yang tidak mengirim *heartbeat* lebih dari **30 detik** otomatis ditandai berstatus **Offline** (indikator merah) dan kembali **Online** (indikator hijau) saat *heartbeat* masuk lagi.
- **Panel Aksi Cepat Helpdesk (One-Click Remediation):**
  - `flush_dns`: Membersihkan cache resolusi DNS (`ipconfig /flushdns` di Windows; `resolvectl flush-caches` / `systemd-resolve --flush-caches` di Linux).
  - `restart_spooler`: Memulai ulang layanan antrean cetak (`Restart-Service -Name Spooler -Force` di Windows; `systemctl restart cups` / `service cups restart` di Linux).
  - `ping_gateway`: Menguji konektivitas ping ke *default gateway* jaringan (atau fallback ke `8.8.8.8`).
  - `check_top_processes`: Menampilkan 5 proses dengan konsumsi memori tertinggi di perangkat target.
- **Penampil Keluaran Terminal Langsung & Riwayat Audit:**
  - Konsol gelap langsung menampilkan `stdout` / `stderr` eksekusi terbaru (maupun baris audit log yang diklik operator) lengkap dengan status `SUCCESS` / `ERROR` dan tombol salin output.
- **AI Log Interpreter (Google Gemini API):**
  - Saat hasil perintah berstatus gagal (`is_error = true`), tombol **"Analisis Galat dengan AI"** muncul di panel terminal.
  - Endpoint `POST /api/analyze-log` memanggil model `gemini-2.5-flash` melalui SDK `google-genai` untuk menghasilkan analisis **akar penyebab galat** dan **langkah perbaikan praktis** dalam bahasa Indonesia yang ringkas.
- **Ketahanan Jaringan Agen:**
  - Agen menangani gangguan jaringan (`requests.RequestException`) dengan log peringatan tanpa menghentikan proses latar belakang, sehingga otomatis tersambung kembali begitu server aktif.

---

## 🛡️ Arsitektur Keamanan (Security-by-Design)

1. **Daftar Izin Perintah Terbatas (*Strict Command Allowlist*):**
   - Agen **tidak pernah** menerima atau mengeksekusi string perintah shell mentah dari jaringan maupun menggunakan `shell=True`.
   - Server hanya mengantrekan `command_key` (misalnya `flush_dns`). Agen memetakannya melalui kamus `COMMAND_ALLOWLIST` di `agent/agent.py` ke daftar argumen perintah OS yang sudah ditentukan sebelumnya (`subprocess.run(..., shell=False)`).
   - Setiap `command_key` di luar daftar langsung ditolak (*SECURITY REJECTION*) dan dilaporkan sebagai eksekusi gagal (`is_error = True`) ke server.
2. **Autentikasi Kunci API (`X-API-Key`):**
   - Seluruh endpoint agen dan dasbor (`/api/heartbeat`, `/api/commands`, `/api/commands/{command_id}/result`, `/api/devices`, `/api/logs`, `/api/analyze-log`) dilindungi dependensi `verify_api_key` yang mencocokkan header `X-API-Key` dengan `RMM_API_KEY` menggunakan `secrets.compare_digest` (tahan *timing attack*).
   - Nilai rahasia (`RMM_API_KEY` dan `GEMINI_API_KEY`) disimpan di berkas `.env` dan dikecualikan dari Git melalui `.gitignore`.
3. **Jejak Audit Permanen (*Immutable Audit Trail*):**
   - Setiap hasil eksekusi perintah dicatat ke tabel `audit_logs` beserta `command_id`, `device_id`, `command_key`, `output`, `is_error`, dan `executed_at` untuk kebutuhan audit operasional IT.

---

## 📁 Struktur Direktori Proyek

```text
Mini Remote Monitoring & Management (RMM) Console/
├── server/
│   ├── __init__.py          # Penanda paket Python server
│   ├── main.py              # Entry point FastAPI, REST API, AI Log Interpreter, & static serving
│   ├── database.py          # Koneksi SQLite & inisialisasi tabel (rmm.db)
│   └── models.py            # Skema validasi request/response Pydantic
├── agent/
│   └── agent.py             # Skrip agen lintas OS (psutil, allowlist, auto-reconnect)
├── dashboard/
│   ├── index.html           # Antarmuka Web Console (HTML5 + Tailwind CSS CDN)
│   └── app.js               # Logika polling 5s, aksi cepat, terminal viewer, & AI analyzer
├── .env.example             # Template variabel lingkungan
├── .gitignore               # Pengecualian .env, __pycache__/, *.db, venv/
├── requirements.txt         # Daftar dependensi Python
└── README.md                # Dokumentasi arsitektur & panduan penggunaan
```

---

## 🗄️ Skema Database SQLite (`server/rmm.db`)

Database terbentuk otomatis saat server FastAPI dimulai melalui `init_db()`:

- **`devices`**: `id` (PK), `hostname`, `os_info`, `ip_address`, `cpu_percent`, `ram_percent`, `disk_free_gb`, `status` (`Online`/`Offline`), `last_seen`.
- **`commands`**: `id` (PK), `device_id` (FK), `command_key`, `status` (`pending` → `sent` → `completed`/`failed`), `created_at`.
- **`audit_logs`**: `id` (PK), `command_id` (FK), `device_id` (FK), `command_key`, `output`, `is_error`, `executed_at`.

---

## 🔌 Spesifikasi Endpoint API

| Method | Endpoint | Auth | Deskripsi |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Publik | Menyajikan antarmuka Web Management Console (`dashboard/`). |
| `GET` | `/api/health` | Publik | Memeriksa status server dan koneksi SQLite. |
| `POST` | `/api/heartbeat` | `X-API-Key` | Menerima telemetri agen, auto-register/update perangkat, dan mengirim 1 perintah `pending` tertua (`sent`). |
| `POST` | `/api/commands` | `X-API-Key` | Menambahkan perintah baru ke antrean berdasarkan `device_id` dan `command_key`. |
| `POST` | `/api/commands/{command_id}/result` | `X-API-Key` | Menerima hasil eksekusi agen, memperbarui status perintah, dan mencatat ke `audit_logs`. |
| `GET` | `/api/devices` | `X-API-Key` | Mengambil daftar perangkat dan menandai `Offline` otomatis jika `last_seen > 30 detik`. |
| `GET` | `/api/logs` | `X-API-Key` | Mengambil riwayat eksekusi terbaru dari `audit_logs` (opsional `?limit=` & `?device_id=`). |
| `POST` | `/api/analyze-log` | `X-API-Key` | Menganalisis log galat menggunakan Google Gemini (`gemini-2.5-flash`). |

---

## 🚀 Panduan Instalasi Langkah demi Langkah

### 1. Prasyarat
- Python **3.10+** (disarankan Python 3.11)
- Kunci API Google Gemini dari [Google AI Studio](https://aistudio.google.com/) (untuk fitur AI Log Interpreter)

### 2. Siapkan Virtual Environment & Instal Dependensi
Buka terminal pada direktori proyek:

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Konfigurasi Variabel Lingkungan (`.env`)
Salin berkas `.env.example` menjadi `.env`:
```powershell
Copy-Item .env.example .env   # Windows PowerShell
# cp .env.example .env        # Linux / macOS
```
Lalu ubah nilai variabel di dalam `.env`:
```ini
RMM_SERVER_URL=http://127.0.0.1:8000
RMM_API_KEY=ganti-dengan-kunci-rahasia-anda
GEMINI_API_KEY=AIzaSy...kunci-gemini-anda
```

### 4. Jalankan Central RMM Server
```powershell
uvicorn server.main:app --host 127.0.0.1 --port 8000 --reload
```
Pastikan server aktif dengan membuka `http://127.0.0.1:8000/api/health` atau langsung membuka dasbor di `http://127.0.0.1:8000`. Saat pertama kali mengakses dasbor, klik tombol **Set API Key** dan masukkan nilai `RMM_API_KEY` yang sama dengan `.env`.

### 5. Jalankan Endpoint Agent
Buka terminal baru (pastikan `venv` aktif) lalu jalankan:
```powershell
python agent/agent.py
```
Dalam beberapa detik, perangkat akan muncul otomatis pada daftar perangkat di dashboard dengan status **Online**.

---

## 🧪 Simulasi Multi-Perangkat (Laptop Utama + Mesin Virtual)

Untuk mensimulasikan pengelolaan banyak perangkat dalam satu jaringan lokal (misalnya **Laptop Utama sebagai Server + Agen #1** dan **VM Linux/Windows atau laptop kedua sebagai Agen #2**):

### Langkah 1 — Jalankan Server agar Terbuka di Jaringan Lokal
Di **Laptop Utama**, jalankan server dengan binding `0.0.0.0` agar dapat menerima koneksi dari VM atau perangkat lain di Wi-Fi/LAN:
```powershell
uvicorn server.main:app --host 0.0.0.0 --port 8000
```
Cari alamat IP lokal Laptop Utama (contoh: `192.168.1.30`):
- Windows: `ipconfig` (lihat IPv4 Address pada adapter Wi-Fi / LAN atau adapter Host-Only VM)
- Linux: `ip addr`

> **Catatan Firewall:** Pastikan port `8000` (TCP inbound) diizinkan pada Windows Defender Firewall / `ufw` di laptop utama agar agen dari VM dapat mengakses server.

### Langkah 2 — Jalankan Agen #1 di Laptop Utama
Pada terminal lain di **Laptop Utama**, pastikan `.env` memiliki `RMM_SERVER_URL=http://127.0.0.1:8000` dan `RMM_API_KEY` yang sesuai, lalu jalankan:
```powershell
python agent/agent.py
```

### Langkah 3 — Jalankan Agen #2 di Mesin Virtual (VirtualBox / VMware / WSL / Perangkat Kedua)
1. Gunakan mode jaringan **Bridged Adapter** atau **Host-Only / NAT** yang dapat menjangkau IP Laptop Utama (`192.168.1.30`).
2. Salin folder `agent/` dan berkas `requirements.txt` ke VM, lalu instal dependensi agen (`pip install psutil requests python-dotenv`).
3. Atur variabel lingkungan di VM agar mengarah ke IP Laptop Utama (ganti IP sesuai milik Anda):
   **Linux VM:**
   ```bash
   export RMM_SERVER_URL="http://192.168.1.30:8000"
   export RMM_API_KEY="ganti-dengan-kunci-rahasia-anda"
   python3 agent/agent.py
   ```
   **Windows VM (PowerShell):**
   ```powershell
   $env:RMM_SERVER_URL = "http://192.168.1.30:8000"
   $env:RMM_API_KEY = "ganti-dengan-kunci-rahasia-anda"
   python agent/agent.py
   ```

### Langkah 4 — Uji Coba & Simulasi AI Log Interpreter
1. Buka `http://127.0.0.1:8000` di browser Laptop Utama. Kedua perangkat (**Host** dan **VM**) akan tampil secara bersamaan dengan metrik CPU, RAM, dan sisa disk masing-masing.
2. Pilih salah satu perangkat, lalu klik **Cek Proses Teratas** atau **Flush DNS** untuk melihat keluaran terminal langsung.
3. Untuk menguji fitur **AI Log Interpreter**, picu skenario gagal (misalnya menjalankan **Restart Print Spooler** saat agen berjalan tanpa hak akses Administrator/root sehingga muncul *Access Denied / Permission Denied*), lalu klik tombol **"Analisis Galat dengan AI"** pada panel terminal untuk melihat analisis penyebab dan langkah perbaikannya.
4. Matikan salah satu agen (`Ctrl+C`) dan tunggu > 30 detik; status perangkat tersebut di dashboard otomatis berubah menjadi **Offline**.
