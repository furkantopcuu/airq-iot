# Konuşmacı notları

Ezber metin değil, anahtar noktalar listesi (TALIMAT §12.0): her slaytı kendi cümlelerinle anlat. Her teknik slaytta
**Söyle:** satırı, hocanın istediği "neyi neden kullandınız" cümlesidir. Bu dosya `slides/src/notes.src.md`'den
üretilir; sayılar `paper/numbers.tex` makrolarından gelir.

## 1. Başlık (0,3 dk)
- Kendini ve ortağını tanıt; dersin adı: Nesnelerin İnterneti
- Tek cümle: "Hava kirliliği tahminini, ölçümü taşıyan IoT hattıyla birlikte ölçtük."

## 1a. Projemiz ne (0,5 dk)
- Tek nefeste: "12 sanal cihaz gerçek hava ölçümlerini MQTT ile gönderiyor; sistem bunları denetliyor, kaydediyor, saatler sonrasını tahmin ediyor ve uyarıyor."
- Önce problem (bir cümle): "Hava kirliliği ciddi bir sağlık riski; önceden haber vermek önlem almaya zaman kazandırır."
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
- Komşu satırlarını göster: komşu istasyon bilgisi 1 ve 6 saatte hatayı %{{nAblKelevenHOne}} ve %{{nAblKelevenHSix}} düşürür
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
- "Sınırlar" kutusunu kendin söyle, sorulmasını bekleme: gerçek sensör yok, tek şehir ve tek test yılı, sentetik hata, şifresiz yerel trafik
- Tek cümle özet + gelecek çalışma (saha testi, TLS, GNN)
- Depo ve makale adresini göster
