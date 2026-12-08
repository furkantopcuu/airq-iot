# Slayt iskeleti: 26 ana slayt, yaklaşık 16 dakika + 5 dakika soru

Süre: yaklaşık 16 dakika + 5 dakika soru (TALIMAT §12.0'ın 12-15 dakikası, hocanın "neyi neden" şartı için 2026-12-06'da genişletildi; ayrıntı docs/KARARLAR.md). Sıra: proje, veri seti ve ön işleme, IoT, makine öğrenmesi, demo, sonuçlar. Başlıklar birer bulgu cümlesidir; içindeki her sayı
`paper/numbers.tex` makrosundan gelir (bu dosya `slides/src/outline.src.md`'den üretilir, elle düzenlenmez).
Şekiller reports/figures klasöründeki PNG dosyalarıdır. Her teknik slaytta bir **Neden?** kutusu vardır: 1-2 cümle ve mümkünse bir sayı.

| # | Slayt | Süre |
|---|---|---|
| 1 | Başlık | 0,3 |
| 1a | Projemiz ne | 0,5 |
| 2 | Problem | 0,5 |
| 3 | Sorular ve katkılar | 0,5 |
| 3a | Veri seti: sütunlar ve satırlar | 0,7 |
| 3b | Veri ön işleme | 0,7 |
| 6 | Verinin bölünmesi | 0,6 |
| 4 | IoT: mimari | 0,8 |
| 5 | IoT: MQTT tasarımı ve edge | 0,7 |
| 5a | IoT: konu ağacı | 0,5 |
| 5b | IoT: bir ölçümün yolculuğu | 0,7 |
| 6a | Neyi neden kullandık | 0,4 |
| 6b | ML: girdiler ve model | 0,7 |
| 6c | ML: erken uyarı kuralı | 0,6 |
| 8a | Sonuç tablosu | 0,7 |
| 8 | RQ1: komşu bilgisi ve ufuk | 0,6 |
| 9 | RQ2: erken uyarı | 0,7 |
| 7a | Demo nasıl çalışıyor | 0,6 |
| 7b | Senaryo Kontrol: komut yolu | 0,5 |
| 7 | Canlı demo | 3,0 |
| 10 | RQ3: ağ ve veri kalitesi | 0,8 |
| 10a | Ölçümün bulduğu kusur | 0,5 |
| 11 | Sınırlamalar | 0,4 |
| 12 | Sonuç ve gelecek çalışma | 0,4 |
| 13 | Sorular | 5 (soru-cevap) |

Toplam: yaklaşık 16,4 dakika (demo dahil) + soru-cevap. Zaman daralırsa 5a, 7b ve 6c kısaltılır ya da yedeğe alınır.

---

## 1. IoT tabanlı hava kalitesi izleme: tahmin ve erken uyarı, ağ ve veri kalitesi altında
- Orhan Akbaba, Furkan Topçu: Bilgisayar Mühendisliği, İstanbul Medeniyet Üniversitesi
- Ders: Nesnelerin İnterneti
- Şekil: yok (kapakta mimari şemasının küçük hâli isteğe bağlı: `reports/figures/architecture.png`)

## 1a. Projemiz: hava kalitesini izleyen, PM2.5'i önceden tahmin edip uyaran bir IoT sistemi
- Ölçüm (12 sanal cihaz) → iletim (MQTT) → denetim ve kayıt (edge, SQLite) → tahmin (LightGBM) → uyarı ve pano
- Sunum sırası: veri seti ve ön işleme, IoT, makine öğrenmesi ve sonuçları, canlı demo, ağ testleri ve sonuç
- **Neden?** Fiziksel sensörümüz yok; gerçek ölçümleri yeniden oynatıyoruz. Soru: sensör ağı bozulursa tahmin ve uyarı hâlâ çalışır mı?

## 2. PM2.5'i önceden bilmek, ölçümün ağdan sağlıklı gelmesine bağlıdır
- PM2.5 izlemesi giderek düşük maliyetli sensör ağlarına dayanıyor [R4][R1]
- Tahmin ve erken uyarı, maruziyeti azaltan kararlar için gerekli [R3]
- Sensörler bozulur (kayma, takılı kalma, ani sıçrama) [R22][R21]; mesajlar kaybolur, gecikir, bir cihaz susar
- Çoğu çalışma temiz, arşivlenmiş veride model karşılaştırır: ölçümü taşıyan IoT hattı ölçülmez
- **Neden bu soru?** Model iyi olsa bile hat bozulursa uyarı çalışır mı? Bunu aynı düzenekte ölçen bir çalışma bulamadık (taramamızda).

## 3. Dört soru, üç katkı: tahmini ve IoT hattını aynı düzenekte ölçtük
- RQ1 tahmin: komşu istasyonlar 1/6/24 saatte ne kadar yardım eder? RQ2 erken uyarı: ne kadar önceden, ne doğrulukla?
- RQ3 dayanıklılık: kayıp, gecikme, kopan cihaz ve hatalı girdi tahmini ne kadar bozar; edge bunu ne kadar engeller?
- RQ4 belirsizlik: tahmin aralıkları kalibre mi?
- K1 sızıntısız çok ufuklu tahmin ve komşu ablasyonu; K2 tahmin tabanlı erken uyarı ve öncül süre; K3 ağ ve veri kalitesinin tahmine etkisi

## 3a. Veri seti: {{nDataStations}} istasyon, 4 yıl, saatlik; her satır bir istasyonun bir saati ({{nDataRows}} satır)
- Pekin Çok İstasyonlu Hava Kalitesi veri seti (UCI #501) [R8d][R8]: {{nDataStations}} istasyon × {{nDataHours}} saat = {{nDataRows}} satır
- Sütunlar: PM2.5 (hedef), PM10, SO₂, NO₂, CO, O₃, sıcaklık, basınç, çiy noktası, yağış, rüzgâr hızı ve yönü; ayrıca zaman damgası ve istasyon
- Eksik değer: PM2.5'te %{{nDataMissingPct}}; en çok CO'da (%{{nMissCo}}); meteoroloji sütunlarında %0.1'in altı
- **Neden?** Fiziksel sensörümüz yok; gerçek ölçüm, 12 istasyon (komşu ablasyonu) ve gerçek haze olayları var. Sentetik veri bunları taşımaz.

## 3b. Veri ön işleme: yalnızca geçmişe bakan 6 adım; verinin tamamı zaman sırasıyla kullanılır
- Birleştirme ve zaman damgası, tam saatlik takvim, rüzgâr yönü (sin, cos), eksik bayrağı, en çok {{nFfillLimit}} saat ileri doldurma, hedef hiç doldurulmaz
- Kullanılan veri: eğitim {{nRowsTrain}} satır (%{{nShareTrain}}), doğrulama {{nRowsVal}} (%{{nShareVal}}), test {{nRowsTest}} (%{{nShareTest}})
- **Neden?** Gerçek sistem geleceği bilmez; ileriye bakan doldurma ya da tüm veride ölçekleme sızıntıdır.

## 6. Verinin bölünmesi zaman sırasıyla: son {{nRowsTest}} satırlık test yılını model hiç görmez
- "R²=0,99" şüphelidir: rastgele bölme ve tüm veride ölçekleme sızıntısı sonucu şişirir [R13][R17][R16]
- Bölme: eğitim {{nTrainStart}}-{{nTrainEnd}}, doğrulama {{nValStart}}-{{nValEnd}}, test {{nTestStart}}-{{nTestEnd}}; uydurma yalnızca eğitimde, seçim yalnızca doğrulamada
- Ölçülmüş PM2.5: eğitimde {{nObservedTrain}}, testte {{nObservedTest}} satır; önlemler testlerle denetlenir
- **Neden?** Gerçek sistem geleceği bilmez. Test dönemi her protokol için bir kez değerlendirildi (tek istisna makalede açıkça yazılı: yeniden üretilebilirlik düzeltmesi).

## 4. {{nDataStations}} sanal cihaz gerçek ölçümleri MQTT ile akıtır; kenarda doğrulanır, tahmine ve uyarıya dönüşür
- Şekil: `../reports/figures/architecture.png`
- Cihaz (LWT, heartbeat, `seq`) → broker → edge doğrulama → ingest (SQLite) → tahmin + uyarı → API → pano
- Komut kanalı (`cmd`/`ack`) aynı MQTT hattından cihazı, ağı ve edge filtresini canlı değiştirir
- **Neden?** Fiziksel sensörümüz yok ama gerçek haze olayları var: gerçek kayıtlı ölçümleri sanal cihazlarla yeniden oynatıyoruz. Bu saha çalışması değil, iz sürümlü emülasyon.

## 5. QoS 1 ve idempotent kayıt: mesaj kaybolmaz, tekrar zararsız (ölçülen tekrar oranı {{nDupRateMax}})
- MQTT: sensör için hafif, yayıncı ile abone birbirini tanımaz, QoS/LWT/retained hazır [R7]
- QoS 1 "en az bir kez": tekrar gelirse `(istasyon, ts)` anahtarıyla idempotent kayıt
- LWT ve retained durum: cihaz çökerse broker `offline` duyurur
- Edge: 5 kural (eksik, aralık dışı, ani sıçrama, takılı kalma, PM2.5 ≤ PM10); filtre açıkken güvenilmez değer `null`
- **Neden?** QoS 0'da ağ kaybında mesaj sessizce gider ve tahmin eksik veriyle çalışır. QoS 1'in bedeli olan tekrar, kayıt anında zararsız: tüm koşularda tekrar oranı {{nDupRateMax}}.

## 5a. MQTT konu ağacı: her mesajın kendi konusu, güvence düzeyi ve sahibi var
- Ölçüm konuları QoS 1; durum mesajı QoS 1 ve retained; heartbeat ve edge istatistiği QoS 0
- Her konunun yayınlayanı ve abonesi belli; her bileşen kendi MQTT kullanıcısıyla girer (6 rol)
- Komut ve onay konuları aynı ağaçta: `airq/cmd/...` ve `airq/cmd/ack/...`
- **Neden?** QoS ve retained her konu için tek dosyada (`topics.py`) tanımlı; durum retained olduğu için yeni abone son durumu hemen görür.

## 5b. Bir ölçümün yolculuğu: cihazdan panodaki uyarıya, 6 durak
- Cihaz → edge → ingest → tahminci → uyarı → API ve pano; her durak ayrı süreç, hepsi MQTT ile bağlı
- Mesaj örneği: gerçek bir satır, `seq` ve `sent_at` eklenmiş JSON; cihazdan veritabanına medyan gecikme {{nLatDbMedian}} ms
- **Neden?** Biri çökerse diğerleri sürer; mesaj kaybolmaz (QoS 1), tekrar zararsız (idempotent kayıt).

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

## 8. Komşu istasyonlar 1 ve 6 saatte RMSE'yi %{{nAblKelevenHOne}} ve %{{nAblKelevenHSix}} düşürür, 24 saatte işe yaramaz
- Şekil: `../reports/figures/rq1_horizon.png`, `../reports/figures/rq1_ablation_loso.png`
- Persistence'a göre RMSE iyileşmesi (M2b): %{{nImprMtwobHOne}} (1 sa), %{{nImprMtwobHSix}} (6 sa), %{{nImprMtwobHTwentyFour}} (24 sa)
- Görülmemiş istasyonda (LOSO) iyileşme %{{nLosoMeanHOne}} (istasyon eğitimdeyken %{{nLosoInSampleHOne}}): genelleme korunuyor
- Olumsuz sonuç: aşırı olaylarda (> {{nExtPNinetyFive}} µg/m³) model düşük tahmin eder ve 24 saatte persistence'ın gerisinde kalır (RMSE {{nExtRmseMtwobHTwentyFour}} karşı {{nExtRmsePersistHTwentyFour}})
- **Neden?** Kirlilik dalgası şehirde istasyondan istasyona yayılır; bunu iddia etmedik, ablasyonla ölçtük: kısa ufukta anlamlı kazanç, 24 saatte yok.

## 9. Uyarı 1 ve 6 saatte işe yarar (F2 {{nWarnFtwoMtwobHOne}} ve {{nWarnFtwoMtwobHSix}}), 24 saatte persistence'ın gerisinde
- Şekil: `../reports/figures/rq2_haze_example.png`, `../reports/figures/rq2_pr_lead.png`
- Kural: tahmin > eşik − δ; δ doğrulamada F2'yi (β={{nBeta}}) en büyük yapacak şekilde seçilir; uyarı sonrası {{nCooldownH}} saat soğuma
- Test yılında {{nEventsHundred}} aşım olayı ve {{nEventsHaze}} bölgesel haze epizodu; 24 saatte M2b {{nHazeCaughtMtwobHTwentyFour}} haze epizodu yakalar, persistence {{nHazeCaughtPersistHTwentyFour}}
- q90 tabanlı uyarı 24 saatte recall'u {{nQwRecMtwobHTwentyFour}}'den {{nQwRecQnineHTwentyFour}}'e çıkarır, yanlış alarm {{nQwFaMtwobHTwentyFour}}'den {{nQwFaQnineHTwentyFour}}'e yükselir
- **Neden?** Olay kaçırmak (sağlık riski) yanlış alarmdan pahalı: F2 duyarlılığa ağırlık verir; δ payı modelin tepeleri küçük tahmin etmesini telafi eder. δ yalnızca doğrulamada seçilir.

## 7a. Demo nasıl çalışıyor: tek komutla 7 süreç; veriyi MQTT taşır, pano API'den okur
- Süreçler: broker, filo (12 sanal cihaz), edge, ingest, tahminci, API, pano; `fullbaslat.ps1` hepsini açar
- Veri: Aralık 2016'dan test yılının sonuna gerçek kayıt, 3600× hızla; ısınma sonrası demo duraklar
- Pano: 12 istasyon kartı, ağ görünümü, uyarılar, sistem sağlığı, Senaryo Kontrol
- **Neden?** Gerçek haze kayıtlarını sanal cihazlarla aynı protokolle yeniden oynatırız; süreçler ayrı olduğu için gerçek dağıtımdaki gibi davranır.

## 7b. Senaryo Kontrol: komut da MQTT'den geçer; cihaz uygular, ack ile yanıtlar
- Pano → API (anahtar ister) → broker (`airq/cmd/...`, yalnızca `control` rolü yazar) → cihaz ya da edge → `airq/cmd/ack/...`
- Yapılabilenler: müdahale (7 mod), ağ bozulması, edge filtresi açık/kapalı, hız ve duraklatma, 7 hazır senaryo
- **Neden?** Kontrol yolu da IoT'nin kendi kanalı; fiziksel sınır dışı değer reddedilir.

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

## 10a. Ölçüm bir tasarım kusurunu buldu: çevrimdışı cihaz beklemesi {{nOffLatOneBefore}} s'den {{nOffLatOneAfter}} s'ye indi
- Neden: tahmin servisi eksik bir istasyonu {{nWaitMs}} ms bekliyordu; kalıcı çevrimdışı cihaz her saat boşa bekletiyordu
- Düzeltme: retained `offline` durumunu gören servis kısa bir ek süreden sonra beklemeyi bırakır; tam ağda gecikme {{nOffLatFullAfter}} s (değişmedi), hiçbir koşu geride kalmadı
- Düzeltme mesaj kaybında yardımcı olmaz: kaybolan mesaj hiçbir şey duyurmaz
- **Neden?** Sistemi ağ koşullarıyla birlikte ölçmeden bu kusur görünmezdi: bu çalışmanın K3 katkısının somut örneği.

## 11. Sınırlamalar: emülasyon, referans veri, sentetik hata, tek şehir, şifresiz trafik
- İz sürümlü emülasyon, saha çalışması değil; referans istasyon verisi, düşük maliyetli sensör değil
- Hatalı girdi sentetik; tek şehir ve tek test yılı; ağ emülasyonu uygulama katmanında, tek makine
- MQTT ve API giriş ister (bileşen rolleri); trafik şifresiz ve cihazlar tek rolde; gerçek dağıtım TLS ve cihaz başına kimlik ister
- Canlı senaryolar birer kez, eşleştirilmiş koşular {{nAbSpikeWindows}} pencere: istatistik değil, gösterim

## 12. Sonuç: tahmin ve uyarı IoT hattıyla birlikte ölçülür; 1-6 saatte işe yarar, uzun ufukta ve aşırı olaylarda yetersizdir
- LightGBM + komşu: persistence'a göre %{{nImprMtwobHOne}} / %{{nImprMtwobHSix}} / %{{nImprMtwobHTwentyFour}}; uyarı 1-6 saatte işe yarar
- Kayıp ve çevrimdışı cihaz gerçek zaman davranışını belirler; ölçüm bir kusuru buldu ve düzelttirdi
- Gelecek çalışma: gerçek düşük maliyetli sensörlerle saha testi (PMS5003 + ESP32) [R20][R1]; TLS ve cihaz başına kimlik; GNN [R12]; aşırı olaylar için asimetrik amaç; anomali tespiti
- Kod, sonuçlar ve makale: github.com/furkantopcuu/airq-iot (sürüm v0.3.0)

## 13. Sorular
- Yedek slaytlar: B1-B7 aşağıda

---

## B1. Hiperparametreler: {{nOptunaTrials}} Optuna denemesi yeterli (10. ile 20. deneme arası ortalama kazanç %{{nTuneGainTenTwenty}})
- Şekil: yok; tablo `reports/tables/rq1_tuning.csv`, `reports/tables/rq1_tuning_convergence.csv`
- Seçim yalnızca doğrulamada; test'e bakılmadı

## B2. Aşırı olay tablosu: hedef > {{nExtPNinetyFive}} µg/m³ iken model düşük tahmin eder
- Tablo: `paper/tables/rq1_extreme.md`; ortalama hata (gerçek eksi tahmin) 24 saatte {{nExtBiasMtwobHTwentyFour}} µg/m³

## B3. LOSO: model {{nLosoStations}} istasyonun {{nLosoBetterHOne}} / {{nLosoBetterHSix}} / {{nLosoBetterHTwentyFour}}'inde görülmeden de persistence'ı geçer (1/6/24 sa)
- Tablo: `paper/tables/rq1_loso.md`

## B4. RQ4: ham aralık kapsaması {{nCovRawHOne}}, kalibre {{nCovCalHOne}} (1 sa); aşırı hedeflerde 24 saatte yalnızca {{nCovExtCalHTwentyFour}}
- Şekil: `../reports/figures/rq4_uncertainty.png`; tablo: `paper/tables/rq4_coverage.md`

## B5. Literatür karşılaştırması: ağ ve veri kalitesi etkisini tahminle birlikte ölçen çalışma bulamadık (taramamızda)
- Tablo: makale Tablo I (`paper/main.tex`)

## B6. Senaryo Kontrol: {{nScnConfirmed}} / {{nScnTotal}} hipotez doğrulandı, {{nScnRefuted}} çürütüldü
- Şekil: `../reports/figures/scenarios_ab.png`, `../reports/figures/scenarios_edge.png`; tablo: `paper/tables/scenarios.md`

## B7. Güvenlik: iki denetimde açıklar düzeltildi, MQTT ve API artık giriş istiyor
- İlk tarama: pano HTML enjeksiyonu, ağa açık pano, API'de Host/Origin denetimi yok; `tests/unit/test_security.py`
- İkinci denetim (canlı saldırı testi): tek mesajla veri girişinin durması, yabancı sitenin panoyu sürebilmesi (CORS), doğrulanmayan istasyon adı, sınırsız istek boyutu; `tests/unit/test_security_hardening.py`
- Erişim denetimi: 6 bileşen rolü, rol başına konu listesi (komutu yalnızca kontrol API'si gönderir), API'de Bearer anahtarı; `tests/integration/test_mqtt_auth.py`
- Kalan sınır: trafik şifresiz (yalnızca yerel), 12 cihaz tek rolü paylaşır; `SECURITY.md`
