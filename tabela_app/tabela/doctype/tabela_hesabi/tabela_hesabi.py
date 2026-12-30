import json

import frappe
from frappe.model.document import Document
from frappe.utils import cint, escape_html, flt

from tabela_app.tabela.doctype.tabela_ayarlari.tabela_ayarlari import kur
from tabela_app.tabela.olcum import Olcum, cizim, gruplari_yaz, resim

ALAN = "Alan (m²)"
SONUC = ("toplam_m2", "uyarilar", "malzeme_toplam", "iscilik_toplam", "fason_toplam", "maliyet", "adet_maliyet", "m2_maliyet", "satis_adet",
	"satis_musteri", "satis_reklamci", "satis", "kar", "vergi", "net_kalan", "net_oran")
ORANLAR = ("kar_adet", "kar_musteri", "kar_reklamci", "vergi_orani")


class TabelaHesabi(Document):
	def before_insert(self):
		ayar = frappe.get_cached_doc("Tabela Ayarlari")
		for alan in ORANLAR:
			if self.get(alan) is None:
				self.set(alan, ayar.get(alan))

	def validate(self):
		if cint(self.adet) < 1:
			frappe.throw("Adet en az 1 olmalı.")
		self.cizimi_isle()
		self.tumunu_hesapla()

	def cizimi_isle(self):
		"""Yeni veya değişen SVG'yi okuyup parça gruplarını ve dış ölçüyü yazar."""
		self.flags.cizim_uyari = []
		if not self.svg_dosya:
			if self.svg_iz:
				self.svg_iz, self.gruplar = None, []
			return
		c = cizim(self.svg_dosya, self.svg_olcek)
		self.flags.cizim_uyari = c["uyarilar"]
		if self.svg_iz != c["iz"]:
			gruplari_yaz(self, c)
			self.en_cm, self.boy_cm = flt(c["en"] / 10, 1), flt(c["boy"] / 10, 1)
			self.svg_iz = c["iz"]
		# Eski veya fiyat dosyasından önce açılmış boş hesap da kaydedilince dolar
		self.varsayilani_ekle()

	def varsayilani_ekle(self):
		"""Boş hesaba çizim gelince ayarlardaki ürünün malzeme ve işçiliklerini koyar."""
		if self.flags.ekran or self.sablon or self.malzemeler or self.iscilikler:
			return
		urun = frappe.db.get_single_value("Tabela Ayarlari", "varsayilan_urun")
		if urun and frappe.db.get_value("Tabela Hesabi", urun, "sablon"):
			self.urunu_yaz(frappe.get_doc("Tabela Hesabi", urun))

	def urunu_yaz(self, kaynak, grup=None):
		for s in kaynak.malzemeler:
			self.append("malzemeler", {"grup": grup, "malzeme": s.malzeme, "olcu": s.olcu, "katsayi": s.katsayi, "en": s.en, "fire": s.fire,
				"uzunluk": s.uzunluk if (s.olcu or "Elle") == "Elle" else 0})
		for s in kaynak.iscilikler:
			self.append("iscilikler", {"grup": grup, "islem": s.islem, "olcu": s.olcu, "katsayi": s.katsayi, "dakika": s.dakika, "kisi": s.kisi,
				"miktar": s.miktar if (s.olcu or "Elle") == "Elle" else 0})
		for s in kaynak.fasonlar:
			self.append("fasonlar", {"fason_isi": s.fason_isi, "tedarikci": s.tedarikci, "tutar": s.tutar})

	def tumunu_hesapla(self):
		self.fiyatlari_getir(hepsi=self.is_new())
		if self.sablon and not self.svg_dosya:
			# Şablonda çizim yoktur; kutu ölçüsü ve elle girilenler hesaplanır, uyarı gösterilmez
			self.uyarilar = None
			Olcum(self).uygula()
		else:
			o = Olcum(self)
			o.uygula()
			if self.svg_dosya and not self.malzemeler and not frappe.db.count("Tabela Malzeme"):
				o.uyar("Malzeme listesi boş. Ayarlar'a fiyat dosyasını ekleyip Fiyatları Yükle'ye basın.")
			self.uyarilar = "\n".join([*(self.flags.cizim_uyari or []), *o.uyarilar]) or None
		self.hesapla()

	def fiyatlari_getir(self, hepsi=False):
		"""Fiyat ilk girişte sabitlenir; kur değişince eski hesaplar kendiliğinden değişmez."""
		ayar = frappe.get_cached_doc("Tabela Ayarlari")
		for s in self.malzemeler:
			degisti = bool(s.kaynak) and s.kaynak != s.malzeme
			if not (hepsi or degisti or not s.kaynak or not s.birim_fiyat):
				continue
			m = frappe.get_cached_doc("Tabela Malzeme", s.malzeme)
			s.kaynak = s.malzeme
			s.hesap_tipi = m.hesap_tipi
			s.birim_fiyat = flt(flt(m.birim_fiyat) * kur(m.para_birimi, ayar), 4)
			if m.hesap_tipi != ALAN:
				s.en = 0
			elif not s.en or degisti:
				s.en = m.tabaka_eni
			if not s.olcu or degisti:
				# Miktarı yazılmış satır elle girilmiş sayılır
				s.olcu = "Elle" if flt(s.uzunluk) and not degisti else (m.olcu or "Elle")
			if not flt(s.katsayi) or degisti:
				s.katsayi = flt(m.katsayi) or 1
			if not s.birim_fiyat:
				frappe.msgprint(f"{s.malzeme}: birim fiyat girilmemiş.", indicator="orange", alert=True)

		for s in self.iscilikler:
			degisti = bool(s.kaynak) and s.kaynak != s.islem
			if not (hepsi or degisti or not s.kaynak or not s.ucret):
				continue
			i = frappe.get_cached_doc("Tabela Islem", s.islem)
			s.kaynak = s.islem
			s.ucret_tipi = i.ucret_tipi
			if i.ucret_tipi == "Birim Ücret":
				s.ucret, s.dakika = flt(i.birim_ucret), 0
			else:
				s.ucret = flt(ayar.cnc_dakika if i.ucret_tipi == "CNC" else ayar.el_dakika)
				if not s.dakika or degisti:
					s.dakika = i.dakika
			if not s.kisi or degisti:
				s.kisi = i.kisi or 1
			if not s.olcu or degisti:
				s.olcu = "Elle" if flt(s.miktar) and not degisti else (i.olcu or "Elle")
			if not flt(s.katsayi) or degisti:
				s.katsayi = flt(i.katsayi) or 1
			if not s.ucret:
				frappe.msgprint(f"{s.islem}: ücret girilmemiş.", indicator="orange", alert=True)

	def hesapla(self):
		# Çizimden gelen miktarlar adedi zaten içerir
		kat = lambda s: self.adet if self.adet_basina and (s.olcu or "Elle") == "Elle" else 1
		self.toplam_m2 = flt(flt(self.en_cm) * flt(self.boy_cm) / 10000 * self.adet, 3)
		for s in self.malzemeler:
			if flt(s.uzunluk) < 0 or flt(s.katsayi) < 0 or flt(s.en) < 0 or flt(s.fire) < 0:
				frappe.throw(f"{s.malzeme}: eksi değer girilemez.")
			carpan = flt(s.en) if s.hesap_tipi == ALAN else 1
			s.miktar = flt(flt(s.uzunluk) * carpan * kat(s) * (1 + flt(s.fire) / 100), 3)
			s.tutar = flt(s.miktar * flt(s.birim_fiyat), 2)
		for s in self.iscilikler:
			if flt(s.miktar) < 0 or flt(s.katsayi) < 0 or flt(s.dakika) < 0 or cint(s.kisi) < 0:
				frappe.throw(f"{s.islem}: eksi değer girilemez.")
			carpan = 1 if s.ucret_tipi == "Birim Ücret" else flt(s.dakika)
			s.tutar = flt(flt(s.miktar) * carpan * kat(s) * cint(s.kisi) * flt(s.ucret), 2)

		self.malzeme_toplam = flt(sum(s.tutar for s in self.malzemeler), 2)
		self.iscilik_toplam = flt(sum(s.tutar for s in self.iscilikler), 2)
		self.fason_toplam = flt(sum(flt(s.tutar) for s in self.fasonlar), 2)
		self.maliyet = flt(self.malzeme_toplam + self.iscilik_toplam + self.fason_toplam, 2)
		self.adet_maliyet = flt(self.maliyet / self.adet, 2)
		self.m2_maliyet = flt(self.maliyet / self.toplam_m2, 2) if self.toplam_m2 else 0

		self.satis_adet = flt(self.maliyet / self.adet * (1 + flt(self.kar_adet) / 100), 2)
		self.satis_musteri = flt(self.m2_maliyet * (1 + flt(self.kar_musteri) / 100), 2)
		self.satis_reklamci = flt(self.m2_maliyet * (1 + flt(self.kar_reklamci) / 100), 2)

		if self.fiyat_tipi == "Adet":
			oran = self.kar_adet
		else:
			if not self.toplam_m2 and self.maliyet:
				frappe.throw("m² fiyatı için en ve boy girin.")
			oran = self.kar_musteri if self.fiyat_tipi == "Müşteri m²" else self.kar_reklamci
		self.satis = flt(self.maliyet * (1 + flt(oran) / 100), 2)
		self.kar = flt(self.satis - self.maliyet, 2)
		self.vergi = flt(max(self.kar, 0) * flt(self.vergi_orani) / 100, 2)
		self.net_kalan = flt(self.kar - self.vergi, 2)
		self.net_oran = flt(self.net_kalan / self.satis * 100, 2) if self.satis else 0

	def olcu_yazisi(self):
		return f"{escape_html(self.baslik)} ({flt(self.en_cm):g} x {flt(self.boy_cm):g} cm)"


@frappe.whitelist(methods=["POST"])
def fiyat_guncelle(name):
	doc = frappe.get_doc("Tabela Hesabi", name)
	doc.check_permission("write")
	doc.fiyatlari_getir(hepsi=True)
	doc.save()
	return doc.maliyet


def _ekrandan(doc):
	"""Ekrandaki (kaydedilmemiş olabilir) hesabı hesaplanmış olarak döndürür."""
	doc = frappe.get_doc(json.loads(doc) if isinstance(doc, str) else doc)
	if not isinstance(doc, TabelaHesabi):
		frappe.throw("Geçersiz istek.")
	doc.check_permission("read" if frappe.db.exists("Tabela Hesabi", doc.name) else "create")
	doc.malzemeler = [s for s in doc.malzemeler if s.malzeme]
	doc.iscilikler = [s for s in doc.iscilikler if s.islem]
	if cint(doc.adet) < 1:
		doc.adet = 1
	doc.flags.ekran = True
	doc.cizimi_isle()
	doc.tumunu_hesapla()
	return doc


@frappe.whitelist(methods=["POST"])
def onizle(doc):
	"""Kaydetmeden hesaplar; ekran her değişiklikte bunu çağırır."""
	doc = _ekrandan(doc)
	alan = lambda s, adlar: {k: s.get(k) for k in adlar}
	return {
		"malzemeler": {s.name: alan(s, ("olcu", "katsayi", "uzunluk", "en", "miktar", "birim_fiyat", "tutar", "hesap_tipi", "kaynak")) for s in doc.malzemeler},
		"iscilikler": {s.name: alan(s, ("olcu", "katsayi", "miktar", "dakika", "kisi", "ucret", "tutar", "ucret_tipi", "kaynak")) for s in doc.iscilikler},
		"toplam": alan(doc, SONUC),
	}


@frappe.whitelist(methods=["POST"])
def cizim_resmi(doc=None, name=None):
	return resim(_ekrandan(doc or frappe.get_doc("Tabela Hesabi", name)))


@frappe.whitelist(methods=["POST"])
def urun_ekle(name, sablon, grup=None, yerine=0):
	"""Ürün şablonundaki malzeme ve işlemleri hesaba, istenen parça grubuna bağlayarak ekler."""
	doc = frappe.get_doc("Tabela Hesabi", name, for_update=True)
	doc.check_permission("write")
	kaynak = frappe.get_doc("Tabela Hesabi", sablon)
	kaynak.check_permission("read")
	if not kaynak.sablon or kaynak.name == doc.name:
		frappe.throw("Listeden bir ürün şablonu seçin.")
	if grup and grup not in [g.grup for g in doc.gruplar]:
		frappe.throw("Parça grubu çizimde yok.")
	if cint(yerine):
		doc.malzemeler, doc.iscilikler, doc.fasonlar = [], [], []
	doc.urunu_yaz(kaynak, grup)
	doc.save()


@frappe.whitelist(methods=["POST"])
def teklif_yap(name):
	doc = frappe.get_doc("Tabela Hesabi", name, for_update=True)
	doc.check_permission("write")
	if doc.sablon:
		frappe.throw("Şablondan önce yeni bir hesap açın.")
	if not doc.musteri or not doc.urun:
		frappe.throw("Teklif için Müşteri ve Tabela Ürünü alanlarını seçin.")
	if not doc.maliyet:
		frappe.throw("Hesapta malzeme veya işçilik yok.")
	if doc.teklif and frappe.db.get_value("Quotation", doc.teklif, "docstatus") in (0, 1):
		frappe.throw(f"Bu hesabın teklifi var: {doc.teklif}")
	sirket = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
	if not sirket:
		frappe.throw("Varsayılan şirket tanımlı değil.")
	if frappe.get_cached_value("Company", sirket, "default_currency") != "TRY":
		frappe.throw("Hesaplar TL üzerinden. Şirketin para birimi TRY olmalı.")
	teklif = frappe.get_doc({
		"doctype": "Quotation", "quotation_to": "Customer", "party_name": doc.musteri, "company": sirket,
		"currency": "TRY", "conversion_rate": 1, "order_type": "Sales", "ignore_pricing_rule": 1,
		"items": [{"item_code": doc.urun, "qty": doc.adet, "rate": flt(doc.satis / doc.adet, 2), "description": doc.olcu_yazisi(), "tabela_hesabi": doc.name}],
	})
	teklif.insert(ignore_permissions=True)
	doc.db_set("teklif", teklif.name)
	return teklif.name
