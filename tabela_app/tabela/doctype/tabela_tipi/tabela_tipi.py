import frappe
from frappe.model.document import Document


class TabelaTipi(Document):
	def validate(self):
		gorulen = set()
		for satir in self.asamalar:
			if satir.asama in gorulen:
				frappe.throw(f"{satir.asama} aşaması iki kez eklenmiş.")
			gorulen.add(satir.asama)
