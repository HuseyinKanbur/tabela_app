"""Hesaba eklenen SVG'yi okur, satır miktarlarını çizimden bulur, yerleşim resmini üretir."""
import hashlib
import json
import math

import frappe
from frappe.utils import cint, flt

from tabela_app import __version__ as surum
from tabela_app.tabela import svg_oku, yerlesim

ALAN_TIPI = "Alan (m²)"
ELLE, YERLESIM, LED = "Elle", "Yerleşim (tabaka)", "LED Gücü (W)"
SURE = 7 * 24 * 3600
EN_COK_RESIM = 12  # malzeme başına çizilen tabaka
SVG_SINIRI = 10 * 1024 * 1024


def _dosya(url):
	ad = frappe.db.get_value("File", {"file_url": url}, order_by="creation desc")
	if not ad:
		frappe.throw("SVG dosyası bulunamadı. Yeniden ekleyin.")
	doc = frappe.get_doc("File", ad)
	doc.check_permission("read")
	icerik = doc.get_content()
	return icerik.encode() if isinstance(icerik, str) else icerik


def cizim(url, olcek):
	if not url.lower().endswith(".svg"):
		frappe.throw("Yalnızca .svg dosyası yükleyin. Corel'de Dosya > Dışa Aktar > SVG.")
	icerik = _dosya(url)
	if len(icerik) > SVG_SINIRI:
		frappe.throw("SVG dosyası 10 MB'tan büyük. İçindeki resimleri silip yeniden kaydedin.")
	iz = hashlib.sha256(icerik + f"|{flt(olcek)}|2".encode()).hexdigest()
	onbellek = frappe.cache()
	c = onbellek.get_value(f"tabela_svg:{iz}")
	if not c:
		try:
			c = svg_oku.oku(icerik.decode("utf-8-sig", errors="replace"), flt(olcek) or 1)
		except svg_oku.SvgHatasi as e:
			frappe.throw(str(e))
		c["iz"] = iz
		onbellek.set_value(f"tabela_svg:{iz}", c, expires_in_sec=SURE)
	return c


def gruplari_yaz(hesap, c):
	"""Renk/katman gruplarını tabloya yazar; kullanıcının hesap dışı bıraktıkları korunur."""
	haric = {g.grup for g in hesap.gruplar if not g.dahil}
	hesap.gruplar = []
	gruplar = {}
	for p in c["parcalar"]:
		gruplar.setdefault(p["grup"], []).append(p)
	for ad, ps in sorted(gruplar.items(), key=lambda x: -sum(p["alan"] for p in x[1])):
		o = _olcu(ps)
		hesap.append("gruplar", {"grup": ad, "dahil": 0 if ad in haric else 1, "parca": len(ps), "en_cm": o["en"] / 10, "boy_cm": o["boy"] / 10,
			"alan_m2": o["alan"], "cevre_m": o["cevre"], "dis_cevre_m": o["dis_cevre"]})


def _olcu(ps):
	k = svg_oku.birlestir([p["kutu"] for p in ps])
	return {"en": k[2] - k[0], "boy": k[3] - k[1], "alan": sum(p["alan"] for p in ps) / 1e6, "sayi": len(ps),
		"dis_cevre": sum(p["dis_cevre"] for p in ps) / 1000, "cevre": sum(p["dis_cevre"] + p["ic_cevre"] for p in ps) / 1000}


class Olcum:
	"""Bir hesabın çizim ölçüleri. Bütün değerler işin tamamı (adet dahil) içindir."""

	def __init__(self, hesap):
		self.hesap = hesap
		self.adet = max(cint(hesap.adet), 1)
		self.cizim = cizim(hesap.svg_dosya, hesap.svg_olcek) if hesap.svg_dosya else None
		self.ayar = frappe.get_cached_doc("Tabela Ayarlari")
		self.uyarilar = []
		self._olculer = {}

	def parcalar(self, grup):
		if not self.cizim:
			return []
		if grup:
			return [p for p in self.cizim["parcalar"] if p["grup"] == grup]
		dahil = {g.grup for g in self.hesap.gruplar if g.dahil}
		return [p for p in self.cizim["parcalar"] if p["grup"] in dahil]

	def olcu(self, grup):
		grup = grup or ""
		if grup not in self._olculer:
			ps = self.parcalar(grup)
			if grup and not ps:
				self.uyar(f"“{grup}” çizimde yok. Bu gruba bağlı satırlar 0 sayıldı.")
			self._olculer[grup] = _olcu(ps) if ps else None
		return self._olculer[grup]

	def uyar(self, yazi):
		if yazi not in self.uyarilar:
			self.uyarilar.append(yazi)

	def deger(self, olcu, grup, ad):
		"""Ölçü seçiminin sayısal karşılığı (m, m² veya adet)."""
		if olcu == "Tabela Adedi":
			return self.adet
		o = self.olcu(grup)
		if olcu in ("Kutu Alanı (m²)", "Kutu Çevresi (m)"):
			en, boy = (o["en"] / 1000, o["boy"] / 1000) if o else ((0, 0) if grup else (flt(self.hesap.en_cm) / 100, flt(self.hesap.boy_cm) / 100))
			return (en * boy if olcu == "Kutu Alanı (m²)" else 2 * (en + boy)) * self.adet
		if not o:
			if not grup:
				self.uyar("SVG yüklenmediği için çizimden hesaplanan satırlar 0. Çizimi yükleyin veya miktarı elle girin.")
			return 0
		anahtar = {"Harf Çevresi (m)": "cevre", "Dış Çevre (m)": "dis_cevre", "Harf Alanı (m²)": "alan", "Parça Sayısı": "sayi"}.get(olcu)
		if not anahtar:
			frappe.throw(f"{ad}: “{olcu}” ölçüsü burada kullanılamaz.")
		return o[anahtar] * self.adet

	def yerlesim(self, grup, en, malzeme):
		ps = self.parcalar(grup)
		if not ps or flt(en) <= 0:
			return None
		m = frappe.get_cached_doc("Tabela Malzeme", malzeme)
		deger = lambda alan, vars_: flt(self.ayar.get(alan)) if self.ayar.get(alan) not in (None, "") else vars_
		ozellik = dict(en=round(flt(en) * 1000, 1), boy=round(flt(m.tabaka_boyu) * 1000, 1), bosluk=deger("parca_boslugu", 8), kenar=deger("kenar_payi", 10),
			adet=self.adet, tam_tabaka=bool(m.tam_tabaka))
		if ozellik["en"] <= 2 * ozellik["kenar"]:
			frappe.throw(f"{malzeme}: tabaka eni kenar payından küçük.")
		iz = hashlib.sha256(json.dumps([self.cizim["iz"], sorted({p["grup"] for p in ps}), ozellik, 3], sort_keys=True).encode()).hexdigest()
		onbellek = frappe.cache()
		y = onbellek.get_value(f"tabela_yer:{iz}")
		if not y:
			y = yerlesim.yerlestir(ps, **ozellik)
			if y:
				onbellek.set_value(f"tabela_yer:{iz}", y, expires_in_sec=SURE)
		return y

	def uygula(self):
		"""Satırların miktarını doldurur. “Elle” satırlara dokunmaz."""
		for s in self.hesap.malzemeler:
			olcu = s.olcu or ELLE
			if olcu in (ELLE, LED):
				continue
			katsayi = flt(s.katsayi)
			if olcu == YERLESIM:
				if s.hesap_tipi != ALAN_TIPI:
					frappe.throw(f"{s.malzeme}: “{YERLESIM}” yalnızca hesap tipi “{ALAN_TIPI}” olan malzemede kullanılır.")
				y = self.yerlesim(s.grup, s.en, s.malzeme)
				if not y:
					self.deger("Harf Alanı (m²)", s.grup, s.malzeme)
				elif y["bolunen"]:
					self.uyar(f"{s.malzeme}: {y['bolunen']} parça tabakaya sığmadı, ekli kesilecek şekilde hesaplandı.")
				s.uzunluk = math.ceil(y["uzunluk"] / 10 - 1e-6) / 100 * katsayi if y else 0
				continue
			d = self.deger(olcu, s.grup, s.malzeme) * katsayi
			if s.hesap_tipi == ALAN_TIPI:
				if "Alan" not in olcu:
					frappe.throw(f"{s.malzeme}: m² ile hesaplanan malzemede “{YERLESIM}” veya alan ölçüsü seçin.")
				d = d / flt(s.en) if flt(s.en) else 0
			s.uzunluk = math.ceil(d - 1e-6) if s.hesap_tipi == "Adet" else flt(d, 3)

		for s in self.hesap.malzemeler:
			if (s.olcu or ELLE) == LED:
				self._guc_kaynagi(s)

		for s in self.hesap.iscilikler:
			olcu = s.olcu or ELLE
			if olcu != ELLE:
				s.miktar = flt(self.deger(olcu, s.grup, s.islem) * flt(s.katsayi), 3)

	def _guc_kaynagi(self, s):
		kapasite = flt(frappe.get_cached_value("Tabela Malzeme", s.malzeme, "watt"))
		if kapasite <= 0:
			frappe.throw(f"{s.malzeme}: Tabela Malzeme kaydında gücünü (watt) girin.")
		toplam = 0
		for l in self.hesap.malzemeler:
			if l is s or (l.olcu or ELLE) == LED or (s.grup and l.grup and l.grup != s.grup):
				continue
			m = frappe.get_cached_doc("Tabela Malzeme", l.malzeme)
			if m.led:
				kat = self.adet if (l.olcu or ELLE) == ELLE and self.hesap.adet_basina else 1
				toplam += flt(l.uzunluk) * flt(m.watt) * kat
		s.uzunluk = math.ceil(toplam * flt(s.katsayi) / kapasite - 1e-6)


# ---------------------------------------------------------------- resim
def _yol(p, ox, oy, k, delik=()):
	d = []
	for kontur in (p, *delik):
		son, n = None, []
		for x, y in kontur:
			q = ((x + ox) * k, (y + oy) * k)
			if son is None or math.dist(q, son) >= 1.2:
				n.append(f"{q[0]:.1f} {q[1]:.1f}")
				son = q
		if len(n) > 2:
			d.append("M" + "L".join(n) + "Z")
	return "".join(d)


def _cm(mm):
	return f"{mm / 10:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _kacis(yazi):
	return frappe.utils.escape_html(str(yazi))


def resim(hesap):
	"""Çizimin ve her tabaka malzemesinin yerleşim resmi (yalnızca kendi ürettiğimiz şekiller)."""
	o = Olcum(hesap)
	if not o.cizim:
		return ""
	c = o.cizim
	k = min(900 / c["en"], 420 / c["boy"])
	dahil = {g.grup for g in hesap.gruplar if g.dahil}
	yollar = ""
	for p in c["parcalar"]:
		ortak = f'fill="{_dolgu(p["renk"])}" stroke="#888" stroke-width=".5" opacity="{1 if p["grup"] in dahil else .15}"'
		yollar += f'<path {ortak} fill-rule="evenodd" d="{_yol(p["dis"], 0, 0, k, p["delikler"])}"/>'
		yollar += "".join(f'<path {ortak} d="{_yol(e, 0, 0, k)}"/>' for e in p["ekler"])
	bolum = [_kutu(f"Programın okuduğu parçalar: {_cm(c['en'])} × {_cm(c['boy'])} cm", c["en"] * k, c["boy"] * k, yollar, "Soluk görünen gruplar hesaba katılmaz.")]
	gorulen = {}
	for s in hesap.malzemeler:
		if s.olcu != YERLESIM:
			continue
		y = o.yerlesim(s.grup, s.en, s.malzeme)
		if not y:
			continue
		iz = (s.grup, s.en, y["uzunluk"], len(y["levhalar"]))
		if iz in gorulen:
			gorulen[iz]["ad"].append(s.malzeme)
		else:
			gorulen[iz] = {"ad": [s.malzeme], "y": y, "ps": o.parcalar(s.grup), "grup": s.grup}
	tabakalar = [_yerlesim_resmi(g) for g in gorulen.values()]
	if not tabakalar:
		tabakalar = [_ornek_yerlesim(o)]
	# Önce tabakalar, en altta programın okuduğu çizim
	return "".join(tabakalar + bolum) + f'<div class="text-muted small">Tabela {surum}. Büyütmek için resme tıklayın.</div>'


def _ornek_yerlesim(o):
	"""Tabaka malzemesi yoksa da dizim görünsün: fiyata girmez."""
	ps = o.parcalar(None)
	if not ps:
		return _uyari("Hesaba katılan parça yok. Parça Grupları tablosunda en az birini işaretleyin.")
	y = yerlesim.yerlestir(ps, 1350, 3050, adet=o.adet)
	return _uyari("Hesapta tabaka malzemesi yok. Aşağıdaki örnek dizim fiyata girmez. Ürün Ekle'ye basın veya Ayarlar'dan fiyat dosyasını yükleyin.") + _yerlesim_resmi(
		{"ad": ["Örnek dizim"], "y": y, "ps": ps, "grup": None})


def _uyari(yazi):
	return f'<div class="alert alert-warning" style="margin-bottom:12px">{_kacis(yazi)}</div>'


def _dolgu(renk):
	"""Beyaz ve çok açık harfler beyaz tabakada kaybolmasın."""
	if not renk.startswith("#"):
		return "#9ec5e8"
	r, g, b = (int(renk[i:i + 2], 16) for i in (1, 3, 5))
	return "#9ec5e8" if 0.299 * r + 0.587 * g + 0.114 * b > 215 else renk


def _yerlesim_resmi(g):
	"""Her tabaka ayrı çizilir: kullanılan bölüm beyaz, artan bölüm taralı. Boy soldan sağa."""
	y, ps, en = g["y"], g["ps"], g["y"]["en"]
	tabaka_boyu = y["tabaka_boyu"]
	uzun = tabaka_boyu or max(y["levhalar"])
	k = min(860 / uzun, 330 / en)
	sekil, ust = "", 0
	for no, boy in enumerate(y["levhalar"][:EN_COK_RESIM]):
		h = en * k
		if tabaka_boyu:
			ad = f"Tabaka {no + 1}: {_cm(en)} × {_cm(tabaka_boyu)} cm, kullanılan {_cm(boy)} cm"
			if tabaka_boyu - boy > 1:
				ad += f", artan {_cm(tabaka_boyu - boy)} cm"
		else:
			ad = f"Rulo: {_cm(en)} cm en, giden {_cm(boy)} cm"
		sekil += f'<text x="0" y="{ust + 13:.1f}" font-size="13" fill="#333">{_kacis(ad)}</text>'
		ust += 20
		sekil += f'<rect x="0" y="{ust:.1f}" width="{uzun * k if tabaka_boyu else boy * k:.1f}" height="{h:.1f}" fill="#dcdcdc" stroke="#444"/>'
		sekil += f'<rect x="0" y="{ust:.1f}" width="{boy * k:.1f}" height="{h:.1f}" fill="#fff" stroke="#444"/>'
		for r in y["yerler"]:
			if r["levha"] != no:
				continue
			x, z = r["x"] * y["hucre"] + y["kenar"], r["y"] * y["hucre"] + y["kenar"]
			if r["ek"]:
				sekil += (f'<rect x="{z * k:.1f}" y="{ust + (en - x - r["en"] * y["hucre"]) * k:.1f}" width="{r["boy"] * y["hucre"] * k:.1f}"'
					f' height="{r["en"] * y["hucre"] * k:.1f}" fill="#f3c98b" stroke="#a60" stroke-dasharray="4 3"/>')
				continue
			# 90° çevrilir; eksenleri yalnızca değiştirmek harfleri aynalardı
			parca = ps[r["no"]]
			tum = [n for d in (parca["dis"], *parca["ekler"]) for n in d]
			tasi = lambda p: [(b + z, en - a - x) for a, b in yerlesim.dondur(p, r["aci"], tum)]
			renk = _dolgu(parca["renk"])
			sekil += (f'<path fill="{renk}" fill-opacity=".8" stroke="#333" stroke-width=".6"'
				f' fill-rule="evenodd" d="{_yol(tasi(parca["dis"]), 0, ust / k, k, [tasi(d) for d in parca["delikler"]])}"/>')
			for e in parca["ekler"]:
				sekil += f'<path fill="{renk}" fill-opacity=".8" stroke="#333" stroke-width=".6" d="{_yol(tasi(e), 0, ust / k, k)}"/>'
		if tabaka_boyu and tabaka_boyu - boy > 1:
			sekil += f'<line x1="{boy * k:.1f}" y1="{ust:.1f}" x2="{boy * k:.1f}" y2="{ust + h:.1f}" stroke="#c00" stroke-width="1.5" stroke-dasharray="7 4"/>'
		ust += h + 14
	baslik = f"{', '.join(g['ad'])}{' / ' + g['grup'] if g['grup'] else ''}"
	alt = f"Toplam giden: {_cm(en)} × {_cm(y['uzunluk'])} cm ({_m2(y['uzunluk'] * en)} m²)"
	if tabaka_boyu:
		alt += f", {y['tabaka']} tabaka"
	alt += f", doluluk %{y['doluluk'] * 100:.0f}"
	if y["kismi"] or len(y["levhalar"]) > EN_COK_RESIM:
		alt += ". Resimde bir kısmı gösteriliyor."
	return _kutu(baslik, uzun * k, ust, sekil, alt)


def _m2(mm2):
	return f"{mm2 / 1e6:.2f}".replace(".", ",")


def _kutu(baslik, en, boy, icerik, alt=""):
	return (f'<div style="margin-bottom:18px"><div style="font-weight:600;margin-bottom:6px">{_kacis(baslik)}</div>'
		f'<svg viewBox="-2 -2 {en + 4:.0f} {boy + 4:.0f}" style="width:100%;max-width:{en + 4:.0f}px;height:auto;background:#fff;cursor:zoom-in" role="img">{icerik}</svg>'
		f'<div class="text-muted small" style="margin-top:4px">{_kacis(alt)}</div></div>')
