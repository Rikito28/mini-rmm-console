# 🖥️ Mini Remote Monitoring & Management (RMM) Console

Platform manajemen dan pemantauan infrastruktur IT terpusat berbasis web yang dilengkapi dengan **AI Log Interpreter**. Dirancang untuk mensimulasikan alur kerja operasional *IT Support / Helpdesk* modern dalam memantau kesehatan perangkat klien, mengeksekusi tugas pemeliharaan jarak jauh secara aman, serta mendiagnosis kegagalan sistem secara otomatis menggunakan Google Gemini.

## 🎯 Latar Belakang & Arsitektur Sistem

Dalam operasional IT skala menengah hingga besar, teknisi tidak dapat memeriksa setiap komputer pengguna secara manual. Sistem RMM ini menerapkan arsitektur **Pull-Based Heartbeat** (komunikasi tarik berkala) yang ringan, di mana agen di sisi klien secara proaktif melaporkan metrik kesehatan perangkat ke server pusat tanpa memerlukan konfigurasi *port-forwarding* yang rumit pada jaringan klien.

```
+-----------------------------------+
|      Web Management Console       |
|  (HTML5, Tailwind CSS, Vanilla JS)|
+-----------------+-----------------+
                  | HTTP / REST API (X-API-Key)
                  v
+-----------------------------------+       +---------------------------+
|        Central RMM Server         | ----> |   Google Gemini API       |
|         (Python FastAPI)          | <---- | (gemini-3.5-flash-lite)   |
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

## ✨ Daftar Fitur Lengkap

* **Auto-Enrollment & Pemantauan Telemetri Real-Time:**

  * Agen (`agent/agent.py`) mengumpulkan `hostname`, `os_info`, `ip_address` lokal, persentase penggunaan `CPU`, persentase `RAM`, dan sisa ruang penyimpanan (`disk_free_gb`) menggunakan `psutil` setiap **10 detik**.

  * Perangkat baru otomatis terdaftar saat mengirim `POST /api/heartbeat` pertama.

* **Deteksi Status Online / Offline Otomatis:**

  * Dashboard melakukan *polling* otomatis setiap **5 detik** ke `GET /api/devices` dan `GET /api/logs` tanpa memuat ulang halaman.

  * Perangkat yang tidak mengirim *heartbeat* lebih dari **30 detik** otomatis ditandai berstatus **Offline** (indikator merah) dan kembali **Online** (indikator hijau) saat *heartbeat* masuk lagi.

* **Panel Aksi Cepat Helpdesk (One-Click Remediation):**

  * `flush_dns`: Membersihkan cache resolusi DNS (`ipconfig /flushdns` di Windows; `resolvectl flush-caches` / `systemd-resolve --flush-caches` di Linux).

  * `restart_spooler`: Memulai ulang layanan antrean cetak (`Restart-Service -Name Spooler -Force` di Windows; `systemctl restart cups` / `service cups restart` di Linux).

  * `ping_gateway`: Menguji konektivitas ping ke *default gateway* jaringan (atau fallback ke `8.8.8.8`).

  * `check_top_processes`: Menampilkan 5 proses dengan konsumsi memori tertinggi di perangkat target.

* **Penampil Keluaran Terminal Langsung & Riwayat Audit:**

  * Konsol gelap langsung menampilkan `stdout` / `stderr` eksekusi terbaru (maupun baris audit log yang diklik operator) lengkap dengan status `SUCCESS` / `ERROR` dan tombol salin output.

* **AI Log Interpreter (Google Gemini API):**

  * Saat hasil perintah berstatus gagal (`is_error = true`), tombol **"Analisis Galat dengan AI"** muncul di panel terminal.

  * Endpoint `POST /api/analyze-log` memanggil model `gemini-3.5-flash-lite` melalui SDK `google-genai` untuk menghasilkan analisis **akar penyebab galat** dan **langkah perbaikan praktis** dalam bahasa Indonesia yang ringkas.

* **Ketahanan Jaringan Agen:**

  * Agen menangani gangguan jaringan (`requests.RequestException`) dengan log peringatan tanpa menghentikan proses latar belakang, sehingga otomatis tersambung kembali begitu server aktif.

## 🛡️ Arsitektur Keamanan (Security-by-Design)

1. **Daftar Izin Perintah Terbatas (*Strict Command Allowlist*):**

   * Agen **tidak pernah** menerima atau mengeksekusi string perintah shell mentah dari jaringan maupun menggunakan `shell=True`.

   * Server hanya mengantrekan `command_key` (misalnya `flush_dns`). Agen memetakannya melalui kamus `COMMAND_ALLOWLIST` di `agent/agent.py` ke daftar argumen perintah OS yang sudah ditentukan sebelumnya (`subprocess.run(..., shell=False)`).

   * Setiap `command_key` di luar daftar langsung ditolak (*SECURITY REJECTION*) dan dilaporkan sebagai eksekusi gagal (`is_error = True`) ke server.

2. **Autentikasi Kunci API (`X-API-Key`):**

   * Seluruh endpoint agen dan dasbor (`/api/heartbeat`, `/api/commands`, `/api/commands/{command_id}/result`, `/api/devices`, `/api/logs`, `/api/analyze-log`) dilindungi dependensi `verify_api_key` yang mencocokkan header `X-API-Key` dengan `RMM_API_KEY` menggunakan `secrets.compare_digest` (tahan *timing attack*).

   * Nilai rahasia (`RMM_API_KEY` dan `GEMINI_API_KEY`) disimpan di berkas `.env` dan dikecualikan dari Git melalui `.gitignore`.

3. **Jejak Audit Permanen (*Immutable Audit Trail*):**

   * Setiap hasil eksekusi perintah dicatat ke tabel `audit_logs` beserta `command_id`, `device_id`, `command_key`, `output`, `is_error`, dan `executed_at` untuk kebutuhan audit operasional IT.

## 📁 Struktur Direktori Proyek

```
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

## 🗄️ Skema Database SQLite (`server/rmm.db`)

Database terbentuk otomatis saat server FastAPI dimulai melalui `init_db()`:

* **`devices`**: `id` (PK), `hostname`, `os_info`, `ip_address`, `cpu_percent`, `ram_percent`, `disk_free_gb`, `status` (`Online`/`Offline`), `last_seen`.

* **`commands`**: `id` (PK), `device_id` (FK), `command_key`, `status` (`pending` → `sent` → `completed`/`failed`), `created_at`.

* **`audit_logs`**: `id` (PK), `command_id` (FK), `device_id` (FK), `command_key`, `output`, `is_error`, `executed_at`.

## 🔌 Spesifikasi Endpoint API

| Method | Endpoint | Auth | Deskripsi | 
| ----- | ----- | ----- | ----- | 
| `GET` | `/` | Publik | Menyajikan antarmuka Web Management Console (`dashboard/`). | 
| `GET` | `/api/health` | Publik | Memeriksa status server dan koneksi SQLite. | 
| `POST` | `/api/heartbeat` | `X-API-Key` | Menerima telemetri agen, auto-register/update perangkat, dan mengirim 1 perintah `pending` tertua (`sent`). | 
| `POST` | `/api/commands` | `X-API-Key` | Menambahkan perintah baru ke antrean berdasarkan `device_id` dan `command_key`. | 
| `POST` | `/api/commands/{command_id}/result` | `X-API-Key` | Menerima hasil eksekusi agen, memperbarui status perintah, dan mencatat ke `audit_logs`. | 
| `GET` | `/api/devices` | `X-API-Key` | Mengambil daftar perangkat dan menandai `Offline` otomatis jika `last_seen > 30 detik`. | 
| `GET` | `/api/logs` | `X-API-Key` | Mengambil riwayat eksekusi terbaru dari `audit_logs` (opsional `?limit=` & `?device_id=`). | 
| `POST` | `/api/analyze-log` | `X-API-Key` | Menganalisis log galat menggunakan Google Gemini (`gemini-3.5-flash-lite`). | 

## 🚀 Panduan Instalasi & Konfigurasi Lengkap

### 1. Prasyarat

* Python **3.10+** (disarankan Python 3.11 atau 3.12). Saat menginstal Python di Windows, pastikan mencentang opsi **Add python.exe to PATH**.

* Koneksi internet untuk mengunduh dependensi dan mengakses Google Gemini API.

### 2. Siapkan Virtual Environment & Instal Dependensi (Di Server Utama)

Buka terminal pada direktori utama proyek:

**Windows (PowerShell):**

```
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt



```

*(Catatan: Jika muncul galat `ExecutionPolicy` saat mengaktifkan `venv`, jalankan `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process` terlebih dahulu. Pastikan awalan `(venv)` muncul di baris prompt terminal).*

**Linux / macOS:**

```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt



```

### 3. Cara Mendapatkan Kunci API (`RMM_API_KEY` & `GEMINI_API_KEY`)

Sebelum mengisi berkas konfigurasi `.env`, siapkan dua kunci autentikasi berikut:

#### A. Membuat `RMM_API_KEY` (Token Autentikasi Internal)

Kunci ini Anda buat sendiri secara acak sebagai token keamanan komunikasi antara **Server Pusat**, **Dashboard**, dan **Endpoint Agent**. Jalankan perintah berikut di terminal untuk menghasilkan deretan karakter acak 64 digit yang aman:

```
python -c "import secrets; print(secrets.token_hex(32))"



```

Salin hasil keluaran terminal tersebut (contoh: `a9f4c2e8...`). **Penting:** Nilai `RMM_API_KEY` yang sama persis wajib digunakan di server pusat maupun di seluruh perangkat klien yang terhubung.

#### B. Mendapatkan `GEMINI_API_KEY` (Gratis via Google AI Studio)

Kunci ini digunakan oleh fitur **AI Log Interpreter** untuk menerjemahkan log galat terminal menggunakan model `gemini-3.5-flash-lite` pada paket gratis Google AI Studio (hanya diperlukan di **PC Server Utama**, tidak perlu dimasukkan di PC klien):

1. Kunjungi situs [**Google AI Studio**](https://aistudio.google.com/) dan masuk menggunakan akun Google Anda.

2. Pada menu navigasi di sisi kiri, klik **Get API key** (atau **API keys**).

3. Klik tombol **Create API key**, lalu pilih proyek Google Cloud yang tersedia atau buat proyek baru apabila diminta.

4. Salin kunci API yang dihasilkan (umumnya diawali dengan `AIzaSy...`) dan simpan di tempat aman.

### 4. Mengisi Berkas Konfigurasi Lingkungan (`.env`)

Salin berkas templat `.env.example` menjadi berkas `.env` di direktori utama proyek:

**Windows (PowerShell):**

```
Copy-Item .env.example .env



```

**Linux / macOS:**

```
cp .env.example .env



```

Buka berkas `.env` menggunakan editor teks, lalu isi setiap variabel dengan kunci yang sudah Anda siapkan pada langkah sebelumnya (pastikan tidak ada spasi berlebih dan nama berkas tepat `.env`, bukan `.env.txt`):

```
# Alamat URL Central RMM Server (gunakan 127.0.0.1 jika agen berjalan di komputer yang sama)
RMM_SERVER_URL=http://127.0.0.1:8000

# Token autentikasi internal hasil generate dari modul secrets Python
RMM_API_KEY=tempel_hasil_token_acak_64_karakter_di_sini

# Kunci API dari Google AI Studio untuk fitur AI Log Interpreter
GEMINI_API_KEY=AIzaSy_tempel_kunci_gemini_api_anda_di_sini



```

### 5. Jalankan Central RMM Server

Pastikan virtual environment (`venv`) sudah aktif, lalu jalankan server pusat:

```
python -m uvicorn server.main:app --host 127.0.0.1 --port 8000 --reload



```

Buka peramban dan akses `http://127.0.0.1:8000`. Saat pertama kali membuka antarmuka dasbor, klik tombol **Set API Key** dan masukkan nilai `RMM_API_KEY` yang sama dengan berkas `.env`.

### 6. Jalankan Endpoint Agent (Mode Pengujian / Terminal)

Buka terminal kedua dengan hak akses **Administrator** (Windows) atau `sudo` (Linux) agar perintah pemeliharaan sistem seperti pembersihan cache DNS dan mulai ulang layanan Print Spooler dapat berjalan penuh, aktifkan `venv`, lalu jalankan:

```
python agent/agent.py



```

Dalam waktu maksimal 10 detik, perangkat akan muncul otomatis pada daftar perangkat di dasbor dengan indikator status **Online**.

## 👻 Menjalankan Agen di Latar Belakang Tanpa Jendela Terminal (Production-Style)

Agar skrip agen tidak memenuhi bilah tugas (*taskbar*) pengguna klien dan tidak tertutup secara tidak sengaja saat jendela CMD/PowerShell diklik, daftarkan `agent.py` ke **Windows Task Scheduler** menggunakan `pythonw.exe`. Berbeda dengan `python.exe`, program `pythonw.exe` mengeksekusi skrip Python secara tersembunyi di latar belakang.

1. **Daftarkan Tugas Otomatis saat Startup (Jalankan di PowerShell Administrator pada PC Klien):**
   *(Sesuaikan jalur `-WorkingDirectory` dengan lokasi folder proyek pada PC klien).*

   ```
   $pythonwPath = (Get-Command pythonw).Source
   $action = New-ScheduledTaskAction -Execute $pythonwPath -Argument "agent\agent.py" -WorkingDirectory "D:\mini-rmm-console-main"
   $trigger = New-ScheduledTaskTrigger -AtStartup
   $principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
   Register-ScheduledTask -TaskName "MiniRMMAgent" -Action $action -Trigger $trigger -Principal $principal -Force
   Start-ScheduledTask -TaskName "MiniRMMAgent"
   
   
   
   ```

2. **Cara Kerja & Verifikasi:**

   * Anda **tidak perlu lagi** melakukan *double-click* pada berkas `agent.py` atau membuka CMD. Agen akan langsung berjalan otomatis setiap kali Windows menyala dengan hak akses tertinggi (`SYSTEM`) tanpa memunculkan jendela apa pun di layar.

   * Konsumsi sumber daya sangat ringan (sekitar **15–30 MB RAM** dan **\~0% CPU** saat jeda 10 detik) sehingga tidak mengganggu aktivitas pengguna klien.

   * Anda dapat memantau status layanan ini melalui aplikasi **Task Scheduler** (cari tugas bernama `MiniRMMAgent`) atau melalui tab **Details** di **Task Manager** (`pythonw.exe`).

3. **Menghapus Layanan Latar Belakang (Jika Tidak Diperlukan):**

   ```
   Stop-ScheduledTask -TaskName "MiniRMMAgent"
   Unregister-ScheduledTask -TaskName "MiniRMMAgent" -Confirm:$false
   
   
   
   ```

## 🧪 Simulasi Multi-Perangkat (Laptop Utama + PC Klien / Mesin Virtual)

Untuk mensimulasikan pengelolaan banyak perangkat dalam satu jaringan Wi-Fi/LAN lokal (misalnya **Laptop Utama sebagai Server + Agen #1** dan **Laptop Kedua / VM sebagai Agen #2**):

### Langkah 1 — Jalankan Server agar Terbuka di Jaringan Lokal & Izinkan Firewall

Di **Laptop Utama**, jalankan server dengan binding `0.0.0.0` agar dapat menerima koneksi dari perangkat lain:

```
python -m uvicorn server.main:app --host 0.0.0.0 --port 8000



```

Cari alamat IPv4 lokal Laptop Utama menggunakan perintah `ipconfig` (Windows) atau `ip addr` (Linux), misalnya `192.168.1.30`. Kemudian buka **PowerShell Administrator** di Laptop Utama dan izinkan koneksi masuk pada port `8000`:

```
New-NetFirewallRule -DisplayName "Mini RMM Server" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow



```

### Langkah 2 — Siapkan dan Jalankan Agen #2 di PC Klien / Mesin Virtual

1. Salin folder `agent/` dan berkas `requirements.txt` ke PC Klien (atau kloning repositori dari GitHub).

2. Instal dependensi khusus agen di terminal PC Klien:

   ```
   python -m pip install psutil requests python-dotenv
   
   
   
   ```

3. Buat berkas `.env` di folder proyek PC Klien (sejajar dengan folder `agent/`) dengan isi sebagai berikut (`GEMINI_API_KEY` tidak diperlukan di sisi klien):

   ```
   RMM_SERVER_URL=http://192.168.1.30:8000
   RMM_API_KEY=tempel_kunci_rmm_yang_sama_persis_dengan_server_utama
   
   
   
   ```

4. Jalankan agen menggunakan **Administrator: Command Prompt / PowerShell** (atau daftarkan ke Task Scheduler):

   ```
   cd /d D:\mini-rmm-console-main
   python agent/agent.py
   
   
   
   ```

### Langkah 3 — Uji Coba Fitur & AI Log Interpreter

1. Buka `http://127.0.0.1:8000` di peramban Laptop Utama. Kedua perangkat akan tampil bersamaan dengan indikator hijau **Online**.

2. Pilih salah satu perangkat, lalu klik **Cek Proses Teratas** atau **Flush DNS** untuk melihat keluaran terminal langsung.

3. Untuk menguji **AI Log Interpreter**, jalankan agen tanpa hak akses Administrator/root lalu klik **Restart Print Spooler**. Perintah akan gagal dengan pesan *Access Denied*, memunculkan tombol **"Analisis Galat dengan AI"** yang akan memberikan penjelasan penyebab dan langkah perbaikan dari Gemini API.

## 🗺️ Roadmap Pengembangan Sistem (Future Improvements)

Untuk meningkatkan kapabilitas sistem agar semakin mendekati standar operasional tim infrastruktur perusahaan (*enterprise-ready*), rencana pengembangan lanjutan dibagi ke dalam enam tahapan berikut:

### Tahap 1: Peningkatan Pemantauan, Manajemen Inventaris, & Peringatan Dini
* **Manajemen Perangkat & Inventaris Perangkat Keras:** Menambahkan tombol hapus perangkat pada kartu dasbor untuk membersihkan entri lama, sekaligus memperluas telemetri dengan informasi tipe prosesor, total kapasitas memori fisik, dan durasi nyala sistem (*uptime*).
* **Grafik Tren Metrik:** Menyimpan sampel riwayat penggunaan CPU dan RAM beberapa jam terakhir di SQLite untuk ditampilkan dalam grafik garis ringan agar teknisi dapat memantau pola lonjakan beban kinerja.
* **Notifikasi Peringatan Otomatis:** Menghubungkan server ke Telegram Bot atau Discord Webhook untuk mengirimkan pesan peringatan seketika saat perangkat berubah menjadi luring atau sisa ruang penyimpanan turun di bawah 10 persen.

### Tahap 2: Perluasan Aksi Helpdesk & Otomasi Pemeliharaan
* **Penambahan Daftar Izin Perintah:** Memperkaya tombol aksi cepat dengan tugas pemeliharaan harian lainnya, seperti penghapusan berkas sementara sistem, pemeriksaan status layanan sistem operasi tertentu, serta pembaruan kebijakan jaringan.
* **Eksekusi Perintah Massal & Terjadwal:** Memungkinkan administrator mengirim satu perintah pemeliharaan ke seluruh perangkat aktif secara bersamaan atau menjadwalkannya secara rutin di luar jam operasional kantor.
* **Ekspor Laporan Audit:** Menyediakan tombol unduh riwayat eksekusi perintah dalam format CSV atau PDF untuk mempermudah pelaporan kinerja bulanan tim IT Support.

### Tahap 3: Peningkatan Keamanan & Arsitektur Waktu Nyata
* **Komunikasi Waktu Nyata Berbasis WebSocket:** Mengganti mekanisme pengambilan data berkala setiap 5 detik dengan jalur WebSocket dua arah agar status perangkat dan hasil terminal muncul seketika tanpa jeda.
* **Enkripsi Lalu Lintas HTTPS:** Menambahkan lapisan *reverse proxy* menggunakan Nginx atau Caddy lengkap dengan sertifikat SSL agar pertukaran kunci API dan data telemetri terenkripsi saat digunakan lintas jaringan.
* **Kontrol Akses Berbasis Peran (RBAC):** Memisahkan akun dasbor antara operator pemantau yang hanya memiliki izin baca dan administrator yang berwenang mengeksekusi perintah jarak jauh.

### Tahap 4: Otomasi *Self-Healing*, *Wake-on-LAN*, & Inventaris Perangkat Lunak
* **Aturan Pemulihan Mandiri (*Auto-Remediation*):** Mengatur pemicu otomatis pada server agar langsung mengirimkan perintah pemeliharaan terdaftar ketika suatu indikator melewati batas kritis—misalnya otomatis menjalankan pembersihan memori atau memulai ulang layanan yang berhenti mendadak tanpa menunggu intervensi manual teknisi.
* **Inventaris Aplikasi & Pemantauan Pembaruan (*Patch Visibility*):** Memperluas tugas agen untuk memindai daftar perangkat lunak yang terpasang beserta versi dan pembaruan sistem operasi yang tertunda (melalui `winget` di Windows atau `apt` di Linux) sehingga tim IT dapat memantau kepatuhan versi aplikasi dari satu layar.
* **Fitur *Wake-on-LAN* (WoL):** Menambahkan tombol pada kartu perangkat yang berstatus luring untuk mengirimkan *magic packet* melalui jaringan lokal guna menyalakan komputer klien dari jarak jauh saat dibutuhkan pemeliharaan di luar jam kerja.

### Tahap 5: Diagnostik AI Kontekstual & Pengumpul Log Sistem Aman
* **Asisten Diagnostik Berbasis Riwayat Perangkat:** Mengembangkan integrasi Gemini AI agar tidak hanya membaca satu pesan galat tunggal, melainkan menganalisis korelasi antara tren lonjakan CPU/RAM beberapa jam terakhir dengan riwayat eksekusi perintah perangkat tersebut untuk merekomendasikan langkah penanganan paling akurat.
* **Pengumpul Log Sistem Terbatas (*Whitelisted Event Log Fetcher*):** Menambahkan aksi aman bagi agen untuk menarik sejumlah baris log kesalahan terbaru dari *Windows Event Viewer* (kategori *Critical/Error*) atau `/var/log/syslog` ke penampil terminal dasbor agar teknisi dapat memeriksa akar kerusakan aplikasi tanpa perlu mengambil alih layar pengguna.
* **Pembuatan Tiket Insiden Otomatis:** Menghasilkan daftar tiket insiden ringan secara otomatis di dasbor setiap kali perangkat terputus mendadak atau kapasitas penyimpanan kritis, lengkap dengan draf ringkasan masalah dari AI.

### Tahap 6: Kemasan Distribusi Skala Kantor & Manajemen Multi-Divisi
* **Pengelompokan Aset Berdasarkan Divisi atau Cabang (*Tagging*):** Menambahkan label departemen pada setiap perangkat klien (seperti `Keuangan`, `Operasional`, `Gudang`, atau `Lantai 2`) beserta fitur penyaringan dan pencarian cepat di halaman dasbor.
* **Kompilasi Agen Mandiri (*Standalone `.exe` Installer*):** Mengemas skrip `agent.py` menggunakan *PyInstaller* menjadi satu berkas program `.exe` mandiri yang sudah memuat konfigurasi server dan otomatis mendaftarkan layanan latar belakang ke sistem operasi, sehingga teknisi tidak perlu lagi memasang Python secara manual di setiap komputer klien baru.
* **Paket Deployment *Docker Compose*:** Membungkus server FastAPI, penyimpanan basis data, dan lapisan keamanan *reverse proxy* ke dalam satu konfigurasi `docker-compose.yml` agar server pusat dapat dijalankan di server Linux kantor atau *homelab* mana pun hanya dengan satu perintah.

## ❓ FAQ & Troubleshooting (Pemecahan Masalah)

### 1. Instalasi & Lingkungan Python

* **T: Mengapa muncul galat `'uvicorn' is not recognized` atau `'pip' is not recognized` di terminal?**

  * **J:** Untuk `uvicorn`, pastikan lingkungan virtual (`venv`) sudah diaktifkan (`.\venv\Scripts\Activate.ps1`) hingga muncul penanda `(venv)` di awal baris prompt, atau jalankan melalui modul Python menggunakan `python -m uvicorn ...`. Untuk `pip` di PC klien, pastikan Python sudah terpasang dengan opsi *Add to PATH* atau panggil melalui `python -m pip install psutil requests python-dotenv` (perhatikan huruf `s` pada `requests`).

* **T: Mengapa perintah `cd D:\folder-proyek` di Command Prompt (CMD) tidak memindahkan posisi direktori?**

  * **J:** Pada Windows Command Prompt (`cmd.exe`), perpindahan antarpartisi drive membutuhkan parameter `/d`. Gunakan perintah `cd /d D:\mini-rmm-console-main` agar posisi aktif langsung berpindah dari `C:\` ke drive `D:`.

* **T: Mengapa berkas `.env` yang saya buat lewat Notepad tidak terbaca oleh server atau agen?**

  * **J:** Windows Notepad sering menambahkan ekstensi tersembunyi `.txt` sehingga nama berkas berubah menjadi `.env.txt`. Jalankan perintah `dir /b` di terminal untuk memeriksa nama asli berkas; jika bernama `.env.txt`, ubah namanya melalui terminal dengan perintah `ren .env.txt .env`.

* **T: Mengapa folder `venv/` dan berkas `server/rmm.db` tidak ikut terunggah saat melakukan `git push` ke GitHub?**

  * **J:** Hal tersebut memang disengaja melalui berkas `.gitignore`. Folder `venv/` berukuran besar dan terikat pada sistem operasi lokal, sedangkan `rmm.db` berisi data jaringan lokal sementara dan akan otomatis dibuat ulang oleh `server/database.py` saat server pertama kali dijalankan.

### 2. Autentikasi, Jaringan, & Koneksi Klien

* **T: Agen di PC klien berjalan, tetapi muncul peringatan `401 Client Error: Unauthorized`. Apa penyebabnya?**

  * **J:** Nilai `RMM_API_KEY` di berkas `.env` PC klien belum diisi atau tidak sama persis dengan `RMM_API_KEY` yang ada di server pusat. Pastikan kedua berkas `.env` memiliki token yang identik tanpa spasi tambahan, lalu mulai ulang skrip agen.

* **T: Agen di PC klien memunculkan pesan `Connection refused` atau `ConnectTimeout` saat menghubungi IP server.**

  * **J:** Periksa tiga hal berikut: (1) Server pusat harus dijalankan menggunakan `--host 0.0.0.0`, bukan `127.0.0.1`; (2) Kedua perangkat harus terhubung ke jaringan Wi-Fi/LAN yang sama; (3) Port `8000` (TCP Inbound) harus diizinkan pada Windows Defender Firewall di laptop server.

* **T: Mengapa IP lokal laptop server berubah setelah pindah jaringan Wi-Fi atau restart router?**

  * **J:** Router rumahan menggunakan DHCP yang memberikan alamat IP dinamis. Periksa kembali IP terbaru laptop server menggunakan perintah `ipconfig`, lalu perbarui variabel `RMM_SERVER_URL` pada berkas `.env` di PC klien.

### 3. Operasional Dashboard, Perintah, & AI Log Interpreter

* **T: Mengapa muncul perangkat bernama `PC-IT-01` dengan status `Offline` padahal saya tidak menjalankannya, dan mengapa laptop server sendiri belum muncul?**

  * **J:** `PC-IT-01` (`dev-001`) adalah data contoh (*dummy*) bawaan saat database SQLite diinisialisasi. Sementara itu, menjalankan `uvicorn` hanya mengaktifkan layanan server pusat; jalankan juga `python agent/agent.py` di laptop server apabila ingin memantau laptop utama di dasbor. Untuk membersihkan data contoh `PC-IT-01`, hentikan server lalu hapus berkas `server/rmm.db` sebelum menjalankan ulang server.

* **T: Mengapa perintah `Restart Print Spooler` atau `Flush DNS` gagal dengan pesan *Access Denied* / *Permission Denied*?**

  * **J:** Pembersihan cache DNS tingkat sistem dan pengaturan layanan sistem operasi membutuhkan hak akses tertinggi. Pastikan agen dijalankan melalui terminal **Run as Administrator** (Windows), menggunakan `sudo` (Linux), atau didaftarkan melalui **Task Scheduler** dengan akun `SYSTEM`.

* **T: Tombol "Analisis Galat dengan AI" sudah diklik, tetapi muncul pesan kesalahan dari server (seperti `404 NOT_FOUND`).**

  * **J:** Pastikan variabel `GEMINI_API_KEY` di dalam berkas `.env` pada **PC Server Utama** sudah terisi kunci valid dari Google AI Studio, model yang dikonfigurasi di `server/main.py` menggunakan versi yang aktif (`gemini-3.5-flash-lite`), server memiliki koneksi internet aktif, serta tidak ada pembatasan kuota (*rate limit*) sementara.