"""SVG çizimini milimetre cinsinden kesim parçalarına çevirir. Ek paket gerektirmez."""
import math
import re
import xml.etree.ElementTree as ET

TOLERANS = 0.05  # mm; eğrinin düz parçalara bölünme hassasiyeti
EN_COK_NOKTA = 600_000
BIRIM = {"mm": 1, "cm": 10, "m": 1000, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6, "px": 25.4 / 96, "": 25.4 / 96}
ATLA = {"defs", "clipPath", "mask", "pattern", "symbol", "marker", "metadata", "style", "title", "desc", "linearGradient", "radialGradient", "filter"}
RENKLER = {
	"Siyah": (0, 0, 0), "Beyaz": (255, 255, 255), "Gri": (128, 128, 128), "Kırmızı": (227, 30, 36), "Koyu Kırmızı": (139, 0, 0),
	"Turuncu": (239, 127, 26), "Sarı": (255, 237, 0), "Yeşil": (0, 152, 70), "Açık Yeşil": (140, 200, 60), "Turkuaz": (0, 175, 190),
	"Mavi": (0, 100, 200), "Açık Mavi": (90, 180, 240), "Lacivert": (30, 40, 110), "Mor": (120, 50, 150), "Pembe": (235, 100, 170),
	"Kahverengi": (120, 75, 40), "Altın": (200, 160, 70),
}
CSS_RENK = {
	"black": "#000000", "white": "#FFFFFF", "red": "#FF0000", "green": "#008000", "lime": "#00FF00", "blue": "#0000FF", "yellow": "#FFFF00",
	"orange": "#FFA500", "gray": "#808080", "grey": "#808080", "silver": "#C0C0C0", "navy": "#000080", "purple": "#800080",
	"maroon": "#800000", "cyan": "#00FFFF", "aqua": "#00FFFF", "magenta": "#FF00FF", "fuchsia": "#FF00FF", "pink": "#FFC0CB", "brown": "#A52A2A",
	"gold": "#FFD700",
}
SAYI = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
YOL = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")


class SvgHatasi(Exception):
	pass


def oku(metin, olcek=1):
	"""{'en','boy','parcalar','uyarilar'}; ölçüler mm. olcek: 1:10 çizim için 10."""
	if re.search(r"<!ENTITY[^>]*&", metin):
		raise SvgHatasi("Dosya desteklenmeyen tanımlar içeriyor. Corel'den yeniden SVG olarak kaydedin.")
	try:
		kok = ET.fromstring(metin)
	except ET.ParseError:
		raise SvgHatasi("Dosya okunamadı. Geçerli bir SVG dosyası değil.") from None
	if _ad(kok) != "svg":
		raise SvgHatasi("Bu dosya SVG değil.")
	return _Okuyucu(kok, float(olcek or 1)).calistir()


def _ad(el):
	return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def _uzunluk(yazi):
	m = re.fullmatch(r"\s*([-+]?[\d.]+(?:[eE][-+]?\d+)?)\s*([a-z%]*)\s*", yazi or "")
	if not m or m.group(2) not in BIRIM:
		return None, None
	return float(m.group(1)) * BIRIM[m.group(2)], m.group(2)


class _Okuyucu:
	def __init__(self, kok, olcek):
		self.kok, self.uyarilar, self.nokta = kok, [], 0
		self.atlanan = {"yazi": 0, "resim": 0, "kopya": 0, "acik": 0, "kullan": 0}
		kutu = [float(x) for x in SAYI.findall(kok.get("viewBox") or "")]
		en, birim = _uzunluk(kok.get("width"))
		boy, _ = _uzunluk(kok.get("height"))
		if len(kutu) == 4 and kutu[2] > 0 and kutu[3] > 0:
			if en and boy:
				sx, sy = en / kutu[2], boy / kutu[3]
				if abs(sx / sy - 1) > 0.005:
					self.uyarilar.append("Çizimin en ve boy ölçeği farklı. Ölçüleri kontrol edin.")
					sx = sy = min(sx, sy)
			else:
				sx = sy = BIRIM["px"]
				birim = ""
			self.taban = (sx * olcek, 0, 0, sy * olcek, -kutu[0] * sx * olcek, -kutu[1] * sy * olcek)
		else:
			s = BIRIM["px"] * olcek
			self.taban = (s, 0, 0, s, 0, 0)
		if birim in ("", "px"):
			self.uyarilar.append("Dosyada mm/cm birimi yok, ölçü piksel üzerinden hesaplandı. Ölçüyü mutlaka kontrol edin.")
		self.stiller = self._css()
		self.katmanlar = [g for g in kok if _ad(g) == "g"]
		self.dolu, self.cizgi = [], {}

	def _css(self):
		sonuc = {}
		for el in self.kok.iter():
			if _ad(el) == "style" and el.text:
				metin = re.sub(r"/\*.*?\*/", "", el.text, flags=re.S)
				for secici, govde in re.findall(r"([^{}]+)\{([^{}]*)\}", metin):
					for s in secici.split(","):
						sonuc.setdefault(s.strip(), {}).update(_bildirim(govde))
		return sonuc

	def calistir(self):
		for el in self.kok:
			katman = None
			if _ad(el) == "g" and len(self.katmanlar) > 1:
				katman = re.sub(r"_x([0-9A-Fa-f]{4})_", lambda m: chr(int(m.group(1), 16)), el.get("id") or "").strip()[:40]
			self._gez(el, self.taban, {"fill": "#000000", "stroke": "none"}, katman)

		parcalar = []
		for grup, renk, konturlar in self.dolu:
			parcalar += _parcala(konturlar, grup, renk)
		for (grup, renk), konturlar in self.cizgi.items():
			parcalar += _parcala(konturlar, grup, renk)

		gorulen, tekil = set(), []
		for p in parcalar:
			if p["alan"] < 1:
				continue
			iz = (p["grup"], *(round(v, 1) for v in p["kutu"]), round(p["alan"], 0))
			if iz in gorulen:
				self.atlanan["kopya"] += 1
				continue
			gorulen.add(iz)
			tekil.append(p)

		a = self.atlanan
		if a["yazi"]:
			self.uyarilar.append(f"{a['yazi']} yazı eğriye çevrilmemiş ve hesaba katılmadı. Corel'de seçip Ctrl+Q yapın.")
		if a["resim"]:
			self.uyarilar.append(f"{a['resim']} resim (bitmap) hesaba katılmadı.")
		if a["kullan"]:
			self.uyarilar.append(f"{a['kullan']} sembol/klon hesaba katılmadı. Corel'de sembolü çözüp yeniden kaydedin.")
		if a["kopya"]:
			self.uyarilar.append(f"Üst üste duran {a['kopya']} aynı parça bir kez sayıldı.")
		if a["acik"]:
			self.uyarilar.append(f"{a['acik']} açık çizgi hesaba katılmadı. Kesilecek parçaysa Corel'de eğriyi kapatın.")
		if not tekil:
			raise SvgHatasi(" ".join(["Dosyada kesilecek kapalı şekil bulunamadı.", *self.uyarilar]))

		kutu = birlestir([p["kutu"] for p in tekil])
		for p in tekil:
			p["dis"] = [(x - kutu[0], y - kutu[1]) for x, y in p["dis"]]
			for ad in ("delikler", "ekler"):
				p[ad] = [[(x - kutu[0], y - kutu[1]) for x, y in d] for d in p[ad]]
			p["kutu"] = (p["kutu"][0] - kutu[0], p["kutu"][1] - kutu[1], p["kutu"][2] - kutu[0], p["kutu"][3] - kutu[1])
		return {"en": kutu[2] - kutu[0], "boy": kutu[3] - kutu[1], "parcalar": tekil, "uyarilar": self.uyarilar}

	def _gez(self, el, matris, stil, katman):
		ad = _ad(el)
		if not ad or ad in ATLA:
			return
		stil = dict(stil)
		bildirim = {}
		bildirim.update(self.stiller.get(ad, {}))
		for alan in ("fill", "stroke", "display", "visibility"):
			if el.get(alan) is not None:
				bildirim[alan] = el.get(alan)
		for sinif in (el.get("class") or "").split():
			bildirim.update(self.stiller.get("." + sinif, {}))
		if el.get("id"):
			bildirim.update(self.stiller.get("#" + el.get("id"), {}))
		bildirim.update(_bildirim(el.get("style") or ""))
		if bildirim.get("display") == "none":
			return
		stil.update({k: v for k, v in bildirim.items() if k != "display" and v != "inherit"})
		if el.get("transform"):
			matris = _carp(matris, _donusum(el.get("transform")))

		if ad in ("g", "a", "switch", "svg"):
			for c in el:
				self._gez(c, matris, stil, katman)
			return
		if stil.get("visibility") in ("hidden", "collapse"):
			return
		if ad in ("text", "flowRoot"):
			self.atlanan["yazi"] += 1
			return
		if ad == "image":
			self.atlanan["resim"] += 1
			return
		if ad == "use":
			self.atlanan["kullan"] += 1
			return
		d = _yol_metni(el, ad)
		if not d:
			return
		dolgu, cizgi = _renk(stil.get("fill")), _renk(stil.get("stroke"))
		if not dolgu and not cizgi:
			return
		konturlar = _duzlestir(d, matris)
		self.nokta += sum(len(k) for k, _ in konturlar)
		if self.nokta > EN_COK_NOKTA:
			raise SvgHatasi("Çizim çok karmaşık. Corel'de düğüm sayısını azaltıp yeniden kaydedin.")
		renk = dolgu or cizgi
		grup = _renk_adi(renk) if dolgu else f"Çizgi {_renk_adi(renk)}"
		if katman:
			grup = f"{katman} / {grup}"
		if dolgu:
			self.dolu.append((grup, renk, [k for k, _ in konturlar]))
		else:
			kapali = [k for k, kapandi in konturlar if kapandi]
			self.atlanan["acik"] += len(konturlar) - len(kapali)
			# Yalnız çizgiyle çizilen harflerin göbeği ayrı nesne olabilir: grup birlikte çözülür
			self.cizgi.setdefault((grup, renk), []).extend(kapali)


def _bildirim(govde):
	sonuc = {}
	for parca in govde.split(";"):
		if ":" in parca:
			k, v = parca.split(":", 1)
			sonuc[k.strip()] = v.replace("!important", "").strip()
	return sonuc


def _renk(deger):
	d = (deger or "").strip()
	if not d or d in ("none", "transparent"):
		return None
	if d.startswith("url("):
		return "degrade"
	if re.fullmatch(r"#[0-9A-Fa-f]{3}", d):
		d = "#" + "".join(c * 2 for c in d[1:])
	if re.fullmatch(r"#[0-9A-Fa-f]{6}", d):
		return d.upper()
	if d.startswith("rgb"):
		s = [float(x) for x in SAYI.findall(d)][:3]
		if len(s) == 3:
			if "%" in d:
				s = [x * 2.55 for x in s]
			return "#" + "".join(f"{max(0, min(255, round(x))):02X}" for x in s)
	return CSS_RENK.get(d.lower(), "#000000")


def _renk_adi(renk):
	if renk == "degrade":
		return "Degrade"
	r = tuple(int(renk[i:i + 2], 16) for i in (1, 3, 5))
	if max(r) - min(r) < 25:
		# Corel'in siyahı #2B2A29 gibi gelir; renksiz tonlar parlaklığa göre adlandırılır
		return f"{'Siyah' if max(r) < 80 else 'Beyaz' if min(r) > 235 else 'Gri'} {renk}"
	ad = min(RENKLER, key=lambda k: sum((a - b) ** 2 for a, b in zip(RENKLER[k], r, strict=True)))
	return f"{ad} {renk}"


def _carp(a, b):
	return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
		a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def _donusum(yazi):
	m = (1, 0, 0, 1, 0, 0)
	for ad, ic in re.findall(r"(\w+)\s*\(([^)]*)\)", yazi):
		s = [float(x) for x in SAYI.findall(ic)]
		if ad == "matrix" and len(s) == 6:
			y = tuple(s)
		elif ad == "translate" and s:
			y = (1, 0, 0, 1, s[0], s[1] if len(s) > 1 else 0)
		elif ad == "scale" and s:
			y = (s[0], 0, 0, s[1] if len(s) > 1 else s[0], 0, 0)
		elif ad == "rotate" and s:
			c, n = math.cos(math.radians(s[0])), math.sin(math.radians(s[0]))
			y = (c, n, -n, c, 0, 0)
			if len(s) == 3:
				y = _carp(_carp((1, 0, 0, 1, s[1], s[2]), y), (1, 0, 0, 1, -s[1], -s[2]))
		elif ad == "skewX" and s:
			y = (1, 0, math.tan(math.radians(s[0])), 1, 0, 0)
		elif ad == "skewY" and s:
			y = (1, math.tan(math.radians(s[0])), 0, 1, 0, 0)
		else:
			continue
		m = _carp(m, y)
	return m


def _yol_metni(el, ad):
	def s(alan):
		m = SAYI.match((el.get(alan) or "").strip())
		return float(m.group()) if m else 0.0

	if ad == "path":
		return el.get("d")
	if ad in ("polygon", "polyline"):
		n = SAYI.findall(el.get("points") or "")
		return f"M{' '.join(n[:len(n) // 2 * 2])}" + ("Z" if ad == "polygon" else "") if len(n) >= 6 else None
	if ad == "rect":
		x, y, w, h = s("x"), s("y"), s("width"), s("height")
		if w <= 0 or h <= 0:
			return None
		rx, ry = s("rx") or s("ry"), s("ry") or s("rx")
		rx, ry = min(rx, w / 2), min(ry, h / 2)
		if not rx:
			return f"M{x} {y}h{w}v{h}h{-w}z"
		return (f"M{x + rx} {y}h{w - 2 * rx}a{rx} {ry} 0 0 1 {rx} {ry}v{h - 2 * ry}a{rx} {ry} 0 0 1 {-rx} {ry}"
			f"h{-(w - 2 * rx)}a{rx} {ry} 0 0 1 {-rx} {-ry}v{-(h - 2 * ry)}a{rx} {ry} 0 0 1 {rx} {-ry}z")
	if ad in ("circle", "ellipse"):
		rx, ry = (s("r"), s("r")) if ad == "circle" else (s("rx"), s("ry"))
		if rx <= 0 or ry <= 0:
			return None
		return f"M{s('cx') - rx} {s('cy')}a{rx} {ry} 0 1 0 {2 * rx} 0a{rx} {ry} 0 1 0 {-2 * rx} 0z"
	return None


def _duzlestir(d, m):
	"""Yolu, matrisi uygulanmış nokta listelerine çevirir: [(noktalar, kapalı_mı)]."""
	parca = YOL.findall(d)
	n, i = len(parca), 0
	konturlar, aktif = [], []
	x = y = bx = by = 0.0
	komut, son_c, son_q = "", None, None

	def t(px, py):
		return m[0] * px + m[2] * py + m[4], m[1] * px + m[3] * py + m[5]

	def bitir(kapali):
		nonlocal aktif
		if len(aktif) >= 3:
			ilk, son = aktif[0], aktif[-1]
			if math.dist(ilk, son) < 0.5:
				kapali = True
				if math.dist(ilk, son) < 1e-6:
					aktif.pop()
			if len(aktif) >= 3:
				konturlar.append((aktif, kapali))
		aktif = []

	def kubik(x1, y1, x2, y2, x3, y3):
		p0, p1, p2, p3 = aktif[-1], t(x1, y1), t(x2, y2), t(x3, y3)
		sapma = max(math.hypot(p0[0] - 2 * p1[0] + p2[0], p0[1] - 2 * p1[1] + p2[1]), math.hypot(p1[0] - 2 * p2[0] + p3[0], p1[1] - 2 * p2[1] + p3[1]))
		adim = min(max(math.ceil(math.sqrt(0.75 * sapma / TOLERANS)), 1), 200)
		for k in range(1, adim + 1):
			u = k / adim
			v = 1 - u
			a, b, c, e = v * v * v, 3 * v * v * u, 3 * v * u * u, u * u * u
			aktif.append((a * p0[0] + b * p1[0] + c * p2[0] + e * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + e * p3[1]))

	def al(kac):
		nonlocal i
		s = []
		for _ in range(kac):
			if i >= n or not parca[i][1]:
				return None
			s.append(float(parca[i][1]))
			i += 1
		return s

	def al_yay():
		# Bayraklar bitişik yazılabilir: "a1 1 0 0110 10"
		nonlocal i
		s = al(3)
		if s is None:
			return None
		for _ in range(2):
			if i >= n or not parca[i][1]:
				return None
			yazi = parca[i][1]
			if yazi[0] not in "01":
				return None
			s.append(float(yazi[0]))
			if len(yazi) > 1:
				parca[i] = ("", yazi[1:])
			else:
				i += 1
		uc = al(2)
		return s + uc if uc else None

	while i < n:
		if parca[i][0]:
			komut = parca[i][0]
			i += 1
			if komut in "Zz":
				bitir(True)
				x, y = bx, by
				son_c = son_q = None
				continue
		elif not komut or komut in "Zz":
			break
		k, goreli = komut.upper(), komut.islower()
		s = al_yay() if k == "A" else al({"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2}[k])
		if s is None:
			break
		if k == "M":
			bitir(False)
			x, y = (x + s[0], y + s[1]) if goreli else (s[0], s[1])
			bx, by = x, y
			aktif = [t(x, y)]
			komut = "l" if goreli else "L"
			son_c = son_q = None
			continue
		if not aktif:
			aktif = [t(x, y)]
			bx, by = x, y
		ox, oy = (x, y) if goreli else (0.0, 0.0)
		yeni_c = yeni_q = None
		if k == "L":
			x, y = ox + s[0], oy + s[1]
			aktif.append(t(x, y))
		elif k == "H":
			x = ox + s[0]
			aktif.append(t(x, y))
		elif k == "V":
			y = oy + s[0]
			aktif.append(t(x, y))
		elif k in "CS":
			if k == "S":
				ilk = (2 * x - son_c[0], 2 * y - son_c[1]) if son_c else (x, y)
				s = [ilk[0] - ox, ilk[1] - oy, *s]
			yeni_c = (ox + s[2], oy + s[3])
			kubik(ox + s[0], oy + s[1], *yeni_c, ox + s[4], oy + s[5])
			x, y = ox + s[4], oy + s[5]
		elif k in "QT":
			if k == "T":
				q = (2 * x - son_q[0], 2 * y - son_q[1]) if son_q else (x, y)
				ux, uy = ox + s[0], oy + s[1]
			else:
				q = (ox + s[0], oy + s[1])
				ux, uy = ox + s[2], oy + s[3]
			yeni_q = q
			kubik(x + 2 / 3 * (q[0] - x), y + 2 / 3 * (q[1] - y), ux + 2 / 3 * (q[0] - ux), uy + 2 / 3 * (q[1] - uy), ux, uy)
			x, y = ux, uy
		elif k == "A":
			ux, uy = ox + s[5], oy + s[6]
			for b in _yay(x, y, s[0], s[1], s[2], s[3] != 0, s[4] != 0, ux, uy):
				kubik(*b)
			x, y = ux, uy
		son_c, son_q = yeni_c, yeni_q
	bitir(False)
	return konturlar


def _yay(x1, y1, rx, ry, aci, buyuk, yon, x2, y2):
	rx, ry = abs(rx), abs(ry)
	if (x1 == x2 and y1 == y2) or not rx or not ry:
		return [(x1, y1, x2, y2, x2, y2)]
	f = math.radians(aci)
	c, s = math.cos(f), math.sin(f)
	dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
	xp, yp = c * dx + s * dy, -s * dx + c * dy
	l = xp * xp / (rx * rx) + yp * yp / (ry * ry)
	if l > 1:
		rx, ry = rx * math.sqrt(l), ry * math.sqrt(l)
	pay = max(rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp, 0)
	k = math.sqrt(pay / (rx * rx * yp * yp + ry * ry * xp * xp)) * (-1 if buyuk == yon else 1)
	cxp, cyp = k * rx * yp / ry, -k * ry * xp / rx
	cx, cy = c * cxp - s * cyp + (x1 + x2) / 2, s * cxp + c * cyp + (y1 + y2) / 2
	a1 = math.atan2((yp - cyp) / ry, (xp - cxp) / rx)
	fark = math.atan2((-yp - cyp) / ry, (-xp - cxp) / rx) - a1
	if yon and fark < 0:
		fark += 2 * math.pi
	elif not yon and fark > 0:
		fark -= 2 * math.pi
	n = max(math.ceil(abs(fark) / (math.pi / 2) - 1e-9), 1)
	d = fark / n
	h = 4 / 3 * math.tan(d / 4)

	def nokta(ux, uy):
		return c * rx * ux - s * ry * uy + cx, s * rx * ux + c * ry * uy + cy

	sonuc = []
	for j in range(n):
		a, b = a1 + j * d, a1 + (j + 1) * d
		ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
		sonuc.append((*nokta(ca - h * sa, sa + h * ca), *nokta(cb + h * sb, sb - h * cb), *(nokta(cb, sb) if j < n - 1 else (x2, y2))))
	return sonuc


# ---------------------------------------------------------------- geometri
def alan(p):
	return abs(sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))) / 2


def cevre(p):
	return sum(math.dist(p[i - 1], p[i]) for i in range(len(p)))


def kutusu(p):
	xs, ys = [a for a, _ in p], [b for _, b in p]
	return min(xs), min(ys), max(xs), max(ys)


def birlestir(kutular):
	return min(k[0] for k in kutular), min(k[1] for k in kutular), max(k[2] for k in kutular), max(k[3] for k in kutular)


def _icinde(nokta, p):
	x, y = nokta
	ic = False
	for i in range(len(p)):
		(x1, y1), (x2, y2) = p[i - 1], p[i]
		if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
			ic = not ic
	return ic


def _ayri_cevre(p, digerleri):
	"""Başka konturun içinde kalan kenarlar kesilmez, çevreye katılmaz."""
	toplam = 0
	for i in range(len(p)):
		a, b = p[i - 1], p[i]
		boy = math.dist(a, b)
		n = min(max(math.ceil(boy / 2), 1), 500)
		for j in range(n):
			o = (a[0] + (b[0] - a[0]) * (j + 0.5) / n, a[1] + (b[1] - a[1]) * (j + 0.5) / n)
			if not any(_icinde(o, d) for d in digerleri):
				toplam += boy / n
	return toplam


def _ortak_alan(p, q):
	k, m = kutusu(p), kutusu(q)
	x0, y0, x1, y1 = max(k[0], m[0]), max(k[1], m[1]), min(k[2], m[2]), min(k[3], m[3])
	if x0 >= x1 or y0 >= y1:
		return 0
	n, ic = 24, 0
	for i in range(n):
		for j in range(n):
			o = (x0 + (i + 0.5) * (x1 - x0) / n, y0 + (j + 0.5) * (y1 - y0) / n)
			ic += _icinde(o, p) and _icinde(o, q)
	return (x1 - x0) * (y1 - y0) * ic / n ** 2


def _iliski(x, y):
	"""x'in y'ye göre durumu: ic (tamamı içinde), bagli (kısmen üst üste) veya ayri."""
	k, m = x["kutu"], y["kutu"]
	if k[0] >= m[2] or k[2] <= m[0] or k[1] >= m[3] or k[3] <= m[1] or x["alan"] > y["alan"] * 0.9999:
		return "ayri"
	p = x["p"]
	adim = max(len(p) // 40, 1)
	# Köşe başka konturun kenarına değebilir; kenar ortaları daha güvenli
	orta = [((p[i - 1][0] + p[i][0]) / 2, (p[i - 1][1] + p[i][1]) / 2) for i in range(0, len(p), adim)]
	ic = sum(_icinde(o, y["p"]) for o in orta) / len(orta)
	if ic > 0.98:
		return "ic"
	return "bagli" if ic > 0.02 else "ayri"


def _parcala(konturlar, grup, renk):
	"""Konturları dış sınır, göbek (O, A, B) ve gövdeye binen ek (Ç, Ş kuyruğu) olarak ayırır."""
	k = [{"p": p, "alan": alan(p), "kutu": kutusu(p)} for p in konturlar]
	k = sorted((x for x in k if x["alan"] > 0.01), key=lambda x: -x["alan"])
	for i, x in enumerate(k):
		saran, bagli = [], None
		for y in k[:i]:
			durum = _iliski(x, y)
			if durum == "ic":
				saran.append(y)
			elif durum == "bagli" and y["derinlik"] % 2 == 0:
				bagli = y
		x["derinlik"], x["ust"], x["bagli"] = len(saran), saran[-1] if saran else None, bagli
	parcalar = {}
	for x in k:
		if x["bagli"] is not None and id(x["bagli"]) in parcalar:
			u = parcalar[id(x["bagli"])]
			u["ekler"].append(x["p"])
			parcalar[id(x)] = u
		elif x["derinlik"] % 2 == 0:
			parcalar[id(x)] = {"grup": grup, "renk": renk, "dis": x["p"], "ekler": [], "delikler": []}
		elif id(x["ust"]) in parcalar:
			parcalar[id(x["ust"])]["delikler"].append(x["p"])

	sonuc = {id(u): u for u in parcalar.values()}
	for u in sonuc.values():
		dislar = [u["dis"], *u["ekler"]]
		brut = 0
		for i, p in enumerate(dislar):
			brut += alan(p) - sum(_ortak_alan(p, q) for q in dislar[:i])
		u["kutu"] = birlestir([kutusu(p) for p in dislar])
		u["brut"] = brut
		u["alan"] = brut - sum(alan(d) for d in u["delikler"])
		u["dis_cevre"] = sum(_ayri_cevre(p, dislar[:i] + dislar[i + 1:]) for i, p in enumerate(dislar)) if u["ekler"] else cevre(u["dis"])
		u["ic_cevre"] = sum(cevre(d) for d in u["delikler"])
	return list(sonuc.values())
