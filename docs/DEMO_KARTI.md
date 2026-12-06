# Demo akış kartı (tek sayfa, sunumda yanında dursun)

**Hazırlık (sunumdan 10 dk önce):** `fullbaslat.cmd` çift tıkla. Pano açılır. Kartlarda "ısınıyor" yazar (≈1 dk).
Isınma bitince demo DURAKLAR; düğmeler açılır. Pencereyi kapatma (Ctrl+C her şeyi kapatır).

| # | Ne yap | Ne söyle | Ne görünmeli |
|---|---|---|---|
| 1 | **▶ Planlı akışı başlat** | "Gerçek bir haze olayını, tahmin sistemine müdahale etmeden oynatıyoruz." | Kartlarda tahmin yükselir, ⚠ UYARI rozetleri; uyarı epizottan saatler önce |
| 2 | Senaryo 2: **Sensör takılması** (Dongsi) | "Sensör takılırsa edge filtresi ne yapıyor? Her zaman kazanmıyor; bunu makalede de gösterdik." | Puan tablosunda edge açık / kapalı satırları |
| 3 | Senaryo 3: **Cihaz kopması** | "Üç cihaz haber vermeden susar; broker 'çevrimdışı' duyurur." | 3 kart ÇEVRİMDIŞI, komşu sayısı düşer |
| 4 | Senaryo 4: **Ağ bozulması** | "Mesaj kaybı ve gecikme: teslim oranı düşer, tahmin servisi bunu hissediyor." | Üstte ağ bandı, teslim oranı < 1 |
| 5 | **Her şeyi sıfırla** | "Temiz duruma dönüyoruz." | Kartlar normale döner |

**Jüri isterse:** istasyon + değer seç (ör. Dongsi PM2.5 → 300); geçersiz değer reddedilir.

**Dikkat:**
- Senaryolar arasında **Her şeyi sıfırla**; rampa kendiliğinden bitmez.
- Canlı ekran "mekanizma gösterimi"dir; geçerli sonuçlar makalede (`reports/`). Canlı sayı başlangıç anına göre değişir.
- "Güvenli mi?" → her bileşen kendi MQTT kullanıcısıyla girer, komutlar API anahtarı ister; TLS yok, yalnızca yerel.

**Demo çökerse (panik yok):** "yedek kayıtlı koşuyu gösteriyorum" → `slides/demo_backup.mp4` → `slides/demo_screens/`.
Yeniden başlatmak: `fullbaslat.cmd` (≈1 dk ısınma).
