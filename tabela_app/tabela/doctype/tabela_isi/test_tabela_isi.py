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
