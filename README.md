# Tabela: ERPNext 15 ve 16 için üretim takibi ve maliyet hesabı

## Kurulum

Önce bir deneme sitesine kurun ve canlı sitenin yedeğini alın. Sonra:

```bash
bench get-app https://github.com/HuseyinKanbur/tabela_app
bench --site <site-adi> install-app tabela_app
bench --site <site-adi> migrate
bench restart
```

Uygulama özel kod içerdiği için sunucuda bench erişimi gerekir.

## Güncelleme

```bash
cd ~/frappe-bench
bench --site <site-adi> backup --with-files
git -C apps/tabela_app pull
bench build --app tabela_app
bench --site <site-adi> migrate
bench restart
```

## İlk ayar

1. Ustalara **Tabela Usta**, atölye sorumlusuna **Tabela Yonetici** rolünü verin.
2. Sattığınız tabela ürünlerinde **Tabela Tipi** alanını doldurun.
3. **Tabela Tipi** listesinden aşamaları ve tahmini süreleri düzenleyin.

## Kullanım

- Satış siparişi onaylanınca, tabela tipi olan her satır için bir **Tabela İşi** açılır.
- Usta kartta **Başla**, **Durdur** ve **Bitir** düğmelerini kullanır. Gün sonunda **Durdur** denmezse gece de süreye eklenir.
- Pano: Tabela İşi listesi > Kanban > **Tabela Üretim**. Kart sürüklenerek aşama değişmez.
- "Sadece Işıklı İşlerde" işaretli aşamalar ışıksız işlere eklenmez.

## Maliyet hesabı

- **Tabela Ayarlari**: kur, dakika ücretleri, kâr oranları. Fiyat dosyası buradan yüklenir. Bu depoda fiyat bulunmaz.
- **Tabela Hesabi**: malzeme, işçilik ve fason girilir. Kaydedince maliyet, satış ve net kalan hesaplanır.
- Fiyatlar girildiği anda sabitlenir. Kur değişince **Fiyatları Güncelle** düğmesini kullanın.
- **Reçete (BOM) Oluştur** ERPNext reçetesini, **Teklif Oluştur** taslak teklifi açar.
- Hesap ve fiyatları yalnızca Tabela Yonetici ve System Manager görür.

## İş kartı, fason ve plan

- **Teklif > Satış Siparişi** yolunda hesap iş kartına kadar taşınır: plan süre, malzeme ve maliyet kartta görünür.
- **Tabela Istasyon**: kişi, günlük saat ve fason dönüş süresi. Kapasite buradan hesaplanır.
- **Tabela Tipi** satırlarında aynı **Sıra No** verilen aşamalar aynı anda yürür.
- Fason aşamalarda **Fasona Gönder** ve **Fasondan Geldi** düğmeleri tarihleri yazar.
- Plan her gece ve yeni iş açılınca yenilenir. Elle: Tabela İşi listesi > **Yeniden Planla**.
- Raporlar: **Tabela Istasyon Doluluk**, **Tabela Is Karliligi**, **Tabela Malzeme Ihtiyaci**.

## Bu sürümde olmayanlar

QR kod, ERPNext stok hareketi ve ERPNext İş Emri (Work Order) kaydı. Süre ve maliyet Tabela İşi üzerinde izlenir.
