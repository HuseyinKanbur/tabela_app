"""Kapasite planı: açık işleri teslim tarihine göre sıralar, aşamaları istasyonların boş gününe yerleştirir."""
from collections import defaultdict
from datetime import timedelta

import frappe
from frappe.utils import cint, flt, getdate

BITEN = ("Tamamlandı", "Atlandı")
UFUK = 730


def _gun_basi(gun, cumartesi):
	while gun.weekday() == 6 or (gun.weekday() == 5 and not cumartesi):
		gun += timedelta(days=1)
	return gun


def hesapla():
	"""(iş -> aşama planı, istasyon -> gün -> dakika) döndürür, kaydetmez."""
	ayar = frappe.get_cached_doc("Tabela Ayarlari")
	cumartesi, varsayilan = cint(ayar.cumartesi), cint(ayar.varsayilan_dk) or 60
	istasyonlar = {i.name: i for i in frappe.get_all("Tabela Istasyon", fields=["name", "kisi", "gunluk_saat", "fason", "fason_gun"])}
	isler = frappe.get_all("Tabela Isi", {"durum": ["in", ["Planlandı", "Üretimde", "Beklemede"]]}, ["name", "teslim_tarihi", "creation"])
	isler.sort(key=lambda x: (x.teslim_tarihi is None, str(x.teslim_tarihi or ""), str(x.creation)))
	asamalar = defaultdict(list)
	if isler:
		for a in frappe.get_all("Tabela Isi Asama", {"parenttype": "Tabela Isi", "parent": ["in", [x.name for x in isler]]},
			["name", "parent", "idx", "grup", "asama", "istasyon", "durum", "plan_dk", "sure_dk", "kisi", "baslangic"], order_by="idx", limit_page_length=0):
			asamalar[a.parent].append(a)

	bugun = _gun_basi(getdate(), cumartesi)
	dolu = defaultdict(lambda: defaultdict(float))
	sonuc = {}
	for x in isler:
		gruplar = defaultdict(list)
		for a in asamalar[x.name]:
			if a.durum not in BITEN:
				gruplar[cint(a.grup) or a.idx].append(a)
		baslangic, plan = bugun, []
		for g in sorted(gruplar):
			bitis = baslangic
			for a in gruplar[g]:
				ist = istasyonlar.get(a.istasyon)
				if ist and ist.fason:
					ilk = getdate(a.baslangic) if a.durum == "Devam Ediyor" and a.baslangic else baslangic
					son = max(_gun_basi(ilk + timedelta(days=max(cint(ist.fason_gun), 0)), cumartesi), bugun)
				else:
					ilk, son = _yerlestir(a, ist, baslangic, dolu, varsayilan, cumartesi)
				plan.append((a.name, ilk, son))
				bitis = max(bitis, son)
			baslangic = bitis
		sonuc[x.name] = {"asamalar": plan, "bitis": baslangic if plan else None, "teslim": x.teslim_tarihi}
	return sonuc, dolu, istasyonlar, bugun


def _yerlestir(a, ist, gun, dolu, varsayilan, cumartesi):
	toplam = flt(a.plan_dk) or varsayilan
	# Planı aşan aşama bitmiş sayılmaz, en az 15 dakika daha yer ayrılır
	kalan = max(toplam - flt(a.sure_dk) * (cint(a.kisi) or 1), 15)
	if not ist:
		return gun, gun
	kapasite = max(cint(ist.kisi), 1) * (flt(ist.gunluk_saat) or 8) * 60
	ilk = None
	for _ in range(UFUK):
		gun = _gun_basi(gun, cumartesi)
		bos = kapasite - dolu[ist.name][gun]
		if bos > 0.01:
			ilk = ilk or gun
			pay = min(bos, kalan)
			dolu[ist.name][gun] += pay
			kalan -= pay
			if kalan <= 0.01:
				break
		gun += timedelta(days=1)
	return ilk or gun, gun


def planla():
	sonuc, *_ = hesapla()
	for ad, p in sonuc.items():
		# Açık ekranlar "belge değişti" hatası almasın diye değiştirme zamanı güncellenmez
		for satir, ilk, son in p["asamalar"]:
			frappe.db.set_value("Tabela Isi Asama", satir, {"plan_baslangic": ilk, "plan_bitis": son}, update_modified=False)
		gec = int(bool(p["teslim"] and p["bitis"] and p["bitis"] > getdate(p["teslim"])))
		frappe.db.set_value("Tabela Isi", ad, {"tahmini_bitis": p["bitis"], "yetismez": gec}, update_modified=False)
	return len(sonuc)


@frappe.whitelist(methods=["POST"])
def yeniden_planla():
	frappe.only_for(("Tabela Yonetici", "System Manager"))
	return planla()
