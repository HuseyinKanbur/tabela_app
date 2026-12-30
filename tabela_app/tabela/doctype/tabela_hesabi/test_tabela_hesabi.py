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
		a.update({"dolar_kuru": 40, "euro_kuru": 50, "cnc_dakika": 20, "el_dakika": 10, "kar_adet": 80, "kar_musteri": 50, "kar_reklamci": 30, "vergi_orani": 25})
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
