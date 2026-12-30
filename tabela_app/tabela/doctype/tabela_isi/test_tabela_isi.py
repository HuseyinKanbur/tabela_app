import frappe
from frappe.tests.utils import FrappeTestCase

from tabela_app.tabela.doctype.tabela_isi.tabela_isi import asama_islemi


class TestTabelaIsi(FrappeTestCase):
	def yeni(self, isik="Önden Işıklı"):
		return frappe.get_doc({"doctype": "Tabela Isi", "baslik": "Deneme", "tabela_tipi": "Lightbox", "isik_tipi": isik}).insert()

	def test_isiksiz_iste_led_yok(self):
		self.assertNotIn("LED Montaj", [a.asama for a in self.yeni("Işıksız").asamalar])
		self.assertIn("LED Montaj", [a.asama for a in self.yeni().asamalar])

	def test_tam_akis(self):
		doc = self.yeni()
		self.assertEqual((doc.durum, doc.guncel_asama), ("Planlandı", "Kesim"))
		self.assertRaises(frappe.ValidationError, asama_islemi, doc.name, "Bitir")
		for a in doc.asamalar:
			asama_islemi(doc.name, "Başla", a.asama)
			asama_islemi(doc.name, "Bitir", a.asama)
		doc.reload()
		self.assertEqual(doc.durum, "Montaja Hazır")
		asama_islemi(doc.name, "Teslim")
		self.assertEqual(frappe.db.get_value("Tabela Isi", doc.name, "guncel_asama"), "Teslim Edildi")

	def test_beklet(self):
		doc = self.yeni()
		asama_islemi(doc.name, "Başla")
		asama_islemi(doc.name, "Beklet", neden="Malzeme yok")
		self.assertRaises(frappe.ValidationError, asama_islemi, doc.name, "Bitir")
		asama_islemi(doc.name, "Devam")
		doc.reload()
		self.assertEqual((doc.durum, doc.asamalar[0].durum), ("Üretimde", "Durduruldu"))

	def test_elle_degisiklik_engellenir(self):
		doc = self.yeni()
		doc.guncel_asama = "Boya"
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_paralel_asamalar(self):
		doc = self.yeni()
		for a in doc.asamalar:
			if a.asama in ("Kaynak", "Boya"):
				frappe.db.set_value("Tabela Isi Asama", a.name, "grup", 2)
		asama_islemi(doc.name, "Başla", "Kesim")
		self.assertRaises(frappe.ValidationError, asama_islemi, doc.name, "Başla", "Kaynak")
		asama_islemi(doc.name, "Bitir", "Kesim")
		asama_islemi(doc.name, "Başla", "Kaynak")
		asama_islemi(doc.name, "Başla", "Boya")
		asama_islemi(doc.name, "Bitir", "Boya")
		doc.reload()
		self.assertEqual(doc.guncel_asama, "Kaynak")
		boya = next(x for x in doc.fasonlar if x.fason_isi == "Fırın Boya")
		self.assertTrue(boya.gonderim and boya.donus)

	def test_plan_kapasiteyi_asmaz(self):
		from tabela_app.tabela.planlama import hesapla
		ilk = self.yeni()
		for _ in range(3):
			d = self.yeni()
			frappe.db.set_value("Tabela Isi Asama", d.asamalar[0].name, "plan_dk", 700)
		_, dolu, ist, _ = hesapla()
		for ad, gunler in dolu.items():
			kapasite = ist[ad].kisi * ist[ad].gunluk_saat * 60
			self.assertTrue(all(v <= kapasite + 0.1 and g.weekday() != 6 for g, v in gunler.items()))
		self.assertGreaterEqual(sum(dolu["CNC Router"].values()), 2100)

	def test_hesaptan_is(self):
		from tabela_app.tabela.doctype.tabela_hesabi.test_tabela_hesabi import TestTabelaHesabi, islem
		from tabela_app.tabela.doctype.tabela_isi.tabela_isi import hesaptan_is
		TestTabelaHesabi.setUp(self)
		h = TestTabelaHesabi.hesap(self, tabela_tipi="Lightbox", isik_tipi="İçten Işıklı")
		frappe.db.set_value("Tabela Islem", islem("T Cnc", "CNC"), {"asama": "Büküm", "istasyon": "Ezbender"})
		frappe.clear_document_cache("Tabela Islem", "T Cnc")
		d = hesaptan_is(h)
		self.assertEqual((d.plan_malzeme, d.plan_iscilik, d.plan_fason, d.plan_maliyet), (3900, 1920, 280, 6100))
		self.assertEqual([a.asama for a in d.asamalar][:3], ["Kesim", "Büküm", "Kaynak"])
		self.assertEqual((d.asamalar[1].plan_dk, d.asamalar[1].istasyon, d.sabit_iscilik), (30, "Ezbender", 120))
		self.assertEqual(sum(a.plan_dk for a in d.asamalar), 150)
		d.asamalar[0].sure_dk = 10
		d.malzeme_girildi = 1
		d.malzemeler[0].gercek_miktar = 4
		d.save()
		self.assertEqual((d.gercek_malzeme, d.gercek_iscilik, d.gercek_fason), (4600, 320, 280))
