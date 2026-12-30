import math

import frappe
from frappe.tests.utils import FrappeTestCase


def malzeme(ad, tip, fiyat, pb="TRY", en=0):
	if not frappe.db.exists("Tabela Malzeme", ad):
		frappe.get_doc({"doctype": "Tabela Malzeme", "malzeme_adi": ad, "hesap_tipi": tip, "birim_fiyat": fiyat, "para_birimi": pb, "tabaka_eni": en}).insert()
	return ad


def islem(ad, tip, dakika=0, ucret=0, kisi=1):
	if not frappe.db.exists("Tabela Islem", ad):
		frappe.get_doc({"doctype": "Tabela Islem", "islem_adi": ad, "ucret_tipi": tip, "dakika": dakika, "birim_ucret": ucret, "kisi": kisi}).insert()
	return ad


class TestTabelaHesabi(FrappeTestCase):
	def setUp(self):
		a = frappe.get_doc("Tabela Ayarlari")
		a.update({"dolar_kuru": 40, "euro_kuru": 50, "cnc_dakika": 20, "el_dakika": 10, "kar_adet": 80, "kar_musteri": 50, "kar_reklamci": 30, "vergi_orani": 25, "varsayilan_urun": None})
		a.save()

	def hesap(self, **kw):
		return frappe.get_doc({"doctype": "Tabela Hesabi", "baslik": "Deneme", "en_cm": 200, "boy_cm": 100, "adet": 2,
			"malzemeler": [
				{"malzeme": malzeme("T Pleksi", "Alan (m²)", 1000, en=1.5), "uzunluk": 2, "fire": 10},
				{"malzeme": malzeme("T Led", "Adet", 1.5, "USD"), "uzunluk": 10},
			],
			"iscilikler": [
				{"islem": islem("T Cnc", "CNC", 1), "miktar": 30},
				{"islem": islem("T Montaj", "El İşçiliği", 30, kisi=2), "miktar": 2},
				{"islem": islem("T Kablo", "Birim Ücret", ucret=24), "miktar": 5},
			],
			"fasonlar": [{"fason_isi": "Fırın Boya", "tutar": 280}], **kw}).insert()

	def test_hesap(self):
		d = self.hesap()
		self.assertEqual((d.malzeme_toplam, d.iscilik_toplam, d.fason_toplam), (3900, 1920, 280))
		self.assertEqual((d.maliyet, d.adet_maliyet, d.m2_maliyet), (6100, 3050, 1525))
		self.assertEqual((d.satis_adet, d.satis_musteri, d.satis_reklamci), (5490, 2287.5, 1982.5))
		self.assertEqual((d.satis, d.kar, d.vergi, d.net_kalan), (10980, 4880, 1220, 3660))

	def test_kur_degisince_eski_hesap_sabit(self):
		d = self.hesap()
		frappe.db.set_single_value("Tabela Ayarlari", "dolar_kuru", 80)
		frappe.clear_document_cache("Tabela Ayarlari", "Tabela Ayarlari")
		d.reload()
		d.save()
		self.assertEqual(d.malzeme_toplam, 3900)
		d.fiyatlari_getir(hepsi=True)
		d.save()
		self.assertEqual(d.malzeme_toplam, 4500)

	def test_malzeme_degisince_fiyat_degisir(self):
		d = self.hesap()
		d.malzemeler[0].malzeme = malzeme("T Foreks", "Alan (m²)", 100, en=2)
		d.save()
		self.assertEqual((d.malzemeler[0].en, d.malzemeler[0].birim_fiyat, d.malzemeler[0].tutar), (2, 100, 440))

	def test_adet_basina(self):
		d = self.hesap(adet_basina=1)
		self.assertEqual((d.malzeme_toplam, d.iscilik_toplam, d.fason_toplam), (7800, 3840, 280))

	def test_eksi_deger(self):
		self.assertRaises(frappe.ValidationError, self.hesap, adet=0)


SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="1000mm" height="500mm" viewBox="0 0 1000 500">
<style>.a{fill:#E31E24}.b{fill:#FFFFFF}</style>
<rect class="b" width="1000" height="500"/>
<path class="a" fill-rule="evenodd" d="M50 50h300v400h-300z M100 100h200v300h-200z"/>
<rect class="a" x="500" y="50" width="300" height="400"/></svg>"""


class TestSvgHesabi(FrappeTestCase):
	def setUp(self):
		TestTabelaHesabi.setUp(self)
		self.m = lambda ad, **kw: frappe.db.set_value("Tabela Malzeme", ad, kw) or frappe.clear_document_cache("Tabela Malzeme", ad) or ad

	def cizimli(self, svg=SVG, **kw):
		from frappe.utils.file_manager import save_file
		url = save_file(f"t-{frappe.generate_hash(length=6)}.svg", svg.encode(), None, None, is_private=1).file_url
		return frappe.get_doc({"doctype": "Tabela Hesabi", "baslik": "Svg", "adet": 1, "svg_dosya": url, **kw}).insert()

	def test_gruplar_ve_olcu(self):
		d = self.cizimli()
		self.assertEqual((d.en_cm, d.boy_cm, len(d.gruplar)), (100, 50, 2))
		k = next(g for g in d.gruplar if "E31E24" in g.grup)
		self.assertEqual((k.parca, round(k.alan_m2, 4), round(k.cevre_m, 3), round(k.dis_cevre_m, 3)), (2, 0.18, 3.8, 2.8))

	def test_satirlar_cizimden(self):
		pl = self.m(malzeme("S Pleksi", "Alan (m²)", 1000, en=1.35), olcu="Yerleşim (tabaka)", katsayi=1)
		led = self.m(malzeme("S Led", "Adet", 10), olcu="Harf Alanı (m²)", katsayi=100, led=1, watt=1.2)
		tr = self.m(malzeme("S Trafo", "Adet", 500), olcu="LED Gücü (W)", katsayi=1.2, watt=20)
		d = self.cizimli(adet=2)
		k = next(g.grup for g in d.gruplar if "E31E24" in g.grup)
		for ad in (pl, led, tr):
			d.append("malzemeler", {"malzeme": ad, "grup": k})
		d.append("iscilikler", {"islem": islem("S Cnc", "CNC", 1), "grup": k, "olcu": "Harf Çevresi (m)"})
		d.save()
		p, l, t = d.malzemeler
		# 4 adet 300×400 parça 1350 ene yan yana sığar: en az 300 + 2×10 kenar
		self.assertTrue(0.32 <= p.uzunluk <= 0.45, p.uzunluk)
		self.assertAlmostEqual(p.tutar, round(p.uzunluk * 1.35, 3) * 1000, 1)
		self.assertEqual((l.uzunluk, t.uzunluk), (36, math.ceil(36 * 1.2 * 1.2 / 20)))
		self.assertAlmostEqual(d.iscilikler[0].tutar, 7.6 * 20, 1)
		onceki = d.maliyet
		d.remove(d.malzemeler[2])
		d.save()
		self.assertAlmostEqual(d.maliyet, onceki - 1500, 2)

	def test_haric_grup(self):
		d = self.cizimli()
		d.append("iscilikler", {"islem": islem("S Cnc", "CNC", 1), "olcu": "Parça Sayısı"})
		d.save()
		self.assertEqual(d.iscilikler[0].miktar, 3)
		next(g for g in d.gruplar if "FFFFFF" in g.grup).dahil = 0
		d.save()
		self.assertEqual(d.iscilikler[0].miktar, 2)

	def test_olcek(self):
		d = self.cizimli(svg_olcek="10")
		self.assertEqual((d.en_cm, d.boy_cm), (1000, 500))

	def test_yazi_uyarisi(self):
		d = self.cizimli(SVG.replace("</svg>", "<text>A</text></svg>"))
		self.assertIn("Ctrl+Q", d.uyarilar)

	def test_onizleme_kaydetmez(self):
		from tabela_app.tabela.doctype.tabela_hesabi.tabela_hesabi import cizim_resmi, onizle
		d = self.cizimli()
		d.append("iscilikler", {"islem": islem("S Cnc", "CNC", 1), "olcu": "Tabela Adedi", "name": "yeni-1"})
		s = onizle(frappe.as_json(d))
		self.assertEqual(s["toplam"]["maliyet"], 20)
		self.assertEqual(frappe.db.get_value("Tabela Hesabi", d.name, "maliyet"), 0)
		self.assertIn("<svg", cizim_resmi(frappe.as_json(d)))

	def test_urun_ekle(self):
		from tabela_app.tabela.doctype.tabela_hesabi.tabela_hesabi import urun_ekle
		s = frappe.get_doc({"doctype": "Tabela Hesabi", "baslik": "Ürün", "sablon": 1, "adet": 1,
			"iscilikler": [{"islem": islem("S Cnc", "CNC", 1), "olcu": "Parça Sayısı", "katsayi": 2}]}).insert()
		d = self.cizimli()
		k = next(g.grup for g in d.gruplar if "E31E24" in g.grup)
		urun_ekle(d.name, s.name, k)
		d.reload()
		self.assertEqual((d.iscilikler[0].grup, d.iscilikler[0].miktar, d.maliyet), (k, 4, 80))
		urun_ekle(d.name, s.name)
		d.reload()
		self.assertEqual((len(d.iscilikler), d.maliyet), (2, 200))
		urun_ekle(d.name, s.name, yerine=1)
		d.reload()
		self.assertEqual((len(d.iscilikler), d.maliyet), (1, 120))

	def test_varsayilan_urun_kendiliginden_gelir(self):
		s = frappe.get_doc({"doctype": "Tabela Hesabi", "baslik": "Ürün", "sablon": 1, "adet": 1,
			"iscilikler": [{"islem": islem("S Cnc", "CNC", 1), "olcu": "Parça Sayısı"}]}).insert()
		a = frappe.get_doc("Tabela Ayarlari")
		a.varsayilan_urun = s.name
		a.save()
		d = self.cizimli()
		self.assertEqual((len(d.iscilikler), d.maliyet), (1, 60))
		d.save()
		self.assertEqual(len(d.iscilikler), 1)

	def test_tabakaya_bolunur(self):
		from tabela_app.tabela.doctype.tabela_hesabi.tabela_hesabi import cizim_resmi
		pl = self.m(malzeme("S Kisa", "Alan (m²)", 1000, en=0.6), olcu="Yerleşim (tabaka)", katsayi=1, tabaka_boyu=0.5)
		d = self.cizimli()
		k = next(g.grup for g in d.gruplar if "E31E24" in g.grup)
		d.append("malzemeler", {"malzeme": pl, "grup": k})
		d.save()
		# 300×400 iki parça 580×480 kullanılabilir alana birlikte sığmaz
		self.assertTrue(0.6 < d.malzemeler[0].uzunluk <= 1, d.malzemeler[0].uzunluk)
		self.assertIn("Tabaka 2: 60 × 50 cm", cizim_resmi(frappe.as_json(d)))

	def test_ust_uste_binen_ek(self):
		# Ç kuyruğu gibi: gövdeye 50 mm giren çubuk göbek değil, aynı parçadır
		d = self.cizimli(SVG.replace('<rect class="a" x="500" y="50" width="300" height="400"/>',
			'<path class="a" d="M500 50h300v300h-300z M600 300h100v150h-100z"/>'))
		k = next(g for g in d.gruplar if "E31E24" in g.grup)
		self.assertEqual(k.parca, 2)
		self.assertAlmostEqual(k.alan_m2, 0.06 + 0.09 + 0.01, 3)
		self.assertAlmostEqual(k.dis_cevre_m, 1.4 + 1.2 + 0.2, 2)

	def test_malzemesiz_de_tabaka_gorunur(self):
		from tabela_app.tabela.doctype.tabela_hesabi.tabela_hesabi import cizim_resmi
		d = self.cizimli()
		r = cizim_resmi(name=d.name)
		self.assertIn("Tabaka 1: 135 × 305 cm", r)
		self.assertIn("fiyata girmez", r)
		self.assertNotIn('fill="#FFFFFF"', r)
