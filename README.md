# 🪰 Panduan Penggunaan Sistem Deteksi & Pengusir Lalat Otomatis

Selamat datang! Panduan ini dibuat khusus untuk Anda (pemula) yang baru saja menerima paket sistem pengusir lalat otomatis ini. Silakan ikuti langkah-langkah di bawah ini secara berurutan agar alat dapat langsung digunakan di komputer/laptop Anda.

---

## 🛠️ TAHAP 1: Persiapan (Install Driver & Python)

Agar laptop Anda mengenali alat ini, kita perlu meng-install dua hal: Driver USB dan Python.

### 1. Install Driver USB (CH340)
Kabel USB dari alat (Arduino/ESP32) menggunakan chip CH340. Jika belum di-install, komputer tidak akan mendeteksi `COM Port` alat ini.
1. Download driver CH340 dari internet (cari di Google: "Download CH340 Driver Windows").
2. Ekstrak file yang di-download, cari file bernama `SETUP.EXE`.
3. Klik kanan pada `SETUP.EXE` lalu pilih **"Run as Administrator"**.
4. Klik tombol **INSTALL**. Tunggu sampai muncul pesan *"Install Success"*.
5. (Opsional) Restart laptop Anda.

### 2. Install Python (Otak Pemroses AI)
Sistem cerdas pendeteksi lalat ini berjalan menggunakan bahasa Python.
1. Buka web resmi Python: [https://www.python.org/downloads/release/python-3120/](https://www.python.org/downloads/release/python-3120/) (Sangat disarankan memakai **Python versi 3.12**).
2. Scroll ke paling bawah, download **Windows installer (64-bit)**.
3. Buka file *installer* yang baru saja didownload.
4. **SANGAT PENTING:** Di layar pertama instalasi, pastikan Anda mencentang kotak di paling bawah yang bertuliskan **"Add Python 3.12 to PATH"**. (Jika lupa dicentang, program tidak akan bisa jalan!).
5. Klik **Install Now** dan tunggu sampai selesai.

---

## 📦 TAHAP 2: Install Kebutuhan Program (Libraries)

Setelah Python ter-install, kita harus memasukkan "buku pintar" (libraries) agar Python tahu cara mengenali lalat.

1. Buka folder `2026-jati-deteksi-lalat` yang Anda terima ini.
2. Di dalam folder tersebut, klik kiri satu kali pada kolom *address bar* di bagian atas jendela folder (tempat yang biasanya bertuliskan *C:\Users\...\026-jati-deteksi-lalat*).
3. Ketik tulisan `cmd` di situ, lalu tekan **Enter**. Jendela layar hitam (Terminal/Command Prompt) akan terbuka.
4. Ketik perintah ini persis tanpa tanda kutip, lalu tekan Enter:
   `pip install -r requirements.txt`
5. Tunggu sampai proses download selesai (butuh koneksi internet). Jika sudah selesai, Anda bisa menutup jendela hitam tersebut.

---

## 🚀 TAHAP 3: Cara Menjalankan Program

Setiap kali Anda ingin menghidupkan sistem ini, ikuti 3 langkah mudah berikut:

1. **Colok Kabel:** Colokkan kabel USB dari alat (Arduino) ke port USB di laptop/PC Anda, dan colokkan juga adaptor pompa ke listrik (jika ada).
2. **Buka Terminal:** Buka folder `026-jati-deteksi-lalat`, ketik `cmd` di *address bar* atas, lalu tekan **Enter**.
3. **Jalankan Aplikasi:** Di layar hitam yang muncul, ketik perintah berikut lalu tekan Enter:
   `streamlit run app.py`

*(Catatan: Jangan tutup jendela hitam tersebut selama Anda sedang menggunakan alat. Biarkan dia berjalan di latar belakang).*

---

## 🎛️ TAHAP 4: Cara Menggunakan Dashboard (Web)

Setelah Anda menjalankan perintah di atas, Browser (Google Chrome/Edge) akan otomatis terbuka dan memunculkan Dashboard Sistem. Ikuti urutan ini dengan teliti:

### ⚠️ URUTAN SANGAT PENTING: HUBUNGKAN ARDUINO DAHULU!
Anda **wajib** menghubungkan mesin pemompa (Arduino) terlebih dahulu sebelum mengaktifkan kamera. Jika terbalik, sistem bisa macet!
1. Lihat menu di sebelah kiri layar (Sidebar), cari bagian **"🔌 Arduino Uno"**.
2. Klik kolom *COM Port* dan pilih **COM...** (misal COM3, COM11) yang tersedia. *(Jika kosong, pastikan kabel USB Arduino sudah dicolok dan driver CH340 ter-install).*
3. Klik tombol **Hubungkan**. Tunggu sampai muncul notifikasi hijau "Serial terbuka."

### 2. Pilih dan Hubungkan Kamera
Setelah Arduino terhubung, barulah kita mengurus kamera. Di bagian paling atas sidebar, Anda bisa memilih 2 jenis sumber video:

**A. ESP32-CAM (Wi-Fi)** *(Kamera Bawaan Alat)*
- Pastikan HP/Laptop Anda satu WiFi dengan ESP32.
- Masukkan *Capture URL* yang muncul di layar LCD kecil pada alat.
- Klik **Connect**.
- Pilih Mode:
  - **Manual (Sekali Jepret)**: Mengambil foto hanya saat tombol diklik.
  - **Mode Live**: Secara otomatis menjepret foto setiap 1 detik. Sangat cocok untuk memantau hama secara *real-time* tanpa membuat mesin panas!

**B. Kamera Lokal (Webcam / Third-Party)** *(Kamera Laptop/USB)*
- Sangat mulus (Anti patah-patah).
- Jika Anda memiliki webcam tambahan (seperti DroidCam atau USB Cam), atur angkanya di bagian **Indeks Kamera** (0, 1, 2, dst).
- Centang kotak **🔴 Mulai Live Camera** untuk melihat video *real-time* dan melacak lalat secara instan.

### 3. Fitur-Fitur Andalan Web
Sistem ini dilengkapi dengan berbagai fitur cerdas standar profesional:
- **Deteksi Cerdas (AI YOLO):** Langsung mengunci posisi lalat (kotak kuning) dari video/foto.
- **Auto-Trigger Pompa:** Jika lalat terdeteksi, AI akan mengirim sinyal ke Arduino untuk otomatis menyemprotkan air/cairan pengusir.
- **Sistem Keamanan JEDA (Cooldown 10 Detik):** AI sangat pintar. Jika mode *Live* menyala dan lalat terus berada di layar, pompa TIDAK akan menyemprot terus-menerus. AI akan mengistirahatkan mesin selama 10 detik setelah setiap semprotan untuk melindungi dinamo pompa agar tidak jebol/terbakar. (Akan muncul kotak peringatan kuning "⏳ Jeda pendinginan").
- **Tombol Darurat (EMERGENCY STOP):** Tombol merah besar di sudut kanan atas untuk mematikan semua mesin seketika jika terjadi kesalahan.

Selamat menggunakan Sistem Pengusir Lalat Otomatis! 🪰💦
