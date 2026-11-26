# AQUA-PULSE — Smart Aquarium IoT & Hybrid Edge-AI

**AQUA-PULSE** adalah sistem pemantauan dan manajemen akuarium pintar berbasis **ESP32 (MicroPython v1.28+)** yang dilengkapi **Hybrid Edge-AI lokal (on-device)**, indikator perangkat keras (**LCD 16x2 I2C** & **LED status 3 warna**), serta antarmuka web real-time (**Digital Twin 2D Aquarium**) bergaya **Apple Liquid Glass UI**.

Seluruh pemrosesan sensor dan inferensi AI berjalan langsung di ESP32 tanpa ketergantungan pada server cloud, dirancang hemat memori (*Ultra-Low-RAM Edition*) agar stabil beroperasi terus-menerus.

---

## Fitur Utama

- **Pemantauan 3 Sensor Real-Time (Siklus 1 Detik)**
  - **Ketinggian Air (`HC-SR04`)**: Mengukur jarak permukaan air (cm), konversi persentase ketinggian (0–100%), serta status (*Aman / Sedang / Kurang Air*).
  - **Kejernihan Air (`Turbidity Sensor`)**: Pembacaan ADC 12-bit dengan rata-rata 12 sampel untuk meredam noise, menghasilkan persentase kejernihan (0–100%) dan status (*Jernih / Agak Keruh / Keruh / Residu Tinggi*).
  - **Suhu Air (`DS18B20`)**: Pembacaan OneWire non-blocking (konversi 750 ms) dengan klasifikasi suhu (*DINGIN / OPTIMAL / HANGAT / PANAS*).
- **Hybrid Edge-AI On-Device (3 Modul Terintegrasi)**
  - **Smart Feeding**: Deteksi dispersi pakan, pemulihan kejernihan, integrasi residu (AUC), dan deteksi *overfeeding*.
  - **Predictive Filter**: Pelacakan degradasi filtrasi jangka panjang, skor kesehatan filter (*Filter Health*), serta estimasi **RUL (*Remaining Useful Life*)**.
  - **Aquarium Advisor & Forecasting 2–3 Jam**: Fusi multi-sensor (*Ecosystem Health Score 0–100*), regresi linier tren (OLS) per jam, rekomendasi jadwal pakan, dan proyeksi risiko 2–3 jam ke depan.
  - Penjelasan matematis dan alur kerja AI lengkap tersedia di **[`AI-AQUAPULSE.md`](./AI-AQUAPULSE.md)**.
- **Dashboard Web Interaktif (`index_iot-ukl.html`)**
  - Simulasi kanvas 2D akuarium ringan (30 FPS) yang merespons ketinggian air, kejernihan, suhu, pelet pakan, gelembung aerator, lapisan residu, dan kesehatan filter secara langsung.
  - Panel kiri (*Detail Sensor*) dan panel kanan (*Edge-AI*) dengan desain **Apple Liquid Glass UI** (translucent frosted glass, specular rim lighting, responsif desktop & mobile).
  - **Mode Demo Offline** dengan 6 skenario preset (*Normal, Panas, Keruh, Surut, Filter, Dingin*) untuk pengujian antarmuka tanpa perangkat ESP32 terhubung.
- **Indikator Perangkat Keras & Kontrol Fisik**
  - **LCD 16x2 I2C** menampilkan 4 slide otomatis secara bergantian setiap 3 siklus (Level Air, Kejernihan, Suhu, dan Skor AI + Status Filter).
  - **LED 3 Warna (Hijau / Kuning / Merah)** mencerminkan kondisi kesehatan ekosistem secara instan.
  - **Tombol BOOT (`GPIO 0`)**: Tekan singkat (`< 2.5 detik`) untuk memicu siklus *Smart Feeding*; tahan `≥ 5 detik` untuk mereset konfigurasi Wi-Fi (`wifi_config.json`) dan restart otomatis.
- **Jaringan Dual-Mode (Access Point + Station)**
  - Membuka Open AP **`ESP32-AquaPulse`** (`192.168.4.1`) sejak bootloader (`boot.py`) agar C-heap Wi-Fi tetap stabil, sekaligus dapat terhubung ke jaringan Wi-Fi 2.4 GHz melalui `wifi_config.json`.

---

## Struktur Proyek

```text
IoT UKL 26-11-2026/
├── boot.py              # Bootloader ESP32: inisialisasi Open AP "ESP32-AquaPulse" sebelum main.py
├── main.py              # Firmware utama: driver sensor, LCD/LED, HTTP API, & 3 modul Hybrid Edge-AI
├── index_iot-ukl.html   # Dashboard Web (Digital Twin 2D + Apple Liquid Glass UI + Mode Demo)
├── wifi_config.json     # Kredensial Wi-Fi STA (SSID & password) yang dibaca oleh main.py
├── AI-AQUAPULSE.md      # Dokumentasi teknis mendalam mekanisme kerja Hybrid Edge-AI
└── README.md            # Panduan umum, wiring hardware, instalasi, & referensi API
```

---

## Wiring & Pinout Hardware (ESP32)

Berdasarkan konfigurasi pin pada `main.py`:

| Komponen | Pin Modul | GPIO ESP32 | Keterangan |
| :--- | :--- | :---: | :--- |
| **HC-SR04** (Ultrasonik) | `TRIG` | `GPIO 5` | Output pulsa 10 µs |
| **HC-SR04** (Ultrasonik) | `ECHO` | `GPIO 18` | Input pembacaan pulsa (`timeout 30 ms`) |
| **Turbidity Sensor** | `AO` (Analog) | `GPIO 35` | ADC 12-bit (`ATTN_11DB`, 12x averaging) |
| **DS18B20** (Suhu Waterproof) | `DATA` | `GPIO 4` | Protokol OneWire (gunakan resistor pull-up 4.7 kΩ ke 3.3V) |
| **LCD 16x2 I2C** | `SDA` | `GPIO 21` | `SoftI2C` 100 kHz (auto-scan alamat `0x27` / `0x3F`) |
| **LCD 16x2 I2C** | `SCL` | `GPIO 26` | `SoftI2C` 100 kHz |
| **LED Merah** (Kritis) | Anoda (+) | `GPIO 13` | Gunakan resistor pembatas arus (220–330 Ω) |
| **LED Kuning** (Waspada/Feeding) | Anoda (+) | `GPIO 12` | Gunakan resistor pembatas arus (220–330 Ω) |
| **LED Hijau** (Normal/Optimal) | Anoda (+) | `GPIO 14` | Gunakan resistor pembatas arus (220–330 Ω) |
| **Tombol Fisik (BOOT)** | Internal | `GPIO 0` | `PULL_UP` (`< 2.5s` = Feed, `≥ 5s` = Reset Wi-Fi) |

---

## Cara Instalasi & Menjalankan

### 1. Menjalankan di ESP32 (MicroPython)

1. Pastikan ESP32 sudah ter-flash firmware **MicroPython v1.28+** (atau kompatibel dengan modul `onewire`, `ds18x20`, `network`, `ujson`).
2. Unggah file berikut ke direktori root ESP32 (menggunakan Thonny, `mpremote`, atau `ampy`):
   - `boot.py`
   - `main.py`
   - `wifi_config.json` *(opsional, isi SSID & password Wi-Fi 2.4 GHz jika ingin mode Station)*
3. Reset/nyalakan ESP32.
4. Sambungkan laptop atau ponsel ke Wi-Fi **`ESP32-AquaPulse`** (Open AP, default IP **`192.168.4.1`**).
5. Buka **`index_iot-ukl.html`** di browser modern (Chrome, Edge, Safari, atau Firefox). Dashboard akan otomatis melakukan polling telemetri ke `http://192.168.4.1/data` setiap 1.5 detik.

### 2. Menjalankan Mode Simulasi di PC (Tanpa ESP32)

`main.py` memiliki fallback otomatis (`MPY = False`) sehingga dapat dijalankan langsung menggunakan Python 3 di PC:

```bash
python main.py
```

Server HTTP lokal akan aktif di port `80` (atau otomatis beralih ke port `8080` jika port `80` terpakai), dan siklus *Smart Feeding* berjalan dalam mode simulasi otomatis.

### 3. Menguji Dashboard Secara Offline (Mode Demo)

Buka `index_iot-ukl.html` langsung di browser, lalu klik tombol **Demo** (atau tekan tombol keyboard **`D`**) untuk mencoba 6 skenario kondisi akuarium. Tekan **`F`** atau tombol **Beri Pakan** untuk memicu animasi pemberian pakan.

---

## Referensi Endpoint HTTP API

ESP32 menjalankan HTTP server ringan (`socket` non-blocking dengan dukungan header CORS):

| Method & Endpoint | Fungsi | Contoh Respons |
| :--- | :--- | :--- |
| `GET /data` | Mengambil seluruh telemetri sensor, status jaringan, dan output 3 modul Edge-AI | JSON telemetri lengkap (lihat di bawah) |
| `GET /feed` | Memicu siklus evaluasi **Smart Feeding** secara manual | `{"status":"ok"}` |
| `GET /scan-wifi` | Memindai hingga 10 SSID Wi-Fi 2.4 GHz di sekitar ESP32 | `{"status":"ok","networks":["SSID_1",...]}` |
| `GET /save-wifi?ssid=...&pass=...` | Menyimpan kredensial ke `wifi_config.json` lalu me-restart ESP32 (±2 detik) | `{"status":"ok","message":"Tersimpan! Restarting..."}` |

### Contoh Payload `GET /data`

```json
{
  "cycle": 42,
  "net": {
    "ip": "192.168.4.1",
    "mode": "AP: ESP32-AquaPulse",
    "is_ap": true,
    "sta_ip": ""
  },
  "w": { "raw": 5.5, "level": 89.3, "status": "Aman" },
  "t": { "raw": 1920, "volt": 1.55, "clarity": 100.0, "kondisi": "Jernih" },
  "s": { "suhu": 27.2, "status": "OPTIMAL", "led": "hijau" },
  "feed": {
    "state": "IDLE (Air Tenang)",
    "inference": "Konsumsi Normal (Stabil)",
    "residue": 0.0,
    "last": "Belum Ada Feeding",
    "last_feed_min": 12.5
  },
  "filter": {
    "health": 95.0,
    "baseline": 1938.4,
    "rul": "~8.3 Hari",
    "alert": "Filter Prima (Sirkulasi Sempurna)"
  },
  "advisor": {
    "score": 96,
    "feed_code": "FEED_NORMAL_2H",
    "forecast_code": "STABLE",
    "next_feed_h": 2.0,
    "temp_slope": 0.02,
    "turb_slope": -1.5,
    "water_slope": -0.1,
    "tag": "Stabil | Pakan normal 2 jam lagi"
  }
}
```

---

## Dokumentasi AI

Untuk memahami secara rinci arsitektur, persamaan matematis (*EMA*, *AUC*, *RUL*, *OLS Linear Regression*), pohon keputusan, dan alur integrasi sensor ke AI, silakan baca dokumen khusus:

👉 **[`AI-AQUAPULSE.md`](./AI-AQUAPULSE.md)**
