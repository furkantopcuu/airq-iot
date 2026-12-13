# Konuşmacı notları

Ezber metin değil, anahtar noktalar listesi (TALIMAT §12.0): her slaytı kendi cümlelerinle anlat. Her teknik slaytta
**Söyle:** satırı, hocanın istediği "neyi neden kullandınız" cümlesidir. Bu dosya `slides/src/notes.src.md`'den
üretilir; sayılar `paper/numbers.tex` makrolarından gelir.

## 1. Başlık (0,3 dk)
- Kendini ve ortağını tanıt; dersin adı: Nesnelerin İnterneti
- Tek cümle: "Hava kirliliği tahminini, ölçümü taşıyan IoT hattıyla birlikte ölçtük."

## 1a. Projemiz ne (0,5 dk)
- Tek nefeste: "12 sanal cihaz gerçek hava ölçümlerini MQTT ile gönderiyor; sistem bunları denetliyor, kaydediyor, saatler sonrasını tahmin ediyor ve uyarıyor."
- Sunum sırasını göster: veri, IoT, makine öğrenmesi ve sonuçları, demo, ağ testleri
- **Söyle:** "Önce veriyi, sonra sistemi, sonra modeli ve sonuçlarını anlatacağız; ardından demo ve ağ testleri."

## 3a. Veri seti (0,7 dk)
- Sayıları söyle: {{nDataStations}} istasyon, her biri {{nDataHours}} saat, toplam {{nDataRows}} satır; Mart 2013 - Şubat 2017
- Tabloyu satır satır okuma: "ilk satır hedefimiz PM2.5; PM10, SO₂, NO₂, CO, O₃ diğer kirleticiler; altı sütun hava durumu"
- Eksik değer: PM2.5'te %{{nDataMissingPct}}, CO'da %{{nMissCo}}; eksikleri yalnızca geçmişe bakarak en çok {{nFfillLimit}} saat doldururuz
- Her satırın zaman damgası ve istasyon adı var; rüzgâr yönü 16 yönlü harf, biz sin ve cos'a çeviririz
- **Söyle:** "Fiziksel sensörümüz yok; ama gerçek ölçümler ve gerçek haze olayları var. Sentetik veri bu olayları taşımaz."

## 3b. Veri ön işleme (0,7 dk)
- 6 adımı sırayla, birer cümle: birleştir, saatleri tamamla, rüzgârı sayıya çevir, eksikleri işaretle, en çok {{nFfillLimit}} saat doldur, hedefi doldurma
- Neresi kullanıldı: bütün istasyonlar ve bütün sütunlar; eğitim {{nRowsTrain}}, doğrulama {{nRowsVal}}, test {{nRowsTest}} satır
- Satır silmedik; hedefi ölçülmemiş saatler yalnızca eğitim ve değerlendirmeye girmez
- **Söyle:** "Doldurma yalnızca geçmişe bakar; gerçek sistem geleceği bilemez."

## 4. Mimari (0,8 dk)
- Şekli soldan sağa izle: cihaz → broker → edge → ingest/SQLite → tahmin → API → pano
- Komut kanalını göster: aynı hat, ters yön
- **Söyle:** "Fiziksel sensörümüz yok; gerçek ölçümleri sanal cihazlarla yeniden oynatıyoruz. Bu emülasyon, saha çalışması değil."

## 6a. Neyi neden kullandık (her tablo 0,4 dk)
- İki tablo var: biri IoT bölümünün, biri makine öğrenmesi bölümünün sonunda. Satır satır okuma; 3 örnek seç: MQTT, SQLite, LightGBM
- Hazırlıklı ol: her satırın arkasında `docs/NEDEN.md` girişi var; jüri hangisini sorarsa oradan anlat
- **Söyle:** "Her seçimin alternatifini de değerlendirdik; tabloda ikinci sütun seçmediğimiz yol."

## 6b. Tahmin modeli: girdiler ve çıktı (0,7 dk)
- Girdi: {{nFeatTotal}} sayı; yedi grup. Hepsi t anında ya da öncesinde biliniyor
- En önemli üç fikir: PM2.5'in kendi geçmişi, komşu istasyonların ortalaması, meteoroloji
- Çıktı: 1, 6 ve 24 saat sonrası; her ufuk için ayrı model; belirsizlik için q10, q50, q90
- Karşılaştırma tabanı persistence: "yarın bugünkü gibi olur" (ŷ = PM2.5(t))
- **Söyle:** "Aynı özellik fonksiyonu eğitimde ve canlı sistemde çalışıyor; parite testiyle denetliyoruz."

## 6c. Erken uyarı kuralı (0,6 dk)
- Kural tek satır: tahmin > eşik − δ ise uyar; eşikler 75 ve 150 µg/m³
- δ'yı doğrulamada F2 ile seçeriz; F2 olayı kaçırmaya ağırlık verir (β={{nBeta}})
- Uyarıdan sonra {{nCooldownH}} saat soğuma: aynı olay için art arda alarm yok
- **Söyle:** "Olay kaçırmak yanlış alarmdan pahalı olduğu için duyarlılığa ağırlık verdik."

## 8a. Sonuç tablosu (0,7 dk)
- Komşu satırlarını göster: komşu istasyon bilgisi 1 ve 6 saatte hatayı %{{nAblKelevenHOne}} ve %{{nAblKelevenHSix}} düşürür (ayrıntı yedekte)
- Tabloyu iki cümleyle oku: "En altta demodaki model; en üstte 'şimdiki değer aynen kalır' tahmini."
- 1 saatte RMSE {{nRmsePersistHOne}}'ten {{nRmseMtwobHOne}}'e, 6 saatte {{nRmsePersistHSix}}'den {{nRmseMtwobHSix}}'e, 24 saatte {{nRmsePersistHTwentyFour}}'den {{nRmseMtwobHTwentyFour}}'e
- 24 saatte R² {{nRTwoMtwobHTwentyFour}}: uzun ufuk zor, bunu saklama
- **Söyle:** "Güçlü bir basit rakibi her ufukta geçtik; en çok kazanç kısa ve orta ufukta kullanışlı."

## 9. RQ2 (0,7 dk)
- Kuralı bir cümlede: tahmin eşiğin δ altına inince uyar; δ doğrulamada, F2 ile
- 1 ve 6 saatte iyi; 24 saatte persistence'ın gerisinde: dürüstçe söyle
- q90 uyarı: recall artar, yanlış alarm da artar (takas)
- **Söyle:** "Olay kaçırmak yanlış alarmdan pahalı olduğu için F2 kullandık."

## 7. Canlı demo (3 dk)
- Başlatma: tek komut; bu sırada bir cümle: "Beş süreç ayağa kalkıyor"
- Demoyu sunumdan 3-4 dakika önce aç: ısınma bitince duraklar. Sırada: senaryoyu seç, "Senaryoyu çalıştır", sonra "▶ Devam"
- A) `gercek_haze_replay`: tahmin yükselir, uyarı epizottan önce çıkar; sonra `sensor_takilmasi`: edge kapalı/açık farkı; `cihaz_kopmasi`: kartlar offline (LWT); `ag_bozulmasi`: teslim oranı düşer, sistem çalışır
- B) Serbest test: jüriden istasyon ve değer iste; geçersiz değer reddedilir; "Sıfırla" her zaman çalışır
- Çökerse: `--offline` + GIF + ekran görüntüleri; panik yok, "yedek planımız var" de
- **Söyle:** "Komut da MQTT'den gidiyor: cihaz uygular, ack ile yanıtlar."

## 10. RQ3 (0,8 dk)
- %20 kayıpta 1 saatlik hata artışı +{{nDmgTwenty}} µg/m³: tahmin yavaş bozulur
- Asıl bulgu: {{nSpeedSlow}}× hızda servis geride kalıyor ({{nBehindTwenty}}/{{nRunsTwenty}} koşu)
- Edge filtresi: persistence'ta %{{nRobRecPersistHOne}}, LightGBM'de %{{nRobRecMtwobHOne}} geri kazanım; her modelde aynı etki değil
- **Söyle:** "Ağı yazılımla emüle ettik: kontrollü ve tekrarlanabilir; gerçek ağ değil."

## 12. Sonuç (0,4 dk)
- Sınırlamaları tek cümleyle söyle: emülasyon, tek şehir, şifresiz yerel trafik (ayrıntı yedekte)
- Tek cümle özet + gelecek çalışma (saha testi, TLS, GNN)
- Depo ve makale adresini göster

## 13. Sorular
- `slides/qa.md`'yi hazır tut; bilmediğini "ölçmedik" diye söyle, uydurma

---

# Yedeğe alınan slaytlar (sorulursa)

## 2. Problem (yedek)
- PM2.5 izleme düşük maliyetli sensör ağlarına dayanıyor; tahmin ve erken uyarı karar için gerekli
- Sensörler bozulur, mesajlar kaybolur: çoğu çalışma bunu hiç ölçmez
- **Söyle:** "Model iyi olsa bile hat bozulursa uyarı çalışır mı? Bunu ölçtük."
- Geçiş: "Bunun için bir sistem kurduk."

## 3. Sorular ve katkılar (yedek)
- RQ1-RQ4'ü sırayla say; ayrıntıya girme
- Katkılar: K1 sızıntısız tahmin ve ablasyon, K2 erken uyarı, K3 ağ ve veri kalitesinin etkisi
- Dürüst ifade: "Taramamızda bu birleşimi ölçen bir hava kalitesi çalışması bulamadık" ("ilk" deme)

## 6. Verinin bölünmesi (yedek)
- Zaman sırasıyla: önce eğitim, sonra doğrulama, en son test; karıştırma yok
- "R²=0,99 gören sızıntıdan şüphelenmeli": rastgele bölme, tüm veride ölçekleme
- Test dönemi bir kez; tek istisnayı bilerek söyle (yeniden üretilebilirlik düzeltmesi, makalede yazılı)
- **Söyle:** "Gerçek sistem geleceği bilmez; modelin de bilmemesini testlerle zorunlu kıldık."

## 5. MQTT tasarımı ve edge (yedek)
- Neden MQTT: hafif, yayıncı-abone, cihaz kopmasını kendisi bildirir (LWT)
- QoS 1: mesaj kaybolmasın; bedeli tekrar; idempotent kayıt zararsız kılar; tekrar oranı {{nDupRateMax}}
- Edge: bozuk değeri sunucuya varmadan işaretler; filtre açıkken `null`
- **Söyle:** "QoS 0'da kayıp sessiz olurdu; QoS 1'in tekrarını kayıt anında eliyoruz."

## 5a. MQTT konu ağacı (yedek)
- Konu adı bir adrestir: `airq/raw/Dongsi/telemetry` "Dongsi'nin ham ölçümü" demek
- QoS 1: ölçüm, durum, uyarı, komut; QoS 0: heartbeat ve edge istatistiği (kaybı önemli değil)
- Retained yalnızca durumda: yeni abone son durumu hemen görür; LWT cihaz çökerse `offline` yazar
- Her bileşen kendi kullanıcısıyla girer: cihaz komut gönderemez, uyarıyı yalnızca tahminci yayınlar
- **Söyle:** "Mesajın kime gideceğini konu adı, ne kadar güvenli teslim edileceğini QoS belirler."

## 5b. Bir ölçümün yolculuğu (yedek)
- Soldaki mesajı göster: gerçek bir satır, JSON; `seq` sıra numarası, `sent_at` gecikmeyi ölçmek için
- Sağdaki 6 durağı sırayla anlat; her durak ayrı süreç: biri çökerse diğerleri sürer
- Edge bozuk değeri sunucuya varmadan işaretler; ingest tekrar gelen mesajı ikinci satır yapmaz
- Tahminci komşu istasyonların aynı saat ölçümünü en çok 500 ms bekler; eğitimdeki aynı özellik kodunu kullanır
- **Söyle:** "Cihazdan veritabanına medyan {{nLatDbMedian}} ms: hat hızlı; ağ bozulunca ne olduğunu ölçtük."

## 7a. Demo nasıl çalışıyor (yedek)
- 7 süreç: broker, filo (12 sanal cihaz), edge, ingest, tahminci, API, pano; `fullbaslat.ps1` tek komutla açar
- Gerçek kayıt saniyede bir saat hızıyla oynar; ısınmadan sonra demo duraklar, "Planlı akışı başlat" ile başlar
- Panoda: kartlar, ağ görünümü, uyarılar, sistem sağlığı, Senaryo Kontrol
- **Söyle:** "Cihazlar gerçek ölçümleri aynı MQTT protokolüyle gönderir; gerçek bir ağdaki gibi."

## 7b. Senaryo Kontrol: komut yolu (yedek)
- Düğmeye bas → API → MQTT `airq/cmd/...` → cihaz uygular → `airq/cmd/ack/...` ile yanıt
- API anahtarsız komutu reddeder; broker yalnızca `control` rolüne komut yazdırır
- Yapılabilenler: müdahale, ağ bozulması, edge filtresi açık/kapalı, hız; 7 hazır senaryo, hipotezi önceden yazılı
- **Söyle:** "Kontrol yolu da IoT'nin kendi kanalı; ayrı bir yan kapı yok."

## 8. RQ1 (yedek)
- Persistence'a göre %{{nImprMtwobHOne}} / %{{nImprMtwobHSix}} / %{{nImprMtwobHTwentyFour}}
- Komşular 1 ve 6 saatte anlamlı, 24 saatte değil
- Olumsuz sonuç söyle: aşırı olaylarda düşük tahmin, 24 saatte persistence'ın gerisinde
- **Söyle:** "Komşuların işe yaradığını varsaymadık, ablasyonla ölçtük."

## 10a. Ölçümün bulduğu kusur (yedek)
- 500 ms bekleme, çevrimdışı cihazı her saat bekletiyordu: {{nOffLatOneBefore}} s → {{nOffLatOneAfter}} s
- Mesaj kaybında düzelmez: bunu da söyle
- **Söyle:** "Bu kusuru ancak sistemi ağ koşullarıyla birlikte ölçerek bulduk."

## 11. Sınırlamalar (yedek)
- Hızlı say: emülasyon, referans veri, sentetik hata, tek şehir, şifresiz trafik
- Sınırlamayı kendin söylersen jüri sormaz

## Yedek slaytlar (B1-B7)
- Sorulursa aç: hiperparametre, aşırı olay, LOSO, RQ4, literatür, senaryolar, güvenlik
