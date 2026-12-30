"""Parçaları tabakaya dizer ve giden boyu bulur.

Parçalar küçük karelere bölünür, her satır bir tam sayının bitleriyle tutulur. Çakışma kontrolü
bit işlemiyle yapıldığı için ek paket gerekmez. Harf göbekleri boş yer sayılmaz (temkinli hesap).
"""
import math
import statistics
import time

EN_COK_PARCA = 300
SURE_SINIRI = 12  # saniye, malzeme başına


def yerlestir(parcalar, en, boy=0, bosluk=8, kenar=10, adet=1, tam_tabaka=False):
	"""Ölçüler mm. uzunluk: harcanan toplam tabaka boyu."""
	ic_en, ic_boy = en - 2 * kenar, (boy - 2 * kenar) if boy else 0
	if ic_en <= 0 or (boy and ic_boy <= 0) or not parcalar:
		return None
	kat = max(min(adet, EN_COK_PARCA // len(parcalar)), 1)

	kisa = statistics.median(min(p["kutu"][2] - p["kutu"][0], p["kutu"][3] - p["kutu"][1]) for p in parcalar)
	hucre = max(min(kisa / 25, 4), 1.5, ic_en / 900)
	w = int(ic_en / hucre + 1e-6)
	h = int(ic_boy / hucre + 1e-6) if boy else 0
	pay = math.ceil(bosluk / hucre - 1e-6)

	hazir, bolunen = [], 0
	onbellek = {}
	for no, p in enumerate(parcalar):
		dislar = [p["dis"], *p.get("ekler", ())]
		iz = tuple(tuple((round(x - p["kutu"][0], 1), round(y - p["kutu"][1], 1)) for x, y in d) for d in dislar)
		if iz not in onbellek:
			onbellek[iz] = _maskeler(dislar, hucre, w, h, pay)
		secenek, ekler = onbellek[iz]
		if ekler:
			bolunen += 1
			for e in ekler:
				hazir.append((no, [e], e["en"] * e["boy"], True))
		else:
			hazir.append((no, secenek, p["brut"] / hucre ** 2, False))
	hazir = [x for x in hazir for _ in range(kat)]

	bitis = time.monotonic() + SURE_SINIRI
	en_iyi = None
	siralar = (
		lambda x: (-max(x[1][0]["en"], x[1][0]["boy"]), -x[2]),
		lambda x: (-x[2],),
		lambda x: (-min(x[1][0]["en"], x[1][0]["boy"]), -x[2]),
	)
	# Serbest dönüş her zaman en iyisi değildir: çizimdeki yön ve 90° dönük yön de ayrıca denenir
	for yonler in (None, (0, 180), (90, 270)):
		liste = hazir
		if yonler:
			liste = [(no, [m for m in sec if m["aci"] in yonler] or sec, alan, ek) for no, sec, alan, ek in hazir]
		for anahtar in siralar:
			sonuc = _diz(sorted(liste, key=anahtar), w, h, pay, bitis if en_iyi else None)
			if sonuc and (en_iyi is None or sonuc[0] < en_iyi[0]):
				en_iyi = sonuc
		if time.monotonic() > bitis:
			break
	_, levhalar, yerler = en_iyi

	boylar = [min(x * hucre + 2 * kenar, boy or math.inf) for x in levhalar]
	if tam_tabaka and boy:
		boylar = [boy] * len(boylar)
	carpan = adet / kat
	uzunluk = sum(boylar) * carpan
	if tam_tabaka and boy:
		uzunluk = math.ceil(uzunluk / boy - 1e-6) * boy
	parca_alani = sum(p["brut"] for p in parcalar) * adet
	return {"uzunluk": uzunluk, "levhalar": boylar, "yerler": yerler, "hucre": hucre, "kenar": kenar, "en": en, "doluluk": min(parca_alani / (uzunluk * en), 1),
		"bolunen": bolunen, "kismi": kat < adet, "tabaka_boyu": boy, "tabaka": math.ceil(len(boylar) * carpan - 1e-6)}


def dondur(p, aci, esas=None):
	"""Döndürüp sol üste yaslar. esas: göbekler dış kontura göre yaslansın diye."""
	q = _cevir(p, aci)
	e = _cevir(esas, aci) if esas else q
	x0, y0 = min(x for x, _ in e), min(y for _, y in e)
	return [(x - x0, y - y0) for x, y in q]


def _cevir(p, aci):
	if aci == 90:
		return [(-y, x) for x, y in p]
	if aci == 180:
		return [(-x, -y) for x, y in p]
	if aci == 270:
		return [(y, -x) for x, y in p]
	return p


def _maskeler(dislar, c, w, h, pay):
	secenek, gorulen = [], set()
	for aci in (0, 90, 180, 270):
		satir, en = _birlesik_tara(dislar, aci, c)
		if tuple(satir) in gorulen:
			continue
		gorulen.add(tuple(satir))
		secenek.append(_maske(satir, en, aci))
	uygun = [s for s in secenek if s["en"] <= w and (not h or s["boy"] <= h)]
	if uygun:
		return uygun, None
	# Tabakaya sığmayan parça ekli kesilir: az malzeme harcayan yönde dilimlenir
	adaylar = [_dilimle(s, w, h) for s in secenek if s["aci"] in (0, 90)]
	return None, min(adaylar, key=lambda e: _diz(sorted(((0, [x], x["en"] * x["boy"], True) for x in e), key=lambda x: -x[2]), w, h, pay, None)[0])


def _dilimle(s, w, h):
	ekler, tum = [], s["satir"]
	for y in range(0, s["boy"], h or s["boy"]):
		for x in range(0, s["en"], w):
			dilim = [(r >> x) & ((1 << w) - 1) for r in tum[y:y + (h or s["boy"])]]
			while dilim and not dilim[-1]:
				dilim.pop()
			while dilim and not dilim[0]:
				dilim.pop(0)
			if dilim:
				kay = min((r & -r).bit_length() - 1 for r in dilim if r)
				dilim = [r >> kay for r in dilim]
				ekler.append({**_maske(dilim, max(r.bit_length() for r in dilim), s["aci"]), "ek": True})
	return ekler


def _birlesik_tara(dislar, aci, c):
	tum = [n for d in dislar for n in d]
	satir, en = [], 0
	for d in dislar:
		s, e = _tara(dondur(d, aci, tum), c)
		en = max(en, e)
		satir += [0] * (len(s) - len(satir))
		for i, r in enumerate(s):
			satir[i] |= r
	return satir, en


def _tara(p, c):
	"""Parçanın değdiği her kareyi işaretler."""
	en = max(math.ceil(max(x for x, _ in p) / c - 1e-6), 1)
	boy = max(math.ceil(max(y for _, y in p) / c - 1e-6), 1)
	satir = [0] * boy
	kesisim = [[] for _ in range(boy)]
	for i in range(len(p)):
		(x1, y1), (x2, y2) = p[i - 1], p[i]
		adim = max(math.ceil(max(abs(x2 - x1), abs(y2 - y1)) / c * 2), 1)
		for k in range(adim + 1):
			u = k / adim
			sx, sy = min(int((x1 + (x2 - x1) * u) / c), en - 1), min(int((y1 + (y2 - y1) * u) / c), boy - 1)
			satir[sy] |= 1 << sx
		if y1 != y2:
			a, b = (y1, y2) if y1 < y2 else (y2, y1)
			for r in range(max(math.ceil(a / c - 0.5), 0), min(math.ceil(b / c - 0.5), boy)):
				kesisim[r].append(x1 + (x2 - x1) * ((r + 0.5) * c - y1) / (y2 - y1))
	for r, xs in enumerate(kesisim):
		xs.sort()
		for a, b in zip(xs[::2], xs[1::2], strict=False):
			i, j = int(a / c), min(int(b / c), en - 1)
			satir[r] |= ((1 << (j - i + 1)) - 1) << i
	return satir, en


def _maske(satir, en, aci):
	kosular = []
	for r in satir:
		liste, x = [], 0
		while r:
			bos = (r & -r).bit_length() - 1
			r >>= bos
			x += bos
			boy = (~r & (r + 1)).bit_length() - 1
			liste.append((x, boy))
			r >>= boy
			x += boy
		kosular.append(liste)
	return {"satir": satir, "en": en, "boy": len(satir), "aci": aci, "kosu": kosular, "ek": False}


def _yay(v, boy):
	n = 1
	while n < boy:
		k = min(n, boy - n)
		v |= v >> k
		n += k
	return v


def _yer_bul(m, dolu, w, h, bas):
	"""En alttaki, sonra en soldaki boş yer."""
	tam = (1 << (w - m["en"] + 1)) - 1
	son = (h - m["boy"]) if h else len(dolu)
	y, n = bas, len(dolu)
	while y <= son:
		izin = tam
		for i in range(min(m["boy"], n - y)):
			d = dolu[y + i]
			if d:
				for x, boy in m["kosu"][i]:
					izin &= ~(_yay(d, boy) >> x)
				if not izin:
					break
		if izin:
			return y, (izin & -izin).bit_length() - 1
		y += 1
	return None


def _diz(liste, w, h, pay, bitis):
	levhalar, yerler, baslangic = [], [], {}
	tam = (1 << w) - 1
	for no, secenek, _, _ek in liste:
		if bitis and time.monotonic() > bitis:
			return None
		secim = None
		for l in range(len(levhalar) + 1):
			if l == len(levhalar):
				levhalar.append({"dolu": [], "boy": 0})
			for m in secenek:
				anahtar = (l, id(m))
				yer = _yer_bul(m, levhalar[l]["dolu"], w, h, baslangic.get(anahtar, 0))
				if not yer:
					baslangic[anahtar] = 10 ** 9
					continue
				baslangic[anahtar] = yer[0]
				puan = (max(yer[0] + m["boy"], levhalar[l]["boy"]), yer[0] + m["boy"], yer[1])
				if secim is None or puan < secim[0]:
					secim = (puan, l, m, yer)
			if secim:
				break
		_, l, m, (y, x) = secim
		lv = levhalar[l]
		eksik = y + m["boy"] + pay - len(lv["dolu"])
		if eksik > 0:
			lv["dolu"] += [0] * eksik
		for i, r in enumerate(m["satir"]):
			genis = _yay(r << (2 * pay), 2 * pay + 1) << x >> pay
			genis &= tam
			for k in range(max(y + i - pay, 0), y + i + pay + 1):
				lv["dolu"][k] |= genis
		lv["boy"] = max(lv["boy"], y + m["boy"])
		yerler.append({"no": no, "levha": l, "aci": m["aci"], "x": x, "y": y, "en": m["en"], "boy": m["boy"], "ek": m["ek"]})
	return sum(x["boy"] for x in levhalar), [x["boy"] for x in levhalar], yerler
