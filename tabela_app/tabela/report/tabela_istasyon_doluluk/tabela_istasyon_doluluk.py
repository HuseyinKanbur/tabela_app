from datetime import timedelta

from frappe.utils import cint, flt

from tabela_app.tabela.planlama import hesapla

GUNLER = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")


def execute(filters=None):
	_, dolu, istasyonlar, bugun = hesapla()
	gunler = [bugun + timedelta(days=n) for n in range(14)]
	sutunlar = [
		{"fieldname": "istasyon", "label": "İstasyon", "fieldtype": "Link", "options": "Tabela Istasyon", "width": 170},
		{"fieldname": "kapasite", "label": "Günlük Saat", "fieldtype": "Float", "precision": 1, "width": 100},
		{"fieldname": "toplam", "label": "Bekleyen İş (saat)", "fieldtype": "Float", "precision": 1, "width": 130},
	] + [{"fieldname": f"g{n}", "label": f"{GUNLER[g.weekday()]} {g:%d.%m}", "fieldtype": "Percent", "width": 90} for n, g in enumerate(gunler)]
	satirlar = []
	for ad, i in istasyonlar.items():
		if i.fason:
			continue
		kapasite = max(cint(i.kisi), 1) * (flt(i.gunluk_saat) or 8)
		satir = {"istasyon": ad, "kapasite": kapasite, "toplam": sum(dolu[ad].values()) / 60}
		for n, g in enumerate(gunler):
			satir[f"g{n}"] = flt(dolu[ad].get(g, 0) / 60 / kapasite * 100, 0)
		satirlar.append(satir)
	satirlar.sort(key=lambda s: -s["toplam"])
	return sutunlar, satirlar
