# AI-AQUAPULSE — Mekanisme Kerja Hybrid Edge-AI

Dokumen ini menjelaskan secara teknis dan matematis bagaimana **Hybrid Edge-AI** pada **AQUA-PULSE** bekerja di atas mikrokontroler **ESP32 (MicroPython)** secara *real-time* dan *Ultra-Low-RAM*, berdasarkan implementasi aktual di `main.py` serta bagaimana hasilnya divisualisasikan di `index_iot-ukl.html`.

---

## 1. Filosofi & Arsitektur Hybrid Edge-AI

AQUA-PULSE tidak bergantung pada model *deep learning* berat atau server cloud. Sebaliknya, sistem menggunakan pendekatan **Hybrid Edge-AI** yang menggabungkan:

1. **Signal Processing & Adaptive Filtering** — *Exponential Moving Average (EMA)* untuk pelacakan baseline dinamis.
2. **Event-Driven Finite State Machine (FSM) + Integrasi Numerik (AUC)** — untuk menganalisis pola dispersi pakan dan residu tak termakan.
3. **Time-Series Trend Forecasting (Ordinary Least Squares / OLS Linear Regression)** — untuk memproyeksikan tren suhu, kejernihan, dan ketinggian air 2–3 jam ke depan.
4. **Rule-Based Multi-Sensor Fusion & Decision Engine** — untuk menyatukan seluruh metrik menjadi skor ekosistem, saran pakan adaptif, serta peringatan dini.

Seluruh perhitungan dieksekusi **100% lokal di ESP32** dalam loop telemetri **1 Hz (setiap 1 detik)** dengan jejak memori sangat kecil (`gc.collect()` setiap 10 siklus).

### Diagram Alir Sistem Edge-AI

```mermaid
flowchart TD
    S1["HC-SR04 (GPIO 5/18)<br/>Jarak & Level Air (%)"] --> FUSE
    S2["Turbidity (GPIO 35)<br/>12x Averaging -> Clarity (%)"] --> NORM["Normalisasi Sinyal AI<br/>ai_adc = 1100 + (clarity/100) * 850"]
    S3["DS18B20 (GPIO 4)<br/>Suhu Air (°C, 750ms)"] --> FUSE

    NORM --> M1["Modul 1: SmartFeeding<br/>FSM + EMA Baseline + AUC"]
    M1 -->|"f_ai.base & f_ai.res (penalti)"| M2["Modul 2: PredictiveFilter<br/>Slow EMA + Degradasi + RUL"]
    M1 -->|"residu, inferensi, last_min"| FUSE
    M2 -->|"filter health & RUL"| FUSE
    NORM --> FUSE

    FUSE["Modul 3: AquariumAdvisor<br/>12-Bucket Ring Buffer (1 Jam)<br/>OLS Slope + Eco Score + Decision Tree"]

    FUSE --> OUT1["LED Fisik (GPIO 14/12/13)<br/>Hijau / Kuning / Merah"]
    FUSE --> OUT2["LCD 16x2 I2C (Slide #4)<br/>Skor AI, Filter, Aksi Singkat"]
    FUSE --> OUT3["HTTP JSON (/data)<br/>Dashboard Web & Visualisasi 2D"]
```

---

## 2. Pra-pemrosesan & Normalisasi Sinyal Sensor

Sebelum masuk ke mesin AI, ketiga sensor diproses agar stabil terhadap *noise* perangkat keras:

| Sensor | Proses di `main.py` | Output ke AI |
| :--- | :--- | :--- |
| **HC-SR04** | Pulsa 10 µs, batas pantulan 30 ms. Jarak dikonversi ke level air: $\text{level} = \text{clamp}\!\left(\frac{18.0 - d}{14.0} \times 100,\ 0,\ 100\right)$ | `wp` (0–100%), `wst` (*Aman / Sedang / Kurang Air / Error*) |
| **Turbidity** | 12 kali pembacaan ADC 12-bit (`ATTN_11DB`) dirata-ratakan (`tot // 12`). Kejernihan dihitung: $\text{clarity} = \text{clamp}\!\left(\frac{\text{raw} - 100}{1820} \times 100,\ 0,\ 100\right)$ | `clarity` (0–100%) dan sinyal terkalibrasi **`ai_adc`** |
| **DS18B20** | Konversi asinkron non-blocking 750 ms dengan filter anomali (`-55 ≤ T ≤ 125` dan `T ≠ 85.0`) | `suhu` (°C atau `None` jika belum siap) |

**Normalisasi `ai_adc`:**
Agar ketiga modul AI selalu bekerja pada rentang numerik yang seragam (terlepas dari variasi kalibrasi sensor optik fisik), kejernihan dipetakan ulang menjadi sinyal standar:

$$\text{ai\_adc} = \left\lfloor 1100.0 + \left(\frac{\text{clarity}}{100.0}\right) \times 850.0 \right\rfloor \quad \in [1100,\ 1950]$$

Nilai tinggi (`~1950`) berarti air sangat jernih; nilai rendah (`~1100`) berarti air sangat keruh.

---

## 3. Modul 1 — `SmartFeeding` (Deteksi Dispersi Pakan & Overfeeding)

**Tujuan:** Memantau perilaku kekeruhan air selama dan sesudah pemberian pakan untuk membedakan apakah pakan habis dimakan ikan atau menyisakan residu berlebih (*overfeeding*).

### 3.1 Finite State Machine (FSM) 3 Tahap

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> FEEDING: trigger() dari /feed atau Tombol BOOT
    FEEDING --> RECOVERY: Setelah 5 detik (5000 ms)
    RECOVERY --> IDLE: Recovery >= 92% ATAU adc >= base - 25 (OPTIMAL)
    RECOVERY --> IDLE: Timeout >= 22 detik (OVERFEEDING)
```

1. **State `IDLE (Air Tenang)`**
   - Sistem terus mengadaptasi baseline kejernihan air tenang menggunakan **Exponential Moving Average (EMA)** dengan $\alpha = 0.04$ (nilai awal `1930.0`):
     $$\text{base}_t = 0.04 \cdot \text{adc}_t + 0.96 \cdot \text{base}_{t-1}$$
   - Menghitung selang waktu sejak pemberian pakan terakhir (`last_min` dalam menit).
2. **State `FEEDING (Dispersi Pakan)` — Durasi 5 detik**
   - Aktif saat dipicu melalui endpoint `GET /feed` (tombol **Beri Pakan** di dashboard) atau tombol fisik **BOOT (`GPIO 0`)**.
   - Mencatat titik terendah kejernihan (`low = min(low, adc)`) akibat pelet pakan yang menyebar di kolom air.
   - Setelah `5000 ms`, otomatis berpindah ke tahap `RECOVERY`.
3. **State `RECOVERY (Pembersihan Partikel)` — Maksimal 22 detik**
   - Setiap siklus (1 detik), AI mengintegrasikan luas defisit kejernihan terhadap baseline sebagai **AUC (*Area Under Curve*)**:
     $$\text{AUC} \mathrel{+}= \frac{\max(0,\ \text{base} - \text{adc})}{50.0}$$
   - Menghitung **Recovery Ratio (`rr`)** untuk melihat seberapa cepat air kembali jernih:
     $$rr = \text{clamp}\!\left(\frac{\text{adc} - \text{low}}{\max(10.0,\ \text{base} - \text{low})} \times 100,\ 0,\ 100\right)$$
   - Evaluasi berakhir lebih cepat (kondisi sehat) bila **`rr >= 92.0%`** atau **`adc >= base - 25`**, atau berakhir paksa (*timeout*) jika durasi mencapai **`22.0 detik`**.

### 3.2 Evaluasi Skor Residu (`_eval`)

- **OVERFEEDING DETECTED** — dipicu jika *timeout* (`rec_s >= 22s`) **ATAU** `AUC > 170.0`:
  $$\text{residu} = \text{clamp}\!\left(\frac{\text{AUC}}{170.0} \times 65.0 + 35.0,\ 35.0,\ 100.0\right)$$
- **OPTIMAL (Pakan Terkonsumsi Habis)** — jika pulih tepat waktu dengan `AUC <= 170.0`:
  $$\text{residu} = \text{clamp}\!\left(\frac{\text{AUC}}{170.0} \times 20.0,\ 0.0,\ 25.0\right)$$

---

## 4. Modul 2 — `PredictiveFilter` (Kesehatan Filter & Estimasi RUL)

**Tujuan:** Memprediksi penyumbatan media filter secara dini dan memperkirakan **Remaining Useful Life (RUL)** sebelum filter buntu total.

### 4.1 Pelacakan Drift Jangka Panjang & Laju Degradasi

- **Slow EMA Baseline** ($\alpha = 0.015$, nilai awal `1940.0`) menggunakan baseline dari `SmartFeeding` (`f_ai.base`), sehingga gejolak sesaat saat pemberian pakan tidak mengganggu pembacaan kondisi filter:
  $$\text{base}_{\text{filter}, t} = 0.015 \cdot \text{base}_{\text{feed}} + 0.985 \cdot \text{base}_{\text{filter}, t-1}$$
- **Laju Degradasi (`deg`, dalam ADC/jam)** diperbarui setiap **60 detik (`dt >= 60000 ms`)** dan dihaluskan lagi dengan EMA ($\alpha = 0.25$):
  $$\text{deg}_t = 0.25 \cdot \left(\frac{\text{base}_{\text{prev}} - \text{base}_{\text{filter}}}{\Delta t_{\text{jam}}}\right) + 0.75 \cdot \text{deg}_{t-1}$$

### 4.2 Skor Kesehatan Filter (*Filter Health*)

Kesehatan filter menggabungkan posisi baseline kejernihan (rentang batas buntu `1250 ADC` hingga prima `1950 ADC`) dikurangi **penalti residu pakan** dari Modul 1 (`0.15 × f_ai.res`):

$$\text{health} = \text{clamp}\!\left(\frac{\text{base}_{\text{filter}} - 1250.0}{700.0} \times 100.0 - 0.15 \times \text{residu},\ 0.0,\ 100.0\right)$$

> **Sinergi Antar-Modul:** Overfeeding yang tercatat oleh `SmartFeeding` langsung memberikan penalti terhadap `Filter Health` karena partikel sisa pakan mempercepat penumpukan kotoran (*silt*) di media filter.

### 4.3 Klasifikasi Status & Estimasi RUL

| Rentang `health` | Status / Alert | Estimasi RUL Statis (`sh`, jam) |
| :--- | :--- | :--- |
| `> 75%` | `Filter Prima (Sirkulasi Sempurna)` | $120 + (\text{health} - 75) \times 4.0$ |
| `40% – 75%` | `Filter Normal (Mulai Terakumulasi Silt)` | $36 + (\text{health} - 40) \times 2.4$ |
| `20% – 40%` | `PERINGATAN: Jadwalkan Pembersihan Filter` | $8 + (\text{health} - 20) \times 1.4$ |
| `≤ 20%` | `KRITIS: Filter Buntu! Wajib Segera Kuras!` | $\max(0.5,\ \text{health} \times 0.4)$ |

Jika terdeteksi degradasi aktif (**`deg > 2.0 ADC/jam`**), AI menghitung proyeksi sisa waktu dinamis menuju ambang buntu (`1250 ADC`) dan mengambil nilai paling konservatif (*worst-case*):

$$\text{RUL}_{\text{jam}} = \min\!\left(\text{sh},\ \max\!\left(0.5,\ \frac{\max(0,\ \text{base}_{\text{filter}} - 1250.0)}{\text{deg}}\right)\right)$$

Hasil diformat otomatis menjadi `~X.X Hari` ($\ge 48$ jam), `~X.X Jam` ($\ge 1$ jam), atau `~XX Menit` ($< 1$ jam).

---

## 5. Modul 3 — `AquariumAdvisor` (Multi-Sensor Fusion & Forecasting 2–3 Jam)

**Tujuan:** Menilai kesehatan ekosistem secara menyeluruh, mendeteksi tren memburuk sebelum melewati ambang bahaya, serta memberikan rekomendasi pakan dan proyeksi risiko **2–3 jam ke depan**.

### 5.1 Ring Buffer & Regresi Linier OLS (Tren per Jam)

- Setiap detik, data suhu, `ai_adc`, dan ketinggian air diakumulasikan.
- Setiap **5 menit (`300.000 ms`)**, nilai rata-ratanya dimasukkan ke dalam **Sliding Window Ring Buffer** berisi maksimal **12 bucket** (mencakup riwayat **60 menit / 1 jam terakhir**).
- Setiap **30 detik (`30.000 ms`)**, AI menghitung kemiringan tren (*slope*) dengan **Ordinary Least Squares (OLS) Linear Regression**:

$$\text{slope}_{\text{per jam}} = \frac{\sum_{i=0}^{n-1}(i - \bar{x})(y_i - \bar{y})}{\sum_{i=0}^{n-1}(i - \bar{x})^2} \times 12$$

Faktor pengali **`12`** mengonversi laju perubahan dari *per bucket 5 menit* menjadi *per jam* ($60 / 5 = 12$), menghasilkan:
- `temp_slope` (°C/jam)
- `turb_slope` (ADC/jam)
- `water_slope` (%/jam)

### 5.2 Ecosystem Health Score (0–100)

Skor gabungan dihitung melalui **Weighted Multi-Sensor Fusion**:

$$\text{Score} = \text{round}\!\Big(0.25\,S_{\text{suhu}} + 0.25\,S_{\text{jernih}} + 0.20\,S_{\text{air}} + 0.15\,(100 - \text{residu}) + 0.15\,\text{health}_{\text{filter}}\Big)$$

dengan komponen skor:
- **$S_{\text{suhu}}$ (25%)**: `100` jika suhu di zona optimal `24.0–29.0 °C`; berkurang `20 poin` per setiap `1 °C` penyimpangan di luar zona optimal (`70` jika sensor suhu belum siap).
- **$S_{\text{jernih}}$ (25%)**: Persentase kejernihan (`clarity`, 0–100%).
- **$S_{\text{air}}$ (20%)**: Persentase ketinggian air (`wp`, 0–100%; menjadi `0` bila sensor error / pantulan hilang).
- **Kebersihan Residu (15%)**: `100 - f_ai.res`.
- **Kesehatan Filter (15%)**: `fl_ai.health`.

### 5.3 Proyeksi Suhu & Decision Tree Saran Pakan (`feed_code`)

AI terlebih dahulu memproyeksikan suhu **2.5 jam ke depan**:
$$p_t = \text{suhu} + (\text{temp\_slope} \times 2.5)$$

Lalu mengevaluasi rekomendasi pakan secara berurutan (prioritas tertinggi di atas):

| Prioritas | Kondisi Pemicu | `feed_code` | Interval (`next_feed_h`) | Arti Rekomendasi |
| :---: | :--- | :--- | :---: | :--- |
| 1 | `OVERFEEDING` atau `residu > 35%` atau `clarity < 45%` | `FEED_HOLD_4H` | `4.0 jam` | Tunda pakan 4 jam agar filter membersihkan residu/kekeruhan |
| 2 | `suhu < 24.0 °C` | `FEED_HALF_3H` | `3.0 jam` | Beri setengah porsi dalam 3 jam (metabolisme ikan melambat) |
| 3 | `suhu ≥ 29.0 °C` atau proyeksi $p_t \ge 30.0\text{ °C}$ | `FEED_LIGHT_2H` | `2.0 jam` | Beri porsi ringan 2 jam lagi untuk menghindari lonjakan amonia |
| 4 | `score ≥ 75` dan `last_feed_min ≥ 240` menit (4 jam) | `FEED_NOW_NORMAL` | `0.0 jam` | Ekosistem stabil & waktu makan tiba — siap beri pakan normal |
| 5 | Kondisi normal lainnya | `FEED_NORMAL_2H` | Dinamis (`0.5–4.0 jam`) | Jadwal pakan normal berikutnya dihitung dari sisa waktu menuju 4 jam |

### 5.4 Decision Tree Proyeksi Risiko 2–3 Jam (`forecast_code`)

Dievaluasi berdasarkan prioritas risiko tertinggi:

| Prioritas | Kondisi Pemicu | `forecast_code` | Tindakan yang Disarankan |
| :---: | :--- | :--- | :--- |
| 1 | `filter.health < 25%` | `FILTER_CRITICAL` | Segera jadwalkan kuras media filter dalam 2–3 jam |
| 2 | `level < 40%` atau `water_slope ≤ -4.0 %/jam` | `WATER_DROPPING` | Siapkan penambahan air bersih & cek kebocoran/penguapan |
| 3 | `suhu ≥ 29.0 °C` atau `temp_slope ≥ +0.4 °C/jam` atau $p_t \ge 30.0\text{ °C}$ | `TEMP_RISING` | Tambah aerasi, kurangi lampu, atau aktifkan kipas pendingin |
| 4 | `suhu < 24.0 °C` atau `temp_slope ≤ -0.4 °C/jam` atau $p_t < 23.5\text{ °C}$ | `TEMP_COLD` | Pastikan heater aktif & jauhkan dari hembusan AC langsung |
| 5 | `clarity < 50%` atau `turb_slope ≤ -40.0 ADC/jam` | `CLARITY_DROP` | Kurangi pakan sementara & periksa aliran outlet filter |
| 6 | Semua parameter stabil | `STABLE` | Tidak ada tindakan darurat diperlukan untuk 2–3 jam ke depan |

---

## 6. Integrasi Output AI ke Perangkat Keras & Dashboard Web

1. **Logika LED Indikator Fisik (`main.py`)**
   - 🔴 **MERAH (`GPIO 13`)**: Jika `Kurang Air` / sensor air error, **atau** `suhu > 32°C`, **atau** `OVERFEEDING`, **atau** `filter.health < 25%`.
   - 🟡 **KUNING (`GPIO 12`)**: Jika level air `Sedang`, **atau** status `SmartFeeding != IDLE`, **atau** `suhu ≥ 29°C`, **atau** `filter.health < 50%`.
   - 🟢 **HIJAU (`GPIO 14`)**: Seluruh parameter ekosistem dalam kondisi aman & optimal.
2. **Tampilan LCD 16x2 (`Slide #4`)**
   - Baris 1: `4.AI:<score> Flt:<health>%`
   - Baris 2: Pesan aksi prioritas (`FEEDING AKTIF!`, `TUNDA PAKAN 4j`, `KURAS FILTER!`, atau ringkasan jadwal pakan + kode proyeksi).
3. **Dashboard Web (`index_iot-ukl.html`)**
   - Menerjemahkan kode ringkas (`feed_code` dan `forecast_code`) menjadi saran bahasa Indonesia kontekstual agar payload JSON dari ESP32 tetap sangat ringan.
   - Menggerakkan **Digital Twin 2D**: kecepatan berenang ikan menyesuaikan suhu dan tingkat kekeruhan/toksisitas, tinggi lapisan residu dasar mengikuti `feed.residue`, warna lampu filter mengikuti `filter.health`, dan gelembung aerator berkurang saat filter tersumbat (`health <= 20%`).
