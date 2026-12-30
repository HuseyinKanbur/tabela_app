"""Tabela Hesabı'ndan ERPNext reçetesi (BOM) ve teklif üretir."""
import math

import frappe
from frappe.utils import flt, nowdate

FIYAT_LISTESI = "Tabela Maliyet"


def _bul_veya_ac(dt, adaylar, alanlar):
	# ERPNext kurulum diline göre "Square Meter" veya "Metrekare" gibi adlar kullanır
	for ad in adaylar:
		for aday in (ad, frappe._(ad, "tr")):
			if frappe.db.exists(dt, aday):
				return aday
	return frappe.get_doc({"doctype": dt, **alanlar}).insert(ignore_permissions=True).name


def _uom(hesap_tipi):
	if hesap_tipi in ("Alan (m²)", "m² (doğrudan)"):
		return _bul_veya_ac("UOM", ("Square Meter", "m²"), {"uom_name": "m²"})
	if hesap_tipi == "Metre":
		return _bul_veya_ac("UOM", ("Meter", "Metre"), {"uom_name": "Metre"})
	return _bul_veya_ac("UOM", ("Nos", "Unit", "Adet"), {"uom_name": "Adet"})


def _grup():
	kok = frappe.db.get_value("Item Group", {"is_group": 1, "parent_item_group": ["in", ["", None]]}, "name")
	return _bul_veya_ac("Item Group", ("Tabela Malzemesi",), {"item_group_name": "Tabela Malzemesi", "parent_item_group": kok})


def _urun_ac(kod, uom, stoklu):
	if not frappe.db.exists("Item", kod):
		frappe.get_doc({
			"doctype": "Item", "item_code": kod, "item_name": kod[:140], "item_group": _grup(), "stock_uom": uom,
			"is_stock_item": stoklu, "is_sales_item": 0, "is_purchase_item": 1, "include_item_in_manufacturing": 1,
		}).insert(ignore_permissions=True)
	return kod


def _malzeme_urunu(malzeme):
	m = frappe.get_doc("Tabela Malzeme", malzeme)
	if not m.urun:
		m.db_set("urun", _urun_ac(m.malzeme_adi[:140], _uom(m.hesap_tipi), 1))
	return m.urun


def _fiyat_yaz(urun, uom, fiyat):
	if not frappe.db.exists("Price List", FIYAT_LISTESI):
		frappe.get_doc({"doctype": "Price List", "price_list_name": FIYAT_LISTESI, "enabled": 1, "buying": 1, "selling": 0, "currency": "TRY"}).insert(ignore_permissions=True)
	ad = frappe.db.get_value("Item Price", {"item_code": urun, "price_list": FIYAT_LISTESI, "uom": uom})
	doc = frappe.get_doc("Item Price", ad) if ad else frappe.get_doc({
		"doctype": "Item Price", "item_code": urun, "price_list": FIYAT_LISTESI, "uom": uom, "valid_from": nowdate()})
	doc.price_list_rate = fiyat
	doc.save(ignore_permissions=True)


def _istasyon(ad, saat_ucreti):
	if not frappe.db.exists("Workstation", ad):
		frappe.get_doc({"doctype": "Workstation", "workstation_name": ad, "hour_rate_labour": saat_ucreti}).insert(ignore_permissions=True)
	return ad


def _operasyon(ad, istasyon):
	if not frappe.db.exists("Operation", ad):
		frappe.get_doc({"doctype": "Operation", "name": ad, "__newname": ad, "workstation": istasyon}).insert(ignore_permissions=True)
	return ad


def _sirket():
	sirket = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
	if not sirket:
		frappe.throw("Varsayılan şirket tanımlı değil.")
	if frappe.get_cached_value("Company", sirket, "default_currency") != "TRY":
		frappe.throw("Hesaplar TL üzerinden. Şirketin para birimi TRY olmalı.")
	return sirket


def recete_olustur(hesap):
	sirket = _sirket()
	malzeme = {}
	for s in hesap.malzemeler:
		if not flt(s.miktar):
			continue
		urun = _malzeme_urunu(s.malzeme)
		kayit = malzeme.setdefault(urun, {"miktar": 0, "tutar": 0})
		kayit["miktar"] += s.miktar
		kayit["tutar"] += s.tutar

	kalemler = []
	for urun, k in malzeme.items():
		uom = frappe.db.get_value("Item", urun, "stock_uom")
		# Adetli ürünlerde ERPNext kesir kabul etmez: miktar yukarı yuvarlanır, tutar aynı kalır
		miktar = math.ceil(k["miktar"] - 1e-6) if frappe.db.get_value("UOM", uom, "must_be_whole_number") else k["miktar"]
		_fiyat_yaz(urun, uom, k["tutar"] / miktar)
		kalemler.append({"item_code": urun, "qty": miktar, "uom": uom, "stock_uom": uom, "conversion_factor": 1})
	for s in hesap.fasonlar:
		if not flt(s.tutar):
			continue
		# Tutar kadar miktar × 1 TL: aynı fason işi farklı tutarlarla iki kez girilebilir
		uom = _bul_veya_ac("UOM", ("TL",), {"uom_name": "TL"})
		urun = _urun_ac(f"Fason - {s.fason_isi}"[:140], uom, 0)
		_fiyat_yaz(urun, uom, 1)
		onceki = next((x for x in kalemler if x["item_code"] == urun), None)
		if onceki:
			onceki["qty"] += flt(s.tutar)
		else:
			kalemler.append({"item_code": urun, "qty": flt(s.tutar), "uom": uom, "stock_uom": uom, "conversion_factor": 1})
	if not kalemler:
		frappe.throw("Reçete için en az bir malzeme miktarı girin.")

	el = flt(frappe.get_cached_doc("Tabela Ayarlari").el_dakika)
	operasyonlar = []
	for s in hesap.iscilikler:
		if not s.tutar:
			continue
		# Birim ücretli iş, tutarı aynı kalacak şekilde el işçiliği dakikasına çevrilir
		dk_ucret = el if s.ucret_tipi == "Birim Ücret" else flt(s.ucret)
		if not dk_ucret:
			frappe.throw("Tabela Ayarları'nda el işçiliği dakika ücretini girin.")
		istasyon = _istasyon(frappe.db.get_value("Tabela Islem", s.islem, "istasyon") or "El İşçiliği", dk_ucret * 60)
		operasyonlar.append({"operation": _operasyon(s.islem, istasyon), "workstation": istasyon,
			"time_in_mins": s.tutar / dk_ucret, "hour_rate": dk_ucret * 60})

	bom = frappe.get_doc({
		"doctype": "BOM", "item": hesap.urun, "company": sirket, "quantity": hesap.adet, "currency": "TRY", "conversion_rate": 1,
		"is_active": 1, "is_default": 0, "rm_cost_as_per": "Price List", "buying_price_list": FIYAT_LISTESI,
		"price_list_currency": "TRY", "plc_conversion_rate": 1, "with_operations": 1 if operasyonlar else 0,
		"items": kalemler, "operations": operasyonlar,
	})
	bom.insert(ignore_permissions=True)
	fark = abs(flt(bom.total_cost) - flt(hesap.maliyet))
	if fark > max(1, hesap.maliyet * 0.001):
		frappe.throw(f"Reçete maliyeti ({bom.total_cost}) hesapla ({hesap.maliyet}) tutmuyor. Reçete kaydedilmedi.")
	bom.flags.ignore_permissions = True
	bom.submit()
	return bom.name


def teklif_olustur(hesap):
	teklif = frappe.get_doc({
		"doctype": "Quotation", "quotation_to": "Customer", "party_name": hesap.musteri, "company": _sirket(),
		"currency": "TRY", "conversion_rate": 1, "order_type": "Sales", "ignore_pricing_rule": 1,
		"items": [{"item_code": hesap.urun, "qty": hesap.adet, "rate": flt(hesap.satis / hesap.adet, 2), "description": hesap.olcu_yazisi(),
			"tabela_hesabi": hesap.name, "tabela_tipi": hesap.tabela_tipi, "tabela_isik_tipi": hesap.isik_tipi,
			"tabela_en_cm": hesap.en_cm, "tabela_boy_cm": hesap.boy_cm}],
	})
	teklif.insert(ignore_permissions=True)
	return teklif.name
