from collections import defaultdict

import frappe
from frappe.utils import flt


def execute(filters=None):
	"""Başlamamış veya malzemesi henüz girilmemiş açık işlerin toplam malzemesi."""
	isler = {x.name: x for x in frappe.get_all("Tabela Isi", {"durum": ["in", ["Planlandı", "Üretimde", "Beklemede"]], "malzeme_girildi": 0}, ["name", "teslim_tarihi"])}
	toplam = defaultdict(lambda: {"miktar": 0, "tutar": 0, "is": set(), "ilk": None, "birim": ""})
	if isler:
		for m in frappe.get_all("Tabela Is Malzeme", {"parenttype": "Tabela Isi", "parent": ["in", list(isler)]}, ["parent", "malzeme", "plan_miktar", "birim", "birim_fiyat"], limit_page_length=0):
			t, teslim = toplam[m.malzeme], isler[m.parent].teslim_tarihi
			t["miktar"] += flt(m.plan_miktar)
			t["tutar"] += flt(m.plan_miktar) * flt(m.birim_fiyat)
			t["is"].add(m.parent)
			t["birim"] = m.birim
			if teslim and (not t["ilk"] or teslim < t["ilk"]):
				t["ilk"] = teslim
	satirlar = []
	for ad, t in toplam.items():
		urun = frappe.db.get_value("Tabela Malzeme", ad, "urun")
		stok = sum(flt(x) for x in frappe.get_all("Bin", {"item_code": urun}, pluck="actual_qty")) if urun else 0
		satirlar.append({"malzeme": ad, "miktar": t["miktar"], "birim": t["birim"], "stok": stok, "eksik": max(t["miktar"] - stok, 0),
			"tutar": flt(t["tutar"], 2), "is_sayisi": len(t["is"]), "ilk": t["ilk"]})
	satirlar.sort(key=lambda s: -s["tutar"])
	sayi = {"fieldtype": "Float", "precision": 2, "width": 110}
	return [
		{"fieldname": "malzeme", "label": "Malzeme", "fieldtype": "Link", "options": "Tabela Malzeme", "width": 230},
		{"fieldname": "miktar", "label": "Gereken", **sayi},
		{"fieldname": "birim", "label": "Birim", "fieldtype": "Data", "width": 70},
		{"fieldname": "stok", "label": "Stokta", **sayi},
		{"fieldname": "eksik", "label": "Eksik", **sayi},
		{"fieldname": "tutar", "label": "Tahmini Tutar (TL)", **{**sayi, "width": 150}},
		{"fieldname": "is_sayisi", "label": "İş Sayısı", "fieldtype": "Int", "width": 90},
		{"fieldname": "ilk", "label": "İlk Teslim", "fieldtype": "Date", "width": 110},
	], satirlar, "Stok ERPNext'te tutulmuyorsa Stokta sütunu 0 görünür."
