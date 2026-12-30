import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime, time_diff_in_seconds

BITEN = ("Tamamlandı", "Atlandı")
KAPALI = ("Teslim Edildi", "İptal")


class TabelaIsi(Document):
	def before_insert(self):
		self.durum = "Planlandı"
		self.asamalar = []
		tip = frappe.get_doc("Tabela Tipi", self.tabela_tipi)
		for a in tip.asamalar:
			if a.sadece_isikli and self.isik_tipi == "Işıksız":
				continue
			self.append("asamalar", {"asama": a.asama, "tahmini_saat": a.tahmini_saat, "durum": "Bekliyor"})
		if not self.asamalar:
			frappe.throw("Bu tabela tipinde uygulanacak üretim aşaması yok.")

	def validate(self):
		if not self.is_new() and not self.flags.asama_islemi:
			eski = self.get_doc_before_save()
			if eski and (self.guncel_asama != eski.guncel_asama or self.durum != eski.durum):
				frappe.throw("Aşama elle değiştirilemez. İş kartını açıp Başla / Bitir düğmelerini kullanın.")
		self.asama_hesapla()

	def asama_hesapla(self):
		if self.durum in KAPALI:
			self.guncel_asama = self.durum
			return
		satir = self.siradaki()
		if not satir:
			self.durum = self.guncel_asama = "Montaja Hazır"
			return
		self.guncel_asama = satir.asama
		if self.durum != "Beklemede":
			basladi = any(a.durum != "Bekliyor" for a in self.asamalar)
			self.durum = "Üretimde" if basladi else "Planlandı"

	def siradaki(self):
		return next((a for a in self.asamalar if a.durum not in BITEN), None)


def _sureyi_ekle(satir):
	if satir.son_baslangic:
		dakika = time_diff_in_seconds(now_datetime(), satir.son_baslangic) / 60
		satir.sure_dk = round((satir.sure_dk or 0) + max(dakika, 0), 1)
		satir.son_baslangic = None


@frappe.whitelist(methods=["POST"])
def asama_islemi(name, islem, asama=None, neden=None):
	"""Atölye düğmeleri: Başla, Durdur, Bitir, Atla, Beklet, Devam, Teslim."""
	doc = frappe.get_doc("Tabela Isi", name, for_update=True)
	doc.check_permission("write")

	if doc.durum in KAPALI:
		frappe.throw(f"Bu iş kapalı: {doc.durum}")
	if islem in ("Atla", "Teslim"):
		frappe.only_for(("Tabela Yonetici", "System Manager"))

	satir = doc.siradaki()
	if islem in ("Başla", "Durdur", "Bitir", "Atla"):
		if not satir:
			frappe.throw("Bütün aşamalar tamamlanmış.")
		# Ekran eskiyse yanlış aşamanın bitirilmesini önler
		if asama and asama != satir.asama:
			frappe.throw(f"İş şu an {satir.asama} aşamasında. Sayfayı yenileyin.")
		if doc.durum == "Beklemede":
			frappe.throw("İş beklemede. Önce Devam Et düğmesine basın.")

	if islem == "Başla":
		if satir.durum == "Devam Ediyor":
			frappe.throw("Bu aşama zaten başlatılmış.")
		satir.durum = "Devam Ediyor"
		satir.personel = frappe.session.user
		satir.son_baslangic = now_datetime()
		satir.baslangic = satir.baslangic or satir.son_baslangic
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
	elif islem == "Atla":
		_sureyi_ekle(satir)
		satir.durum = "Atlandı"
	elif islem == "Beklet":
		if not (neden or "").strip():
			frappe.throw("Bekleme nedenini yazın.")
		if not satir or doc.durum == "Beklemede":
			frappe.throw("Bu iş beklemeye alınamaz.")
		if satir.durum == "Devam Ediyor":
			_sureyi_ekle(satir)
			satir.durum = "Durduruldu"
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
	doc.save()
	return doc.guncel_asama


def siparisten_olustur(so, method=None):
	"""Satış siparişi onaylanınca, tabela tipi olan her satır için iş kartı açar."""
	acilan = []
	for s in so.items:
		tip = s.get("tabela_tipi") or frappe.db.get_value("Item", s.item_code, "tabela_tipi")
		if not tip or frappe.db.exists("Tabela Isi", {"siparis_satiri": s.name}):
			continue
		doc = frappe.get_doc({
			"doctype": "Tabela Isi",
			"baslik": f"{so.customer_name or so.customer} - {s.item_name}"[:140],
			"tabela_tipi": tip,
			"isik_tipi": s.get("tabela_isik_tipi") or "Işıksız",
			"adet": s.qty,
			"en_cm": s.get("tabela_en_cm"),
			"boy_cm": s.get("tabela_boy_cm"),
			"derinlik_cm": s.get("tabela_derinlik_cm"),
			"teslim_tarihi": s.delivery_date or so.delivery_date,
			"satis_siparisi": so.name,
			"siparis_satiri": s.name,
			"musteri": so.customer,
			"urun": s.item_code,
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
