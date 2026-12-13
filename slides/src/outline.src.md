# Slayt iskeleti: 14 slayt, yaklaşık 11 dakika + 5 dakika soru

Süre: yaklaşık 11 dakika + 5 dakika soru (sunum uzun olmasın diye 2026-12-13'te kısaltıldı; ayrıntı docs/KARARLAR.md). Sıra: proje, veri seti ve ön işleme, IoT, makine öğrenmesi ve sonuçları, canlı demo, ağ testi ve sonuç. Başlıklar birer bulgu cümlesidir; içindeki her sayı
`paper/numbers.tex` makrosundan gelir (bu dosya `slides/src/outline.src.md`'den üretilir, elle düzenlenmez).
Şekiller reports/figures klasöründeki PNG dosyalarıdır. Her teknik slaytta bir **Neden?** kutusu vardır: 1-2 cümle ve mümkünse bir sayı.

| # | Slayt | Süre |
|---|---|---|
| 1 | Başlık | 0,3 |
| 1a | Projemiz ne | 0,5 |
| 3a | Veri seti: sütunlar ve satırlar | 0,7 |
| 3b | Veri ön işleme | 0,7 |
| 4 | IoT: ne yaptık (mimari) | 0,8 |
| 6a | Neden bu teknolojiler (IoT ve ML tabloları) | 0,8 |
| 6b | ML: girdiler ve model | 0,7 |
| 6c | ML: erken uyarı kuralı | 0,6 |
| 8a | ML sonucu: model tablosu | 0,7 |
| 9 | ML sonucu: erken uyarı | 0,7 |
| 7 | Canlı demo | 3,0 |
| 10 | Ağ bozulunca ne oldu | 0,8 |
| 12 | Sonuç ve gelecek çalışma | 0,5 |

Toplam: yaklaşık 11 dakika (demo dahil) + soru-cevap.

---

## 1. IoT tabanlı hava kalitesi izleme: tahmin ve erken uyarı, ağ ve veri kalitesi altında
- Orhan Akbaba, Furkan Topçu: Bilgisayar Mühendisliği, İstanbul Medeniyet Üniversitesi
- Ders: Nesnelerin İnterneti
- Şekil: yok (kapakta mimari şemasının küçük hâli isteğe bağlı: `reports/figures/architecture.png`)

## 1a. Projemiz: hava kalitesini izleyen, PM2.5'i önceden tahmin edip uyaran bir IoT sistemi
- Ölçüm (12 sanal cihaz) → iletim (MQTT) → denetim ve kayıt (edge, SQLite) → tahmin (LightGBM) → uyarı ve pano
- Sunum sırası: veri seti ve ön işleme, IoT, makine öğrenmesi ve sonuçları, canlı demo, ağ testleri ve sonuç
- **Neden?** Hava kirliliği kentlerde en önemli çevresel sağlık risklerinden biri; PM2.5'i önceden bilmek maruziyeti azaltan kararlar için gerekli [R3]. Fiziksel sensörümüz yok; gerçek ölçümleri yeniden oynatıyoruz. Soru: ağ bozulursa uyarı hâlâ çalışır mı?

## 3a. Veri seti: {{nDataStations}} istasyon, 4 yıl, saatlik; her satır bir istasyonun bir saati ({{nDataRows}} satır)
- Pekin Çok İstasyonlu Hava Kalitesi veri seti (UCI #501) [R8d][R8]: {{nDataStations}} istasyon × {{nDataHours}} saat = {{nDataRows}} satır
- Sütunlar: PM2.5 (hedef), PM10, SO₂, NO₂, CO, O₃, sıcaklık, basınç, çiy noktası, yağış, rüzgâr hızı ve yönü; ayrıca zaman damgası ve istasyon
- Eksik değer: PM2.5'te %{{nDataMissingPct}}; en çok CO'da (%{{nMissCo}}); meteoroloji sütunlarında %0.1'in altı
- **Neden?** Fiziksel sensörümüz yok; gerçek ölçüm, 12 istasyon (komşu ablasyonu) ve gerçek haze olayları var. Sentetik veri bunları taşımaz.

## 3b. Veri ön işleme: yalnızca geçmişe bakan 6 adım; verinin tamamı zaman sırasıyla kullanılır
- Birleştirme ve zaman damgası, tam saatlik takvim, rüzgâr yönü (sin, cos), eksik bayrağı, en çok {{nFfillLimit}} saat ileri doldurma, hedef hiç doldurulmaz
- Kullanılan veri: eğitim {{nRowsTrain}} satır (%{{nShareTrain}}), doğrulama {{nRowsVal}} (%{{nShareVal}}), test {{nRowsTest}} (%{{nShareTest}})
- **Neden?** Gerçek sistem geleceği bilmez; ileriye bakan doldurma ya da tüm veride ölçekleme sızıntıdır.

## 4. {{nDataStations}} sanal cihaz gerçek ölçümleri MQTT ile akıtır; kenarda doğrulanır, tahmine ve uyarıya dönüşür
- Şekil: `../reports/figures/architecture.png`
- Cihaz (LWT, heartbeat, `seq`) → broker → edge doğrulama → ingest (SQLite) → tahmin + uyarı → API → pano
- Komut kanalı (`cmd`/`ack`) aynı MQTT hattından cihazı, ağı ve edge filtresini canlı değiştirir
- **Neden?** Fiziksel sensörümüz yok ama gerçek haze olayları var: gerçek kayıtlı ölçümleri sanal cihazlarla yeniden oynatıyoruz. Bu saha çalışması değil, iz sürümlü emülasyon.

## 6a. Neyi neden kullandık
| Teknoloji | Neden | Alternatif ve neden seçilmedi |
|---|---|---|
| MQTT | sensör için hafif, yayıncı-abone, cihaz kopmasını kendisi bildirir | HTTP/CoAP: istek-yanıt, kopmayı bildirmez |
| QoS 1 + idempotent kayıt | kayıpta mesaj gitmez, tekrar zararsız | QoS 0 kayıp; QoS 2 gereksiz yük |
| LWT + retained durum | çöken cihazı broker duyurur | yalnızca heartbeat zaman aşımı: yavaş, belirsiz |
| Edge veri kalitesi | bozuk değer tahmini bozar; kaynakta temizle | sunucuda doğrulama: hatalı veri ağdan geçer |
| SQLite (WAL) | saatte {{nDataStations}} satırlık yük; kurulum yok | PostgreSQL/TimescaleDB: bu ölçekte fayda yok |
| LightGBM | tabloda hızlı, eksik değer, SHAP ile açıklanabilir | LSTM/GNN: daha çok ayar, koordinat yok |
| Komşu özellikleri | kirlilik şehirde yayılır; ablasyonla ölçtük | GNN: koordinat ve süre maliyeti |
| Kronolojik bölme | gelecek sızıntısı olmasın | rastgele K-fold |
| F2 ve δ payı | olay kaçırmak yanlış alarmdan pahalı | F1, sabit eşik (δ=0) |
| Optuna (TPE) | az denemede iyi ayar; {{nOptunaTrials}} deneme yeterli (10→20 kazanç %{{nTuneGainTenTwenty}}) | ızgara: pahalı; elle: tekrar edilemez |
- Her satırın gerekçesi `docs/NEDEN.md`'de.

## 6b. Tahmin modeli: {{nFeatTotal}} girdi, 3 ufuk (1, 6, 24 saat), her ufuk için ayrı LightGBM
- Girdi grupları: PM2.5 geçmişi {{nFeatLags}}, diğer kirleticiler {{nFeatCopoll}}, kayan pencere {{nFeatRolling}}, meteoroloji {{nFeatMeteo}}, takvim {{nFeatCalendar}}, veri kalitesi {{nFeatQuality}}, komşular {{nFeatNeighbors}}, istasyon kimliği 1
- Çıkış: t+1, t+6, t+24 saat sonrasının PM2.5 değeri; belirsizlik için q10, q50, q90 modelleri
- Karşılaştırma: persistence, tek istasyon LightGBM, komşulu LightGBM; Optuna ile {{nOptunaTrials}} deneme
- **Neden?** Özellikler tek fonksiyonda (`build_features`); eğitimde ve canlı sistemde aynı kod çalışır, hiçbir girdi t anından sonrasına bakmaz.

## 6c. Erken uyarı kuralı: tahmin eşiğin δ altına inince uyar; δ'yı doğrulama verisi seçer
- Kural: ŷ(t+h) > eşik − δ (eşikler 75 ve 150 µg/m³); uyarıdan sonra {{nCooldownH}} saat soğuma
- δ doğrulamada F2'yi (β={{nBeta}}) en yükseği yapan değerdir; test'e bakılmaz
- Haze epizodu: en az {{nHazeMinStations}} istasyonda 150 µg/m³ üstü, en az {{nHazeMinHours}} saat; test yılında {{nEventsHaze}} epizot
- **Neden?** Olay kaçırmak yanlış alarmdan pahalı; δ payı modelin tepeleri küçük tahmin etmesini telafi eder. Demoda uyarı gerçek haze'den {{nScnHazeLead}} saat önce çıkar.

## 8a. Sonuç: LightGBM, persistence'tan 1, 6, 24 saatte %{{nImprMtwobHOne}}, %{{nImprMtwobHSix}}, %{{nImprMtwobHTwentyFour}} daha az hata yapıyor
- Altı model aynı test yılında: persistence, mevsimsel naif, Ridge, LightGBM (tek istasyon, 3 komşu, 11 komşu)
- Demodaki model (11 komşu): RMSE {{nRmseMtwobHOne}} / {{nRmseMtwobHSix}} / {{nRmseMtwobHTwentyFour}} µg/m³, R² {{nRTwoMtwobHOne}} / {{nRTwoMtwobHSix}} / {{nRTwoMtwobHTwentyFour}}
- **Neden?** Persistence güçlü bir rakip; onu geçmeyen model işe yaramaz. 24 saatte R² düşük: olduğu gibi raporluyoruz.

## 9. Uyarı 1 ve 6 saatte işe yarar (F2 {{nWarnFtwoMtwobHOne}} ve {{nWarnFtwoMtwobHSix}}), 24 saatte persistence'ın gerisinde
- Şekil: `../reports/figures/rq2_haze_example.png`, `../reports/figures/rq2_pr_lead.png`
- Kural: tahmin > eşik − δ; δ doğrulamada F2'yi (β={{nBeta}}) en büyük yapacak şekilde seçilir; uyarı sonrası {{nCooldownH}} saat soğuma
- Test yılında {{nEventsHundred}} aşım olayı ve {{nEventsHaze}} bölgesel haze epizodu; 24 saatte M2b {{nHazeCaughtMtwobHTwentyFour}} haze epizodu yakalar, persistence {{nHazeCaughtPersistHTwentyFour}}
- q90 tabanlı uyarı 24 saatte recall'u {{nQwRecMtwobHTwentyFour}}'den {{nQwRecQnineHTwentyFour}}'e çıkarır, yanlış alarm {{nQwFaMtwobHTwentyFour}}'den {{nQwFaQnineHTwentyFour}}'e yükselir
- **Neden?** Olay kaçırmak (sağlık riski) yanlış alarmdan pahalı: F2 duyarlılığa ağırlık verir; δ payı modelin tepeleri küçük tahmin etmesini telafi eder. δ yalnızca doğrulamada seçilir.

## 7. Canlı demo: tek komut, planlı akış yaklaşık 3 dakika
- Başlatma: `fullbaslat.ps1` (sağ tık > Run with PowerShell): ortamı kurar, açık demoyu kapatır, broker, edge, ingest, tahmin, filo, API ve panoyu açar; ısınma (~1 dk) bitince demo duraklar, hazır olunca **▶ Devam**. Ctrl+C hepsini kapatır; elle: `python -m scripts.demo`
- A) Planlı akış: `gercek_haze_replay` (uyarı epizottan {{nScnHazeLead}} saat önce), `sensor_takilmasi` (edge önce kapalı sonra açık), `cihaz_kopmasi` (LWT, kartlar offline), `ag_bozulmasi` (teslim oranı {{nScnDelivery}}, p95 {{nScnLatencyP}} ms)
- B) Serbest test (jüri seçer): istasyon + değer, örneğin "Dongsi PM2.5 6 saatte 300'e çıksın"; geçersiz değer reddedilir; "Sıfırla" temiz duruma döner
- Yedekler: `python -m scripts.demo --offline` (kayıtlı koşu, broker yok), `docs/assets/demo_dashboard.gif`, `slides/demo_screens/`, `slides/demo_backup.mp4`
- **Neden?** Komut MQTT'den gider (`cmd`/`ack`): kontrol yolu da IoT'nin kendi kanalı; her senaryonun hipotezi önceden yazıldı ({{nScnConfirmed}} / {{nScnTotal}} kontrol doğrulandı, {{nScnRefuted}} çürütüldü ve olduğu gibi raporlandı).

## 10. %20 kayıpta 1 saatlik hata +{{nDmgTwenty}} µg/m³; edge filtresi hatalı girdinin zararının %{{nRobRecPersistHOne}} ve %{{nRobRecMtwobHOne}}'ini geri alır
- Şekil: `../reports/figures/rq3a_system.png`, `../reports/figures/rq3b_damage.png`
- Teslim oranı yapılandırılan kayıpla örtüşür ({{nPdrTwenty}} @ %20 kayıp); cihazdan veritabanına medyan gecikme {{nLatDbMedian}} ms
- {{nSpeedSlow}}× hızda tahmin servisi %20 kayıpta {{nRunsTwenty}} koşunun {{nBehindTwenty}}'ünde geride kalır (medyan gecikme {{nWarnLatBehind}} s)
- Edge filtresi basit modele (persistence) çok, öğrenilmiş modele (M2b) daha az yardım eder; eşleştirilmiş koşularda spike altında 1 saatte yardım eder, 6 saatte zarar verebilir
- **Neden?** Ağ bozulması uygulama katmanında emüle edildi (kontrollü, tohumlu, tekrarlanabilir); tüm {{nRunsTotal}} koşu ayrı süreçlerle ve ayrı Mosquitto ile alındı.

## 12. Sonuç: tahmin ve uyarı IoT hattıyla birlikte ölçülür; 1-6 saatte işe yarar, uzun ufukta ve aşırı olaylarda yetersizdir
- LightGBM + komşu: persistence'a göre %{{nImprMtwobHOne}} / %{{nImprMtwobHSix}} / %{{nImprMtwobHTwentyFour}}; uyarı 1-6 saatte işe yarar
- Sınırlar: gerçek sensör yok (emülasyon); tek şehir, tek test yılı; sentetik hata; MQTT trafiği şifresiz
- Gelecek çalışma: gerçek düşük maliyetli sensörlerle saha testi (PMS5003 + ESP32) [R20][R1]; TLS ve cihaz başına kimlik; GNN [R12]; aşırı olaylar için asimetrik amaç; anomali tespiti
- Kod, sonuçlar ve makale: github.com/furkantopcuu/airq-iot (sürüm v0.3.0)
