import frappe
from frappe.model.document import Document


class TabelaMalzeme(Document):
	def validate(self):
		if self.hesap_tipi == "Alan (m²)" and not (self.tabaka_eni or 0) > 0:
			frappe.throw("Alan hesabı için tabaka enini girin.")
		if (self.birim_fiyat or 0) < 0:
			frappe.throw("Birim fiyat eksi olamaz.")
