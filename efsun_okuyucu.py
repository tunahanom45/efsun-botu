# -*- coding: utf-8 -*-
"""
Efsun okuyucu: ekrandan alınan görüntüdeki efsun satırlarını okur,
isim + değer olarak ayırır ve kullanıcının hedefleriyle karşılaştırır.

Bu dosyada Windows'a özel hiçbir şey yok; Linux'ta da test edilebilir.
"""
import re
import shutil
import os

# ---------------------------------------------------------------------------
# Bilinen efsun isimleri (Türkçe istemci). Liste tam olmak zorunda değil:
# OCR'ın okuduğu satır en yakın bilinen isme oturtulur, böylece
# "Maks. HP" ile "Maks. SP" gibi birbirine çok benzeyen isimler karışmaz.
# Kendi sunucunda farklı yazılan efsunlar varsa buraya ekleyebilirsin.
# ---------------------------------------------------------------------------
BILINEN_EFSUNLAR = [
    "Max. HP", "Max. SP", "Yaşam Gücü", "Zeka", "Güç", "Çeviklik",
    "Saldırı Hızı", "Hareket Hızı", "Büyü Hızı",
    "HP Üretimi", "SP Üretimi", "HP Emme", "SP Emme",
    "Zehirleme Şansı", "Sersemletme Şansı", "Yavaşlatma Şansı",
    "Yavaşlama Şansı", "Bayılma Şansı",
    "Kritik Vuruş Şansı", "Delici Vuruş Şansı",
    "Yarı İnsanlara Karşı Güçlü", "Hayvanlara Karşı Güçlü", "Orklara Karşı Güçlü",
    "Mistiklere Karşı Güçlü", "Ölümsüzlere Karşı Güçlü", "Şeytanlara Karşı Güçlü",
    "Canavarlara Karşı Güçlü", "Metin Taşlarına Karşı Güçlü", "Patronlara Karşı Güçlü",
    "Savaşçılara Karşı Güçlü", "Ninjalara Karşı Güçlü", "Suralara Karşı Güçlü",
    "Şamanlara Karşı Güçlü", "Lycanlara Karşı Güçlü",
    "Savaşçılara Karşı Savunma", "Ninjalara Karşı Savunma", "Suralara Karşı Savunma",
    "Şamanlara Karşı Savunma", "Lycanlara Karşı Savunma",
    "Ortalama Zarar", "Beceri Hasarı",
    "Ortalama Zarar Direnci", "Beceri Hasarı Direnci",
    "Kılıç Savunması", "Çift El Savunması", "Bıçak Savunması", "Çan Savunması",
    "Yelpaze Savunması", "Oka Karşı Dayanıklılık", "Pençe Savunması",
    "Ateşe Karşı Dayanıklılık", "Şimşeğe Karşı Dayanıklılık", "Büyüye Karşı Dayanıklılık",
    "Rüzgara Karşı Dayanıklılık", "Buza Karşı Dayanıklılık", "Toprağa Karşı Dayanıklılık",
    "Karanlığa Karşı Dayanıklılık", "Zehre Karşı Dayanıklılık",
    "Yakın Dövüş Hasarını Yansıtma", "Bloklama Şansı", "Kaçınma Şansı",
    "Saldırı Değeri", "Savunma", "Büyü Saldırısı", "Büyü Savunması",
    "Tecrübe Bonusu", "Yang Düşürme Şansı", "Eşya Düşürme Şansı",
    "Sersemlemeye Karşı Bağışıklık", "Yavaşlamaya Karşı Bağışıklık",
    "Kritik Vuruşa Karşı Direnç", "Delici Vuruşa Karşı Direnç",
    # Eksik olanlar / sunucuya göre farklı yazılanlar
    "Canlılık", "Tecrübe Puanı", "Tecrübe Puanı Bonusu", "Exp Bonusu", "Ekstra Tecrübe", "Tecrübe",
    "Yang Düşme Şansı", "Eşya Düşme Şansı",
    "Hasar HP Olarak Emilecek", "Hasar SP Olarak Emilecek",
    "SP Çalma Şansı", "HP Çalma Şansı", "Rakibin SP'sini Çalma Şansı",
    "Yakın Dövüş Saldırılarını Bloklama", "Oklardan Kaçınma Şansı",
    "Bayılmaya Karşı Bağışıklık", "Düşmeye Karşı Bağışıklık",
    "Zehre Karşı Direnç", "Ateşe Karşı Direnç", "Şimşeğe Karşı Direnç",
    "Büyüye Karşı Direnç", "Rüzgara Karşı Direnç", "Buza Karşı Direnç",
    "Toprağa Karşı Direnç", "Karanlığa Karşı Direnç",
    "Kılıç Savunması", "İki El Savunması", "Oka Karşı Savunma",
    "Büyü Saldırı Değeri", "Saldırı Değeri Bonusu", "Savunma Değeri",
    "Canavarlara Karşı Direnç", "Yarı İnsanlara Karşı Direnç",
    "Sersemletme Şansı", "Kritik Vuruş Direnci", "Delici Vuruş Direnci",
    "Max. HP %", "Max. SP %",
    "EXP Bonus Şansı", "Sersemlik Karşısında Bağışıklık", "Yavaşlık Karşısında Bağışıklık",
    "Düşme Karşısında Bağışıklık", "Defans",
    "Yakın Dövüş Vuruşlarını Yansıtma Şansı", "Çift El Savunma",
]
BILINEN_EFSUNLAR = list(dict.fromkeys(BILINEN_EFSUNLAR))  # tekrarları at

# Arama kutusu için kısaltmalar: 'exp' yazınca Tecrübe efsunları da çıksın
TAKMA_ADLAR = {
    "exp": ["Tecrübe Bonusu", "Tecrübe Puanı", "Tecrübe Puanı Bonusu", "Exp Bonusu"],
    "tecrube": ["Tecrübe Bonusu", "Tecrübe Puanı", "Tecrübe Puanı Bonusu", "Exp Bonusu"],
    "ort": ["Ortalama Zarar", "Ortalama Zarar Direnci"],
    "oz": ["Ortalama Zarar"], "bh": ["Beceri Hasarı"],
    "krit": ["Kritik Vuruş Şansı"], "delici": ["Delici Vuruş Şansı"],
    "yari": ["Yarı İnsanlara Karşı Güçlü"], "yi": ["Yarı İnsanlara Karşı Güçlü"],
    "hp": ["Max. HP", "Max. HP %", "HP Üretimi", "HP Emme"],
    "sp": ["Max. SP", "Max. SP %", "SP Üretimi", "SP Emme"],
    "max": ["Max. HP", "Max. HP %", "Max. SP", "Max. SP %"],
    "maks": ["Max. HP", "Max. HP %", "Max. SP", "Max. SP %"],
    "vit": ["Canlılık", "Yaşam Gücü"], "can": ["Canlılık"], "yasam": ["Yaşam Gücü", "Canlılık"],
    "str": ["Güç"], "dex": ["Çeviklik"], "int": ["Zeka"],
    "yang": ["Yang Düşürme Şansı", "Yang Düşme Şansı"], "drop": ["Eşya Düşürme Şansı", "Eşya Düşme Şansı"],
    "sersem": ["Sersemletme Şansı", "Bayılma Şansı"], "bayil": ["Bayılma Şansı"],
    "yavas": ["Yavaşlatma Şansı", "Yavaşlama Şansı"], "zehir": ["Zehirleme Şansı"],
    "metin": ["Metin Taşlarına Karşı Güçlü"], "patron": ["Patronlara Karşı Güçlü"], "boss": ["Patronlara Karşı Güçlü"],
}

_TR_ASCII = str.maketrans({
    "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "ı": "i", "I": "i", "İ": "i",
    "ö": "o", "Ö": "o", "ü": "u", "Ü": "u", "ç": "c", "Ç": "c",
    "â": "a", "î": "i", "û": "u",
})


def sadelestir(metin: str) -> str:
    """Türkçe harfleri sadeleştirir, küçük harfe çevirir, noktalama ve sayıları atar.
    '%' işareti 'yuzde' kelimesine çevrilir: 'Max. HP %' ile 'Max. HP' ayrı efsunlardır."""
    m = metin.replace("%", " yuzde ").translate(_TR_ASCII).lower()
    m = re.sub(r"[^a-z ]+", " ", m)
    m = re.sub(r"\bmaks?\b|\bmax\b|\bmaximum\b|\bmaksimum\b", "maks", m)  # Max./Maks. aynı
    return re.sub(r"\s+", " ", m).strip()


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    onceki = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        simdiki = [i]
        for j, cb in enumerate(b, 1):
            simdiki.append(min(onceki[j] + 1, simdiki[j - 1] + 1,
                               onceki[j - 1] + (ca != cb)))
        onceki = simdiki
    return onceki[-1]


def benzerlik(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    return 1.0 - levenshtein(a, b) / max(len(a), len(b))


_KOK_ATLA = {"ve", "ile", "de", "da"}


def _kokler(sade):
    """'sersemlik karsisinda bagisiklik' -> {'serse', 'karsi', 'bagis'} (ilk 5 harf)."""
    return {w[:5] for w in sade.replace(".", " ").split() if len(w) >= 3 and w not in _KOK_ATLA}


class EfsunSozlugu:
    """OCR'dan gelen ismi en yakın bilinen efsun ismine oturtur."""

    def __init__(self, ekstra=()):
        self.isimler = {}
        for isim in list(BILINEN_EFSUNLAR) + list(ekstra):
            s = sadelestir(isim)
            if s:
                self.isimler.setdefault(s, isim)

    def ekle(self, isim):
        s = sadelestir(isim)
        if s:
            self.isimler.setdefault(s, isim)

    def bul(self, ham_isim: str, esik: float = 0.72):
        """(standart_ad, benzerlik) döndürür. Hiçbirine yakın değilse (ham, 0).
        Sonuçlar hatırlanır: aynı isim her denemede tekrar tekrar hesaplanmasın (hız)."""
        on = self.__dict__.setdefault("_onbellek", {})
        anahtar = (ham_isim, esik, len(self.isimler))
        if anahtar not in on:
            if len(on) > 5000:
                on.clear()
            on[anahtar] = self._bul(ham_isim, esik)
        return on[anahtar]

    def _bul(self, ham_isim: str, esik: float = 0.72):
        s = sadelestir(ham_isim)
        if not s:
            return None, 0.0
        if s in self.isimler:
            return s, 1.0
        en_iyi, en_iyi_puan = None, 0.0
        for aday in self.isimler:
            p = benzerlik(s, aday)
            if p > en_iyi_puan:
                en_iyi, en_iyi_puan = aday, p
        if en_iyi_puan >= esik:
            return en_iyi, en_iyi_puan
        # Kelime köklerine göre eşleştir: sunucular aynı efsunu farklı yazabiliyor
        # ('Sersemlik karşısında bağışıklık' = 'Sersemlemeye Karşı Bağışıklık')
        kok = _kokler(s)
        if len(kok) >= 2:
            secim, secim_puan = None, (0, 0.0)
            for aday in self.isimler:
                ak = _kokler(aday)
                if len(ak) < 2 or not ak <= kok:
                    continue  # adayın bütün kökleri satırda olmalı
                puan = (len(ak), len(ak) / len(kok))
                if puan > secim_puan:
                    secim, secim_puan = aday, puan
            if secim:
                return secim, 0.75
        # Kısa isimlerde tek harf hatasına izin ver ("Gus" -> "Güç"), ama tek aday varsa
        if len(s) >= 3:
            bir_hata = [a for a in self.isimler if levenshtein(s, a) == 1]
            if len(bir_hata) == 1:
                return bir_hata[0], benzerlik(s, bir_hata[0])
        return s, 0.0


# ---------------------------------------------------------------------------
# Satır ayrıştırma
# ---------------------------------------------------------------------------
_RAKAM_DUZELT = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0",
                               "l": "1", "I": "1", "|": "1", "i": "1", "!": "1",
                               "S": "5", "s": "5", "B": "8", "Z": "2", "g": "9", "q": "9"})
# İsim içinde harf yerine okunmuş rakamlar ("Mak5", "G0c0", "Hiz1")
_HARF_DUZELT = str.maketrans({"0": "o", "1": "i", "5": "s", "8": "b", "6": "g", "3": "e", "!": "i"})

# Değeri düz sayı olan efsunlar (bunlarda yüzde işareti düzeltmesi yapılmaz)
YUZDE_SINIR = 100  # yüzdelik bir efsunun alabileceği en yüksek değer

DUZ_DEGERLI = {"maks hp", "maks sp", "yasam gucu", "zeka", "guc", "ceviklik", "canlilik", "defans",
               "saldiri degeri", "savunma", "buyu saldirisi", "buyu savunmasi"}


def _deger_parcasi_mi(parca: str) -> bool:
    if re.search(r"[+%]", parca):
        return True
    rakam = sum(c.isdigit() for c in parca)
    harf = sum(c.isalpha() and c not in "OoIlSsBZDgq" for c in parca)
    return rakam > 0 and harf <= max(1, rakam // 2)


HP_SP = {"maks hp", "maks sp"}


def _hp_yuzdelik_mi(t: str) -> bool:
    """Max. HP / Max. SP satırında değer yüzdelik mi? Bu sunucuda iki ayrı HP efsunu var:
    'Max. HP +500' (düz) ve 'Max. HP %5' (yüzdelik). OCR '%' işaretini '96', '9', '6' okuyabilir."""
    if "%" in t:
        return True
    d = re.sub(r"\D", "", t)
    if not d:
        return False
    if d.startswith("96") and 3 <= len(d) <= 4:
        return True  # '%12' -> '9612'
    if int(d) < 100:
        return True  # düz HP efsunu 100'den küçük olmaz
    if len(d) == 3 and d[0] in "96" and int(d) % 50 != 0:
        return True  # '%15' -> '915'; düz HP değerleri 50'nin katı (500, 1500...)
    return False


def satir_ayristir(satir: str, std_bul=None):
    """'Ortalama Zarar +%35' -> ('Ortalama Zarar', 35). Değer yoksa ikinci eleman None.
    std_bul verilirse (isim -> standart ad) değerin düz mü yüzdelik mi olduğuna
    OCR'ın okuduğu isme göre değil, oturtulduğu efsuna göre karar verilir."""
    isim_p, deger_p = [], []
    # "YasamGucu+2" gibi boşluksuz okunan satırlarda işaretten önce boşluk aç
    satir = re.sub(r"(?<=[A-Za-zÇĞİÖŞÜçğıöşü.])(?=[+%])", " ", satir.strip())
    satir = re.sub(r"(?<=[A-Za-zÇĞİÖŞÜçğıöşü])(?=\d[\dOoIl]+$)", " ", satir)
    for parca in satir.split():
        (deger_p if _deger_parcasi_mi(parca) else isim_p).append(parca)
    isim = " ".join(p.translate(_HARF_DUZELT) if re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]", p) else ""
                    for p in isim_p)
    isim = re.sub(r"[^\wÇĞİÖŞÜçğıöşü. ]", " ", isim)
    isim = re.sub(r"\s+", " ", isim).strip(" .")
    ham = "".join(deger_p)
    # Rakama benzeyen harfleri düzelt, sadece rakam, +, -, % kalsın
    t = ham.replace("–", "-").replace("—", "-").replace("~", "-")
    t = "".join(ch.translate(_RAKAM_DUZELT) if ch not in "+-%" else ch for ch in t)
    t = re.sub(r"[^0-9+%-]", "", t)
    if not re.search(r"\d", t):
        return isim, None
    anahtar = sadelestir(isim)
    if std_bul:
        anahtar = std_bul(isim) or anahtar
    if anahtar in HP_SP or anahtar in {k + " yuzde" for k in HP_SP}:
        if _hp_yuzdelik_mi(t):
            isim = re.sub(r"\s*%$", "", isim) + " %"
            anahtar = None  # yüzdelik yola düş
        else:
            isim = re.sub(r"\s*%$", "", isim)
            anahtar = anahtar.replace(" yuzde", "")
    if anahtar in DUZ_DEGERLI:
        m = re.search(r"(-?)(\d+)(?:\D+(\d+))?", t.lstrip("+%"))
        if not m:
            return isim, None
        return isim, int(m.group(2) + (m.group(3) or "")) * (-1 if m.group(1) else 1)
    # Yüzdelik efsun: bu sunucuda değerin başında hep '%' var ('%8', '+%15', '%-1').
    # OCR '%' işaretini bazen '6', '9' ya da '96' okur ('%8' -> '68').
    # '%' işareti bu yazı tipinde çoğu zaman iki karakter okunur: '%6', '9%', '96'.
    # Başındaki bu işaret parçasını at, kalan rakamlar değerdir.
    m = re.match(r"^\+?(?:96%|9%6|%96|%6|%9|9%|6%|96|%|9|6)(-?)(\d+)", t)
    if not m:
        m = re.match(r"^\+?(-?)(\d+)", t)
    if not m:
        return isim, None
    deger = int(m.group(2))
    if deger > YUZDE_SINIR:
        return isim, None  # mantıksız değer: bilinmiyor say, bot bu yüzden durmaz
    return isim, (-deger if m.group(1) else deger)


# ---------------------------------------------------------------------------
# Hedef kontrolü
# ---------------------------------------------------------------------------
class Hedef:
    def __init__(self, isim: str, en_az: int = 0):
        self.isim = isim.strip()
        self.en_az = int(en_az or 0)

    def __repr__(self):
        return f"Hedef({self.isim!r}, >= {self.en_az})"


def efsunlari_cikar(satirlar, sozluk: EfsunSozlugu):
    """OCR satırlarını [(standart_ad, gorunen_ad, deger, ham_satir)] listesine çevirir."""
    sonuc, gorulen = [], set()
    for ham in satirlar:
        ham = ham.strip()
        if len(sadelestir(ham)) < 2:
            continue
        def _std(ad):
            st, pu = sozluk.bul(ad)
            return st if pu > 0 else None
        isim, deger = satir_ayristir(ham, _std)
        std, puan = sozluk.bul(isim)
        if std is None or puan <= 0:
            # Listede olmayan efsun olabilir (sunucuya özel): değeri varsa sakla
            if deger is None or not isim or len(sadelestir(isim)) < 3 or re.search(r"seviye|pala|\+\d+$", ham.lower()):
                continue
            std = "?" + sadelestir(isim)
        if (std, deger) in gorulen:
            continue
        gorulen.add((std, deger))
        gorunen = sozluk.isimler.get(std, isim)
        sonuc.append((std, gorunen, deger, ham))
    # Aynı efsun iki okumada farklı değerle geldiyse ('%67' ve '967' gibi):
    # gerçek '%' işareti okunanı seç; yine de çelişki varsa düşük olanı al
    # (yanlışlıkla durmamak için güvenli taraf).
    secilen = {}
    for kayit in sonuc:
        std, _g, deger, ham = kayit
        if std not in secilen:
            secilen[std] = kayit
            continue
        eski = secilen[std]
        e_yuzde, y_yuzde = "%" in eski[3], "%" in ham
        if y_yuzde and not e_yuzde:
            secilen[std] = kayit
        elif y_yuzde == e_yuzde and deger is not None and (eski[2] is None or deger < eski[2]):
            secilen[std] = kayit
    return [k for k in sonuc if secilen.get(k[0]) is k]


# Aynı efsunun sunucudan sunucuya farklı adları: biri seçilince hepsi sayılır
ESANLAMLI = [
    ["Tecrübe Bonusu", "Tecrübe Puanı", "Tecrübe Puanı Bonusu", "Exp Bonusu", "Ekstra Tecrübe", "Tecrübe",
     "EXP Bonus Şansı"],
    ["Sersemlemeye Karşı Bağışıklık", "Sersemlik Karşısında Bağışıklık", "Bayılmaya Karşı Bağışıklık"],
    ["Yavaşlamaya Karşı Bağışıklık", "Yavaşlık Karşısında Bağışıklık"],
    ["Düşmeye Karşı Bağışıklık", "Düşme Karşısında Bağışıklık"],
    ["Yang Düşürme Şansı", "Yang Düşme Şansı"],
    ["Eşya Düşürme Şansı", "Eşya Düşme Şansı"],
    ["Yavaşlatma Şansı", "Yavaşlama Şansı"],
    ["Yaşam Gücü", "Canlılık"],
    ["Oka Karşı Dayanıklılık", "Oka Karşı Savunma"],
    ["Çift El Savunması", "İki El Savunması", "Çift El Savunma"],
    ["Kritik Vuruşa Karşı Direnç", "Kritik Vuruş Direnci"],
    ["Delici Vuruşa Karşı Direnç", "Delici Vuruş Direnci"],
    ["Yakın Dövüş Hasarını Yansıtma", "Yakın Dövüş Vuruşlarını Yansıtma Şansı"],
]
_GRUP = {}
for _i, _g in enumerate(ESANLAMLI):
    for _ad in _g:
        _GRUP[sadelestir(_ad)] = _i


def _ayni_efsun(a, b):
    if a is None or b is None:
        return False
    if a == b:
        return True
    ga, gb = _GRUP.get(a), _GRUP.get(b)
    return ga is not None and ga == gb


def _isim_tutar(hedef_adi, ham):
    """Listede olmayan/farklı yazılan efsunlar için: hedefin kelimeleri satırda geçiyor mu?"""
    h = sadelestir(hedef_adi)
    ad = sadelestir(satir_ayristir(ham)[0] or "")
    if not h or not ad:
        return False
    if h in ad or benzerlik(h, ad) >= 0.8:
        return True
    hk, ak = h.split(), ad.split()
    return bool(hk) and all(any(w.startswith(x[:max(3, len(x) - 1)]) or benzerlik(x, w) >= 0.8 for w in ak) for x in hk)


def hedef_degeri(h, efsunlar, sozluk=None):
    """Hedef efsunun bu okumadaki değeri (yoksa None) ve bulunup bulunmadığı."""
    sozluk = sozluk or EfsunSozlugu()
    h_std, puan = sozluk.bul(h.isim)
    bilinen = puan >= 0.99  # hedef listedeki bir efsun mu?
    for std, _gor, deger, ham in efsunlar:
        if bilinen:
            # Listedeki efsunlarda sadece aynı efsun (ya da eş adı) sayılır:
            # 'Ortalama Zarar' hedefi 'Ortalama Zarar Direnci' satırını tutmasın.
            if _ayni_efsun(std, h_std):
                return True, deger
        elif _isim_tutar(h.isim, ham):
            return True, deger
    return False, None


def hedefleri_kontrol_et(efsunlar, hedefler, mod: str = "hepsi", sozluk: EfsunSozlugu = None):
    """
    efsunlar: efsunlari_cikar çıktısı
    mod: 'hepsi' -> tüm hedefler aynı anda gelmeli
         'herhangi' -> hedeflerden biri yeterli
    Döner: (tamam_mi, [karşılanan hedefler])
    """
    sozluk = sozluk or EfsunSozlugu()
    karsilanan = []
    for h in hedefler:
        var, deger = hedef_degeri(h, efsunlar, sozluk)
        if var and (h.en_az <= 0 or (deger is not None and deger >= h.en_az)):
            karsilanan.append(h)
    if not hedefler:
        return False, []
    if mod == "herhangi":
        return len(karsilanan) > 0, karsilanan
    return len(karsilanan) == len(hedefler), karsilanan


# ---------------------------------------------------------------------------
# OCR motorları
# ---------------------------------------------------------------------------
from PIL import Image


def goruntu_hazirla(img, buyutme: int = 3):
    """PIL görüntüsünü OCR için büyütür (Metin2 yazısı küçük olduğu için)."""
    img = img.convert("RGB")
    if buyutme and buyutme > 1:
        img = img.resize((img.width * buyutme, img.height * buyutme), Image.LANCZOS)
    return img


def tesseract_yolu():
    yol = shutil.which("tesseract")
    if yol:
        return yol
    for aday in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                 r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
                 os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")):
        if os.path.isfile(aday):
            return aday
    return None


class OcrMotoru:
    """
    'rapid'     -> RapidOCR (pip ile kurulur, ek program gerekmez)
    'tesseract' -> Tesseract (ayrıca kurulmalı, Türkçe dil paketiyle)
    'otomatik'  -> RapidOCR (denemelerde daha isabetli çıktı)
    """

    def __init__(self, motor: str = "otomatik", buyutme: int = 3, cift: bool = True):
        self.buyutme = buyutme
        self.cift = cift  # iki farklı büyütmeyle okuyup birleştir (kaçırma ihtimali azalır)
        self.ad = motor
        self._rapid = None
        if motor in ("otomatik", ""):
            self.ad = "rapid"  # denemelerde RapidOCR daha isabetli okudu
        if self.ad == "tesseract":
            import pytesseract
            yol = tesseract_yolu()
            if not yol:
                raise RuntimeError("Tesseract bulunamadı. Kurulum rehberine bak ya da RapidOCR seç.")
            pytesseract.pytesseract.tesseract_cmd = yol
            self._pyt = pytesseract
            diller = set(pytesseract.get_languages(config=""))
            self.dil = "tur" if "tur" in diller else "eng"
        else:
            try:
                from rapidocr import RapidOCR  # yeni paket (Python 3.12-3.14)
                self._yeni = True
            except ImportError:
                from rapidocr_onnxruntime import RapidOCR  # eski paket
                self._yeni = False
            self._rapid = RapidOCR()
        self._kutu = None  # hızlı okuma için satır yerleri (pencere sabit olduğu için bir kez bulunur)
        self._kutu_boyut = None

    def oku(self, img):
        """Görüntüdeki satırları yukarıdan aşağıya liste olarak döndürür."""
        if self._rapid is not None and getattr(self, "_yeni", False):
            for _ in range(2):
                try:
                    hizli = self._oku_sabit(img)
                except Exception:
                    hizli = []
                if hizli:
                    return hizli
                self._kutu = None  # pencere yer değiştirmiş olabilir: satırları yeniden bul
            hizli = self._oku_hizli(img)
            if hizli:
                return hizli
        satirlar = self._oku_tek(img, self.buyutme)
        if self.cift:
            satirlar += [s for s in self._oku_tek(img, self.buyutme + 1) if s not in satirlar]
        return satirlar

    @staticmethod
    def _gri(img):
        from PIL import ImageOps
        import numpy as np
        g = img.convert("L")
        if np.asarray(g).mean() < 128:
            g = ImageOps.invert(g)  # koyu zemin / açık yazı -> beyaz zemin / koyu yazı
        return g

    def _satirlari_bul(self, g):
        """Yazı satırlarının yerini bulur (ağır adım, sadece ilk okumada ya da gerektiğinde)."""
        import numpy as np
        buyuk = g.resize((g.width * 2, g.height * 2), Image.LANCZOS)
        r = self._rapid(np.asarray(buyuk.convert("RGB")), use_det=True, use_cls=False, use_rec=False)
        kutular = getattr(r, "boxes", None)
        if kutular is None or len(kutular) == 0:
            return None
        b = np.asarray(kutular, dtype=float) / 2.0
        # Yazılar ortalı ve uzunlukları denemeden denemeye değişir: tüm genişliği oku
        x0, x1 = 0, g.width
        ys = sorted((int(q[:, 1].min()), int(q[:, 1].max())) for q in b)
        # Aynı satırda birden çok kutu varsa birleştir
        birlesik = []
        for y0, y1 in ys:
            if birlesik and y0 <= birlesik[-1][1] - 3:
                birlesik[-1] = (birlesik[-1][0], max(birlesik[-1][1], y1))
            else:
                birlesik.append((y0, y1))
        # Sonraki denemelerde efsun sayısı artabilir: son satırın altına da boş yuvalar ekle
        if len(birlesik) >= 2:
            adim = int(np.median([b2[0] - b1[0] for b1, b2 in zip(birlesik, birlesik[1:])]))
            boy = int(np.median([y1 - y0 for y0, y1 in birlesik]))
            y = birlesik[-1][0] + adim
            eklenen = 0
            while y + boy <= g.height and adim > 0 and eklenen < 4:
                birlesik.append((y, y + boy))
                y += adim
                eklenen += 1
        return x0, x1, birlesik

    @staticmethod
    def _yazi_bantlari(g):
        """Gri (beyaz zemin, koyu yazı) görüntüde yazı bulunan yatay bantlar (ucuz)."""
        import numpy as np
        a = np.asarray(g)
        m = a < 128
        m[:, m.mean(0) > 0.5] = False  # çerçeve çizgileri
        m[m.mean(1) > 0.6, :] = False
        satir = m.sum(1) >= 3
        bantlar, i, n = [], 0, len(satir)
        while i < n:
            if satir[i]:
                j = i
                while j < n and satir[j]:
                    j += 1
                if j - i >= 4:
                    bantlar.append((i, j))
                i = j
            else:
                i += 1
        return bantlar

    def _oku_sabit(self, img):
        """Satır yerleri bilindikten sonra sadece o satırları tek seferde okur (hızlı)."""
        import numpy as np
        from PIL import ImageOps
        from rapidocr.ch_ppocr_rec import TextRecInput
        g = self._gri(img)
        if self._kutu is None or self._kutu_boyut != g.size:
            self._kutu = self._satirlari_bul(g)
            self._kutu_boyut = g.size
            if self._kutu is None:
                return []
            if getattr(self._rapid, "text_rec", None) is None:  # tanıma modelini yükle
                self._rapid(np.full((32, 64, 3), 255, np.uint8), use_det=False, use_cls=False, use_rec=True)
        # Bu görüntüde yazı olan her bant bilinen bir satır yerine düşüyor mu?
        # Düşmüyorsa (ör. ilk okumada boş olan yere yeni bir efsun satırı geldiyse)
        # satır yerlerini bu görüntüden yeniden bul. Eskiden bu satır hiç okunmuyordu
        # ve o satırdaki efsun (ör. 'Max. HP +1500') "yok" sanılıyordu.
        bantlar = self._yazi_bantlari(g)
        if bantlar and not all(any(y0 - 3 <= (b0 + b1) / 2 <= y1 + 3 for y0, y1 in self._kutu[2])
                               for b0, b1 in bantlar):
            yeni = self._satirlari_bul(g)
            if yeni is not None:
                eski = self._kutu[2]
                birlesik = list(yeni[2])
                for y0, y1 in eski:  # eski yerlerden yenisiyle çakışmayanları da tut
                    if not any(min(y1, b1) - max(y0, b0) > 0 for b0, b1 in birlesik):
                        birlesik.append((y0, y1))
                self._kutu = (yeni[0], yeni[1], sorted(birlesik))
        x0, x1, satirlar = self._kutu
        if not hasattr(self, "_onbellek"):
            self._onbellek = {}
        sonuc = [None] * len(satirlar)
        hamlar = [None] * len(satirlar)
        okunacak, anahtarlar, seritler = [], [], []
        for i, (y0, y1) in enumerate(satirlar):
            ham = g.crop((x0, max(0, y0 - 2), x1, min(g.height, y1 + 2)))
            a = np.asarray(ham)
            if a.size == 0 or a.min() > 170:  # boş satır: okumaya gerek yok
                sonuc[i] = ""
                continue
            hamlar[i] = ham
            anahtar = a.tobytes()
            if anahtar in self._onbellek:  # bu satır önceki denemeyle aynı: tekrar okuma
                sonuc[i] = self._onbellek[anahtar]
                continue
            s = ham.resize((ham.width * 2, ham.height * 2), Image.LANCZOS)
            okunacak.append(i); anahtarlar.append(anahtar)
            seritler.append(np.asarray(ImageOps.expand(s, 6, fill=255).convert("RGB")))
        if seritler:
            cikti = self._rapid.text_rec(TextRecInput(img=seritler))
            for i, anahtar, t, puan in zip(okunacak, anahtarlar, cikti.txts, cikti.scores):
                metin = t.strip() if (t and puan >= 0.5) else ""
                sonuc[i] = metin
                # Sadece emin olunan okumaları hatırla. Eskiden emin olunmayan (boş ya da
                # yanlış) bir okuma da saklanıyordu; aynı satır (ör. 'Max. HP +1500') bir
                # daha gelince hep o yanlış sonuç kullanılıyor, efsun kaçırılıyordu.
                if metin and puan >= 0.85:
                    if len(self._onbellek) > 2000:
                        self._onbellek.clear()
                    self._onbellek[anahtar] = metin
        # Hedef satırı gerekirse başka yöntemlerle yeniden okuyabilmek için sakla
        self._son_seritler = [(sonuc[i], hamlar[i]) for i in range(len(satirlar))
                              if sonuc[i] and hamlar[i] is not None]
        return [m for m in sonuc if m]

    def satiri_yeniden_oku(self, secici):
        """Son hızlı okumada secici(metin) True olan satırları farklı büyütmelerle
        tekrar okur. [(ilk_metin, [farklı okumalar...]), ...] döner."""
        import numpy as np
        from PIL import ImageOps
        sonuc = []
        for metin, ham in getattr(self, "_son_seritler", []) or []:
            try:
                if not secici(metin):
                    continue
            except Exception:
                continue
            okumalar = []
            seritler = [np.asarray(ImageOps.expand(ham.resize((ham.width * o, ham.height * o), y), 8,
                                                   fill=255).convert("RGB"))
                        for o, y in ((3, Image.LANCZOS), (4, Image.BICUBIC), (3, Image.NEAREST), (4, Image.NEAREST))]
            try:
                from rapidocr.ch_ppocr_rec import TextRecInput
                cikti = self._rapid.text_rec(TextRecInput(img=seritler))  # tek seferde (hızlı)
                okumalar = [t.strip() for t, p in zip(cikti.txts, cikti.scores) if t and t.strip() and p >= 0.5]
            except Exception:
                for x in seritler:
                    try:
                        r = self._rapid(x, use_det=False, use_cls=False)
                    except Exception:
                        continue
                    if r is not None and getattr(r, "txts", None) and r.txts[0].strip():
                        okumalar.append(r.txts[0].strip())
            sonuc.append((metin, okumalar))
        return sonuc

    def dogrulama_oku(self, img):
        """Hızlı okumadan bağımsız ikinci bir okuma: tam sayfa yazı bulma + satır satır oylama.
        Durmadan önce kullanılır; iki yöntemin aynı yanlışı yapması çok zordur."""
        sonuc = []
        try:
            sonuc += self._oku_tek(img, 3)
        except Exception:
            pass
        try:
            sonuc += self._oku_hizli(img)
        except Exception:
            pass
        return sonuc

    def satir_yerlerini_sifirla(self):
        self._kutu = None

    @staticmethod
    def satir_kirp(img):
        """Koyu zemindeki açık renk yazıyı satır satır keser (hızlı okuma için)."""
        import numpy as np
        a = np.asarray(img.convert("RGB")).astype(int)
        lum = a.max(2)
        m = (lum - np.median(lum)) > 60
        # Pencere çerçeveleri gibi boydan boya uzanan çizgileri at
        m[:, m.mean(0) > 0.5] = False
        m[m.mean(1) > 0.6, :] = False
        # Tek tük parlak pikselleri (gürültü) sayma
        satirlar = m.sum(1) >= 2
        out, i, n = [], 0, len(satirlar)
        while i < n:
            if satirlar[i]:
                j = i
                while j < n and satirlar[j]:
                    j += 1
                if j - i >= 4:
                    cols = np.where(m[i:j].any(0))[0]
                    out.append(img.crop((max(0, cols[0] - 3), max(0, i - 2),
                                         min(a.shape[1], cols[-1] + 4), min(n, j + 2))))
                i = j
            else:
                i += 1
        # Çok uzun parçalar (simge, çerçeve) yazı satırı değildir
        if out:
            boylar = sorted(p.height for p in out)
            orta = boylar[len(boylar) // 2]
            out = [p for p in out if p.height <= orta * 2.2]
        return out

    def _oku_hizli(self, img):
        """Her satırı ayrı ayrı, birkaç farklı büyütmeyle okur ve oylar.
        '%' işaretini doğru okuyan bir sonuç varsa o seçilir."""
        from PIL import ImageOps
        import numpy as np
        parcalar = self.satir_kirp(img)
        if not parcalar or len(parcalar) > 30:
            return []
        sonuc = []
        for p in parcalar:
            g = p.convert("L")
            if np.asarray(g).mean() < 128:
                g = ImageOps.invert(g)
            oylar = {}
            for olcek, yontem in ((3, Image.LANCZOS), (2, Image.LANCZOS), (4, Image.BICUBIC)):
                x = ImageOps.expand(g.resize((g.width * olcek, g.height * olcek), yontem), 8, fill=255)
                r = self._rapid(np.asarray(x.convert("RGB")), use_det=False, use_cls=False)
                if r is not None and r.txts and r.txts[0].strip():
                    t = r.txts[0].strip()
                    oylar[t] = oylar.get(t, 0) + 1
                if not self.cift:
                    break
            if not oylar:
                continue
            yuzdeli = [t for t in oylar if re.search(r"%[-+]?\d", t)]
            secim = max(yuzdeli or oylar, key=lambda t: oylar[t])
            sonuc.append(secim)
        return sonuc

    def _oku_tek(self, img, buyutme):
        from PIL import ImageOps
        import numpy as np
        img = goruntu_hazirla(img, buyutme)
        # Oyun yazısı koyu zemin üstünde açık renk: griye çevirip tersine çeviriyoruz
        # (beyaz zemin üstünde siyah yazı OCR için en kolayı)
        gri = img.convert("L")
        if np.array(gri).mean() < 128:
            gri = ImageOps.invert(gri)
        gri = ImageOps.expand(gri, 16, fill=255)
        if self.ad == "tesseract":
            a = np.array(gri)
            esik = min(200, int(a.mean() - a.std() * 0.5))
            ikili = Image.fromarray(((a > esik) * 255).astype("uint8"))
            metin = self._pyt.image_to_string(ikili, lang=self.dil, config="--psm 6")
            return [s for s in metin.splitlines() if s.strip()]
        cikti = self._rapid(np.array(gri.convert("RGB")), use_det=True, use_cls=False, use_rec=True)
        if getattr(self, "_yeni", False):
            if cikti is None or getattr(cikti, "txts", None) is None or getattr(cikti, "boxes", None) is None:
                return []
            sonuc = list(zip(cikti.boxes.tolist(), cikti.txts, cikti.scores))
        else:
            sonuc = cikti[0]
        if not sonuc:
            return []
        # Kutuları satırlara grupla (aynı yükseklikte olanları birleştir)
        kutular = []
        for kutu, metin, _guven in sonuc:
            ys = [p[1] for p in kutu]
            xs = [p[0] for p in kutu]
            kutular.append(((min(ys) + max(ys)) / 2, min(xs), max(ys) - min(ys), metin))
        kutular.sort()
        satirlar, grup, son_y, son_h = [], [], None, 0
        for y, x, h, metin in kutular:
            if son_y is not None and abs(y - son_y) > max(h, son_h) * 0.6:
                satirlar.append(" ".join(t for _, t in sorted(grup)))
                grup = []
            grup.append((x, metin))
            son_y, son_h = y, h
        if grup:
            satirlar.append(" ".join(t for _, t in sorted(grup)))
        return satirlar
