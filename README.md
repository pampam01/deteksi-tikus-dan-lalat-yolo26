# Sistem Deteksi dan Pengusir Hama Lalat

Sistem ini dirancang untuk mendeteksi hama lalat secara *real-time* menggunakan model **YOLO** (You Only Look Once), kamera **ESP32-CAM** (melalui jaringan Wi-Fi/LAN), dan sebuah **Arduino Uno** yang terhubung via serial (USB) untuk mengendalikan **Pompa**, **Buzzer**, dan **LCD**. Dashboard untuk memantau sistem dibangun menggunakan **Streamlit**.

---

## 1. Arsitektur Sistem

Arsitektur aplikasi dibagi menjadi beberapa komponen secara modular:
1. **Camera Stream**: Thread background non-blocking yang terhubung ke IP MJPEG stream ESP32-CAM.
2. **YOLO Detector**: Mengolah frame OpenCV untuk mendeteksi lalat, dengan mekanisme konfirmasi temporal (beberapa frame berturut-turut).
3. **Actuator Manager**: Mengimplementasikan *State Machine* (IDLE → DETECTED → ACTIVE → COOLDOWN → IDLE). 
4. **Serial Controller**: Thread pembaca background yang aman (`pyserial`) dengan mekanisme parsing pesan Arduino yang asinkron (`ACK`, `ACTION_DONE`, dll).
5. **UI (Streamlit)**: File `app.py` merangkum semua proses dan menampilkannya dalam format dashboard interaktif.

## 2. Struktur Direktori

```text
fly_detection_system/
├── app.py                      # Aplikasi utama Streamlit
├── config.yaml                 # Konfigurasi parameter sistem (terbuat otomatis/dapat diubah)
├── requirements.txt            # Package Python yang dibutuhkan
├── README.md                   # Dokumen ini
├── models/                     
│   ├── best.pt                 # Model YOLO (PyTorch)
│   └── best.onnx               # (Opsional) Model ONNX 
├── core/                       # Core logic modules
│   ├── actuator_manager.py     # State machine aktuator & cooldown
│   ├── camera_stream.py        # ESP32-CAM IP Stream reader
│   ├── config_manager.py       # Wrapper YAML
│   ├── detector.py             # Inferensi YOLO & validasi frame
│   ├── event_logger.py         # Pencatatan CSV & penyimpan Snapshot
│   └── serial_controller.py    # Handler Serial Arduino 
├── utils/                      # Helper scripts
│   ├── image_utils.py          # Gambar bounding box & teks ke OpenCV Frame
│   └── port_utils.py           # Pendeteksi COM Port
├── data/
│   ├── logs/                   # Lokasi CSV
│   └── snapshots/              # Lokasi gambar snapshot
└── arduino/
    └── arduino_controller.ino  # Kode firmware Arduino Uno
```

---

## 3. Persiapan dan Instalasi

### 3.1. Penempatan Model YOLO
Pastikan file hasil training Anda (`best.pt` atau `best.onnx`) ditempatkan di dalam folder `fly_detection_system/models/`. Secara default, aplikasi mencari `models/best.pt`.

### 3.2. Instalasi Python & Requirements
Direkomendasikan menggunakan Python 3.10 atau lebih baru.
Buka terminal/command prompt pada folder proyek ini dan jalankan:

```bash
pip install -r requirements.txt
```

### 3.3. Mengupload Kode Arduino
1. Buka Arduino IDE.
2. Buka file `arduino/arduino_controller.ino`.
3. Pastikan Library `LiquidCrystal_I2C` oleh Frank de Brabander sudah terinstall melalui *Library Manager*.
4. Hubungkan Arduino Uno via USB, pilih Port-nya, lalu klik **Upload**.

### 3.4. Konfigurasi ESP32-CAM
1. Anda perlu mem-flash ESP32-CAM dengan contoh sketch `CameraWebServer` bawaan (pastikan SSID dan Password Wi-Fi diset dengan benar).
2. Lihat Serial Monitor Arduino IDE untuk mengetahui IP ESP32-CAM (misal: `http://192.168.1.50`).
3. Stream video biasanya tersedia di alamat IP port 81: `http://192.168.1.50:81/stream`.

---

## 4. Cara Menjalankan Aplikasi

Jalankan perintah berikut di dalam terminal pada direktori `fly_detection_system/`:

```bash
streamlit run app.py
```

Jika Anda ingin agar dashboard dapat diakses dari PC lain dalam jaringan yang sama:

```bash
streamlit run app.py --server.address 0.0.0.0
```

---

## 5. Penggunaan Dashboard Streamlit

Setelah dashboard terbuka di browser, ikuti langkah berikut:

1. **Bagian Kamera (ESP32-CAM)**
   - Masukkan `Stream URL` ESP32-CAM Anda di *sidebar*.
   - Klik **Connect** dan tunggu sebentar.
   - Klik **Test** untuk memastikan *connection flag* bernilai benar.

2. **Bagian Arduino Uno**
   - Pilih *COM Port* yang terhubung ke Arduino dari dropdown.
   - Klik **Hubungkan**.
   - Klik **Ping** untuk mengetes Handshake. Jika terhubung, Arduino akan mengirim balasan `PONG` secara internal.
   - Anda dapat menekan **Test Pompa** di layar utama untuk memeriksa respon perangkat.

3. **Memulai Deteksi**
   - Centang kotak **Mulai Pemantauan Real-time** pada layar utama.
   - Stream kamera akan muncul dan inferensi YOLO akan dimulai.
   - Ketika kondisi *Valid Detection* tercapai (secara default: lalat terdeteksi minimal 3 frame berturut-turut), Python mengirim pesan ke Arduino, Pompa dan Buzzer menyala sesuai durasi, dan LCD berubah pesannya.
   - Setelah menyala, sistem masuk tahap *Cooldown* sebelum dapat memicu aktuator lagi.

4. **Kondisi Darurat**
   - Tekan tombol merah **EMERGENCY STOP**. Ini akan mengirim perintah matikan total ke Arduino (`ALL_OFF`) dan me-reset status Python menjadi `IDLE`.

---

## 6. Troubleshooting

1. **Troubleshooting Kamera ESP32-CAM**
   - Pastikan komputer dan ESP32-CAM berada di Wi-Fi yang sama.
   - Jika stream tiba-tiba berhenti, periksa ketersediaan daya ESP32-CAM (jangan gunakan sembarang power supply murahan, minimal 5V 1A stabil atau 2A).
   
2. **Troubleshooting COM Port**
   - Jika *COM Port* tidak terdeteksi, pastikan tidak ada program lain (seperti Arduino IDE Serial Monitor atau aplikasi lain) yang sedang menggunakan *port* tersebut. Pyserial tidak bisa berbagi *port*.
   - Jika ditekan "Connect" namun "Test Handshake" gagal, pastikan baud rate (115200) sudah cocok.
   
3. **Troubleshooting Model**
   - Jika deteksi sangat lambat, Anda bisa mencoba mencentang nilai `Frame Skip` di dashboard (misalnya di-set ke 1 atau 2). Ini memaksa Python hanya melakukan inferensi pada kelipatan frame tertentu.
   - Ubah `Confidence Threshold` pada sidebar jika model mendeteksi lalat palsu (*false positive*).

4. **Relay "Active-Low" vs "Active-High"**
   - Kebanyakan modul Relay Arduino merupakan **Active-Low** (mengirim sinyal LOW akan menyalakan saklar relay).
   - Di file `arduino_controller.ino`, Anda bisa mengubah konstanta `RELAY_ACTIVE_LOW` dari `true` ke `false` jika relay Anda justru bekerja kebalikannya.

## 7. Catatan Keselamatan

- Hati-hati saat menghubungkan jalur listrik AC 220V pada relay pompa air. Pastikan insulasi kabel baik.
- Pisahkan jalur power supply mikrokontroler (Arduino) dari pompa DC bertenaga besar jika menggunakan DC. Gunakan optocoupler relay untuk mengurangi risiko *noise* listrik mereset Arduino.
