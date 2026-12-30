import frappe
from frappe.model.document import Document
from frappe.utils import cint, escape_html, flt

from tabela_app.tabela.doctype.tabela_ayarlari.tabela_ayarlari import kur
from tabela_app.tabela.recete import recete_olustur, teklif_olustur

ALAN = "Alan (m²)"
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
		self.fiyatlari_getir()
		self.hesapla()
		if self.recete and self.has_value_changed("maliyet") and not self.is_new():
			frappe.msgprint(f"Maliyet değişti, ama {self.recete} reçetesi eski hesapla duruyor.", indicator="orange", alert=True)

	def fiyatlari_getir(self, hepsi=False):
		"""Fiyat ilk girişte sabitlenir; kur değişince eski hesaplar kendiliğinden değişmez."""
		ayar = frappe.get_cached_doc("Tabela Ayarlari")
		eski = None if self.is_new() else self.get_doc_before_save()
		eski_malzeme = {s.name: s.malzeme for s in eski.malzemeler} if eski else {}
		eski_islem = {s.name: s.islem for s in eski.iscilikler} if eski else {}

		for s in self.malzemeler:
			degisti = eski_malzeme.get(s.name) != s.malzeme
			if not (hepsi or degisti or not s.birim_fiyat):
				continue
			m = frappe.get_cached_doc("Tabela Malzeme", s.malzeme)
			s.hesap_tipi = m.hesap_tipi
			s.birim_fiyat = flt(flt(m.birim_fiyat) * kur(m.para_birimi, ayar), 4)
			if m.hesap_tipi != ALAN:
				s.en = 0
			elif not s.en or (degisti and s.name in eski_malzeme):
				s.en = m.tabaka_eni
			if not s.birim_fiyat and flt(s.uzunluk):
				frappe.msgprint(f"{s.malzeme}: birim fiyat girilmemiş.", indicator="orange", alert=True)

		for s in self.iscilikler:
			degisti = eski_islem.get(s.name) != s.islem
			if not (hepsi or degisti or not s.ucret):
				continue
			i = frappe.get_cached_doc("Tabela Islem", s.islem)
			s.ucret_tipi = i.ucret_tipi
			if i.ucret_tipi == "Birim Ücret":
				s.ucret, s.dakika = flt(i.birim_ucret), 0
			else:
				s.ucret = flt(ayar.cnc_dakika if i.ucret_tipi == "CNC" else ayar.el_dakika)
				if not s.dakika or (degisti and s.name in eski_islem):
					s.dakika = i.dakika
			if not s.kisi or (degisti and s.name in eski_islem):
				s.kisi = i.kisi or 1
			if not s.ucret and flt(s.miktar):
				frappe.msgprint(f"{s.islem}: ücret girilmemiş.", indicator="orange", alert=True)

	def hesapla(self):
		kat = self.adet if self.adet_basina else 1
		self.toplam_m2 = flt(flt(self.en_cm) * flt(self.boy_cm) / 10000 * self.adet, 3)
		for s in self.malzemeler:
			if flt(s.uzunluk) < 0 or flt(s.en) < 0 or flt(s.fire) < 0:
				frappe.throw(f"{s.malzeme}: eksi değer girilemez.")
			carpan = flt(s.en) if s.hesap_tipi == ALAN else 1
			s.miktar = flt(flt(s.uzunluk) * carpan * kat * (1 + flt(s.fire) / 100), 3)
			s.tutar = flt(s.miktar * flt(s.birim_fiyat), 2)
		for s in self.iscilikler:
			if flt(s.miktar) < 0 or flt(s.dakika) < 0 or cint(s.kisi) < 0:
				frappe.throw(f"{s.islem}: eksi değer girilemez.")
			carpan = 1 if s.ucret_tipi == "Birim Ücret" else flt(s.dakika)
			s.tutar = flt(flt(s.miktar) * carpan * kat * cint(s.kisi) * flt(s.ucret), 2)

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


def _hazir(name):
	doc = frappe.get_doc("Tabela Hesabi", name, for_update=True)
	doc.check_permission("write")
	if doc.sablon:
		frappe.throw("Şablondan önce yeni bir hesap açın.")
	if not doc.urun:
		frappe.throw("Tabela Ürünü alanını seçin.")
	if not doc.maliyet:
		frappe.throw("Hesapta miktar girilmemiş.")
	return doc


@frappe.whitelist(methods=["POST"])
def recete_yap(name):
	doc = _hazir(name)
	if doc.recete and frappe.db.get_value("BOM", doc.recete, "docstatus") in (0, 1):
		frappe.throw(f"Bu hesabın reçetesi var: {doc.recete}. Yenisi için önce onu iptal edin.")
	doc.db_set("recete", recete_olustur(doc))
	return doc.recete


@frappe.whitelist(methods=["POST"])
def is_karti_ac(name):
	from tabela_app.tabela.doctype.tabela_isi.tabela_isi import hesaptan_is
	doc = _hazir(name)
	if not doc.tabela_tipi:
		frappe.throw("Tabela Tipi alanını seçin.")
	if doc.is_karti and frappe.db.get_value("Tabela Isi", doc.is_karti, "durum") not in (None, "İptal"):
		frappe.throw(f"Bu hesabın iş kartı var: {doc.is_karti}")
	return hesaptan_is(doc).name


@frappe.whitelist(methods=["POST"])
def teklif_yap(name):
	doc = _hazir(name)
	if not doc.musteri:
		frappe.throw("Müşteriyi seçin.")
	if doc.teklif and frappe.db.get_value("Quotation", doc.teklif, "docstatus") in (0, 1):
		frappe.throw(f"Bu hesabın teklifi var: {doc.teklif}")
	doc.db_set("teklif", teklif_olustur(doc))
	return doc.teklif
