"""
Otomatik güncelleme: bot açılırken GitHub'daki yeni sürümü kontrol eder,
varsa dosyaları indirip kendini yeniden başlatır. Ayarlar (ayarlar.json) ve
teyit resimleri olduğu gibi kalır.
"""
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

KAYNAK = "https://raw.githubusercontent.com/tunahanom45/efsun-botu/main/"
# Sadece bu dosyalar güncellenir (başka hiçbir dosyaya dokunulmaz)
IZINLI = {"efsun_botu.py", "efsun_okuyucu.py", "guncelle.py", "requirements.txt",
          "baslat.bat", "exe_yap.bat", "KURULUM.md", "surum.json"}


def _klasor():
    return os.path.dirname(os.path.abspath(__file__))


def _indir(ad, zaman=6):
    with urllib.request.urlopen(KAYNAK + ad, timeout=zaman) as y:
        return y.read()


def yerel_surum():
    try:
        with open(os.path.join(_klasor(), "surum.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"surum": 0, "dosyalar": {}}


def guncellemeyi_uygula(log=print, yeniden_baslat=True):
    """Yeni sürüm varsa indirir. Güncellendiyse True döner."""
    if getattr(sys, "frozen", False):
        return False  # .exe sürümü kendini güncelleyemez
    try:
        uzak = json.loads(_indir("surum.json").decode("utf-8"))
    except Exception as h:
        log(f"Güncelleme kontrol edilemedi ({h.__class__.__name__}). Bot mevcut sürümle açılıyor.")
        return False
    yerel = yerel_surum()
    if int(uzak.get("surum", 0)) <= int(yerel.get("surum", 0)):
        return False
    log(f"Yeni sürüm bulundu ({yerel.get('surum', 0)} -> {uzak['surum']}). İndiriliyor...")
    klas = _klasor()
    yeni = {}
    try:
        for ad, ozet in uzak.get("dosyalar", {}).items():
            if ad not in IZINLI or os.path.basename(ad) != ad:
                continue
            if yerel.get("dosyalar", {}).get(ad) == ozet and os.path.exists(os.path.join(klas, ad)):
                continue
            veri = _indir(ad, 20)
            if hashlib.sha256(veri).hexdigest() != ozet:
                raise ValueError(f"{ad} bozuk indi")
            yeni[ad] = veri
    except Exception as h:
        log(f"Güncelleme indirilemedi ({h}). Bot mevcut sürümle açılıyor.")
        return False
    # Hepsi sağlam indiyse yaz (yarım güncelleme olmasın)
    for ad, veri in yeni.items():
        gecici = os.path.join(klas, ad + ".yeni")
        with open(gecici, "wb") as f:
            f.write(veri)
        os.replace(gecici, os.path.join(klas, ad))
    with open(os.path.join(klas, "surum.json"), "w", encoding="utf-8") as f:
        json.dump(uzak, f, ensure_ascii=False, indent=2)
    if "requirements.txt" in yeni:
        log("Yeni paketler kuruluyor...")
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r",
                            os.path.join(klas, "requirements.txt")], check=False, timeout=600)
        except Exception:
            pass
    log(f"Sürüm {uzak['surum']} yüklendi. Yeniden başlatılıyor...")
    if yeniden_baslat:
        os.execv(sys.executable, [sys.executable] + sys.argv)
    return True
