# Tabela: SVG'den malzeme ve fiyat hesabı

ERPNext 15 ve 16. Corel çiziminden parçaları okur, tabakaya dizer, malzemeyi, işçiliği ve satış fiyatını hesaplar.

## Kurulum

```bash
cd ~/frappe-bench
bench get-app https://github.com/HuseyinKanbur/tabela_app
bench --site <site-adi> install-app tabela_app
bench --site <site-adi> migrate
bench restart
```

## Güncelleme

```bash
cd ~/frappe-bench
bench --site <site-adi> backup --with-files
git -C apps/tabela_app pull
bench build --app tabela_app
bench --site <site-adi> migrate
bench restart
```

## Kullanım

1. **Tabela Ayarlari**: kur, dakika ücretleri, kâr oranları, parça boşluğu. Fiyat dosyası buradan yüklenir. Bu depoda fiyat bulunmaz.
2. Corel'de yazıları eğriye çevirin (Ctrl+Q), birebir ölçüde SVG kaydedin.
3. Yeni **Tabela Hesabi** açıp SVG'yi ekleyin. Parçalar renge ve katmana göre gruplanır.
4. **Ürün Ekle** ile bir ürün şablonunu bütün çizime veya tek bir gruba uygulayın. Satır ekleyip silince fiyat anında değişir.
5. **Teklif Oluştur** taslak teklif açar.

**Tabela Ayarlari > Varsayılan Ürün** seçiliyse SVG yüklenince malzeme ve işçilikler kendiliğinden gelir.

Tabaka boyu **Tabela Malzeme** kaydındadır. Boş bırakılırsa malzeme rulo gibi hesaplanır.

Kendi ürününüz için bir hesabı **Ürün Şablonu** olarak işaretleyin.

## Miktar kaynakları

| Kaynak | Anlamı |
|---|---|
| Yerleşim (tabaka) | Parçalar tabakaya dizilir, giden boy alınır |
| Harf Çevresi / Dış Çevre | Göbekler dahil / hariç kontur boyu |
| Harf Alanı, Parça Sayısı | Çizimdeki net alan ve parça sayısı |
| Kutu Alanı / Çevresi | Grubun dış ölçüsü; SVG yoksa En × Boy |
| LED Gücü | LED'lerin toplam gücünden trafo sayısı |
| Elle | Miktarı siz girersiniz |

Yerleşim tahmindir: harf göbekleri boş yer sayılmaz, parçalar 90 derece adımlarla döndürülür.
