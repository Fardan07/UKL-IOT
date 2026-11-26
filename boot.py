# boot.py - AQUA-PULSE Bootloader (MicroPython v1.28 / ESP-IDF v5.5+)
# Aktifkan Wi-Fi AP Open (security=0) saat C-heap 100% kosong SEBELUM main.py dikompilasi.
# Menggunakan Open AP karena WPA2 SoftAP (security=3) pada ESP-IDF v5.5.1 sering menolak handshake HP/Laptop.

import gc
import time

gc.collect()

try:
    import network  # type: ignore

    _ap = network.WLAN(network.AP_IF)
    _ap.active(True)
    _sleep_ms = getattr(time, "sleep_ms", None)
    if _sleep_ms is not None:
        _sleep_ms(150)
    else:
        time.sleep(0.15)

    for _kw in (
        {"ssid": "ESP32-AquaPulse", "security": 0},
        {"essid": "ESP32-AquaPulse", "authmode": 0},
    ):
        try:
            _ap.config(**_kw)
            break
        except Exception:
            pass
except Exception:
    pass

gc.collect()
