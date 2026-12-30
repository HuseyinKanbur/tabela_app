import json

import frappe
from frappe.model.document import Document
from frappe.utils import flt


class TabelaAyarlari(Document):
	pass


def kur(para_birimi, ayar):
	if para_birimi in (None, "", "TRY"):
		return 1
	deger = flt(ayar.dolar_kuru if para_birimi == "USD" else ayar.euro_kuru)
	if deger <= 0:
		frappe.throw(f"Tabela Ayarları'nda {para_birimi} kuru girilmemiş.")
	return deger


@frappe.whitelist(methods=["POST"])
def fiyat_yukle():
	"""Eklenen dosyadaki ayar, malzeme, işlem ve şablonları ekler veya günceller."""
	frappe.only_for(("Tabela Yonetici", "System Manager"))
	ayar = frappe.get_doc("Tabela Ayarlari")
	if not ayar.fiyat_dosyasi:
		frappe.throw("Önce fiyat dosyasını ekleyip kaydedin.")
	dosya = frappe.get_doc("File", {"file_url": ayar.fiyat_dosyasi, "attached_to_doctype": "Tabela Ayarlari"})
	icerik = dosya.get_content()
	if isinstance(icerik, bytes):
		icerik = icerik.decode("utf-8-sig")
	try:
		veri = json.loads(icerik)
	except ValueError:
		frappe.throw("Dosya okunamadı. Doğru .json dosyasını ekleyin.")
	if not isinstance(veri, dict) or veri.get("tur") != "tabela_fiyat":
		frappe.throw("Bu dosya bir tabela fiyat dosyası değil.")

	ayar.update(_sec(veri.get("ayarlar", {}), "Tabela Ayarlari", haric=("fiyat_dosyasi",)))
	ayar.save()
	sayi = {}
	for s in veri.get("islemler", []):
		if s.get("istasyon") and not frappe.db.exists("Tabela Istasyon", s["istasyon"]):
			frappe.get_doc({"doctype": "Tabela Istasyon", "istasyon_adi": s["istasyon"]}).insert()
	for t in veri.get("tipler", []):
		if not frappe.db.exists("Tabela Tipi", t["tip_adi"]):
			frappe.get_doc({**t, "doctype": "Tabela Tipi"}).insert()
	for anahtar, dt, ad in (("malzemeler", "Tabela Malzeme", "malzeme_adi"), ("islemler", "Tabela Islem", "islem_adi")):
		for satir in veri.get(anahtar, []):
			degerler = _sec(satir, dt, haric=("urun",))
			doc = frappe.get_doc(dt, satir[ad]) if frappe.db.exists(dt, satir[ad]) else frappe.new_doc(dt)
			doc.update(degerler)
			doc.save()
		sayi[anahtar] = len(veri.get(anahtar, []))
	yeni = 0
	for s in veri.get("sablonlar", []):
		if frappe.db.exists("Tabela Hesabi", {"baslik": s["baslik"], "sablon": 1}):
			continue
		if s.get("tabela_tipi") and not frappe.db.exists("Tabela Tipi", s["tabela_tipi"]):
			s["tabela_tipi"] = None
		frappe.get_doc({**s, "doctype": "Tabela Hesabi", "sablon": 1}).insert()
		yeni += 1
	return f"{sayi['malzemeler']} malzeme, {sayi['islemler']} işlem ve {yeni} yeni şablon yüklendi."


def _sec(kaynak, dt, haric=()):
	izinli = {d.fieldname for d in frappe.get_meta(dt).fields} - set(haric)
	return {k: v for k, v in kaynak.items() if k in izinli}
