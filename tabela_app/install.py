import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

ROL = "Tabela Yonetici"
BAGLANTI = {"fieldname": "tabela_hesabi", "label": "Tabela Hesabı", "fieldtype": "Link", "options": "Tabela Hesabi", "read_only": 1,
	"insert_after": "description"}

# 0.x sürümlerinin başka belgelere eklediği ve kaldırılınca geride kalan alanlar
ESKI_ALANLAR = {
	"Item": ["tabela_tipi"],
	"Quotation Item": ["tabela_tipi", "tabela_isik_tipi", "tabela_en_cm", "tabela_boy_cm"],
	"Sales Order Item": ["tabela_sb", "tabela_tipi", "tabela_isik_tipi", "tabela_cb", "tabela_en_cm", "tabela_boy_cm", "tabela_derinlik_cm", "tabela_sb_son"],
}
ESKI_BELGELER = ["Tabela Isi", "Tabela Isi Asama", "Tabela Is Malzeme", "Tabela Is Fason", "Tabela Istasyon", "Tabela Tipi", "Tabela Tipi Asama"]
ESKI_RAPORLAR = ["Tabela Istasyon Doluluk", "Tabela Is Karliligi", "Tabela Malzeme Ihtiyaci"]


def before_install():
	if not frappe.db.exists("Role", ROL):
		frappe.get_doc({"doctype": "Role", "role_name": ROL, "desk_access": 1}).insert(ignore_permissions=True)


def after_install():
	eski_surumu_temizle()
	guncelle()


def after_migrate():
	guncelle()


def guncelle():
	create_custom_fields({"Quotation Item": [dict(BAGLANTI)], "Sales Order Item": [dict(BAGLANTI)]})
	# Tekil kayıtta varsayılanlar kendiliğinden yazılmaz
	for alan, deger in (("parca_boslugu", 8), ("kenar_payi", 10)):
		if not frappe.db.exists("Singles", {"doctype": "Tabela Ayarlari", "field": alan}):
			frappe.db.set_single_value("Tabela Ayarlari", alan, deger)


def eski_surumu_temizle():
	"""Üretim takibi içeren 0.x sürümünden kalanları siler. Yalnız bu uygulamanın adlarına dokunur."""
	for dt, alanlar in ESKI_ALANLAR.items():
		for ad in frappe.get_all("Custom Field", {"dt": dt, "fieldname": ["in", alanlar]}, pluck="name"):
			frappe.delete_doc("Custom Field", ad, ignore_permissions=True, force=True)
	for ad in frappe.get_all("Kanban Board", {"reference_doctype": "Tabela Isi"}, pluck="name"):
		frappe.delete_doc("Kanban Board", ad, ignore_permissions=True, force=True)
	for ad in ESKI_RAPORLAR:
		frappe.delete_doc("Report", ad, ignore_permissions=True, force=True, ignore_missing=True)
	for ad in ESKI_BELGELER:
		frappe.delete_doc("DocType", ad, ignore_permissions=True, force=True, ignore_missing=True)
	if frappe.db.exists("Role", "Tabela Usta"):
		frappe.db.delete("Has Role", {"role": "Tabela Usta"})
		frappe.delete_doc("Role", "Tabela Usta", ignore_permissions=True, force=True)
	frappe.clear_cache()
