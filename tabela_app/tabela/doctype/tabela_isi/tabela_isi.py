import frappe
from frappe.model.document import Document
from frappe.utils import cint, flt, now_datetime, nowdate, time_diff_in_seconds

BITEN = ("Tamamlandı", "Atlandı")
KAPALI = ("Teslim Edildi", "İptal")
SIRA = ("Kesim", "Büküm", "Kaynak", "Polisaj", "Boya", "Baskı ve Folyo", "LED Montaj", "Birleştirme", "Elektrik Test", "Paketleme")


def grup_no(satir):
	return cint(satir.grup) or cint(satir.idx)


class TabelaIsi(Document):
	def before_insert(self):
		self.durum = "Planlandı"
		self.asamalar = []
		tip = frappe.get_doc("Tabela Tipi", self.tabela_tipi)
		for a in tip.asamalar:
			if a.sadece_isikli and self.isik_tipi == "Işıksız":
				continue
			self.append("asamalar", {"asama": a.asama, "istasyon": a.istasyon, "grup": grup_no(a),
				"tahmini_saat": a.tahmini_saat, "plan_dk": flt(a.tahmini_saat) * 60, "durum": "Bekliyor", "kisi": 1})
		if self.hesap:
			self.hesaptan_doldur()
		if not self.asamalar:
			frappe.throw("Bu tabela tipinde uygulanacak üretim aşaması yok.")
		self.istasyon_bilgisi()

	def hesaptan_doldur(self):
		hesap = frappe.get_doc("Tabela Hesabi", self.hesap)
		kat = hesap.adet if hesap.adet_basina else 1
		self.sabit_iscilik = 0
		plan = {}
		for s in hesap.iscilikler:
			if not flt(s.tutar):
				continue
			if s.ucret_tipi == "Birim Ücret":
				self.sabit_iscilik += s.tutar
				continue
			i = frappe.get_cached_doc("Tabela Islem", s.islem)
			p = plan.setdefault(i.asama or "Birleştirme", {"dk": 0, "kisi": 1, "istasyon": {}})
			dk = flt(s.miktar) * flt(s.dakika) * cint(s.kisi) * kat
			p["dk"] += dk
			p["istasyon"][i.istasyon] = p["istasyon"].get(i.istasyon, 0) + dk
			p["kisi"] = max(p["kisi"], cint(s.kisi))
		for ad, p in plan.items():
			satir = next((a for a in self.asamalar if a.asama == ad), None) or self.asama_ekle(ad)
			satir.plan_dk = p["dk"]
			satir.kisi = p["kisi"]
			# Hesaptaki istasyon tipteki varsayılandan daha doğru: en çok süre harcanan alınır
			agir = max(p["istasyon"], key=lambda k: p["istasyon"][k])
			satir.istasyon = agir or satir.istasyon

		self.malzemeler, self.fasonlar = [], []
		for s in hesap.malzemeler:
			if flt(s.miktar):
				birim = {"Metre": "m", "Adet": "adet"}.get(s.hesap_tipi, "m²")
				self.append("malzemeler", {"malzeme": s.malzeme, "plan_miktar": s.miktar, "gercek_miktar": s.miktar, "birim": birim, "birim_fiyat": flt(s.tutar) / flt(s.miktar)})
		for s in hesap.fasonlar:
			self.append("fasonlar", {"fason_isi": s.fason_isi, "tedarikci": s.tedarikci, "plan_tutar": s.tutar})
		self.plan_iscilik = hesap.iscilik_toplam
		if not flt(self.satis):
			self.satis = hesap.satis

	def asama_ekle(self, ad):
		"""Hesapta olup tipte olmayan aşamayı doğal sırasına koyar."""
		konum = next((n for n, a in enumerate(self.asamalar) if SIRA.index(a.asama) > SIRA.index(ad)), len(self.asamalar))
		grup = grup_no(self.asamalar[konum]) if konum < len(self.asamalar) else max([grup_no(a) for a in self.asamalar] or [0]) + 1
		for a in self.asamalar[konum:]:
			a.grup = grup_no(a) + 1
		satir = self.append("asamalar", {"asama": ad, "durum": "Bekliyor", "grup": grup, "kisi": 1})
		self.asamalar.insert(konum, self.asamalar.pop())
		for n, a in enumerate(self.asamalar, 1):
			a.idx = n
		return satir

	def istasyon_bilgisi(self):
		ayar = frappe.get_cached_doc("Tabela Ayarlari")
		for a in self.asamalar:
			if not a.istasyon:
				continue
			ist = frappe.get_cached_doc("Tabela Istasyon", a.istasyon)
			a.fason = ist.fason
			a.dk_ucret = 0 if ist.fason else flt(ayar.cnc_dakika if ist.ucret_tipi == "CNC" else ayar.el_dakika)
			if ist.fason and not any(x.fason_isi == a.istasyon for x in self.fasonlar):
				self.append("fasonlar", {"fason_isi": a.istasyon, "plan_tutar": 0})

	def validate(self):
		if not self.is_new() and not self.flags.asama_islemi:
			eski = self.get_doc_before_save()
			if eski and (self.guncel_asama != eski.guncel_asama or self.durum != eski.durum):
				frappe.throw("Aşama elle değiştirilemez. İş kartını açıp Başla / Bitir düğmelerini kullanın.")
		self.asama_hesapla()
		self.maliyet_hesapla()
		self.yetismez = int(bool(self.durum not in (*KAPALI, "Montaja Hazır") and self.teslim_tarihi and self.tahmini_bitis
			and str(self.tahmini_bitis) > str(self.teslim_tarihi)))

	def after_insert(self):
		if self.hesap:
			frappe.db.set_value("Tabela Hesabi", self.hesap, "is_karti", self.name)
		planla_arkada()

	def asama_hesapla(self):
		if self.durum in KAPALI:
			self.guncel_asama = self.durum
			return
		sira = self.siradakiler()
		if not sira:
			self.durum = self.guncel_asama = "Montaja Hazır"
			return
		self.guncel_asama = next((a for a in sira if a.durum == "Devam Ediyor"), sira[0]).asama
		if self.durum != "Beklemede":
			basladi = any(a.durum != "Bekliyor" for a in self.asamalar)
			self.durum = "Üretimde" if basladi else "Planlandı"

	def siradakiler(self):
		"""Şu anda çalışılabilecek aşamalar: bitmemiş en küçük sıra numarasındakiler."""
		acik = [a for a in self.asamalar if a.durum not in BITEN]
		if not acik:
			return []
		ilk = min(grup_no(a) for a in acik)
		return [a for a in acik if grup_no(a) == ilk]

	def maliyet_hesapla(self):
		ayar = frappe.get_cached_doc("Tabela Ayarlari")
		for m in self.malzemeler:
			if flt(m.gercek_miktar) < 0:
				frappe.throw(f"{m.malzeme}: eksi miktar girilemez.")
			if not m.birim:
				k = frappe.get_cached_doc("Tabela Malzeme", m.malzeme)
				from tabela_app.tabela.doctype.tabela_ayarlari.tabela_ayarlari import kur
				m.birim = {"Metre": "m", "Adet": "adet"}.get(k.hesap_tipi, "m²")
				m.birim_fiyat = flt(k.birim_fiyat) * kur(k.para_birimi, ayar)
		self.plan_malzeme = flt(sum(flt(m.plan_miktar) * flt(m.birim_fiyat) for m in self.malzemeler), 2)
		self.plan_fason = flt(sum(flt(x.plan_tutar) for x in self.fasonlar), 2)
		self.plan_maliyet = flt(self.plan_malzeme + flt(self.plan_iscilik) + self.plan_fason, 2)
		self.plan_kar = flt(flt(self.satis) - self.plan_maliyet, 2) if self.hesap else 0

		self.gercek_malzeme = flt(sum(flt(m.gercek_miktar) * flt(m.birim_fiyat) for m in self.malzemeler), 2) if self.malzeme_girildi else self.plan_malzeme
		self.gercek_iscilik = flt(flt(self.sabit_iscilik) + sum(flt(a.sure_dk) * (cint(a.kisi) or 1) * flt(a.dk_ucret) for a in self.asamalar if not a.fason), 2)
		self.gercek_fason = flt(sum(flt(x.gercek_tutar) or flt(x.plan_tutar) for x in self.fasonlar), 2)
		self.gercek_maliyet = flt(self.gercek_malzeme + self.gercek_iscilik + self.gercek_fason, 2)
		self.gercek_kar = flt(flt(self.satis) - self.gercek_maliyet, 2) if flt(self.satis) else 0


def _sureyi_ekle(satir):
	if satir.son_baslangic:
		if not satir.fason:
			dakika = time_diff_in_seconds(now_datetime(), satir.son_baslangic) / 60
			satir.sure_dk = round((satir.sure_dk or 0) + max(dakika, 0), 1)
		satir.son_baslangic = None


def _fason_tarihi(doc, satir, alan):
	if not satir.fason:
		return
	kayit = next((x for x in doc.fasonlar if x.fason_isi == satir.istasyon), None)
	if kayit and not kayit.get(alan):
		kayit.set(alan, nowdate())


@frappe.whitelist(methods=["POST"])
def asama_islemi(name, islem, asama=None, neden=None):
	"""Atölye düğmeleri: Başla, Durdur, Bitir, Atla, Beklet, Devam, Teslim."""
	doc = frappe.get_doc("Tabela Isi", name, for_update=True)
	doc.check_permission("write")

	if doc.durum in KAPALI:
		frappe.throw(f"Bu iş kapalı: {doc.durum}")
	if islem in ("Atla", "Teslim"):
		frappe.only_for(("Tabela Yonetici", "System Manager"))

	sira = doc.siradakiler()
	satir = next((a for a in sira if a.asama == asama), None) if asama else (sira[0] if sira else None)
	if islem in ("Başla", "Durdur", "Bitir", "Atla"):
		if not sira:
			frappe.throw("Bütün aşamalar tamamlanmış.")
		# Ekran eskiyse yanlış aşamanın bitirilmesini önler
		if not satir:
			frappe.throw(f"İş şu an {', '.join(a.asama for a in sira)} aşamasında. Sayfayı yenileyin.")
		if doc.durum == "Beklemede":
			frappe.throw("İş beklemede. Önce Devam Et düğmesine basın.")

	if islem == "Başla":
		if satir.durum == "Devam Ediyor":
			frappe.throw("Bu aşama zaten başlatılmış.")
		satir.durum = "Devam Ediyor"
		satir.personel = frappe.session.user
		satir.son_baslangic = now_datetime()
		satir.baslangic = satir.baslangic or satir.son_baslangic
		_fason_tarihi(doc, satir, "gonderim")
	elif islem == "Durdur":
		if satir.durum != "Devam Ediyor":
			frappe.throw("Bu aşama çalışmıyor.")
		_sureyi_ekle(satir)
		satir.durum = "Durduruldu"
	elif islem == "Bitir":
		if satir.durum not in ("Devam Ediyor", "Durduruldu"):
			frappe.throw("Önce Başla düğmesine basın.")
		_sureyi_ekle(satir)
		satir.durum = "Tamamlandı"
		satir.bitis = now_datetime()
		_fason_tarihi(doc, satir, "donus")
	elif islem == "Atla":
		_sureyi_ekle(satir)
		satir.durum = "Atlandı"
	elif islem == "Beklet":
		if not (neden or "").strip():
			frappe.throw("Bekleme nedenini yazın.")
		if not sira or doc.durum == "Beklemede":
			frappe.throw("Bu iş beklemeye alınamaz.")
		for a in sira:
			if a.durum == "Devam Ediyor" and not a.fason:
				_sureyi_ekle(a)
				a.durum = "Durduruldu"
		doc.durum = "Beklemede"
		doc.bekleme_nedeni = neden.strip()
	elif islem == "Devam":
		if doc.durum != "Beklemede":
			frappe.throw("İş beklemede değil.")
		doc.durum = "Üretimde"
		doc.bekleme_nedeni = None
	elif islem == "Teslim":
		if doc.durum != "Montaja Hazır":
			frappe.throw("Üretimi bitmeyen iş teslim edilemez.")
		doc.durum = "Teslim Edildi"
	else:
		frappe.throw("Geçersiz işlem.")

	doc.flags.asama_islemi = True
	# Yetki yukarıda kontrol edildi; ustanın göremediği maliyet alanları da güncellenmeli
	doc.save(ignore_permissions=True)
	return doc.guncel_asama


def hesaptan_is(hesap, **ek):
	doc = frappe.get_doc({
		"doctype": "Tabela Isi", "baslik": hesap.baslik[:140], "hesap": hesap.name, "tabela_tipi": hesap.tabela_tipi,
		"isik_tipi": hesap.isik_tipi or "Işıksız", "adet": hesap.adet, "en_cm": hesap.en_cm, "boy_cm": hesap.boy_cm,
		"musteri": hesap.musteri, "urun": hesap.urun, **ek,
	})
	doc.insert(ignore_permissions=True)
	return doc


def siparisten_olustur(so, method=None):
	"""Satış siparişi onaylanınca, tabela tipi olan her satır için iş kartı açar."""
	acilan = []
	for s in so.items:
		hesap = s.get("tabela_hesabi") and frappe.get_doc("Tabela Hesabi", s.tabela_hesabi)
		tip = s.get("tabela_tipi") or (hesap and hesap.tabela_tipi) or frappe.db.get_value("Item", s.item_code, "tabela_tipi")
		if not tip or frappe.db.exists("Tabela Isi", {"siparis_satiri": s.name}):
			continue
		ortak = {
			"teslim_tarihi": s.delivery_date or so.delivery_date, "satis_siparisi": so.name, "siparis_satiri": s.name,
			"musteri": so.customer, "satis": flt(s.base_net_amount),
		}
		# İş kartı hesaptan önceden açıldıysa ikinci kart yerine siparişe bağlanır
		mevcut = hesap and frappe.db.get_value("Tabela Isi", {"hesap": hesap.name, "satis_siparisi": ["is", "not set"], "durum": ["!=", "İptal"]})
		if mevcut:
			doc = frappe.get_doc("Tabela Isi", mevcut)
			doc.update(ortak)
			doc.save(ignore_permissions=True)
			continue
		# Bir hesap tek iş içindir; kopya siparişte plan ikinci karta da yazılmaz
		if hesap and frappe.db.exists("Tabela Isi", {"hesap": hesap.name, "durum": ["!=", "İptal"]}):
			hesap = None
		doc = frappe.get_doc({
			"doctype": "Tabela Isi",
			"baslik": f"{so.customer_name or so.customer} - {s.item_name}"[:140],
			"hesap": hesap.name if hesap else None,
			"tabela_tipi": tip,
			"isik_tipi": s.get("tabela_isik_tipi") or (hesap and hesap.isik_tipi) or "Işıksız",
			"adet": s.qty,
			"en_cm": s.get("tabela_en_cm"),
			"boy_cm": s.get("tabela_boy_cm"),
			"derinlik_cm": s.get("tabela_derinlik_cm"),
			"urun": s.item_code,
			**ortak,
		})
		# Satışçının iş kartı oluşturma yetkisi yok; kart sipariş onayıyla açılır
		doc.insert(ignore_permissions=True)
		acilan.append(doc.name)
	if acilan:
		frappe.msgprint("Açılan iş kartları: " + ", ".join(acilan), alert=True)


def siparis_iptal(so, method=None):
	for name in frappe.get_all("Tabela Isi", {"satis_siparisi": so.name, "durum": ["not in", KAPALI]}, pluck="name"):
		doc = frappe.get_doc("Tabela Isi", name)
		for satir in doc.asamalar:
			if satir.durum == "Devam Ediyor":
				_sureyi_ekle(satir)
				satir.durum = "Durduruldu"
		doc.durum = "İptal"
		doc.flags.asama_islemi = True
		doc.save(ignore_permissions=True)


def planla_arkada():
	if frappe.flags.in_test or frappe.flags.in_install:
		return
	frappe.enqueue("tabela_app.tabela.planlama.planla", enqueue_after_commit=True, job_id="tabela_planla", deduplicate=True)
