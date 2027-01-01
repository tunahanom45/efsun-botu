# -*- coding: utf-8 -*-
"""
Metin2 Efsun Botu (ekran okuyarak) - kendi sunucun için.

Çalışma şekli:
  1) Ayarladığın adımları yapar (oyundaki "değiştir" tuşuna tıklama, onay vb.)
  2) Biraz bekler, efsunların göründüğü ekran alanının görüntüsünü alır
  3) Yazıyı okur (OCR), efsunları ve değerlerini çıkarır
  4) Seçtiğin efsun(lar) geldiyse durur ve ses çıkarır; gelmediyse başa döner

Kısayollar (oyun açıkken de çalışır):
  F9  -> Başlat / Durdur
  F10 -> Acil durdur
"""
import ctypes
import json
import os
import queue
import sys
import threading
import time

# pythonw ile (konsolsuz) açılınca stdout/stderr yok: kütüphane logları hata vermesin
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")
import tkinter as tk
from tkinter import ttk, messagebox

from efsun_okuyucu import (BILINEN_EFSUNLAR, TAKMA_ADLAR, EfsunSozlugu, Hedef, OcrMotoru, sadelestir,
                           efsunlari_cikar, hedefleri_kontrol_et, hedef_degeri, tesseract_yolu)
try:
    from efsun_okuyucu import _isim_tutar
except ImportError:  # eski efsun_okuyucu.py
    def _isim_tutar(a, b):
        return False

WINDOWS = sys.platform == "win32"

# ---------------------------------------------------------------------------
# Windows: DPI farkındalığı (ekran ölçekleme %125/%150 olsa da koordinatlar doğru olsun)
# ---------------------------------------------------------------------------
if WINDOWS:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def uygulama_klasoru():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


AYAR_DOSYASI = os.path.join(uygulama_klasoru(), "ayarlar.json")

# ---------------------------------------------------------------------------
# Fare / klavye (SendInput, DirectInput kullanan oyunlarda da çalışır)
# ---------------------------------------------------------------------------
if WINDOWS:
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _INPUTunion(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]

    INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
    MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
    MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
    KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x0002, 0x0008

    def _gonder(*girdiler):
        dizi = (INPUT * len(girdiler))(*girdiler)
        user32.SendInput(len(girdiler), dizi, ctypes.sizeof(INPUT))

    def _fare(bayrak):
        return INPUT(type=INPUT_MOUSE, u=_INPUTunion(mi=MOUSEINPUT(0, 0, 0, bayrak, 0, 0)))

    def fare_tasi(x, y):
        user32.SetCursorPos(int(x), int(y))

    def tikla(x, y, sag=False):
        fare_tasi(x, y)
        time.sleep(0.04)  # oyun farenin üstüne geldiğini algılasın
        if sag:
            _gonder(_fare(MOUSEEVENTF_RIGHTDOWN)); time.sleep(0.03); _gonder(_fare(MOUSEEVENTF_RIGHTUP))
        else:
            _gonder(_fare(MOUSEEVENTF_LEFTDOWN)); time.sleep(0.03); _gonder(_fare(MOUSEEVENTF_LEFTUP))

    WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0200, 0x0201, 0x0202
    WM_RBUTTONDOWN, WM_RBUTTONUP = 0x0204, 0x0205
    MK_LBUTTON, MK_RBUTTON = 0x0001, 0x0002
    user32.WindowFromPoint.restype = wintypes.HWND
    user32.WindowFromPoint.argtypes = [wintypes.POINT]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _pencere_onbellek = {}

    def pencere_bul(x, y):
        """Ekrandaki noktanın altındaki oyun penceresini ve pencere içi koordinatı bulur."""
        hwnd = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        if not hwnd:
            return None
        p = wintypes.POINT(int(x), int(y))
        user32.ScreenToClient(hwnd, ctypes.byref(p))
        return hwnd, p.x, p.y

    def pencereleri_sifirla():
        _pencere_onbellek.clear()

    def arka_tikla(x, y, sag=False):
        """Fareyi oynatmadan tıklamayı doğrudan oyun penceresine gönderir."""
        anahtar = (int(x), int(y))
        if anahtar not in _pencere_onbellek:
            bulunan = pencere_bul(x, y)
            if not bulunan:
                return False
            _pencere_onbellek[anahtar] = bulunan
        hwnd, cx, cy = _pencere_onbellek[anahtar]
        lp = ((cy & 0xFFFF) << 16) | (cx & 0xFFFF)
        asagi, yukari, tus = ((WM_RBUTTONDOWN, WM_RBUTTONUP, MK_RBUTTON) if sag
                              else (WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON))
        user32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lp)
        time.sleep(0.01)
        user32.PostMessageW(hwnd, asagi, tus, lp)
        time.sleep(0.03)
        user32.PostMessageW(hwnd, yukari, 0, lp)
        return True

    def geri_donen_tikla(x, y, sag=False):
        """Gerçek tıklama yapar, oyun tıklamayı işleyince fareyi eski yerine koyar.
        Oyun fareyi kare başına bir kez okuduğu için fare hedefte birkaç kare bekletilir,
        yoksa oyun tıklamayı farenin döndüğü yere uygular."""
        eski = fare_konumu()
        fare_tasi(x, y)
        time.sleep(0.06)   # oyun farenin düğmenin üstüne geldiğini görsün
        fare_tasi(x, y)    # kullanıcı bu arada fareyi oynattıysa tekrar hedefe al
        if sag:
            _gonder(_fare(MOUSEEVENTF_RIGHTDOWN)); time.sleep(0.05); _gonder(_fare(MOUSEEVENTF_RIGHTUP))
        else:
            _gonder(_fare(MOUSEEVENTF_LEFTDOWN)); time.sleep(0.05); _gonder(_fare(MOUSEEVENTF_LEFTUP))
        time.sleep(0.07)   # oyun tıklamayı işlesin
        fare_tasi(*eski)

    def fare_konumu():
        p = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def tus_basili_mi(vk):
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)
else:  # Linux'ta test için boş sürümler
    def fare_tasi(x, y): pass
    def tikla(x, y, sag=False): pass
    def fare_konumu(): return 0, 0
    def arka_tikla(x, y, sag=False): return True
    def geri_donen_tikla(x, y, sag=False): pass
    def pencereleri_sifirla(): pass
    def tus_basili_mi(vk): return False


VK_ADLARI = {
    "space": 0x20, "bosluk": 0x20, "enter": 0x0D, "esc": 0x1B, "tab": 0x09,
    "shift": 0x10, "ctrl": 0x11, "alt": 0x12, "up": 0x26, "down": 0x28,
    "left": 0x25, "right": 0x27,
}
for _i in range(1, 13):
    VK_ADLARI[f"f{_i}"] = 0x6F + _i


def vk_bul(ad: str):
    ad = ad.strip().lower()
    if ad in VK_ADLARI:
        return VK_ADLARI[ad]
    if len(ad) == 1 and (ad.isalnum()):
        return ord(ad.upper())
    return None


def tusa_bas(ad: str, basili_sn: float = 0.04):
    if not WINDOWS:
        return
    vk = vk_bul(ad)
    if vk is None:
        raise ValueError(f"Bilinmeyen tuş: {ad}")
    scan = user32.MapVirtualKeyW(vk, 0)
    asagi = INPUT(type=INPUT_KEYBOARD, u=_INPUTunion(ki=KEYBDINPUT(0, scan, KEYEVENTF_SCANCODE, 0, 0)))
    yukari = INPUT(type=INPUT_KEYBOARD, u=_INPUTunion(ki=KEYBDINPUT(0, scan, KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP, 0, 0)))
    _gonder(asagi); time.sleep(basili_sn); _gonder(yukari)


def _tus_olay(ad: str, yukari: bool):
    if not WINDOWS:
        return
    vk = vk_bul(ad)
    if vk is None:
        raise ValueError(f"Bilinmeyen tuş: {ad}")
    scan = user32.MapVirtualKeyW(vk, 0)
    bayrak = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if yukari else 0)
    _gonder(INPUT(type=INPUT_KEYBOARD, u=_INPUTunion(ki=KEYBDINPUT(0, scan, bayrak, 0, 0))))


def tusu_tut(ad: str):
    _tus_olay(ad, False)


def tusu_birak(ad: str):
    _tus_olay(ad, True)


MAKRO_VARSAYILAN = {
    "tut": {"tus": "space", "acik": True},
    "tuslar": [{"tus": t, "adet": 200, "acik": True} for t in ("3", "4", "f1", "f2", "f3", "f4")],
    "aralik_ms": 1000,
}
MAKRO_ESKI_ARALIK = 100   # eski varsayılan: tuşlar neredeyse aynı anda basılıyordu
MAKRO_BASILI_MS = 60      # her tuş bu kadar basılı tutulup bırakılır (oyun kesin algılasın)
MAKRO_EN_AZ_ARALIK = 300  # iki basış arası bundan kısa olamaz
# Botun kendi kısayolları: makro bunlara basarsa bot kendini başlatıp durdurur, o yüzden basılmaz
KISAYOL_TUSLARI = {"f5": "makroyu başlatıp durdurur", "f9": "efsun botunu başlatıp durdurur",
                   "f10": "acil durdurur"}


def on_pencere():
    """Öndeki (klavyenin gittiği) pencere."""
    if not WINDOWS:
        return 0
    return user32.GetForegroundWindow() or 0


def pencere_pid(hwnd):
    if not WINDOWS or not hwnd:
        return 0
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


class MakroBot(threading.Thread):
    """Bir tuşu basılı tutar, seçili tuşlara sırayla belirlenen adet kadar basar.
    Sadece oyun penceresi öndeyken çalışır: başka pencereye geçince bekler,
    oyuna dönünce basılı tuşu yeniden basıp kaldığı yerden devam eder."""

    def __init__(self, makro, kuyruk, on_pencere_f=None, pid_f=None):
        super().__init__(daemon=True)
        self.m = makro
        self.kuyruk = kuyruk
        self.dur_istegi = threading.Event()
        self._on = on_pencere_f or on_pencere
        self._pid = pid_f or pencere_pid
        self._kendi_pid = os.getpid()
        self.oyun = None
        self._tutuluyor = False
        self._son_yenileme = 0.0
        self._bekliyor = False
        self._son_oyunda = False

    def durdur(self):
        self.dur_istegi.set()

    def log(self, mesaj):
        self.kuyruk.put(("log", "[Makro] " + mesaj))

    def _oyunda(self):
        # Oyunu pencere tanıtıcısıyla değil, işlemiyle (PID) tanıyoruz: Metin2 istemcisi
        # sohbet kutusu, onay penceresi gibi anlarda öne başka bir kendi penceresini
        # getirebiliyor; tanıtıcıya bakınca makro yanlışlıkla "oyundan çıktın" diyordu.
        hwnd = self._on()
        if not WINDOWS and not hwnd:
            return True
        if not hwnd:
            return self.oyun is not None and self._son_oyunda  # kısa geçişlerde durumu koru
        pid = self._pid(hwnd)
        if self.oyun is None:
            if pid and pid != self._kendi_pid:
                self.oyun = pid
                self._son_oyunda = True
                return True
            return False
        self._son_oyunda = (pid == self.oyun)
        return self._son_oyunda

    def _tut(self, tutulan):
        tusu_tut(tutulan)
        self._tutuluyor = True
        self._son_yenileme = time.monotonic()

    def _birak(self, tutulan):
        if self._tutuluyor:
            try:
                tusu_birak(tutulan)
            except Exception:
                pass
        self._tutuluyor = False

    def _oyunu_bekle(self, tutulan):
        """Oyun öndeyse True. Değilse basılı tuşu bırakıp oyun öne gelene kadar bekler.
        Durdurulursa False."""
        ilk_bekleme = True
        while not self.dur_istegi.is_set():
            if self._oyunda():
                if self._bekliyor:
                    self._bekliyor = False
                    self.log("Oyuna döndün, devam ediyorum.")
                if tutulan and not self._tutuluyor:
                    self._tut(tutulan)
                return True
            if tutulan:
                self._birak(tutulan)
            if ilk_bekleme and not self._bekliyor:
                self._bekliyor = True
                if self.oyun is None:
                    self.log("Oyun penceresine tıkla, makro oyun öne gelince başlayacak.")
                else:
                    self.log("Oyun penceresinden çıktın, makro bekliyor.")
            ilk_bekleme = False
            self.dur_istegi.wait(0.05)
        return False

    def _bekle(self, sure, tutulan):
        """sure kadar bekler; bu sırada oyundan çıkılırsa duraklar. Durdurulursa True."""
        bitis = time.monotonic() + sure
        while True:
            if not self._oyunu_bekle(tutulan):
                return True
            kalan = bitis - time.monotonic()
            if kalan <= 0:
                return False
            if self.dur_istegi.wait(min(0.05, kalan)):
                return True

    def run(self):
        tut = self.m.get("tut") or {}
        tutulan = tut.get("tus") if tut.get("acik") and tut.get("tus") else None
        if tutulan and tutulan.strip().lower() in KISAYOL_TUSLARI:
            self.log(f"{tutulan.upper()} botun kısayolu ({KISAYOL_TUSLARI[tutulan.strip().lower()]}), basılı tutulmayacak.")
            tutulan = None
        for t in self.m.get("tuslar", []):
            ad = (t.get("tus") or "").strip().lower()
            if t.get("acik") and ad in KISAYOL_TUSLARI:
                self.log(f"{ad.upper()} botun kısayolu ({KISAYOL_TUSLARI[ad]}), makro bu tuşa basmayacak.")
        kalan = {i: int(t.get("adet") or 0) for i, t in enumerate(self.m.get("tuslar", []))
                 if t.get("acik") and t.get("tus") and int(t.get("adet") or 0) > 0
                 and t.get("tus").strip().lower() not in KISAYOL_TUSLARI}
        tuslar = self.m.get("tuslar", [])
        aralik = max(MAKRO_EN_AZ_ARALIK, int(self.m.get("aralik_ms") or MAKRO_VARSAYILAN["aralik_ms"])) / 1000.0
        toplam = sum(kalan.values())
        basilan = 0
        try:
            if self._oyunu_bekle(tutulan) and tutulan:
                self.log(f"{tutulan} basılı tutuluyor.")
            if not kalan:
                self.log("Basılacak tuş seçili değil. Sadece basılı tutuyorum, durdurmak için F5.")
                while not self._bekle(0.05, tutulan):
                    pass
            # Sırayla: listedeki ilk tuşa "Kaç kez" kadar bas, bitince sonraki tuşa geç.
            # Her basış tek tuş: bas, basılı tut, bırak, sonra "Her basış arası" kadar bekle.
            for i in sorted(kalan):
                if self.dur_istegi.is_set():
                    break
                ad, adet = tuslar[i]["tus"], kalan[i]
                self.log(f"{ad.upper()} tuşuna {adet} kez basılıyor.")
                for n in range(1, adet + 1):
                    if not self._oyunu_bekle(tutulan):
                        break
                    tusa_bas(ad, MAKRO_BASILI_MS / 1000.0)
                    basilan += 1
                    self.kuyruk.put(("makro_ilerleme", (basilan, toplam, ad, n, adet)))
                    if self._bekle(aralik, tutulan):
                        break
            if not self.dur_istegi.is_set():
                self.log(f"Bitti: toplam {basilan} tuşa basıldı.")
            else:
                self.log(f"Durduruldu ({basilan}/{toplam}).")
            self.durduruldu = self.dur_istegi.is_set()
            self.toplam = toplam
        except Exception as h:
            self.log(f"HATA: {h}")
        finally:
            if tutulan:
                self._birak(tutulan)  # tuş basılı kalmasın
            self.kuyruk.put(("makro_bitti", (basilan, getattr(self, "toplam", 0),
                                             getattr(self, "durduruldu", True))))


def bip(basari=True):
    if WINDOWS:
        try:
            import winsound
            if basari:
                for f in (880, 1175, 1568):
                    winsound.Beep(f, 140)
            else:
                winsound.Beep(400, 300)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Ekran görüntüsü
# ---------------------------------------------------------------------------
def ekran_al(alan=None):
    """alan=(sol, ust, genislik, yukseklik); None ise tüm ekranlar. PIL Image döner."""
    import mss
    from PIL import Image
    with mss.mss() as sct:
        if alan is None:
            m = sct.monitors[0]
            alan = (m["left"], m["top"], m["width"], m["height"])
        sol, ust, gen, yuk = alan
        g = sct.grab({"left": int(sol), "top": int(ust), "width": int(gen), "height": int(yuk)})
        return Image.frombytes("RGB", g.size, g.bgra, "raw", "BGRX"), (sol, ust)


# ---------------------------------------------------------------------------
# Efsun penceresini ekranda bulma (pencere taşınınca tıklama ve okuma yerleri kaymasın)
# ---------------------------------------------------------------------------
SABLON_YARI_G, SABLON_YARI_Y = 30, 14


def sablon_al(x, y):
    """Tıklanan düğmenin (ör. Değiştir tuşu) küçük bir resmini alır."""
    import base64, io
    sol, ust = int(x) - SABLON_YARI_G, int(y) - SABLON_YARI_Y
    img, _ = ekran_al((sol, ust, SABLON_YARI_G * 2, SABLON_YARI_Y * 2))
    tampon = io.BytesIO(); img.save(tampon, "PNG")
    return {"x": sol, "y": ust, "png": base64.b64encode(tampon.getvalue()).decode("ascii")}


def pencere_kaymasi(sablon, ekran=None, esik=0.82):
    """Şablonu ekranda arar. Bulursa (dx, dy) kaymasını, bulamazsa None döner."""
    import base64, io
    import numpy as np
    import cv2
    from PIL import Image
    if not sablon or not sablon.get("png"):
        return None
    sab = np.asarray(Image.open(io.BytesIO(base64.b64decode(sablon["png"]))).convert("L"))
    if ekran is None:
        ekran, (ox, oy) = ekran_al()
    else:
        ox, oy = 0, 0
    tam = np.asarray(ekran.convert("L"))
    sonuc = cv2.matchTemplate(tam, sab, cv2.TM_CCOEFF_NORMED)
    _, enb, _, yer = cv2.minMaxLoc(sonuc)
    if enb < esik:
        return None
    return (yer[0] + ox) - sablon["x"], (yer[1] + oy) - sablon["y"]


def ayari_kaydir(ayar, dx, dy):
    """Tüm tıklama yerlerini, okuma alanını ve şablonu (dx, dy) kadar kaydırır."""
    for ad in ayar.get("adimlar", []):
        if ad.get("tur") == "tikla":
            ad["x"] += dx; ad["y"] += dy
    if ayar.get("ustune_gel"):
        ayar["ustune_gel"] = [ayar["ustune_gel"][0] + dx, ayar["ustune_gel"][1] + dy]
    if ayar.get("alan"):
        a = ayar["alan"]; ayar["alan"] = [a[0] + dx, a[1] + dy, a[2], a[3]]
    if ayar.get("sablon"):
        ayar["sablon"]["x"] += dx; ayar["sablon"]["y"] += dy


class EkranSecici:
    """Tüm ekranın görüntüsünü tam ekran gösterip alan ya da nokta seçtirir."""

    def __init__(self, kok, mod, geri_cagir, baslik):
        from PIL import ImageTk, ImageEnhance
        self.mod, self.geri_cagir = mod, geri_cagir
        img, (self.ox, self.oy) = ekran_al()
        karartilmis = ImageEnhance.Brightness(img).enhance(0.75)
        self.pen = tk.Toplevel(kok)
        self.pen.overrideredirect(True)
        self.pen.attributes("-topmost", True)
        self.pen.geometry(f"{img.width}x{img.height}+{self.ox}+{self.oy}")
        self.tuval = tk.Canvas(self.pen, width=img.width, height=img.height,
                               highlightthickness=0, cursor="crosshair")
        self.tuval.pack()
        self.foto = ImageTk.PhotoImage(karartilmis)
        self.tuval.create_image(0, 0, image=self.foto, anchor="nw")
        self.tuval.create_rectangle(10, 10, 760, 46, fill="black", outline="yellow")
        self.tuval.create_text(20, 28, anchor="w", fill="yellow", font=("Segoe UI", 13, "bold"),
                               text=baslik + "   (Vazgeçmek için Esc)")
        self.bas = None
        self.kutu = None
        self.tuval.bind("<ButtonPress-1>", self._bas)
        self.tuval.bind("<B1-Motion>", self._surukle)
        self.tuval.bind("<ButtonRelease-1>", self._birak)
        self.pen.bind("<Escape>", lambda e: self.pen.destroy())
        self.pen.focus_force()

    def _bas(self, e):
        self.bas = (e.x, e.y)
        if self.mod == "nokta":
            self.pen.destroy()
            self.geri_cagir((e.x + self.ox, e.y + self.oy))

    def _surukle(self, e):
        if self.mod != "alan" or not self.bas:
            return
        if self.kutu:
            self.tuval.delete(self.kutu)
        self.kutu = self.tuval.create_rectangle(*self.bas, e.x, e.y, outline="red", width=2)

    def _birak(self, e):
        if self.mod != "alan" or not self.bas:
            return
        x1, y1 = self.bas
        sol, ust = min(x1, e.x), min(y1, e.y)
        gen, yuk = abs(e.x - x1), abs(e.y - y1)
        self.pen.destroy()
        if gen > 5 and yuk > 5:
            self.geri_cagir((sol + self.ox, ust + self.oy, gen, yuk))


# ---------------------------------------------------------------------------
# Bot döngüsü
# ---------------------------------------------------------------------------
class Bot(threading.Thread):
    def __init__(self, ayar, log_kuyrugu):
        super().__init__(daemon=True)
        self.ayar = ayar
        self.log = lambda m: log_kuyrugu.put(("log", m))
        self.kuyruk = log_kuyrugu
        self.dur_istegi = threading.Event()
        self.tik_modu = ayar.get("tik_modu", "gercek")
        self._arka_basarili = 0

    def _pencereyi_bul(self, ilk=False):
        """Efsun penceresi taşındıysa yeni yerini bulup tüm yerleri kaydırır."""
        a = self.ayar
        if not a.get("sablon"):
            tik = next((x for x in a.get("adimlar", []) if x.get("tur") == "tikla"), None)
            if ilk and tik:
                # Eski ayarlar: tuşun resmini şimdi al (pencere şu an doğru yerde kabul edilir)
                try:
                    a["sablon"] = sablon_al(tik["x"], tik["y"])
                    self.kuyruk.put(("sablon", a["sablon"]))
                    self.log("Değiştir tuşunun resmi alındı. Bundan sonra pencereyi taşırsan yeni yerini kendim bulurum.")
                except Exception as h:
                    self.log(f"Tuşun resmi alınamadı: {h}")
            return False
        try:
            kayma = pencere_kaymasi(a["sablon"])
        except Exception as h:
            self.log(f"Pencere aranamadı: {h}")
            return False
        if kayma is None:
            if ilk:
                self.log("UYARI: Değiştir tuşunu ekranda bulamadım. Efsun penceresi açık ve görünür mü?")
            return False
        dx, dy = kayma
        if dx == 0 and dy == 0:
            return False
        ayari_kaydir(a, dx, dy)
        pencereleri_sifirla()
        self.kuyruk.put(("kaydir", (dx, dy)))
        self.log(f"Efsun penceresi yer değiştirmiş, yeni yerini buldum ({dx:+d}, {dy:+d} piksel). Devam ediyorum.")
        return True

    def _arka_vazgec(self, neden):
        if self.tik_modu == "arka":
            self.tik_modu = "geri"
            self.log(f"Arka planda tıklama oyunda çalışmadı ({neden}). "
                     "Gerçek tıklamaya geçtim, fare her tıklamadan sonra eski yerine dönüyor.")

    def durdur(self):
        self.dur_istegi.set()

    def _bekle(self, ms):
        bitis = time.time() + ms / 1000.0
        while time.time() < bitis:
            if self.dur_istegi.is_set():
                return False
            time.sleep(0.01)
        return True

    def _yeni_efsunu_bekle(self, alan, once_img, en_az_ms, en_cok_ms=2000):
        """Tıklamadan sonra efsun penceresi değişip durulana kadar bekler.
        Böylece eski efsun ya da yarım çizilmiş pencere okunmaz, hiçbir atış atlanmaz."""
        if not self._bekle(max(0, int(en_az_ms))):
            return None
        once = once_img.tobytes()
        basla = time.time()
        img, _ = ekran_al(alan)
        while img.tobytes() == once and (time.time() - basla) * 1000 < en_cok_ms:
            if self.dur_istegi.is_set():
                return None
            time.sleep(0.01)
            img, _ = ekran_al(alan)
        if img.tobytes() == once:
            # Tıklama sonrası ekran hiç değişmedi. Arka plan tıklaması oyuna gitmiyor olabilir.
            if self.tik_modu == "arka" and self._arka_basarili == 0:
                self._arka_vazgec("tıklamadan sonra efsun değişmedi")
                self.kuyruk.put(("tik_modu", "geri"))
                self._deneme_tekrar = True
            return img
        if self.tik_modu == "arka":
            self._arka_basarili += 1
        # Değişti: görüntü en az 45 ms boyunca (art arda 3 yakalama) aynı kalana kadar
        # bekle (en fazla 500 ms). Oyun yeni efsunu birkaç karede çizebiliyor; tek
        # karelik bekleme eski/yarım yazıyı okutabiliyordu.
        durulma = time.time()
        ayni, ayni_bas = 0, time.time()
        while (time.time() - durulma) < 0.5:
            if self.dur_istegi.is_set():
                return None
            time.sleep(0.015)
            yeni, _ = ekran_al(alan)
            if yeni.tobytes() == img.tobytes():
                ayni += 1
                if ayni >= 2 and (time.time() - ayni_bas) >= 0.045:
                    return yeni
            else:
                ayni, ayni_bas = 0, time.time()
            img = yeni
        return img

    @staticmethod
    def _yakin_mi(efsunlar, satirlar, hedefler, sozluk):
        """Hedef efsun gelmiş ama değeri düşük okunmuş ya da adı bozuk okunmuş olabilir mi?
        Öyleyse başka okuma yöntemleriyle bir daha bakmaya değer."""
        for h in hedefler:
            var, d = hedef_degeri(h, efsunlar, sozluk)
            if var and d is not None and h.en_az > 0 and d < h.en_az:
                return True
            if not var:
                for ham in satirlar:
                    try:
                        if _isim_tutar(h.isim, ham):
                            return True
                    except Exception:
                        pass
        return False

    def _oyla(self, ocr, img, sozluk, hedefler, mod, ilk_efs, ilk_tamam):
        """Aynı görüntüyü farklı yöntemlerle okur. En az 2 yöntem hedefi görürse True.
        Tek bir yöntemin yanlış okuması ne botu boşuna durdurur ne de efsunu kaçırtır."""
        yontemler = []
        if getattr(ocr, "_rapid", None) is not None:
            yontemler = [("satır satır", getattr(ocr, "_oku_hizli", None)),
                         ("tam sayfa x3", lambda i: ocr._oku_tek(i, 3)),
                         ("tam sayfa x4", lambda i: ocr._oku_tek(i, 4))]
        yontemler = [(ad, f) for ad, f in yontemler if f]
        oy = 1 if ilk_tamam else 0
        gorulen = [ilk_efs]
        tutan_efs = ilk_efs if ilk_tamam else None
        # 1) Ucuz yol: sadece hedefe benzeyen satırı farklı büyütmelerle yeniden oku
        yeniden = getattr(ocr, "satiri_yeniden_oku", None)
        if yeniden and getattr(ocr, "_son_seritler", None):
            def secici(metin):
                for h in hedefler:
                    if _isim_tutar(h.isim, metin) or hedef_degeri(h, efsunlari_cikar([metin], sozluk), sozluk)[0]:
                        return True
                return False
            tekrarlar = yeniden(secici)
            if tekrarlar:
                ilk_satirlar = [m for m, _ in ocr._son_seritler]
                ek_oy = 0
                for metin, okumalar in tekrarlar:
                    for ok in okumalar:
                        e = efsunlari_cikar([ok if m == metin else m for m in ilk_satirlar], sozluk)
                        gorulen.append(e)
                        if hedefleri_kontrol_et(e, hedefler, mod, sozluk)[0]:
                            ek_oy += 1
                            tutan_efs = tutan_efs or e
                toplam = oy + ek_oy
                if toplam >= 3:
                    return True, toplam, tutan_efs, gorulen
                okuma_sayisi = sum(len(o) for _m, o in tekrarlar)
                if toplam == 0 or (toplam == 1 and okuma_sayisi - ek_oy >= 3):
                    return False, toplam, tutan_efs, gorulen
                oy = toplam if toplam < 2 else 1  # 2 oy: tam sayfa okumayla bir kez daha bak
                if toplam == 2:
                    yontemler = [y for y in yontemler if y[0] == "tam sayfa x3"]
        # 2) Tam sayfa okumalar (hızlı okuma kullanılamıyorsa ya da oylar bölünmüşse)
        for i, (_ad, f) in enumerate(yontemler):
            if oy >= 2:
                break
            if oy + (len(yontemler) - i) < 2:
                break  # kalan yöntemlerle 2'ye ulaşılamaz
            try:
                e = efsunlari_cikar(f(img), sozluk)
            except Exception:
                continue
            gorulen.append(e)
            if hedefleri_kontrol_et(e, hedefler, mod, sozluk)[0]:
                oy += 1
                tutan_efs = tutan_efs or e
        return oy >= 2, oy, tutan_efs, gorulen

    @staticmethod
    def _hedef_ozeti(efsunlar, hedefler, sozluk):
        """Bildirim ekranı için sadece seçtiğin efsunları gösterir."""
        if not efsunlar:
            return "(okunamadı)"
        parcalar = []
        for h in hedefler:
            std, _ = sozluk.bul(h.isim)
            ad = sozluk.isimler.get(std, h.isim) if std else h.isim
            var, d = hedef_degeri(h, efsunlar, sozluk)
            if var and d is None:  # değeri olmayan efsun (ör. bağışıklık): varsa yeterli
                parcalar.append(f"{ad} var" + (" ✔" if h.en_az <= 0 else ""))
                continue
            if not var or d is None:
                parcalar.append(f"{ad} yok")
            else:
                tamam = h.en_az <= 0 or d >= h.en_az
                parcalar.append(f"{ad} {d}" + (" ✔" if tamam else f" < {h.en_az}"))
        return " | ".join(parcalar) + f"   ({len(efsunlar)} efsun okundu)"

    def adimlari_yap(self):
        a = self.ayar
        for adim in a["adimlar"]:
            if self.dur_istegi.is_set():
                return False
            if adim["tur"] == "tikla":
                mod = self.tik_modu
                if mod == "arka":
                    if not arka_tikla(adim["x"], adim["y"], sag=adim.get("sag", False)):
                        self._arka_vazgec("tıklanacak yerde oyun penceresi bulunamadı")
                        geri_donen_tikla(adim["x"], adim["y"], sag=adim.get("sag", False))
                elif mod == "geri":
                    geri_donen_tikla(adim["x"], adim["y"], sag=adim.get("sag", False))
                else:
                    tikla(adim["x"], adim["y"], sag=adim.get("sag", False))
            elif adim["tur"] == "tus":
                tusa_bas(adim["tus"])
            if not self._bekle(a["adim_arasi_ms"]):
                return False
        return True

    def run(self):
        a = self.ayar
        try:
            self.log("OCR motoru yükleniyor...")
            ocr = OcrMotoru(a["motor"], a["buyutme"], a.get("cift_okuma", True))
            self.log(f"OCR motoru hazır: {ocr.ad}")
        except Exception as hata:
            self.log(f"HATA: OCR başlatılamadı: {hata}")
            self.kuyruk.put(("bitti", None))
            return
        sozluk = EfsunSozlugu([h["isim"] for h in a["hedefler"]])
        hedefler = [Hedef(h["isim"], h["en_az"]) for h in a["hedefler"]]
        pencereleri_sifirla()
        self._pencereyi_bul(ilk=True)
        alan = tuple(a["alan"])
        import efsun_okuyucu as _eo
        if not hasattr(_eo.OcrMotoru, "dogrulama_oku"):
            self.log("UYARI: efsun_okuyucu.py eski sürüm. Klasördeki iki .py dosyasını da yenileriyle değiştir.")
        if self.tik_modu == "arka":
            self.log("Tıklama: arka planda (deneysel). Oyun doğru uygulamazsa kendiliğinden gerçek tıklamaya geçer.")
        onceki, ayni_sayisi, bos_sayisi = None, 0, 0
        deneme = 0
        try:
            while not self.dur_istegi.is_set():
                if a["maks_deneme"] > 0 and deneme >= a["maks_deneme"]:
                    self.log(f"Deneme sınırına ulaşıldı ({a['maks_deneme']}). Durdu.")
                    bip(False)
                    break
                deneme += 1
                once_img, _ = ekran_al(alan)  # tıklamadan önceki görüntü
                if not self.adimlari_yap():
                    break
                if a.get("ustune_gel"):
                    fare_tasi(*a["ustune_gel"])
                # Bot ne kadar hızlı olursa olsun her yeni efsunu okumak için:
                # ekran değişene ve yazı durulana kadar bekle, sonra oku.
                img = self._yeni_efsunu_bekle(alan, once_img, a["okuma_gecikmesi_ms"])
                if img is None:
                    break
                if getattr(self, "_deneme_tekrar", False):  # tıklama şekli değişti: bu atışı yeniden yap
                    self._deneme_tekrar = False
                    deneme -= 1
                    continue
                satirlar = ocr.oku(img)
                efsunlar = efsunlari_cikar(satirlar, sozluk)
                for _tekrar in range(3):  # pencere o an yenileniyorsa biraz bekleyip tekrar oku
                    if efsunlar or self.dur_istegi.is_set():
                        break
                    time.sleep(0.03)
                    img, _ = ekran_al(alan)
                    satirlar = ocr.oku(img)
                    efsunlar = efsunlari_cikar(satirlar, sozluk)
                ozet = ", ".join(f"{g} {d if d is not None else '?'}" for _s, g, d, _h in efsunlar) or "(okunamadı)"
                self.kuyruk.put(("deneme", deneme))
                tamam, _k = hedefleri_kontrol_et(efsunlar, hedefler, a["mod"], sozluk)
                not_ = ""
                ilk_tamam = tamam
                if tamam or self._yakin_mi(efsunlar, satirlar, hedefler, sozluk):
                    # Aynı görüntüyü farklı yöntemlerle de oku: en az ikisi hedefi görmeli.
                    tamam, oy, tutan_efs, gorulen = self._oyla(ocr, img, sozluk, hedefler, a["mod"],
                                                               efsunlar, ilk_tamam)
                    if tamam:
                        # Pencere o an hâlâ değişiyorsa emin olmak için biraz sonra bir daha bak
                        self._bekle(80)
                        img2, _ = ekran_al(alan)
                        if img2.tobytes() != img.tobytes():
                            e2 = efsunlari_cikar(ocr.oku(img2), sozluk)
                            t2, _ = hedefleri_kontrol_et(e2, hedefler, a["mod"], sozluk)
                            if not t2:
                                t2, _o, _t, _g = self._oyla(ocr, img2, sozluk, hedefler, a["mod"], e2, False)
                            if not t2:
                                tamam = False
                                not_ = "   [pencere değişiyordu, tekrar bakıldı]"
                                efsunlar = e2
                        if tamam:
                            efsunlar = tutan_efs or efsunlar
                            if not ilk_tamam:
                                not_ = "   [ilk okuma düşük görmüştü, diğer okumalar doğruladı]"
                    if not tamam:
                        # Kayda hedefi görmeyen okumayı yaz (çoğunluk o)
                        for e in gorulen[1:] + gorulen[:1]:
                            if not hedefleri_kontrol_et(e, hedefler, a["mod"], sozluk)[0]:
                                efsunlar = e
                                break
                    if not tamam and oy == 1:
                        # Bir yöntem gördü, diğerleri görmedi: durmuyoruz ama resmi saklıyoruz
                        not_ = "   [bir okuma hedefi gördü, diğerleri görmedi, devam]"
                        try:
                            klas = os.path.join(uygulama_klasoru(), "teyit")
                            os.makedirs(klas, exist_ok=True)
                            eskiler = sorted(os.listdir(klas))
                            for eski in eskiler[:-40]:
                                os.remove(os.path.join(klas, eski))
                            img.save(os.path.join(klas, f"deneme{deneme:05d}.png"))
                        except Exception:
                            pass
                self.log(f"#{deneme}: {self._hedef_ozeti(efsunlar, hedefler, sozluk)}{not_}")
                if tamam:
                    img.save(os.path.join(uygulama_klasoru(), "bulunan_efsun.png"))
                    self.log(f"BULUNDU! {deneme}. denemede istediğin efsun geldi. Bot durdu.")
                    bip(True)
                    self.kuyruk.put(("bulundu", ozet))
                    break
                # Güvenlik: efsun hiç değişmiyorsa ya da hiç okunamıyorsa dur
                if not efsunlar and self.tik_modu == "arka":
                    # Arka plan tıklaması bu oyunda kayıyor (oyun gerçek farenin yerine tıklıyor):
                    # efsun penceresi kayboldu. Kalıcı olarak gerçek tıklamaya geç.
                    self._arka_vazgec("oyun tıklamayı farenin durduğu yere uyguladı, efsun penceresi kayboldu")
                    self.kuyruk.put(("tik_modu", "geri"))
                    self.log("Efsun penceresi kapandıysa tekrar aç, bot bekliyor...")
                if not efsunlar and self._pencereyi_bul():
                    # Pencere taşınmış: yeni yerden oku, bu atışı sayma
                    alan = tuple(a["alan"])
                    ocr.satir_yerlerini_sifirla()
                    deneme -= 1
                    continue
                if not efsunlar:
                    bos_sayisi += 1
                    if bos_sayisi >= a["bos_sinir"]:
                        self.log("Üst üste hiçbir efsun okunamadı. Okuma alanını ya da 'Alanı oku' testini kontrol et. Durdu.")
                        bip(False)
                        break
                else:
                    bos_sayisi = 0
                if ozet == onceki and efsunlar:
                    ayni_sayisi += 1
                    if ayni_sayisi >= a["ayni_sinir"]:
                        self.log("Efsun üst üste değişmedi (efsun nesnesi bitmiş ya da tıklama oyuna gitmiyor olabilir). Durdu.")
                        bip(False)
                        break
                else:
                    ayni_sayisi = 0
                onceki = ozet
        except Exception as hata:
            self.log(f"HATA: {hata}")
        self.kuyruk.put(("bitti", None))


# ---------------------------------------------------------------------------
# Arayüz
# ---------------------------------------------------------------------------
TIK_MODLARI = {
    "arka": "Arka planda (deneysel, her oyunda çalışmaz)",
    "geri": "Gerçek tıklama, fare geri dönsün",
    "gercek": "Gerçek tıklama",
}

VARSAYILAN = {
    "alan": None, "adimlar": [], "ustune_gel": None, "hedefler": [], "mod": "hepsi",
    "okuma_gecikmesi_ms": 400, "adim_arasi_ms": 150, "maks_deneme": 500,
    "motor": "rapid", "buyutme": 3, "cift_okuma": True, "ayni_sinir": 6, "bos_sinir": 5, "tik_modu": "gercek",
}


class Uygulama:
    def __init__(self, kok):
        self.kok = kok
        kok.title("Efsun Botu  -  F9: Başlat/Durdur   F10: Acil dur")
        kok.geometry("880x760")
        kok.minsize(640, 420)
        self.ayar = dict(VARSAYILAN)
        self.ayar.update(self._yukle())
        if self.ayar.get("pencere"):
            try:
                kok.geometry(self.ayar["pencere"])
            except tk.TclError:
                pass
        self.kuyruk = queue.Queue()
        self.bot = None
        self._arayuz()
        self._ayarlari_goster()
        self.kok.after(100, self._kuyruk_isle)
        threading.Thread(target=self._kisayol_dinle, daemon=True).start()
        kok.protocol("WM_DELETE_WINDOW", self._kapat)

    # ----- dosya -----
    def _yukle(self):
        try:
            with open(AYAR_DOSYASI, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    # ----- tuş makrosu -----
    def _makro_ayar(self):
        m = self.ayar.get("makro")
        if not m:
            m = json.loads(json.dumps(MAKRO_VARSAYILAN)); self.ayar["makro"] = m
        if not m.get("aralik_v6"):
            # Eski varsayılan 100 ms'de 6 tuş 1 saniyeden kısa sürede basılıyor, oyunda hepsi
            # aynı anda basılmış gibi oluyordu. Değiştirilmemiş eski değeri yeni varsayılana çek.
            if int(m.get("aralik_ms") or MAKRO_ESKI_ARALIK) <= MAKRO_ESKI_ARALIK:
                m["aralik_ms"] = MAKRO_VARSAYILAN["aralik_ms"]
            m["aralik_v6"] = True
        return m

    def _makro_penceresi(self):
        if getattr(self, "makro_pen", None) and self.makro_pen.winfo_exists():
            self.makro_pen.lift(); return
        m = self._makro_ayar()
        pen = tk.Toplevel(self.kok); pen.title("Tuş makrosu  -  F5: Başlat/Durdur"); pen.resizable(False, False)
        self.makro_pen = pen
        p = dict(padx=6, pady=3)
        ttk.Label(pen, text="Açık olanlar çalışır. Kutuyu kaldırarak tek tek kapatabilirsin.").grid(
            row=0, column=0, columnspan=4, sticky="w", **p)
        self.mk_tut_acik = tk.BooleanVar(value=m["tut"].get("acik", True))
        self.mk_tut_tus = tk.StringVar(value=m["tut"].get("tus", "space"))
        ttk.Checkbutton(pen, text="Basılı tut:", variable=self.mk_tut_acik).grid(row=1, column=0, sticky="w", **p)
        ttk.Entry(pen, textvariable=self.mk_tut_tus, width=8).grid(row=1, column=1, sticky="w", **p)
        ttk.Label(pen, text="(bitene ya da durdurana kadar)").grid(row=1, column=2, columnspan=2, sticky="w", **p)
        ttk.Separator(pen).grid(row=2, column=0, columnspan=4, sticky="ew", pady=4)
        ttk.Label(pen, text="Aç").grid(row=3, column=0, sticky="w", **p)
        ttk.Label(pen, text="Tuş").grid(row=3, column=1, sticky="w", **p)
        ttk.Label(pen, text="Kaç kez").grid(row=3, column=2, sticky="w", **p)
        self.mk_satirlar = []
        for i, t in enumerate(m["tuslar"]):
            a = tk.BooleanVar(value=t.get("acik", True)); k = tk.StringVar(value=t.get("tus", ""))
            n = tk.StringVar(value=str(t.get("adet", 200)))
            ttk.Checkbutton(pen, variable=a).grid(row=4 + i, column=0, sticky="w", **p)
            ttk.Entry(pen, textvariable=k, width=8).grid(row=4 + i, column=1, sticky="w", **p)
            ttk.Entry(pen, textvariable=n, width=8).grid(row=4 + i, column=2, sticky="w", **p)
            self.mk_satirlar.append((a, k, n))
        r = 4 + len(m["tuslar"])
        ttk.Label(pen, text="Her basış arası (ms):").grid(row=r, column=0, columnspan=2, sticky="w", **p)
        self.mk_aralik = tk.StringVar(value=str(m.get("aralik_ms", MAKRO_VARSAYILAN["aralik_ms"])))
        ttk.Entry(pen, textvariable=self.mk_aralik, width=8).grid(row=r, column=2, sticky="w", **p)
        self.mk_btn = ttk.Button(pen, text="BAŞLAT (F5)", command=self._makro_baslat_durdur)
        self.mk_btn.grid(row=r + 1, column=0, columnspan=2, sticky="w", **p)
        self.mk_durum = ttk.Label(pen, text="Hazır")
        self.mk_durum.grid(row=r + 1, column=2, columnspan=2, sticky="w", **p)
        if getattr(self, "makro", None) and self.makro.is_alive():
            self.mk_btn.config(text="DURDUR (F5)")
        pen.protocol("WM_DELETE_WINDOW", lambda: (self._makro_formdan_oku(), self._kaydet(), pen.destroy()))

    def _makro_formdan_oku(self):
        m = self._makro_ayar()
        if not (getattr(self, "makro_pen", None) and self.makro_pen.winfo_exists()):
            return m
        m["tut"] = {"tus": self.mk_tut_tus.get().strip().lower() or "space", "acik": bool(self.mk_tut_acik.get())}
        tuslar = []
        for a, k, n in self.mk_satirlar:
            try:
                adet = max(0, int(n.get()))
            except ValueError:
                adet = 0
            tuslar.append({"tus": k.get().strip().lower(), "adet": adet, "acik": bool(a.get())})
        m["tuslar"] = tuslar
        try:
            m["aralik_ms"] = max(MAKRO_EN_AZ_ARALIK, int(self.mk_aralik.get()))
        except ValueError:
            m["aralik_ms"] = MAKRO_VARSAYILAN["aralik_ms"]
        m["aralik_v6"] = True
        return m

    def _makro_baslat_durdur(self):
        if getattr(self, "makro", None) and self.makro.is_alive():
            self.makro.durdur(); return
        m = self._makro_formdan_oku()
        hatali = [t["tus"] for t in m["tuslar"] if t["acik"] and t["tus"] and vk_bul(t["tus"]) is None]
        if m["tut"]["acik"] and vk_bul(m["tut"]["tus"]) is None:
            hatali.append(m["tut"]["tus"])
        if hatali:
            messagebox.showwarning("Bilinmeyen tuş", "Şu tuşlar tanınmadı: " + ", ".join(hatali)); return
        self._kaydet()
        self.makro = MakroBot(json.loads(json.dumps(m)), self.kuyruk)
        self.makro.start()
        if getattr(self, "makro_pen", None) and self.makro_pen.winfo_exists():
            self.mk_btn.config(text="DURDUR (F5)"); self.mk_durum.config(text="Çalışıyor...")
        self._log("[Makro] Başladı. Oyun penceresine tıkla ki tuşlar oyuna gitsin. Durdurmak için F5 ya da F10.")

    def _sifirla(self, sor=True):
        if self.bot and self.bot.is_alive():
            messagebox.showinfo("Bot çalışıyor", "Önce botu durdur (F9)."); return
        if sor and not messagebox.askyesno("Ayarları sıfırla",
                "Okuma alanı, tıklamalar, istediğin efsunlar ve diğer ayarlar silinip baştan başlanacak. Emin misin?"):
            return
        sakla = {k: self.ayar.get(k) for k in ("pencere", "bolme_y") if self.ayar.get(k)}
        self.ayar = json.loads(json.dumps(VARSAYILAN))
        self.ayar.update(sakla)
        self._ayarlari_goster(); self._kaydet()
        self._log("Ayarlar sıfırlandı. Sırayla: 1) Alanı seç  2) + Tıklama ekle ile Değiştir tuşunu seç  3) Efsun ekle.")

    def _bolme_yukle(self):
        try:
            y = int(self.ayar.get("bolme_y") or 0)
            if y > 0:
                self.bolme.sash_place(0, 0, y)
        except (tk.TclError, ValueError, TypeError):
            pass

    def _kaydet(self):
        self._formdan_oku()
        try:
            self._makro_formdan_oku()
        except (tk.TclError, AttributeError):
            pass
        try:
            self.ayar["bolme_y"] = int(self.bolme.sash_coord(0)[1])
            self.ayar["pencere"] = self.kok.geometry()
        except (tk.TclError, AttributeError, IndexError):
            pass
        try:
            with open(AYAR_DOSYASI, "w", encoding="utf-8") as f:
                json.dump(self.ayar, f, ensure_ascii=False, indent=2)
        except Exception as h:
            self._log(f"Ayarlar kaydedilemedi: {h}")

    # ----- arayüz -----
    def _arayuz(self):
        p = dict(padx=6, pady=3)
        ana = ttk.Frame(self.kok, padding=8)
        ana.pack(fill="both", expand=True)
        # Üst (ayarlar) ve alt (bildirim) kısım arasında sürüklenebilir ayırıcı
        self.bolme = tk.PanedWindow(ana, orient="vertical", sashwidth=8, sashrelief="raised",
                                    showhandle=False, opaqueresize=True)
        self.bolme.pack(fill="both", expand=True)
        ust = ttk.Frame(self.bolme)
        alt_bolum = ttk.Frame(self.bolme)
        self.bolme.add(ust, minsize=120, stretch="never")
        self.bolme.add(alt_bolum, minsize=120, stretch="always")

        # 1) Okuma alanı
        c1 = ttk.LabelFrame(ust, text="1) Efsunların göründüğü alan")
        c1.pack(fill="x", **p)
        self.alan_etiket = ttk.Label(c1, text="Seçilmedi")
        self.alan_etiket.pack(side="left", **p)
        ttk.Button(c1, text="Alanı seç", command=self._alan_sec).pack(side="right", **p)
        ttk.Button(c1, text="Alanı oku (test)", command=self._test_oku).pack(side="right", **p)

        # 2) Adımlar
        c2 = ttk.LabelFrame(ust, text="2) Her denemede yapılacaklar (sırayla)")
        c2.pack(fill="x", **p)
        self.adim_liste = tk.Listbox(c2, height=4)
        self.adim_liste.pack(side="left", fill="x", expand=True, **p)
        b2 = ttk.Frame(c2); b2.pack(side="right")
        ttk.Button(b2, text="+ Tıklama ekle", command=lambda: self._tiklama_ekle(False)).pack(fill="x", pady=1)
        ttk.Button(b2, text="+ Sağ tık ekle", command=lambda: self._tiklama_ekle(True)).pack(fill="x", pady=1)
        ttk.Button(b2, text="+ Tuş ekle", command=self._tus_ekle).pack(fill="x", pady=1)
        ttk.Button(b2, text="Seçileni sil", command=self._adim_sil).pack(fill="x", pady=1)

        c2b = ttk.Frame(ust); c2b.pack(fill="x", **p)
        self.ustune_etiket = ttk.Label(c2b, text="Okumadan önce fare: (yok)")
        self.ustune_etiket.pack(side="left", **p)
        ttk.Button(c2b, text="Kaldır", command=self._ustune_kaldir).pack(side="right", **p)
        ttk.Button(c2b, text="Eşyanın üstünü seç", command=self._ustune_sec).pack(side="right", **p)

        # 3) Hedefler
        c3 = ttk.LabelFrame(ust, text="3) İstediğin efsunlar")
        c3.pack(fill="x", **p)
        satir = ttk.Frame(c3); satir.pack(fill="x")
        ttk.Label(satir, text="Efsun:").pack(side="left", **p)
        self.hedef_isim = ttk.Combobox(satir, values=sorted(BILINEN_EFSUNLAR), width=34)
        self.hedef_isim.pack(side="left", **p)
        # Yazdıkça listeyi süz: 'ortalama' yazınca Ortalama Zarar vb. çıksın
        self.hedef_isim.bind("<KeyRelease>", self._efsun_suz)
        self.hedef_isim.bind("<Return>", self._efsun_enter)
        self.hedef_isim.bind("<Escape>", lambda e: self._oneri_gizle())
        self.hedef_isim.bind("<FocusOut>", lambda e: self.kok.after(200, self._oneri_odak_kontrol))
        self.hedef_isim.bind("<<ComboboxSelected>>", lambda e: self._oneri_gizle())
        # Yazarken altında açılan öneri listesi (arama kutusu gibi)
        self.oneri = tk.Listbox(self.kok, height=8, activestyle="dotbox", exportselection=False)
        self.oneri.bind("<ButtonRelease-1>", self._oneri_sec)
        self.oneri.bind("<Return>", self._oneri_sec)
        self.oneri.bind("<Escape>", lambda e: (self._oneri_gizle(), self.hedef_isim.focus_set()))
        self.oneri.bind("<FocusOut>", lambda e: self.kok.after(200, self._oneri_odak_kontrol))
        self._oneri_acik = False
        ttk.Label(satir, text="En az:").pack(side="left", **p)
        self.hedef_deger = ttk.Spinbox(satir, from_=0, to=100000, width=8)
        self.hedef_deger.set(0)
        self.hedef_deger.pack(side="left", **p)
        self.hedef_deger.bind("<Return>", lambda e: self._hedef_ekle())
        ttk.Button(satir, text="Ekle", command=self._hedef_ekle).pack(side="left", **p)
        ttk.Button(satir, text="Seçileni sil", command=self._hedef_sil).pack(side="left", **p)
        self.hedef_liste = tk.Listbox(c3, height=4)
        self.hedef_liste.pack(fill="x", **p)
        modsatir = ttk.Frame(c3); modsatir.pack(fill="x")
        self.mod_var = tk.StringVar(value="hepsi")
        ttk.Radiobutton(modsatir, text="Hepsi aynı anda gelsin", variable=self.mod_var, value="hepsi").pack(side="left", **p)
        ttk.Radiobutton(modsatir, text="Biri gelse yeter", variable=self.mod_var, value="herhangi").pack(side="left", **p)

        # 4) Ayarlar
        c4 = ttk.LabelFrame(ust, text="4) Ayarlar")
        c4.pack(fill="x", **p)
        self.v_okuma = tk.StringVar(); self.v_adim = tk.StringVar(); self.v_maks = tk.StringVar()
        self.v_motor = tk.StringVar(); self.v_buyut = tk.StringVar()
        izgara = [("Okuma beklemesi (ms):", self.v_okuma), ("Adımlar arası (ms):", self.v_adim),
                  ("En fazla deneme (0=sınırsız):", self.v_maks)]
        for i, (et, var) in enumerate(izgara):
            ttk.Label(c4, text=et).grid(row=0, column=i * 2, sticky="e", **p)
            ttk.Entry(c4, textvariable=var, width=7).grid(row=0, column=i * 2 + 1, sticky="w", **p)
        ttk.Label(c4, text="Okuma motoru:").grid(row=1, column=0, sticky="e", **p)
        ttk.Combobox(c4, textvariable=self.v_motor, values=["rapid", "tesseract"],
                     width=10, state="readonly").grid(row=1, column=1, sticky="w", **p)
        ttk.Label(c4, text="Büyütme (2-4):").grid(row=1, column=2, sticky="e", **p)
        ttk.Entry(c4, textvariable=self.v_buyut, width=7).grid(row=1, column=3, sticky="w", **p)
        self.v_cift = tk.BooleanVar(value=True)
        ttk.Checkbutton(c4, text="Çift okuma (daha az kaçırır, biraz yavaş)", variable=self.v_cift).grid(
            row=2, column=0, columnspan=4, sticky="w", **p)
        ttk.Label(c4, text="Tıklama şekli:").grid(row=3, column=0, sticky="e", **p)
        self.v_tik = tk.StringVar()
        ttk.Combobox(c4, textvariable=self.v_tik, values=list(TIK_MODLARI.values()), state="readonly",
                     width=32).grid(row=3, column=1, columnspan=3, sticky="w", **p)

        # Başlat / durum
        alt = ttk.Frame(alt_bolum); alt.pack(fill="x", **p)
        self.baslat_btn = ttk.Button(alt, text="BAŞLAT (F9)", command=self._baslat_durdur)
        self.baslat_btn.pack(side="left", **p)
        ttk.Button(alt, text="Ayarları kaydet", command=lambda: (self._kaydet(), self._log("Ayarlar kaydedildi."))).pack(side="left", **p)
        ttk.Button(alt, text="Ayarları sıfırla", command=self._sifirla).pack(side="left", **p)
        ttk.Button(alt, text="Tuş makrosu (F5)", command=self._makro_penceresi).pack(side="left", **p)
        self.durum = ttk.Label(alt, text="Hazır", font=("Segoe UI", 10, "bold"))
        self.durum.pack(side="right", **p)

        log_cerceve = ttk.Frame(alt_bolum); log_cerceve.pack(fill="both", expand=True, **p)
        kaydir = ttk.Scrollbar(log_cerceve, orient="vertical")
        self.log_kutu = tk.Text(log_cerceve, height=6, state="disabled", wrap="word",
                                yscrollcommand=kaydir.set)
        kaydir.config(command=self.log_kutu.yview)
        kaydir.pack(side="right", fill="y")
        self.log_kutu.pack(side="left", fill="both", expand=True)
        # Ayırıcının yerini hatırla
        self.kok.after(300, self._bolme_yukle)

    def _ayarlari_goster(self):
        a = self.ayar
        self._alan_goster()
        self._adimlari_goster()
        self._ustune_goster()
        self._hedefleri_goster()
        self.mod_var.set(a["mod"])
        self.v_okuma.set(str(a["okuma_gecikmesi_ms"]))
        self.v_adim.set(str(a["adim_arasi_ms"]))
        self.v_maks.set(str(a["maks_deneme"]))
        self.v_motor.set(a["motor"])
        self.v_buyut.set(str(a["buyutme"]))
        self.v_cift.set(bool(a.get("cift_okuma", True)))
        self.v_tik.set(TIK_MODLARI.get(a.get("tik_modu", "arka"), TIK_MODLARI["arka"]))

    def _formdan_oku(self):
        a = self.ayar
        def sayi(var, vars_):
            try:
                return max(0, int(var.get()))
            except ValueError:
                return vars_
        a["mod"] = self.mod_var.get()
        a["okuma_gecikmesi_ms"] = sayi(self.v_okuma, 400)
        a["adim_arasi_ms"] = sayi(self.v_adim, 150)
        a["maks_deneme"] = sayi(self.v_maks, 500)
        a["motor"] = self.v_motor.get() or "rapid"
        a["buyutme"] = min(4, max(1, sayi(self.v_buyut, 3)))
        a["cift_okuma"] = bool(self.v_cift.get())
        a["tik_modu"] = next((k for k, v in TIK_MODLARI.items() if v == self.v_tik.get()), "arka")

    def _log(self, mesaj):
        self.log_kutu.configure(state="normal")
        self.log_kutu.insert("end", time.strftime("%H:%M:%S ") + mesaj + "\n")
        satir_sayisi = int(self.log_kutu.index("end-1c").split(".")[0])
        if satir_sayisi > 500:
            self.log_kutu.delete("1.0", f"{satir_sayisi - 500}.0")
        self.log_kutu.see("end")
        self.log_kutu.configure(state="disabled")

    # ----- seçimler -----
    def _gizle_ve(self, is_):
        self.kok.withdraw()
        self.kok.after(350, is_)

    def _geri_goster(self):
        self.kok.deiconify()
        self.kok.lift()

    def _alan_sec(self):
        def bitti(alan):
            self.ayar["alan"] = list(alan)
            self._alan_goster(); self._kaydet(); self._geri_goster()
        def ac():
            s = EkranSecici(self.kok, "alan", bitti, "Efsun yazılarının olduğu alanı fareyle sürükleyerek seç")
            s.pen.bind("<Destroy>", lambda e: self._geri_goster() if e.widget is s.pen else None)
        self._gizle_ve(ac)

    def _tiklama_ekle(self, sag):
        def bitti(nokta):
            ilk = not any(a.get("tur") == "tikla" for a in self.ayar["adimlar"])
            self.ayar["adimlar"].append({"tur": "tikla", "x": nokta[0], "y": nokta[1], "sag": sag})
            if ilk:  # Değiştir tuşunun resmini sakla: pencere taşınınca yerini bununla buluruz
                def sakla():
                    try:
                        self.ayar["sablon"] = sablon_al(*nokta); self._kaydet()
                    except Exception as h:
                        self._log(f"Tuşun resmi alınamadı: {h}")
                self.kok.after(300, sakla)
            self._adimlari_goster(); self._kaydet(); self._geri_goster()
        def ac():
            s = EkranSecici(self.kok, "nokta", bitti, "Oyunda tıklanacak yere (ör. Değiştir tuşu) bir kez tıkla")
            s.pen.bind("<Destroy>", lambda e: self._geri_goster() if e.widget is s.pen else None)
        self._gizle_ve(ac)

    def _ustune_sec(self):
        def bitti(nokta):
            self.ayar["ustune_gel"] = list(nokta)
            self._ustune_goster(); self._kaydet(); self._geri_goster()
        def ac():
            s = EkranSecici(self.kok, "nokta", bitti, "Efsun yazısının çıkması için farenin duracağı yere (eşyanın üstü) tıkla")
            s.pen.bind("<Destroy>", lambda e: self._geri_goster() if e.widget is s.pen else None)
        self._gizle_ve(ac)

    def _ustune_kaldir(self):
        self.ayar["ustune_gel"] = None
        self._ustune_goster(); self._kaydet()

    def _tus_ekle(self):
        pen = tk.Toplevel(self.kok); pen.title("Tuş ekle"); pen.transient(self.kok); pen.grab_set()
        ttk.Label(pen, text="Basılacak tuş (ör. F5, e, 1, space, enter):").pack(padx=10, pady=6)
        g = ttk.Entry(pen, width=12); g.pack(padx=10); g.focus_set()
        def tamam():
            t = g.get().strip()
            if vk_bul(t) is None:
                messagebox.showerror("Tuş", f"'{t}' tanınmadı.", parent=pen); return
            self.ayar["adimlar"].append({"tur": "tus", "tus": t})
            self._adimlari_goster(); self._kaydet(); pen.destroy()
        ttk.Button(pen, text="Ekle", command=tamam).pack(pady=8)
        pen.bind("<Return>", lambda e: tamam())

    def _sablonu_tazele(self):
        if not any(a.get("tur") == "tikla" for a in self.ayar["adimlar"]):
            self.ayar.pop("sablon", None)

    def _adim_sil(self):
        s = self.adim_liste.curselection()
        if s:
            del self.ayar["adimlar"][s[0]]
            self._sablonu_tazele()
            self._adimlari_goster(); self._kaydet()

    def _efsun_eslesenler(self, yazi):
        y = sadelestir(yazi)
        tum = sorted(BILINEN_EFSUNLAR)
        if not y:
            return tum
        bas = [e for e in tum if sadelestir(e).startswith(y)]
        ic = [e for e in tum if y in sadelestir(e) and e not in bas]
        takma = []
        for k, liste in TAKMA_ADLAR.items():
            if k.startswith(y) or y.startswith(k):
                takma += [e for e in liste if e in tum and e not in bas and e not in ic and e not in takma]
        return sorted(bas, key=len) + takma + sorted(ic, key=len)

    def _efsun_suz(self, olay=None):
        if olay is not None:
            if olay.keysym == "Down" and self._oneri_acik:
                self.oneri.focus_set()
                self.oneri.selection_clear(0, "end"); self.oneri.selection_set(0); self.oneri.activate(0)
                return
            if olay.keysym in ("Up", "Return", "Escape", "Tab", "Shift_L", "Shift_R",
                               "Control_L", "Control_R", "Alt_L", "Alt_R"):
                return
        yazi = self.hedef_isim.get()
        if not yazi.strip():
            self._oneri_gizle(); return
        eslesen = self._efsun_eslesenler(yazi)
        if not eslesen or (len(eslesen) == 1 and eslesen[0] == yazi):
            self._oneri_gizle(); return
        self.oneri.delete(0, "end")
        for e in eslesen[:12]:
            self.oneri.insert("end", e)
        self.oneri.config(height=min(8, len(eslesen)))
        self.kok.update_idletasks()
        x = self.hedef_isim.winfo_rootx() - self.kok.winfo_rootx()
        y = self.hedef_isim.winfo_rooty() - self.kok.winfo_rooty() + self.hedef_isim.winfo_height()
        self.oneri.place(x=x, y=y, width=self.hedef_isim.winfo_width())
        self.oneri.lift()
        self._oneri_acik = True

    def _oneri_gizle(self):
        if self._oneri_acik:
            self.oneri.place_forget()
            self._oneri_acik = False

    def _oneri_odak_kontrol(self):
        try:
            odak = self.kok.focus_get()
        except (KeyError, tk.TclError):
            odak = None
        if odak not in (self.oneri, self.hedef_isim):
            self._oneri_gizle()

    def _oneri_sec(self, olay=None):
        sec = self.oneri.curselection()
        if not sec:
            return
        self.hedef_isim.set(self.oneri.get(sec[0]))
        self._oneri_gizle()
        self.hedef_deger.focus_set()
        self.hedef_deger.selection_range(0, "end")

    def _efsun_enter(self, olay=None):
        yazi = self.hedef_isim.get().strip()
        if self._oneri_acik and yazi not in BILINEN_EFSUNLAR:
            self.oneri.selection_clear(0, "end"); self.oneri.selection_set(0)
            self._oneri_sec()
            return
        self._hedef_ekle()

    def _hedef_ekle(self):
        isim = self.hedef_isim.get().strip()
        if not isim:
            return
        # Yazılanı listedeki tam efsun adına çevir ('ortalama' -> 'Ortalama Zarar')
        if isim not in BILINEN_EFSUNLAR:
            eslesen = self._efsun_eslesenler(isim)
            if eslesen:
                isim = eslesen[0]
            else:
                pass  # listede yok: oyunda yazdığı gibi aranır (sunucuya özel efsun)
        self.hedef_isim.set(isim)
        self._oneri_gizle()
        try:
            en_az = int(self.hedef_deger.get() or 0)
        except ValueError:
            en_az = 0
        for h in self.ayar["hedefler"]:
            if h["isim"] == isim:  # aynı efsun zaten varsa çift eklemek yerine değerini güncelle
                h["en_az"] = en_az
                break
        else:
            self.ayar["hedefler"].append({"isim": isim, "en_az": en_az})
        self._hedefleri_goster(); self._kaydet()

    def _hedef_sil(self):
        s = self.hedef_liste.curselection()
        if s:
            del self.ayar["hedefler"][s[0]]
            self._hedefleri_goster(); self._kaydet()

    # ----- gösterim -----
    def _alan_goster(self):
        a = self.ayar["alan"]
        self.alan_etiket.config(text=f"x={a[0]} y={a[1]}  {a[2]}x{a[3]} piksel" if a else "Seçilmedi")

    def _adimlari_goster(self):
        self.adim_liste.delete(0, "end")
        for i, ad in enumerate(self.ayar["adimlar"], 1):
            if ad["tur"] == "tikla":
                t = f"{i}. {'Sağ tık' if ad.get('sag') else 'Tıkla'}  ({ad['x']}, {ad['y']})"
            else:
                t = f"{i}. Tuşa bas: {ad['tus']}"
            self.adim_liste.insert("end", t)

    def _ustune_goster(self):
        u = self.ayar.get("ustune_gel")
        self.ustune_etiket.config(text=f"Okumadan önce fare şuraya gider: ({u[0]}, {u[1]})" if u
                                  else "Okumadan önce fare: (yok, efsunlar pencerede hep görünüyorsa gerekmez)")

    def _hedefleri_goster(self):
        self.hedef_liste.delete(0, "end")
        for h in self.ayar["hedefler"]:
            self.hedef_liste.insert("end", f"{h['isim']}" + (f"  (en az {h['en_az']})" if h["en_az"] else "  (değer fark etmez)"))

    # ----- test -----
    def _test_oku(self):
        self._formdan_oku()
        if not self.ayar["alan"]:
            messagebox.showinfo("Alan", "Önce efsunların göründüğü alanı seç."); return
        self._log("Alan okunuyor (ilk seferde motor yüklenirken birkaç saniye sürebilir)...")
        def is_():
            try:
                if self.ayar.get("ustune_gel"):
                    fare_tasi(*self.ayar["ustune_gel"]); time.sleep(0.3)
                img, _ = ekran_al(tuple(self.ayar["alan"]))
                img.save(os.path.join(uygulama_klasoru(), "son_okuma.png"))
                ocr = OcrMotoru(self.ayar["motor"], self.ayar["buyutme"], self.ayar.get("cift_okuma", True))
                satirlar = ocr.oku(img)
                sozluk = EfsunSozlugu([h["isim"] for h in self.ayar["hedefler"]])
                efs = efsunlari_cikar(satirlar, sozluk)
                self.kuyruk.put(("log", f"[{ocr.ad}] Okunan satırlar: " + (" | ".join(satirlar) or "(boş)")))
                self.kuyruk.put(("log", "Anlaşılan efsunlar: " + (", ".join(f"{g} = {d}" for _s, g, d, _h in efs) or "(yok)")))
                tamam, _ = hedefleri_kontrol_et(efs, [Hedef(h["isim"], h["en_az"]) for h in self.ayar["hedefler"]],
                                                self.ayar["mod"], sozluk)
                self.kuyruk.put(("log", "Hedef şu an karşılanıyor mu: " + ("EVET" if tamam else "hayır")))
                self.kuyruk.put(("log", "Okunan görüntü son_okuma.png olarak kaydedildi."))
            except Exception as h:
                self.kuyruk.put(("log", f"Test hatası: {h}"))
        threading.Thread(target=is_, daemon=True).start()

    # ----- başlat / durdur -----
    def _baslat_durdur(self):
        if self.bot and self.bot.is_alive():
            self.bot.durdur(); self._log("Durduruluyor..."); return
        self._formdan_oku(); self._kaydet()
        a = self.ayar
        eksik = []
        if not a["alan"]: eksik.append("okuma alanı")
        if not a["adimlar"]: eksik.append("en az bir tıklama/tuş adımı")
        if not a["hedefler"]: eksik.append("en az bir hedef efsun")
        if eksik:
            messagebox.showwarning("Eksik ayar", "Şunlar eksik: " + ", ".join(eksik)); return
        self.bot = Bot(json.loads(json.dumps(a)), self.kuyruk)
        self.bot.start()
        self.baslat_btn.config(text="DURDUR (F9)")
        self.durum.config(text="Çalışıyor...")
        self._log("Bot başladı. Durdurmak için F9 ya da F10.")

    def _kuyruk_isle(self):
        try:
            while True:
                tur, veri = self.kuyruk.get_nowait()
                if tur == "log":
                    self._log(veri)
                elif tur == "sablon":
                    self.ayar["sablon"] = veri; self._kaydet()
                elif tur == "kaydir":  # bot pencerenin yeni yerini buldu: ayarlara da uygula
                    ayari_kaydir(self.ayar, *veri)
                    self._alan_goster(); self._adimlari_goster(); self._ustune_goster(); self._kaydet()
                elif tur == "tik_modu":  # bot tıklama şeklini değiştirdi: ayara da yaz
                    self.ayar["tik_modu"] = veri
                    self.v_tik.set(TIK_MODLARI.get(veri, TIK_MODLARI["geri"]))
                    self._kaydet()
                elif tur == "deneme":
                    self.durum.config(text=f"Çalışıyor... deneme {veri}")
                elif tur == "bulundu":
                    self.durum.config(text="BULUNDU!")
                    self._geri_goster()
                elif tur == "bitti":
                    self.baslat_btn.config(text="BAŞLAT (F9)")
                    self._geri_goster()
                    if self.durum.cget("text") != "BULUNDU!":
                        self.durum.config(text="Durdu")
                elif tur == "makro_ilerleme":
                    if getattr(self, "makro_pen", None) and self.makro_pen.winfo_exists():
                        if len(veri) >= 5:
                            self.mk_durum.config(text=f"{veri[2].upper()}: {veri[3]}/{veri[4]}   (toplam {veri[0]}/{veri[1]})")
                        else:
                            self.mk_durum.config(text=f"{veri[0]}/{veri[1]} basıldı")
                elif tur == "makro_bitti":
                    if getattr(self, "makro_pen", None) and self.makro_pen.winfo_exists():
                        b, t, durdu = veri if isinstance(veri, tuple) else (veri, 0, False)
                        yazi = f"Durduruldu ({b}/{t})" if durdu else f"Bitti ({b}/{t})"
                        self.mk_btn.config(text="BAŞLAT (F5)"); self.mk_durum.config(text=yazi)
                elif tur == "kisayol":
                    if veri == "f9":
                        self._baslat_durdur()
                    elif veri == "f5":
                        self._makro_baslat_durdur()
                    elif veri == "f10":
                        if self.bot and self.bot.is_alive():
                            self.bot.durdur(); self._log("Acil durdurma (F10).")
                        if getattr(self, "makro", None) and self.makro.is_alive():
                            self.makro.durdur(); self._log("[Makro] Acil durdurma (F10).")
        except queue.Empty:
            pass
        self.kok.after(50, self._kuyruk_isle)

    def _kisayol_dinle(self):
        onceki = {0x74: False, 0x78: False, 0x79: False}  # F5, F9, F10
        while True:
            for vk, ad in ((0x74, "f5"), (0x78, "f9"), (0x79, "f10")):
                basili = tus_basili_mi(vk)
                if basili and not onceki[vk]:
                    self.kuyruk.put(("kisayol", ad))
                onceki[vk] = basili
            time.sleep(0.03)

    def _kapat(self):
        if self.bot and self.bot.is_alive():
            self.bot.durdur()
        if getattr(self, "makro", None) and self.makro.is_alive():
            self.makro.durdur(); self.makro.join(1.0)  # basılı tuşu bırakması için
        self._kaydet()
        self.kok.destroy()


def main():
    mesajlar = []
    surum = 0
    try:
        import guncelle
        guncelle.guncellemeyi_uygula(log=mesajlar.append)  # yeni sürüm varsa indirir ve yeniden başlatır
        surum = guncelle.yerel_surum().get("surum", 0)
    except Exception as h:
        mesajlar.append(f"Güncelleme kontrolünde hata: {h}")
    kok = tk.Tk()
    try:
        ttk.Style().theme_use("vista" if WINDOWS else "clam")
    except Exception:
        pass
    app = Uygulama(kok)
    if surum:
        kok.title(kok.title() + f"   (sürüm {surum})")
        mesajlar.append(f"Sürüm {surum}. Güncellemeler her açılışta otomatik kontrol ediliyor.")
    for m in mesajlar:
        app._log(m)
    kok.mainloop()


if __name__ == "__main__":
    main()
