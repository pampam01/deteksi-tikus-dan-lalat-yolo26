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
1. Buka web resmi Python: [https://www.python.org/downloads/release/python-3120/](https://www.python.org/downloads/release/python-3120//) (Sangat disarankan memakai **Python versi 3.12**).
2. Scroll ke paling bawah, download **Windows installer (64-bit)**.
3. Buka file *installer* yang baru saja didownload.
4. **SANGAT PENTING:** Di layar pertama instalasi, pastikan Anda mencentang kotak di paling bawah yang bertuliskan **"Add Python 3.10 to PATH"**. (Jika lupa dicentang, program tidak akan bisa jalan!).
5. Klik **Install Now** dan tunggu sampai selesai.

---

## 📦 TAHAP 2: Install Kebutuhan Program (Libraries)

Setelah Python ter-install, kita harus memasukkan "buku pintar" (libraries) agar Python tahu cara mengenali lalat.

1. Buka folder `fly_detection_system` yang Anda terima ini.
2. Di dalam folder tersebut, klik kiri satu kali pada kolom *address bar* di bagian atas jendela folder (tempat yang biasanya bertuliskan *C:\Users\...\fly_detection_system*).
3. Ketik tulisan `cmd` di situ, lalu tekan **Enter**. Jendela layar hitam (Terminal/Command Prompt) akan terbuka.
4. Ketik perintah ini persis tanpa tanda kutip, lalu tekan Enter:
   `pip install -r requirements.txt`
5. Tunggu sampai proses download selesai (butuh koneksi internet). Jika sudah selesai, Anda bisa menutup jendela hitam tersebut.

---

## 🚀 TAHAP 3: Cara Menjalankan Program

Setiap kali Anda ingin menghidupkan sistem ini, ikuti 3 langkah mudah berikut:

1. **Colok Kabel:** Colokkan kabel USB dari alat (Arduino) ke port USB di laptop/PC Anda, dan colokkan juga adaptor pompa ke listrik (jika ada).
2. **Buka Terminal:** Buka folder `fly_detection_system`, ketik `cmd` di *address bar* atas, lalu tekan **Enter**.
3. **Jalankan Aplikasi:** Di layar hitam yang muncul, ketik perintah berikut lalu tekan Enter:
   `streamlit run app.py`

*(Catatan: Jangan tutup jendela hitam tersebut selama Anda sedang menggunakan alat. Biarkan dia berjalan di latar belakang).*

---

## 🎛️ TAHAP 4: Cara Menggunakan Dashboard (Web)

Setelah Anda menjalankan perintah di atas, Browser (Google Chrome/Edge) akan otomatis terbuka dan memunculkan Dashboard Sistem. Berikut cara menyambungkannya:

### 1. Hubungkan Arduino
- Lihat menu di sebelah kiri layar (Sidebar). 
- Di bagian **"Pengaturan Hardware"**, klik kolom *Arduino COM Port*.
- Pilih **COM...** (misal COM3, COM11) yang muncul di sana. Jika tidak muncul, pastikan kabel USB dicolok dengan baik dan driver CH340 sudah ter-install (Tahap 1).
- Klik tombol **Hubungkan Arduino**. Tunggu sampai status Arduino berubah menjadi "AKTIF".

### 2. Hubungkan Kamera
- Di menu sebelah kiri, pada bagian *Sumber Video*, pilih **ESP32-CAM (Wi-Fi)** jika Anda menggunakan kamera bawaan alat, atau **Kamera Lokal (Webcam)** jika ingin menggunakan kamera laptop.
- Jika menggunakan ESP32-CAM, tunggu beberapa saat sampai muncul tulisan hijau "Kamera Berhasil Terhubung".

### 3. Mulai Deteksi!
- Lihat ke tengah layar. Akan ada dua kotak gambar: **Gambar Asli** (apa yang dilihat kamera) dan **Hasil Deteksi**.
- Klik tombol merah besar bertuliskan **"📸 Ambil Foto (Capture)"**.
- Sistem akan menjepret foto, berpikir sejenak, lalu:
  - Jika **Tidak Ada Lalat**: Layar akan menampilkan pesan hijau "✅ Area aman".
  - Jika **Ada Lalat**: Kotak hijau/kuning akan mengunci lalat di gambar, muncul pesan "💦 Lalat terdeteksi!", dan **Pompa Air akan otomatis menyemprot** selama 4 detik, lalu mati sendiri!

### Fitur Lainnya:
- **Test Pompa / Test Buzzer:** Tombol di sudut kanan bawah untuk mengetes menyalakan pompa/bunyi secara manual (tanpa perlu deteksi lalat).
- **Jeda (Cooldown):** Setelah pompa menyemprot, sistem akan beristirahat (JEDA) selama 10 detik. Selama Jeda, pompa tidak akan menyemprot meskipun ada lalat yang difoto. Ini untuk melindungi mesin pompa agar tidak kepanasan. Tunggu 10 detik, lalu jepret lagi!

Selamat menggunakan Sistem Pengusir Lalat Otomatis! 🪰💦
