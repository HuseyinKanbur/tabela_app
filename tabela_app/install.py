import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

TIPLER = {
	"Paslanmaz Kutu Harf": ["Kesim", "Büküm", "Kaynak", "Polisaj", "LED Montaj", "Elektrik Test", "Paketleme"],
	"Kompozit Üzeri Işıklı Kutu Harf": ["Kesim", "Büküm", "Kaynak", "Boya", "LED Montaj", "Birleştirme", "Elektrik Test", "Paketleme"],
	"Lightbox": ["Kesim", "Kaynak", "Boya", "Baskı ve Folyo", "LED Montaj", "Birleştirme", "Elektrik Test", "Paketleme"],
	"Totem": ["Kesim", "Büküm", "Kaynak", "Boya", "Baskı ve Folyo", "LED Montaj", "Birleştirme", "Elektrik Test", "Paketleme"],
}
ISIKLI = ("LED Montaj", "Elektrik Test")
PANO = "Tabela Üretim"


def before_install():
	for rol in ("Tabela Yonetici", "Tabela Usta"):
		if not frappe.db.exists("Role", rol):
			frappe.get_doc({"doctype": "Role", "role_name": rol, "desk_access": 1}).insert(ignore_permissions=True)


def after_install():
	create_custom_fields({
		"Item": [
			{"fieldname": "tabela_tipi", "label": "Tabela Tipi", "fieldtype": "Link", "options": "Tabela Tipi", "insert_after": "item_group"},
		],
		"Sales Order Item": [
			{"fieldname": "tabela_sb", "label": "Tabela Bilgileri", "fieldtype": "Section Break", "insert_after": "description"},
			{"fieldname": "tabela_tipi", "label": "Tabela Tipi", "fieldtype": "Link", "options": "Tabela Tipi", "fetch_from": "item_code.tabela_tipi", "fetch_if_empty": 1, "insert_after": "tabela_sb"},
			{"fieldname": "tabela_isik_tipi", "label": "Işık Tipi", "fieldtype": "Select", "options": "\nIşıksız\nÖnden Işıklı\nArkadan Işıklı\nÖnden ve Arkadan Işıklı\nİçten Işıklı", "insert_after": "tabela_tipi", "depends_on": "tabela_tipi", "mandatory_depends_on": "tabela_tipi"},
			{"fieldname": "tabela_cb", "fieldtype": "Column Break", "insert_after": "tabela_isik_tipi"},
			{"fieldname": "tabela_en_cm", "label": "En (cm)", "fieldtype": "Float", "insert_after": "tabela_cb", "depends_on": "tabela_tipi"},
			{"fieldname": "tabela_boy_cm", "label": "Boy (cm)", "fieldtype": "Float", "insert_after": "tabela_en_cm", "depends_on": "tabela_tipi"},
			{"fieldname": "tabela_derinlik_cm", "label": "Derinlik (cm)", "fieldtype": "Float", "insert_after": "tabela_boy_cm", "depends_on": "tabela_tipi"},
			{"fieldname": "tabela_sb_son", "fieldtype": "Section Break", "insert_after": "tabela_derinlik_cm"},
		],
	})

	for tip, asamalar in TIPLER.items():
		if not frappe.db.exists("Tabela Tipi", tip):
			frappe.get_doc({
				"doctype": "Tabela Tipi",
				"tip_adi": tip,
				"asamalar": [{"asama": a, "sadece_isikli": int(a in ISIKLI)} for a in asamalar],
			}).insert(ignore_permissions=True)

	if not frappe.db.exists("Kanban Board", PANO):
		secenekler = frappe.get_meta("Tabela Isi").get_field("guncel_asama").options.split("\n")
		frappe.get_doc({
			"doctype": "Kanban Board",
			"kanban_board_name": PANO,
			"reference_doctype": "Tabela Isi",
			"field_name": "guncel_asama",
			"show_labels": 1,
			"fields": '["musteri", "teslim_tarihi", "durum"]',
			"columns": [
				{"column_name": a, "status": "Active", "indicator": "Green" if a == "Montaja Hazır" else "Blue"}
				for a in secenekler if a not in ("Teslim Edildi", "İptal")
			],
		}).insert(ignore_permissions=True)
