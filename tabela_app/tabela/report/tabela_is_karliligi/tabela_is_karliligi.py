import frappe
from frappe.utils import flt


def execute(filters=None):
	f = frappe._dict(filters or {})
	kosul = {"durum": f.durum} if f.durum else {"durum": ["!=", "İptal"]}
	if f.baslangic and f.bitis:
		kosul["creation"] = ["between", [f.baslangic, f.bitis]]
	para = {"fieldtype": "Float", "precision": 2, "width": 120}
	sutunlar = [
		{"fieldname": "name", "label": "İş", "fieldtype": "Link", "options": "Tabela Isi", "width": 130},
		{"fieldname": "baslik", "label": "İş Adı", "fieldtype": "Data", "width": 220},
		{"fieldname": "durum", "label": "Durum", "fieldtype": "Data", "width": 110},
		{"fieldname": "satis", "label": "Satış", **para},
		{"fieldname": "plan_maliyet", "label": "Plan Maliyet", **para},
		{"fieldname": "gercek_maliyet", "label": "Gerçek Maliyet", **para},
		{"fieldname": "fark", "label": "Fark", **para},
		{"fieldname": "plan_kar", "label": "Plan Kâr", **para},
		{"fieldname": "gercek_kar", "label": "Gerçek Kâr", **para},
		{"fieldname": "oran", "label": "Kâr / Satış %", "fieldtype": "Percent", "width": 110},
		{"fieldname": "malzeme_girildi", "label": "Malzeme Girildi", "fieldtype": "Check", "width": 110},
	]
	satirlar = frappe.get_all("Tabela Isi", kosul, ["name", "baslik", "durum", "satis", "plan_maliyet", "gercek_maliyet", "plan_kar", "gercek_kar", "malzeme_girildi", "hesap"], order_by="creation desc", limit_page_length=0)
	for s in satirlar:
		s.fark = flt(s.gercek_maliyet - s.plan_maliyet, 2) if s.hesap else None
		s.oran = flt(s.gercek_kar / s.satis * 100, 1) if flt(s.satis) else None
	return sutunlar, satirlar, "Süren işlerde gerçek maliyet o ana kadar olan işçiliği gösterir. Kesin sonuç, iş bitip kullanılan malzeme girilince çıkar."
