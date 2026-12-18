# Gündem

Her sabah 07:00'de (TR) seçtiğin konulardan Türkçe gündem özeti üretir ve bir web sayfası olarak yayınlar. Ücretsiz, sunucusuz.

Özetler Gemini ücretsiz katmanıyla hazırlanır: GitHub'da `GEMINI_API_KEY` adlı gizli değer (Settings > Secrets and variables > Actions) tanımlı olmalı. Anahtar yoksa ya da limit dolarsa otomatik olarak daha basit cümle seçme yöntemine düşer.

Çalışma şekli: GitHub Actions `build.py` çalıştırır, RSS'leri çeker, aynı olayı anlatan haberleri kümeler, çok kaynakta çıkanları öne alır, kaynak açıklamalarından özet seçer ve `docs/data/` altına JSON yazar. GitHub Pages `docs/` klasörünü yayınlar.

## Kurulum (5 dk)

1. GitHub'da **public** yeni repo aç (ör. `gundem`). Pages ücretsiz sadece public repoda çalışır.
2. Bu klasörün tüm içeriğini (`.github` gizli klasörü dahil) repoya yükle.
3. Repo > **Settings > Pages**: Source = *Deploy from a branch*, Branch = `main`, klasör = `/docs`.
4. Repo > **Settings > Actions > General > Workflow permissions**: *Read and write permissions* seç.
5. Repo > **Actions > Günlük özet > Run workflow**. Bitince `https://KULLANICI.github.io/gundem/` açılır.

Sonra her sabah kendiliğinden güncellenir. Telefonda siteyi tarayıcıdan "Ana ekrana ekle" yap.

## Özelleştirme

Her şey `config.toml` içinde: konu ekle/çıkar, RSS adresi değiştir, `keywords` ile filtrele, haber sayısını ayarla.
Actions günlüğünde `WARN` görürsen o RSS adresi çalışmıyordur, adresini düzelt veya sil.

## Bilinen sınırlar

- Özet, kaynakların RSS açıklamalarından cümle seçer (çevrim/yeniden yazım yok). Açıklaması kısa olan sitelerde özet kısa kalır.
- Küme eşleştirme başlık ve açıklama kelime benzerliğine dayanır, bazen aynı haberi ayrı gösterebilir.
- GitHub zamanlayıcısı birkaç dakika, yoğun saatte daha fazla gecikebilir. 60 gün hiç repo etkinliği olmazsa zamanlama durur; her gün commit atıldığı için normalde sorun olmaz.
- Testler: `python test_build.py`
