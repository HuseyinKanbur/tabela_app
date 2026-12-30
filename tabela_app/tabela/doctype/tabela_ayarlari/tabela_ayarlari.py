import json

import frappe
from frappe.model.document import Document
from frappe.utils import flt


class TabelaAyarlari(Document):
	def validate(self):
		if flt(self.parca_boslugu) < 0 or flt(self.kenar_payi) < 0:
			frappe.throw("Boşluk ve kenar payı eksi olamaz.")
		if self.varsayilan_urun and not frappe.db.get_value("Tabela Hesabi", self.varsayilan_urun, "sablon"):
			frappe.throw("Varsayılan ürün, “Ürün Şablonu” işaretli bir hesap olmalı.")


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

	ayar.update(_sec(veri.get("ayarlar", {}), "Tabela Ayarlari", haric=("fiyat_dosyasi", "varsayilan_urun")))
	ayar.save()
	sayi = {}
	for anahtar, dt, ad in (("malzemeler", "Tabela Malzeme", "malzeme_adi"), ("islemler", "Tabela Islem", "islem_adi")):
		for satir in veri.get(anahtar, []):
			degerler = _sec(satir, dt)
			doc = frappe.get_doc(dt, satir[ad]) if frappe.db.exists(dt, satir[ad]) else frappe.new_doc(dt)
			doc.update(degerler)
			doc.save()
		sayi[anahtar] = len(veri.get(anahtar, []))
	yeni = 0
	for s in veri.get("sablonlar", []):
		if frappe.db.exists("Tabela Hesabi", {"baslik": s["baslik"], "sablon": 1}):
			continue
		frappe.get_doc({**s, "doctype": "Tabela Hesabi", "sablon": 1}).insert()
		yeni += 1
	urun = veri.get("varsayilan_urun") and frappe.db.get_value("Tabela Hesabi", {"baslik": veri["varsayilan_urun"], "sablon": 1})
	if urun and not ayar.varsayilan_urun:
		ayar.varsayilan_urun = urun
		ayar.save()
	return f"{sayi['malzemeler']} malzeme, {sayi['islemler']} işlem ve {yeni} yeni şablon yüklendi."


def _sec(kaynak, dt, haric=()):
	izinli = {d.fieldname for d in frappe.get_meta(dt).fields} - set(haric)
	return {k: v for k, v in kaynak.items() if k in izinli}
