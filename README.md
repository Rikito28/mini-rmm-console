# 🖥️ Mini Remote Monitoring & Management (RMM) Console

Platform manajemen dan pemantauan infrastruktur IT terpusat berbasis web yang dilengkapi dengan **AI Log Interpreter**. Dirancang untuk mensimulasikan alur kerja operasional *IT Support / Helpdesk* modern dalam memantau kesehatan perangkat klien, mengeksekusi tugas pemeliharaan rutin jarak jauh, serta mendiagnosis kegagalan sistem secara otomatis.

---

## 🎯 Latar Belakang & Tujuan Proyek

Dalam operasional IT skala menengah hingga besar, teknisi tidak dapat memeriksa setiap komputer pengguna secara manual satu per satu. Sistem RMM ini menerapkan arsitektur **Pull-Based Heartbeat** (komunikasi tarik berkala) yang ringan, di mana agen di sisi klien secara proaktif melaporkan status kesehatan perangkat ke server pusat tanpa memerlukan konfigurasi *port-forwarding* yang rumit pada jaringan klien.

### Nilai Utama Sistem:
- **Pemantauan Real-Time:** Deteksi otomatis perangkat *Online/Offline* berdasarkan *heartbeat* 10 detik dan batas toleransi 30 detik.
- **Remediasi Satu Klik:** Eksekusi perintah pemeliharaan harian (*Flush DNS*, *Restart Print Spooler*, *Network Ping*, *Kill Process*) langsung dari peramban web.
- **Diagnostik Cerdas (AI Log Interpreter):** Integrasi dengan **Gemini API** untuk menerjemahkan pesan galat terminal yang mentah menjadi analisis akar masalah dan panduan perbaikan praktis.
- **Keamanan Standar Industri:** Penerapan *Command Whitelisting*, autentikasi berbasis *API Token*, serta pencatatan *Audit Log* menyeluruh.

---

## 🏗️ Arsitektur Sistem

Sistem terdiri dari empat komponen utama yang saling terintegrasi:

```text
+-----------------------------------+
|      Web Management Console       |
|  (HTML, Tailwind CSS, JavaScript) |
+-----------------+-----------------+
                  | HTTP / REST API
                  v
+-----------------------------------+       +-------------------------+
|        Central RMM Server         | ----> |   Gemini API (Free)     |
|     (Python FastAPI / Node.js)    | <---- |  (AI Log Interpreter)   |
+-----------------+-----------------+       +-------------------------+
                  |
                  v
         [ SQLite Database ]
         (Devices, Queue, Logs)
                  ^
                  | Heartbeat (10s) & Task Polling (API Key Auth)
       +----------+----------+
       |                     |
+------+------+       +------+------+
|  Endpoint   |       |  Endpoint   |
|  Agent #1   |       |  Agent #2   |
| (Host OS)   |       | (VM/Device) |
+-------------+       +-------------+
```

### Rincian Komponen & Tumpukan Teknologi
1. **Central RMM Server (`Python FastAPI` / `Node.js` + `SQLite`):**
   - Menangani registrasi perangkat otomatis (*auto-enrollment*).
   - Menyimpan telemetri perangkat, mengelola antrean perintah (*command queue*), dan mencatat riwayat eksekusi.
   - Menjalankan *background task* untuk memeriksa perangkat yang melewati batas *timeout* 30 detik.
2. **Web Management Console (`HTML5`, `Tailwind CSS`, `Vanilla JS`):**
   - Antarmuka dasbor responsif untuk memvisualisasikan status perangkat, metrik penggunaan RAM & penyimpanan, tombol aksi cepat, serta penampil keluaran terminal (*live terminal output viewer*).
3. **Endpoint Agent (`Python` / `PowerShell`):**
   - Skrip mandiri lintas platform yang berjalan di latar belakang (*background process*).
   - Mengirimkan detak jantung (*heartbeat*) berisi informasi sistem setiap 10 detik sekaligus menarik perintah yang tertunda untuk dieksekusi.
4. **AI Log Interpreter (`Google Gemini API`):**
   - Menganalisis konteks perintah yang gagal beserta *standard error (`stderr`)* untuk memberikan rekomendasi solusi kepada administrator.

---

## ✨ Fitur Utama

- **Indikator Status & Telemetri Dasar:**
  - Mengumpulkan `Hostname`, `OS Version`, `Local IP Address`, `RAM Usage (%)`, dan `Disk Free Space (GB)` setiap 10 detik.
  - Otomatis mengubah status perangkat menjadi **Offline** jika tidak ada *heartbeat* masuk selama `> 30 detik`.
- **Tombol Aksi Cepat Helpdesk (One-Click Remediation):**
  - `FLUSH_DNS`: Membersihkan cache resolusi DNS sistem operasi.
  - `RESTART_SPOOLER`: Memulai ulang layanan antrean cetak (*Print Spooler*).
  - `PING_GATEWAY`: Menguji konektivitas dan latensi ke *default gateway* jaringan.
  - `KILL_NOT_RESPONDING`: Menghentikan proses aplikasi yang mengalami *hang / not responding*.
- **Penampil Keluaran Terminal & Analisis AI:**
  - Menampilkan `stdout` dan `stderr` hasil eksekusi perintah secara terstruktur di dasbor.
  - Tombol **"Analyze Error with AI"** muncul ketika perintah gagal (`exit_code != 0`) untuk menjelaskan penyebab galat secara instan.
- **Dukungan Simulasi Multi-Perangkat:**
  - Dapat dijalankan bersamaan pada komputer utama (*Host*) dan mesin virtual ringan (*VirtualBox/VMware/WSL*) atau perangkat lain dalam satu jaringan Wi-Fi untuk mensimulasikan manajemen banyak aset kantor.

---

## 🛡️ Mekanisme Keamanan (Security-by-Design)

Sebagai sistem kendali jarak jauh, keamanan dirancang menjadi prioritas utama:

1. **Daftar Izin Perintah Terbatas (*Strict Command Whitelisting*):**
   - Agen **tidak menerima** string perintah *shell* mentah dari jaringan.
   - Server hanya mengirimkan *Command ID* (contoh: `FLUSH_DNS`). Agen kemudian memetakan ID tersebut ke perintah sistem lokal yang sudah di-*hardcode* secara aman. Permintaan di luar daftar izin akan langsung ditolak untuk mencegah kerentanan *Arbitrary Remote Code Execution (RCE)*.
2. **Autentikasi Kunci API (*Bearer/Header API Token*):**
   - Setiap komunikasi antara agen dan server wajib menyertakan header autentikasi `X-API-Key` yang valid.
3. **Jejak Audit Sistem (*Immutable Audit Trail*):**
   - Setiap pengiriman perintah dicatat ke tabel audit dalam database SQLite mencakup: `timestamp`, `target_device_id`, `command_key`, `status`, `exit_code`, dan `raw_output`.
4. **Manajemen Rahasia Lingkungan (*Environment Variables*):**
   - Seluruh kredensial sensitif (`RMM_API_KEY` dan `GEMINI_API_KEY`) disimpan di dalam berkas `.env` dan dikecualikan dari repositori menggunakan `.gitignore`.

---

## 🗄️ Rancangan Skema Database (SQLite)

### 1. Tabel `devices`
| Kolom | Tipe Data | Keterangan |
| :--- | :--- | :--- |
| `device_id` | `TEXT (PK)` | Identitas unik perangkat (UUID / MAC Hash) |
| `hostname` | `TEXT` | Nama komputer klien |
| `os_info` | `TEXT` | Nama dan versi sistem operasi |
| `ip_address` | `TEXT` | Alamat IP lokal perangkat |
| `ram_usage` | `REAL` | Persentase pemakaian memori saat ini |
| `disk_free_gb` | `REAL` | Sisa kapasitas penyimpanan dalam GB |
| `status` | `TEXT` | `ONLINE` atau `OFFLINE` |
| `last_seen` | `DATETIME` | Waktu terakhir *heartbeat* diterima |

### 2. Tabel `command_logs`
| Kolom | Tipe Data | Keterangan |
| :--- | :--- | :--- |
| `id` | `INTEGER (PK)` | ID unik riwayat perintah (Auto-increment) |
| `device_id` | `TEXT (FK)` | Referensi ke perangkat target |
| `command_key` | `TEXT` | Kode perintah dari daftar izin (mis. `FLUSH_DNS`) |
| `status` | `TEXT` | `PENDING`, `RUNNING`, `SUCCESS`, `FAILED` |
| `output` | `TEXT` | Keluaran terminal (`stdout` / `stderr`) |
| `ai_analysis` | `TEXT` | Hasil penjelasan akar masalah dari Gemini API |
| `created_at` | `DATETIME` | Waktu perintah dibuat oleh operator |
| `executed_at` | `DATETIME` | Waktu hasil eksekusi diterima dari agen |

---

## 🔌 Spesifikasi Endpoint API Utama

| Method | Endpoint | Aktor | Deskripsi |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/agent/heartbeat` | Endpoint Agent | Mengirim metrik sistem & menerima antrean perintah berstatus `PENDING`. |
| `POST` | `/api/agent/result` | Endpoint Agent | Mengirim hasil eksekusi perintah (`exit_code` & `output`) ke server. |
| `GET` | `/api/devices` | Web Console | Mengambil daftar seluruh perangkat beserta status dan telemetri terbaru. |
| `POST` | `/api/devices/{id}/command` | Web Console | Menambahkan perintah baru dari *whitelist* ke antrean perangkat target. |
| `GET` | `/api/commands/{id}` | Web Console | Mengambil detail keluaran terminal dari eksekusi perintah tertentu. |
| `POST` | `/api/commands/{id}/analyze` | Web Console | Mengirim log galat ke Gemini API untuk menghasilkan panduan solusi. |

---

## 📁 Struktur Direktori Proyek

```text
mini-rmm-console/
├── server/
│   ├── main.py              # Entry point FastAPI & routing API
│   ├── database.py          # Koneksi SQLite & inisialisasi tabel
│   ├── models.py            # Skema validasi data (Pydantic)
│   ├── ai_interpreter.py    # Integrasi Google Gemini API
│   └── static/              # File antarmuka Web Console
│       ├── index.html       # Struktur UI dasbor (Tailwind CSS)
│       └── app.js           # Logika pembaruan data & aksi tombol
├── agent/
│   └── agent.py             # Skrip agen mandiri (telemetri & command whitelist)
├── .env.example             # Template variabel lingkungan (API Keys)
├── .gitignore               # Pengecualian .env, __pycache__, dan file .db
├── requirements.txt         # Daftar dependensi Python (fastapi, uvicorn, psutil, dll.)
└── README.md                # Dokumentasi arsitektur & panduan proyek
```

---

## 🚀 Tahapan Implementasi (Roadmap Pengembangan)

- [ ] **Fase 1 - Backend & Database:** Inisialisasi server FastAPI, pembuatan skema SQLite, dan pembuatan endpoint *heartbeat* serta pencatatan audit.
- [ ] **Fase 2 - Endpoint Agent:** Pembuatan skrip agen dengan pustaka `psutil`, implementasi *command whitelist*, dan mekanisme *auto-reconnect* saat koneksi terputus.
- [ ] **Fase 3 - Web Management Console:** Pembuatan antarmuka dasbor dengan pembaruan otomatis (*polling* tiap 5 detik), indikator status perangkat, dan *terminal output modal*.
- [ ] **Fase 4 - AI Log Interpreter:** Integrasi Gemini API untuk menganalisis *log* perintah yang gagal dan menampilkannya di dasbor.
- [ ] **Fase 5 - Pengujian Multi-Perangkat:** Simulasi menjalankan server + 1 agen di laptop utama serta 1 agen tambahan di mesin virtual / perangkat kedua pada jaringan Wi-Fi lokal.