# Efsun Botu (ekran okuyarak) — Kurulum ve Kullanım

Kendi Metin2 sunucun için. Bot, ayarladığın tuşa/yere tıklar, ekrandaki efsun yazısını okur
ve seçtiğin efsun gelince durup 3 kez bip sesi çıkarır.

## 1. Kurulum (bir kerelik)

1. **Python 3.12** kur: https://www.python.org/downloads/ adresinden Windows sürümünü indir.
   Kurulumun ilk ekranında **"Add python.exe to PATH"** kutusunu işaretle.
2. `efsun-botu` klasörünü bilgisayarında bir yere koy (ör. `C:\EfsunBotu`).
3. **`baslat.bat`** dosyasına çift tıkla.
   İlk seferde gerekli paketleri kurar (birkaç dakika sürer), sonra program açılır.
   Sonraki açılışlar hızlıdır.

**İstersen .exe yap:** `exe_yap.bat` dosyasına çift tıkla. Bitince
`dist\EfsunBotu\EfsunBotu.exe` oluşur. Bu exe, yanındaki `_internal` klasörüyle birlikte çalışır;
`dist\EfsunBotu` klasörünü komple taşı.

## 2. Kullanım

Oyunu **pencere modunda** aç, efsunlanacak eşyayı ve efsun değiştirme penceresini hazırla.

1. **Alanı seç:** Ekran donar, efsun satırlarının olduğu bölgeyi fareyle sürükleyerek çiz.
   Bütün efsun satırları içinde kalsın ama çok da geniş olmasın.
2. **Alanı oku (test):** Altta okunan satırlar ve anlaşılan efsunlar yazar.
   Efsunlar ve değerleri doğru görünüyorsa devam et.
   Okunan görüntü `son_okuma.png` olarak kaydedilir; yanlış yer seçildiyse buradan anlarsın.
3. **Her denemede yapılacaklar:**
   - **+ Tıklama ekle:** Ekran donar, oyundaki "değiştir" tuşuna bir kez tıkla.
   - Onay penceresi ("Evet") çıkıyorsa onu da ikinci tıklama olarak ekle.
   - Klavye kısayolu varsa **+ Tuş ekle** (ör. `F5`, `e`, `1`, `space`, `enter`).
   - Adımlar sırayla yapılır.
4. **Eşyanın üstünü seç** (gerekirse): Efsunlar sadece fare eşyanın üstündeyken görünüyorsa,
   farenin okumadan önce duracağı yeri seç. Efsunlar pencerede hep görünüyorsa gerekmez.
5. **İstediğin efsunlar:** Listeden seç ya da adını yaz, **En az** kutusuna en düşük değeri yaz
   (yüzdeli efsunlarda sadece sayıyı yaz: %10 için `10`; değer fark etmezse `0`). **Ekle**'ye bas.
   - **Hepsi aynı anda gelsin:** Eklediğin tüm efsunlar aynı anda gelince durur.
   - **Biri gelse yeter:** Herhangi biri gelince durur.
6. **BAŞLAT** ya da **F9**. Program simge durumuna küçülür ki tıklama yerlerinin önünde kalmasın.
   - **F9:** Başlat / Durdur   **F10:** Acil durdur (oyun açıkken de çalışır)
   - **F5:** Tuş makrosunu başlatır / durdurur
   - Bulunca 3 bip çalar, pencere geri gelir, efsunun görüntüsü `bulunan_efsun.png` olarak kaydedilir.

Ayarlar `ayarlar.json` dosyasına kendiliğinden kaydedilir; bir dahaki açılışta hazır gelir.

### Kendiliğinden durduğu durumlar

- Efsun üst üste 6 kez hiç değişmezse (efsun nesnesi bitmiş ya da tıklama oyuna gitmiyor olabilir)
- Üst üste 5 kez hiçbir efsun okunamazsa (alan yanlış ya da pencere kapanmış olabilir)
- **En fazla deneme** sayısına ulaşınca (0 yazarsan sınırsız)

## 3. Sorun çıkarsa

- **Tıklamalar oyuna gitmiyor:** Oyun yönetici olarak açıksa botu da yönetici olarak aç
  (`baslat.bat` ya da exe'ye sağ tık > Yönetici olarak çalıştır).
- **Yanlış yere tıklıyor:** Oyun penceresini taşıdıysan ya da çözünürlüğü değiştirdiysen
  alanı ve tıklamaları yeniden seç.
- **Efsun yanlış okunuyor:** **Büyütme**'yi 4 yap, alanı biraz daralt.
  "Çift okuma" açık kalsın (daha az kaçırır).
- **Yeni efsun gelmeden okuyor:** **Okuma beklemesi**'ni artır (ör. 600-800 ms).
- **Sunucunda özel bir efsun var:** Listede yoksa adını kutuya elle yaz, olduğu gibi çalışır.
- **Okuma motoru:** Varsayılan `rapid`, ek bir program istemez.
  `tesseract` isteğe bağlıdır; denemelerde daha kötü okudu, onu kullanmak istersen
  Tesseract-OCR'ı Türkçe dil paketiyle ayrıca kurman gerekir.

## Dosyalar

- `efsun_botu.py` — arayüz, tıklama, bot döngüsü
- `efsun_okuyucu.py` — yazı okuma, efsun adı/değer ayıklama, hedef kontrolü
  (bilinen efsun listesi en üstte; istersen ekleme yapabilirsin)
- `baslat.bat` — kurar ve çalıştırır
- `exe_yap.bat` — .exe oluşturur
- `requirements.txt` — gerekli Python paketleri
