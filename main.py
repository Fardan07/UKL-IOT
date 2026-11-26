# AQUA-PULSE ESP32 MicroPython v1.28+ (Ultra-Low-RAM Edition)
try:
    import machine, onewire, ds18x20, network, ujson as json, time, socket, gc, os  # type: ignore
    from machine import Pin, ADC, time_pulse_us, SoftI2C  # type: ignore
    random = None  # type: ignore
    MPY = True
    gc.collect()
except ImportError:
    import json, time, socket, random, os, gc
    machine = Pin = ADC = time_pulse_us = SoftI2C = onewire = ds18x20 = network = None  # type: ignore
    MPY = False

AP_SSID = "ESP32-AquaPulse"
CFG = "wifi_config.json"

_tms = getattr(time, "ticks_ms", None)
_tdf = getattr(time, "ticks_diff", None)
_sms = getattr(time, "sleep_ms", None)
_sus = getattr(time, "sleep_us", None)

def ms(): return _tms() if _tms else int(time.time() * 1000)
def elap(a, b): return _tdf(a, b) if _tdf else (a - b)
def slp_ms(v): _sms(v) if _sms else time.sleep(v / 1000.0)
def slp_us(v): _sus(v) if _sus else time.sleep(v / 1000000.0)
def clp(v, a, b): return a if v < a else (b if v > b else v)

def urldec(s):
    r = s.replace("+", " ").encode("utf-8")
    o = bytearray()
    i, n = 0, len(r)
    while i < n:
        if r[i] == 37 and i + 2 < n:
            try:
                o.append(int(r[i + 1:i + 3], 16)); i += 3; continue
            except Exception:
                pass
        o.append(r[i]); i += 1
    return o.decode("utf-8", "ignore")

def load_wifi():
    try:
        with open(CFG, "r") as f:
            d = json.load(f)
            return d.get("ssid", "").strip(), d.get("password", "").strip()
    except Exception:
        return "", ""

def save_wifi(ssid, pw):
    try:
        with open(CFG, "w") as f:
            json.dump({"ssid": ssid, "password": pw}, f)
        return True
    except Exception:
        return False

def reset_wifi():
    try:
        os.remove(CFG)
    except Exception:
        pass

def cfg_ap(ap):
    for kw in ({"ssid": AP_SSID, "security": 0}, {"essid": AP_SSID, "authmode": 0}):
        try:
            ap.config(**kw); return
        except Exception:
            pass

def scan_wifi():
    if not MPY or network is None:
        return ["MyHome_WiFi", "Aqua_IoT_Net"]
    try:
        sta = network.WLAN(network.STA_IF)
        was = sta.active()
        if not was:
            sta.active(True); slp_ms(120)
        res = []
        for it in sta.scan():
            s = it[0].decode("utf-8", "ignore").strip()
            if s and s not in res:
                res.append(s)
        if not was and not sta.isconnected():
            sta.active(False)
        return res[:10]
    except Exception:
        return []

def init_net():
    if not MPY or network is None:
        return "127.0.0.1", "Simulasi PC", False, ""
    ap_ip = "192.168.4.1"
    try:
        gc.collect()
        ap = network.WLAN(network.AP_IF)
        if not ap.active():
            ap.active(True); slp_ms(150); cfg_ap(ap)
        else:
            try:
                s0, sec = ap.config("ssid"), ap.config("security")
            except Exception:
                s0, sec = "", -1
            if s0 != AP_SSID or sec != 0:
                cfg_ap(ap)
        ap_ip = ap.ifconfig()[0]
        print("[AP]", AP_SSID, "Open IP:", ap_ip)
    except Exception as e:
        print("[AP Err]", e)

    ssid, pw = load_wifi()
    if ssid:
        sta = network.WLAN(network.STA_IF)
        try:
            sta.active(True); slp_ms(120); sta.connect(ssid, pw)
            t0 = ms()
            while not sta.isconnected() and elap(ms(), t0) < 8000:
                slp_ms(300)
            if sta.isconnected():
                sip = sta.ifconfig()[0]
                return ap_ip, f"WiFi: {ssid} ({sip})", False, sip
            sta.disconnect(); sta.active(False)
        except Exception:
            try:
                sta.disconnect(); sta.active(False)
            except Exception:
                pass
    return ap_ip, f"AP: {AP_SSID}", True, ""

# --- SENSORS & ACTUATORS ---
class HCSR04:
    def __init__(self, tp=5, ep=18):
        self.t = Pin(tp, Pin.OUT) if (MPY and Pin) else None
        self.e = Pin(ep, Pin.IN) if (MPY and Pin) else None
        if self.t:
            self.t.value(0)

    def read(self):
        if not MPY or not self.t or not self.e or not time_pulse_us:
            d = 5.5 + (random.uniform(-0.2, 0.2) if random else 0.0)
        else:
            try:
                self.t.value(0); slp_us(2); self.t.value(1); slp_us(10); self.t.value(0)
                dur = time_pulse_us(self.e, 1, 30000)
                if dur <= 0:
                    return 0.0, 0.0, "Pantulan Hilang"
                d = (dur / 2.0) / 29.1
            except Exception:
                return 0.0, 0.0, "Sensor Error"
        p = clp(((18.0 - d) / 14.0) * 100.0, 0.0, 100.0)
        st = "Aman" if p >= 65.0 else ("Sedang" if p >= 35.0 else "Kurang Air")
        return round(d, 1), round(p, 1), st

class Turbidity:
    def __init__(self, p=35):
        self.adc = None
        if MPY and ADC and Pin:
            self.adc = ADC(Pin(p))
            try:
                self.adc.atten(ADC.ATTN_11DB)
            except Exception:
                pass
            try:
                self.adc.width(ADC.WIDTH_12BIT)
            except Exception:
                pass

    def read(self, sim=None):
        if not MPY or not self.adc:
            raw = int(clp(((sim - 1100.0) / 850.0) * 3650.0 + 100.0, 100, 3750)) if sim is not None else 3750
            v = round((raw / 4095.0) * 3.3, 2)
        else:
            tot = 0
            for _ in range(12):
                tot += self.adc.read(); slp_ms(2)
            raw = tot // 12
            try:
                v = round(self.adc.read_uv() / 1000000.0, 2)
            except Exception:
                v = round((raw / 4095.0) * 3.3, 2)
        c = round(clp(((raw - 100.0) / 1820.0) * 100.0, 0.0, 100.0), 1)
        k = "Jernih" if c >= 70.0 else ("Agak Keruh" if c >= 35.0 else "Keruh / Residu Tinggi")
        return raw, v, c, k

class DS18:
    def __init__(self, p=4):
        self.val = 27.2; self.st = "Inisialisasi"; self.ok = False; self.t0 = 0; self.wait = False; self.roms = []; self.ds = None
        if MPY and Pin and onewire and ds18x20:
            try:
                self.ds = ds18x20.DS18X20(onewire.OneWire(Pin(p)))
                self.roms = self.ds.scan()
            except Exception:
                self.ds = None

    def update(self):
        if not MPY:
            self.val = round(27.2 + (random.uniform(-0.2, 0.3) if random else 0.0), 2)
            self.ok = True; self.st = "OPTIMAL"
            return self.val, self.st
        if not self.ds:
            return None, "Sensor Error"
        if not self.roms:
            try:
                self.roms = self.ds.scan()
            except Exception:
                pass
            if not self.roms:
                self.st = "Belum Terdeteksi"; return None, self.st
        now = ms()
        if not self.wait:
            try:
                self.ds.convert_temp(); self.t0 = now; self.wait = True
            except Exception:
                self.roms = []; self.st = "Error Trigger"
        elif elap(now, self.t0) >= 750:
            try:
                v = self.ds.read_temp(self.roms[0])
                if v is not None and -55 <= v <= 125 and v != 85.0:
                    self.val = round(v, 2); self.ok = True
                    self.st = "PANAS (Waspada)" if v > 32.0 else ("HANGAT" if v >= 29.0 else ("DINGIN" if v < 24.0 else "OPTIMAL"))
                self.wait = False
            except Exception:
                self.roms = []; self.wait = False; self.st = "CRC Error"
        return (self.val if self.ok else None), self.st

class LEDs:
    def __init__(self, r=13, y=12, g=14):
        self.p = (Pin(r, Pin.OUT), Pin(y, Pin.OUT), Pin(g, Pin.OUT)) if (MPY and Pin) else None
        self.col = "OFF"; self.off()

    def off(self):
        if self.p:
            for x in self.p:
                x.off()

    def set(self, c):
        self.col = c; self.off()
        if self.p:
            idx = 0 if c == "RED" else (1 if c == "YELLOW" else (2 if c == "GREEN" else -1))
            if idx >= 0:
                self.p[idx].on()

class LCD16x2:
    def __init__(self, sda=21, scl=26):
        self.i2c = None; self.addr = None; self.ok = False; self.b = bytearray(1); self.p0 = ""; self.p1 = ""
        if not MPY or not SoftI2C or not Pin:
            return
        try:
            self.i2c = SoftI2C(scl=Pin(scl), sda=Pin(sda), freq=100000)
            devs = self.i2c.scan()
            if not devs:
                print("[LCD] Tidak terdeteksi (D21/D26)"); return
            self.addr = 0x27 if 0x27 in devs else (0x3F if 0x3F in devs else devs[0])
            slp_ms(50)
            for _ in range(3):
                self._w4(0x30, 0); slp_ms(5)
            self._w4(0x20, 0); slp_ms(1)
            for c in (0x28, 0x0C, 0x06, 0x01):
                self._cmd(c)
            slp_ms(2); self.ok = True
            print("[LCD] OK:", hex(self.addr))
            self.show("AQUA-PULSE READY", "IP:192.168.4.1")
        except Exception as e:
            print("[LCD Err]", e)

    def _w4(self, n, rs):
        d = (n & 0xF0) | 0x08 | rs
        self.b[0] = d | 0x04; self.i2c.writeto(self.addr, self.b); slp_us(150)  # type: ignore
        self.b[0] = d & ~0x04; self.i2c.writeto(self.addr, self.b); slp_us(150)  # type: ignore

    def _cmd(self, v): self._w4(v & 0xF0, 0); self._w4((v << 4) & 0xF0, 0)
    def _ch(self, v): self._w4(v & 0xF0, 1); self._w4((v << 4) & 0xF0, 1)

    def show(self, l0, l1=""):
        if not self.ok:
            return
        s0, s1 = "{:<16}".format(str(l0))[:16], "{:<16}".format(str(l1))[:16]
        try:
            if s0 != self.p0:
                self._cmd(0x80)
                for ch in s0: self._ch(ord(ch))
                self.p0 = s0
            if s1 != self.p1:
                self._cmd(0xC0)
                for ch in s1: self._ch(ord(ch))
                self.p1 = s1
        except Exception:
            pass

    def render(self, cyc, w, t, s, f_ai, fl_ai, adv):
        if not self.ok:
            return
        sl = (cyc // 3) % 4
        if sl == 0:
            self.show(f"1.AIR : {w[1]:>5.1f}%", f"{w[2][:9]} {w[0]:.1f}cm")
        elif sl == 1:
            self.show(f"2.JERNIH: {t[2]:>4.1f}%", f"Stat: {t[3][:10]}")
        elif sl == 2:
            ts = f"{s[0]:.1f} C" if s[0] is not None else "--.- C"
            self.show(f"3.SUHU : {ts}", f"Stat: {s[1][:10]}")
        else:
            l1 = "FEEDING AKTIF!" if f_ai.state != f_ai.S_IDLE else ("TUNDA PAKAN 4j" if adv.feed_code == "FEED_HOLD_4H" else ("KURAS FILTER!" if adv.forecast_code == "FILTER_CRITICAL" else f"Pkn:{adv.next_feed_h:.0f}j {adv.forecast_code[:8]}"))
            self.show(f"4.AI:{adv.score:>3} Flt:{fl_ai.health:>2.0f}%", l1)

# --- HYBRID EDGE-AI ENGINES ---
class SmartFeeding:
    S_IDLE = "IDLE (Air Tenang)"
    S_FEED = "FEEDING (Dispersi Pakan)"
    S_REC = "RECOVERY (Pembersihan Partikel)"

    def __init__(self, auto_on=False):
        now = ms()
        self.state = self.S_IDLE; self.base = 1930.0; self.low = 1930.0
        self.t_f = 0; self.t_r = 0; self.rec_s = 0.0; self.res = 0.0; self.auc = 0.0
        self.inf = "Konsumsi Normal (Stabil)"; self.last = "Belum Ada Feeding"
        self.auto_on = auto_on; self.t_auto = now; self.t_last = now; self.last_min = 0.0

    def trigger(self):
        if self.state == self.S_IDLE:
            now = ms(); self.state = self.S_FEED; self.t_f = now; self.t_last = now; self.last_min = 0.0
            self.low = self.base; self.auc = 0.0; self.inf = "Menganalisis Pola Dispersi Pakan..."
            return True
        return False

    def update(self, adc):
        now = ms()
        self.last_min = round(elap(now, self.t_last) / 60000.0, 1)
        if self.state == self.S_IDLE:
            self.base = 0.04 * adc + 0.96 * self.base
            if self.auto_on and elap(now, self.t_auto) >= 70000:
                self.t_auto = now; self.trigger()
        elif self.state == self.S_FEED:
            if adc < self.low: self.low = adc
            if elap(now, self.t_f) >= 5000:
                self.state = self.S_REC; self.t_r = now
        else:
            self.rec_s = elap(now, self.t_r) / 1000.0
            self.auc += max(0.0, self.base - adc) / 50.0
            rr = clp(((adc - self.low) / max(10.0, self.base - self.low)) * 100.0, 0.0, 100.0)
            if rr >= 92.0 or adc >= self.base - 25:
                self._eval(False)
            elif self.rec_s >= 22.0:
                self._eval(True)

    def _eval(self, over):
        now = ms(); self.state = self.S_IDLE; self.t_auto = now; self.t_last = now; self.last_min = 0.0
        if over or self.auc > 170.0:
            self.res = clp(round((self.auc / 170.0) * 65.0 + 35.0, 1), 35.0, 100.0)
            self.inf = "OVERFEEDING DETECTED (Residu Pakan Berlebih!)"
            self.last = f"Residu Tinggi ({self.rec_s:.1f}s, AUC:{self.auc:.0f})"
        else:
            self.res = clp(round((self.auc / 170.0) * 20.0, 1), 0.0, 25.0)
            self.inf = "OPTIMAL (Pakan Terkonsumsi Habis)"
            self.last = f"Sempurna ({self.rec_s:.1f}s, AUC:{self.auc:.0f})"

class PredictiveFilter:
    def __init__(self):
        self.base = 1940.0; self.health = 95.0; self.hrs = 168.0; self.alert = "Filter Prima"
        self.t_rt = ms(); self.b_rt = 1940.0; self.deg = 0.0

    def update(self, cur_base, pen):
        self.base = 0.015 * cur_base + 0.985 * self.base
        now = ms(); dt = elap(now, self.t_rt)
        if dt >= 60000:
            self.deg = 0.25 * ((self.b_rt - self.base) / (dt / 3600000.0)) + 0.75 * self.deg
            self.t_rt = now; self.b_rt = self.base
        self.health = round(clp(((self.base - 1250.0) / 700.0) * 100.0 - pen * 0.15, 0.0, 100.0), 1)
        if self.health > 75.0:
            self.alert = "Filter Prima (Sirkulasi Sempurna)"; sh = 120.0 + (self.health - 75.0) * 4.0
        elif self.health > 40.0:
            self.alert = "Filter Normal (Mulai Terakumulasi Silt)"; sh = 36.0 + (self.health - 40.0) * 2.4
        elif self.health > 20.0:
            self.alert = "PERINGATAN: Jadwalkan Pembersihan Filter"; sh = 8.0 + (self.health - 20.0) * 1.4
        else:
            self.alert = "KRITIS: Filter Buntu! Wajib Segera Kuras!"; sh = max(0.5, self.health * 0.4)
        self.hrs = min(sh, max(0.5, max(0.0, self.base - 1250.0) / self.deg)) if self.deg > 2.0 else sh

    def rul(self):
        return f"~{self.hrs / 24.0:.1f} Hari" if self.hrs >= 48.0 else (f"~{self.hrs:.1f} Jam" if self.hrs >= 1.0 else f"~{int(self.hrs * 60)} Menit")

class AquariumAdvisor:
    def __init__(self):
        now = ms()
        self.tb, self.ab, self.wb = [], [], []
        self.b_t0 = now; self.at = 0.0; self.atn = 0; self.aa = 0.0; self.aw = 0.0; self.an = 0
        self.e_t0 = now; self.once = False
        self.score = 90; self.feed_code = "FEED_NORMAL_2H"; self.forecast_code = "STABLE"; self.next_feed_h = 2.0
        self.ts = 0.0; self.as_ = 0.0; self.ws = 0.0; self.tag = "Stabil | Pantau normal"

    def _push(self, b, v):
        if len(b) >= 12: b.pop(0)
        b.append(v)

    def _slope(self, b):
        n = len(b)
        if n < 2: return 0.0
        mx, my = (n - 1) * 0.5, sum(b) / n
        num = den = 0.0
        for i in range(n):
            dx = i - mx; num += dx * (b[i] - my); den += dx * dx
        return (num / den) * 12.0 if den > 0.0 else 0.0

    def update(self, suhu, wp, wst, adc, clr, f_ai, fl_ai):
        now = ms()
        if suhu is not None: self.at += suhu; self.atn += 1
        self.aa += adc; self.aw += wp; self.an += 1
        if elap(now, self.b_t0) >= 300000 and self.an > 0:
            if self.atn > 0: self._push(self.tb, self.at / self.atn)
            self._push(self.ab, self.aa / self.an); self._push(self.wb, self.aw / self.an)
            self.b_t0 = now; self.at = self.aa = self.aw = 0.0; self.atn = self.an = 0

        if self.once and elap(now, self.e_t0) < 30000:
            return
        self.e_t0 = now; self.once = True
        self.ts = round(self._slope(self.tb), 2)
        self.as_ = round(self._slope(self.ab), 1)
        self.ws = round(self._slope(self.wb), 2)

        st = 70.0 if suhu is None else (100.0 if 24.0 <= suhu <= 29.0 else clp(100.0 - abs(suhu - (29.0 if suhu > 29.0 else 24.0)) * 20.0, 0.0, 100.0))
        sw = 0.0 if wst in ("Sensor Error", "Pantulan Hilang") else clp(wp, 0.0, 100.0)
        self.score = int(round(clp(0.25 * st + 0.25 * clp(clr, 0.0, 100.0) + 0.20 * sw + 0.15 * clp(100.0 - f_ai.res, 0.0, 100.0) + 0.15 * clp(fl_ai.health, 0.0, 100.0), 0.0, 100.0)))

        pt = (suhu + self.ts * 2.5) if suhu is not None else None
        if "OVERFEEDING" in f_ai.inf or f_ai.res > 35.0 or clr < 45.0:
            self.feed_code, self.next_feed_h, self.tag = "FEED_HOLD_4H", 4.0, "Tunda pakan 4j | Air keruh/residu"
        elif suhu is not None and suhu < 24.0:
            self.feed_code, self.next_feed_h, self.tag = "FEED_HALF_3H", 3.0, "Pakan 1/2 porsi 3j | Suhu dingin"
        elif suhu is not None and (suhu >= 29.0 or (pt is not None and pt >= 30.0)):
            self.feed_code, self.next_feed_h, self.tag = "FEED_LIGHT_2H", 2.0, "Pakan ringan 2j | Tren suhu naik"
        elif self.score >= 75 and f_ai.last_min >= 240.0:
            self.feed_code, self.next_feed_h, self.tag = "FEED_NOW_NORMAL", 0.0, "Siap beri pakan | Ekosistem stabil"
        else:
            self.feed_code = "FEED_NORMAL_2H"
            self.next_feed_h = round(clp((240.0 - f_ai.last_min) / 60.0, 0.5, 4.0), 1) if f_ai.last_min > 0.5 else 2.0
            self.tag = "Stabil | Pakan normal 2 jam lagi"

        if fl_ai.health < 25.0:
            self.forecast_code, self.tag = "FILTER_CRITICAL", "Filter kritis | Wajib kuras"
        elif wp < 40.0 or self.ws <= -4.0:
            self.forecast_code, self.tag = "WATER_DROPPING", "Level air turun | Tambah air"
        elif suhu is not None and (suhu >= 29.0 or self.ts >= 0.4 or (pt is not None and pt >= 30.0)):
            self.forecast_code = "TEMP_RISING"
        elif suhu is not None and (suhu < 24.0 or self.ts <= -0.4 or (pt is not None and pt < 23.5)):
            self.forecast_code = "TEMP_COLD"
        elif clr < 50.0 or self.as_ <= -40.0:
            self.forecast_code = "CLARITY_DROP"
        else:
            self.forecast_code = "STABLE"

    def to_dict(self):
        return {"score": self.score, "feed_code": self.feed_code, "forecast_code": self.forecast_code,
                "next_feed_h": self.next_feed_h, "temp_slope": self.ts, "turb_slope": self.as_,
                "water_slope": self.ws, "tag": self.tag[:45]}

# --- HTTP ---
def send_all(cl, b):
    o, n = 0, len(b)
    while o < n:
        s = cl.send(b[o:])
        if not s or s <= 0:
            raise OSError()
        o += s

def send_204(cl):
    try:
        send_all(cl, b"HTTP/1.1 204 No Content\r\nAccess-Control-Allow-Origin: *\r\nAccess-Control-Allow-Private-Network: true\r\nAccess-Control-Allow-Methods: GET, POST, OPTIONS\r\nConnection: close\r\n\r\n")
    except Exception:
        pass

def send_res(cl, ct, body):
    try:
        b = body.encode("utf-8") if isinstance(body, str) else body
        send_all(cl, f"HTTP/1.1 200 OK\r\nContent-Type: {ct}\r\nContent-Length: {len(b)}\r\nAccess-Control-Allow-Origin: *\r\nAccess-Control-Allow-Private-Network: true\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n".encode("utf-8"))
        for i in range(0, len(b), 512):
            send_all(cl, b[i:i + 512]); slp_ms(1)
    except Exception:
        pass

def main():
    gc.collect()
    ip, net_info, is_ap, sta_ip = init_net()
    gc.collect()

    # PENTING: Buka TCP server socket SEBELUM inisialisasi ADC/OneWire/LCD agar C-heap lwIP lega!
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    port = 80
    if not MPY:
        try: srv.bind(("0.0.0.0", port))
        except Exception: port = 8080; srv.bind(("0.0.0.0", port))
    else:
        srv.bind(("0.0.0.0", port))
    srv.listen(2); srv.settimeout(0.08)

    w_s = HCSR04(); t_s = Turbidity(); d_s = DS18(); leds = LEDs(); lcd = LCD16x2(21, 26)
    btn = Pin(0, Pin.IN, Pin.PULL_UP) if (MPY and Pin) else None
    f_ai = SmartFeeding(auto_on=(not MPY)); fl_ai = PredictiveFilter(); adv = AquariumAdvisor()
    gc.collect()

    print("[SIAP]", net_info, f"http://{ip}" + ("" if port == 80 else f":{port}"))
    cyc = 0; t_tel = ms(); sim_a = 1930.0; b_t0 = 0; rst = False; reb = False; reb_t = 0; w_chk = ms()
    tel = {"cycle": 0, "net": {"ip": ip, "mode": net_info, "is_ap": is_ap, "sta_ip": sta_ip},
           "w": {"raw": 0, "level": 0.0, "status": "--"}, "t": {"raw": 0, "volt": 0.0, "clarity": 0.0, "kondisi": "--"},
           "s": {"suhu": None, "status": "--", "led": "hijau"},
           "feed": {"state": "--", "inference": "--", "residue": 0.0, "last": "--", "last_feed_min": 0.0},
           "filter": {"health": 95.0, "baseline": 1940.0, "rul": "--", "alert": "--"}, "advisor": adv.to_dict()}

    try:
        while True:
            now = ms()
            if reb and elap(now, reb_t) >= 2000:
                if MPY and machine: machine.reset()
                reb = False

            try:
                cl, _ = srv.accept()
                try:
                    cl.settimeout(2.0)
                    raw = cl.recv(512)
                    if raw:
                        f1 = raw.decode("utf-8", "ignore").split("\r\n", 1)[0]
                        if f1.startswith("OPTIONS ") or "GET /favicon.ico" in f1:
                            send_204(cl)
                        elif "GET /data" in f1:
                            send_res(cl, "application/json", json.dumps(tel))
                        elif "GET /feed" in f1:
                            f_ai.trigger(); send_res(cl, "application/json", '{"status":"ok"}')
                        elif "GET /scan-wifi" in f1:
                            send_res(cl, "application/json", json.dumps({"status": "ok", "networks": scan_wifi()}))
                        elif "/save-wifi" in f1:
                            ns, np = "", ""
                            if "ssid=" in f1:
                                try:
                                    for p in f1.split("/save-wifi?")[1].split(" ")[0].split("&"):
                                        if p.startswith("ssid="): ns = urldec(p[5:])
                                        elif p.startswith("pass="): np = urldec(p[5:])
                                except Exception: pass
                            if ns:
                                save_wifi(ns, np); send_res(cl, "application/json", '{"status":"ok","message":"Tersimpan! Restarting..."}')
                                reb = True; reb_t = now
                            else:
                                send_res(cl, "application/json", '{"status":"error","message":"SSID kosong"}')
                        else:
                            send_res(cl, "text/html", "<html><body style='background:#0b0e13;color:#fff;font-family:sans-serif;padding:20px'><h3>AQUA-PULSE API OK</h3><a href='/data' style='color:#0ea5e9'>/data</a></body></html>")
                except Exception:
                    pass
                finally:
                    try: cl.close()
                    except Exception: pass
            except OSError:
                pass

            if btn is not None:
                if btn.value() == 0:
                    if b_t0 == 0: b_t0 = now
                    elif elap(now, b_t0) >= 5000 and not rst:
                        rst = True; reset_wifi()
                        for _ in range(6): leds.set("RED"); slp_ms(120); leds.off(); slp_ms(120)
                        if MPY and machine: machine.reset()
                elif b_t0 > 0:
                    if elap(now, b_t0) < 2500 and not rst: f_ai.trigger()
                    b_t0 = 0; rst = False

            if elap(now, w_chk) >= 5000:
                w_chk = now
                if MPY and network:
                    try:
                        ap = network.WLAN(network.AP_IF)
                        if not ap.active(): ap.active(True); cfg_ap(ap)
                    except Exception: pass

            if elap(now, t_tel) >= 1000:
                t_tel = now; cyc += 1
                w = w_s.read(); s = d_s.update()
                if not MPY:
                    sim_a = max(1120.0, sim_a - 140.0) if f_ai.state == f_ai.S_FEED else (min(f_ai.base, sim_a + 45.0) if f_ai.state == f_ai.S_REC else sim_a * 0.9 + 1930.0 * 0.1)
                    t = t_s.read(int(sim_a))
                else:
                    t = t_s.read()

                ai_adc = int(1100.0 + (t[2] / 100.0) * 850.0)
                f_ai.update(ai_adc); fl_ai.update(f_ai.base, f_ai.res); adv.update(s[0], w[1], w[2], ai_adc, t[2], f_ai, fl_ai)

                if w[2] in ("Kurang Air", "Sensor Error", "Pantulan Hilang") or (s[0] is not None and s[0] > 32.0) or "OVERFEEDING" in f_ai.inf or fl_ai.health < 25.0:
                    leds.set("RED"); ll = "merah"
                elif w[2] == "Sedang" or f_ai.state != f_ai.S_IDLE or (s[0] is not None and s[0] >= 29.0) or fl_ai.health < 50.0:
                    leds.set("YELLOW"); ll = "kuning"
                else:
                    leds.set("GREEN"); ll = "hijau"

                tel = {"cycle": cyc, "net": {"ip": ip, "mode": net_info, "is_ap": is_ap, "sta_ip": sta_ip},
                       "w": {"raw": w[0], "level": w[1], "status": w[2]}, "t": {"raw": t[0], "volt": t[1], "clarity": t[2], "kondisi": t[3]},
                       "s": {"suhu": s[0], "status": s[1], "led": ll},
                       "feed": {"state": f_ai.state, "inference": f_ai.inf, "residue": f_ai.res, "last": f_ai.last, "last_feed_min": f_ai.last_min},
                       "filter": {"health": fl_ai.health, "baseline": fl_ai.base, "rul": fl_ai.rul(), "alert": fl_ai.alert},
                       "advisor": adv.to_dict()}

                ts = f"{s[0]:.1f}C" if s[0] is not None else "--C"
                print(f"[#{cyc}] Air:{w[1]:.0f}% T:{ts} Jernih:{t[2]:.0f}%(ADC:{t[0]}) | Eco:{adv.score} [{adv.forecast_code}] {adv.tag}")
                lcd.render(cyc, w, t, s, f_ai, fl_ai, adv)
                if cyc % 10 == 0: gc.collect()
    finally:
        try: srv.close()
        except Exception: pass

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt:
        try: LEDs().off()
        except Exception: pass