import frappe
from frappe.model.document import Document
from frappe.utils import cint, flt


class TabelaIstasyon(Document):
	def validate(self):
		if not self.fason and (cint(self.kisi) < 1 or not 0 < flt(self.gunluk_saat) <= 24):
			frappe.throw("Kişi en az 1, günlük çalışma 0 ile 24 saat arasında olmalı.")
