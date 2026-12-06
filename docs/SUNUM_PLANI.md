# Sunum öncesi plan (6 – 20 Aralık 2026)

Hocanın tek şartı: güzel bir sunum, "neyi neden kullandınız" açık olsun. Bu yüzden yeni özellik yok; kalan süre
kurulumu, sunumu ve yedekleri sağlamlaştırmaya gidiyor. Her adımın bitiş kanıtı yazılı.

## Durum (6 Aralık)

| Adım | Durum | Kanıt |
|---|---|---|
| MQTT kimlik doğrulama ve rol bazlı konu denetimi | bitti | `tests/integration/test_mqtt_auth.py`, iki broker |
| API anahtarı (Bearer) | bitti | `tests/unit/test_control_api.py` |
| "▶ Planlı akışı başlat" düğmesi | bitti | `tests/unit/test_dashboard_app.py`, temiz klonda elle denendi |
| Hash kilitli ortam (`requirements.lock`) | bitti | temiz klon, Python 3.11: `pip check` temiz |
| Docker imajı ve compose | bitti | imaj yerelde kuruldu ve çalıştı |
| Makale sınırlaması, slaytlar, Q&A, kılavuz güncel | bitti | commit `f12c3c9`, CI yeşil |
| Temiz klon kurulum testi | bitti | 502 test geçti, demo başladı, uyarılar geldi |

## Hafta 2

**14 Aralık (Pzt): kod dondurma.** Bundan sonra yalnızca hata düzeltme. Dondurma günü: `ruff`, `mypy`, birim ve
entegrasyon testleri, `python -m scripts.check_paper`, `python -m scripts.make_pptx --check`, GitHub CI yeşil.

**15 Aralık: ikinci bilgisayarda kurulum.** Temiz bir Windows'ta `fullbaslat.cmd` çift tıkla. Beklenen: Python 3.11
seçilir, kilit dosyası kurulur, veri ve model iner, pano açılır. Başaramazsa Docker yolu: `docker compose up`.
Kanıt: ekran görüntüsü + süre. Ayrıca CI'ın son koşusu yeşil.

**16 Aralık: yedekler.**
1. Slaytların PDF'i (`slides/airq_iot_sunum.pdf`), PowerPoint'ten dışa aktar; slayt kaymalarına bak.
2. Yedek video: `slides/demo_backup.mp4` var; yeni durumla (Planlı akışı başlat düğmesi) sesli anlatımlı kayıt.
   Kaydı Furkan yapar (kendi sesi), ben akışı yazarım.
3. Tek sayfalık demo akış kartı (`docs/DEMO_KARTI.md`): hangi düğme, ne zaman, ne söylenecek.
4. Sunum bilgisayarında bu klasörün tamamı + PDF + video USB'de de dursun.

**17 – 18 Aralık: prova.** Süreli iki tam prova (hedef 12–15 dk, demo dahil). Projeksiyon çözünürlüğünde (1280×720 ve
1920×1080) pano ve slaytlar okunuyor mu? Soruları `slides/qa.md`'den karışık sor-cevapla. Yalnızca hata düzeltme.

**19 Aralık: sürüm.** `v1.0.0` etiketi ve Release **yalnızca açık onayla**. Onay gelmeden etiket yok.

## Kesme sırası (zaman daralırsa)

1. Docker yolu denemesi (ikinci bilgisayarda `fullbaslat` çalışıyorsa gerekmez)
2. Gerçekçi hız (60×) gösterimi
3. Ek senaryolar (sıçrama, yerel, bölgesel): zorunlu dört senaryo kalır
4. Sürüm etiketi ve Release

Asla kesilmeyecekler: çalışan demo ya da yedek video, makale sayıları `reports/`'tan, "neyi neden" cevapları.

## Kullanıcı yapacaklar

- [ ] `paper/main.tex` Overleaf'te güncel (6 Aralık'ta yüklendi)
- [ ] 16 Aralık: sesli yedek video kaydı
- [ ] 15 Aralık: ikinci bilgisayar kurulum testi
- [ ] Yedek klasörü `airq-iot-yedek-gmail-oncesi` memnun kalınca sil
- [ ] 19 Aralık: Release için açık onay (ya da vazgeç)
