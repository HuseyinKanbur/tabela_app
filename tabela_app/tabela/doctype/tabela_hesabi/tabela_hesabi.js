const HESAP = "tabela_app.tabela.doctype.tabela_hesabi.tabela_hesabi.";

function grup_secenekleri(frm) {
	const adlar = (frm.doc.gruplar || []).map((g) => g.grup);
	["malzemeler", "iscilikler"].forEach((t) => {
		frm.fields_dict[t].grid.update_docfield_property("grup", "options", adlar);
	});
	return adlar;
}

// Kaydetmeden anında hesap: yalnız hesaplanan hücreler yenilenir, imleç yerinde kalır
const anlik_hesap = frappe.utils.debounce((frm) => {
	if (!frm.doc || frm.doc.doctype !== "Tabela Hesabi") return;
	const sira = (frm._hesap_sira = (frm._hesap_sira || 0) + 1);
	frappe.call({
		method: HESAP + "onizle",
		args: { doc: frm.doc },
		callback: (r) => {
			// Geç gelen eski yanıt yeni değerin üzerine yazmasın
			if (!r.message || sira !== frm._hesap_sira) return;
			["malzemeler", "iscilikler"].forEach((t) => {
				const grid = frm.fields_dict[t].grid;
				(frm.doc[t] || []).forEach((satir) => {
					const yeni = r.message[t][satir.name];
					if (!yeni) return;
					Object.entries(yeni).forEach(([alan, deger]) => {
						if (satir[alan] === deger) return;
						satir[alan] = deger;
						const g = grid.grid_rows_by_docname[satir.name];
						if (g) g.refresh_field(alan);
					});
				});
			});
			Object.entries(r.message.toplam).forEach(([alan, deger]) => {
				frm.doc[alan] = deger;
				frm.refresh_field(alan);
			});
			onizleme_goster(frm);
		},
	});
}, 500);

// Dosya <img> içinde açılır: çizim olduğu gibi görünür, içindeki betikler çalışmaz
function svg_goster(frm) {
	const kutu = $(frm.fields_dict.svg_goster.wrapper).empty();
	const adres = frm.doc.svg_dosya;
	if (!adres) return;
	const resim = (yukseklik) =>
		$('<img alt="Yüklenen SVG çizimi">')
			.attr("src", encodeURI(decodeURI(adres)))
			.css({ width: "100%", maxHeight: yukseklik, objectFit: "contain", background: "#e9ecef", border: "1px solid var(--border-color)", borderRadius: "8px", padding: "8px" });
	resim("420px")
		.css("cursor", "zoom-in")
		.on("click", () => {
			const d = new frappe.ui.Dialog({ title: frm.doc.baslik || "Yüklenen Çizim", size: "extra-large" });
			resim("80vh").appendTo(d.body);
			d.show();
		})
		.on("error", () => kutu.text("Çizim gösterilemedi. Dosyayı yeniden ekleyin."))
		.appendTo(kutu);
	$('<div class="text-muted small" style="margin-top:4px"></div>').text("Büyütmek için çizime tıklayın.").appendTo(kutu);
}

function onizleme_goster(frm) {
	const kutu = $(frm.fields_dict.onizleme.wrapper);
	kutu.off("click").on("click", "svg", function () {
		const d = new frappe.ui.Dialog({ title: "Dizilmiş Tabakalar", size: "extra-large" });
		$(this).clone().css({ maxWidth: "100%", width: "100%", cursor: "default" }).appendTo(d.body);
		d.show();
	});
	if (!frm.doc.svg_dosya) {
		kutu.empty();
		return;
	}
	const sira = (frm._resim_sira = (frm._resim_sira || 0) + 1);
	if (!kutu.children().length) kutu.text("Tabakalara diziliyor…");
	frappe.call({
		method: HESAP + "cizim_resmi",
		args: { doc: frm.doc },
		callback: (r) => {
			if (sira === frm._resim_sira) kutu.html(r.message || "");
		},
		error: () => {
			if (sira === frm._resim_sira) kutu.text("Tabakalar çizilemedi. Ekrandaki hata mesajını kontrol edin.");
		},
	});
}

frappe.ui.form.on("Tabela Hesabi", {
	setup(frm) {
		frm.set_query("malzeme", "malzemeler", () => ({ filters: { pasif: 0 } }));
	},
	refresh(frm) {
		// Başka hesaba geçilince eski resim kalmasın
		if (frm._resim_hesabi !== frm.doc.name) $(frm.fields_dict.onizleme.wrapper).empty();
		frm._resim_hesabi = frm.doc.name;
		grup_secenekleri(frm);
		frm.set_df_property("gruplar", "cannot_add_rows", true);
		frm.set_df_property("gruplar", "cannot_delete_rows", true);
		frm.trigger("dugmeler");
		svg_goster(frm);
		onizleme_goster(frm);
	},
	dugmeler(frm) {
		frm.clear_custom_buttons();
		if (frm.is_new()) return;
		const calistir = (metot, git) => {
			if (frm.is_dirty()) {
				frappe.msgprint("Önce hesabı kaydedin.");
				return;
			}
			frappe.call({
				method: HESAP + metot,
				args: { name: frm.doc.name },
				freeze: true,
				callback: (r) => {
					if (git && r.message) frappe.set_route("Form", git, r.message);
					else frm.reload_doc();
				},
			});
		};
		frm.add_custom_button("Ürün Ekle", () => { frm.trigger("urun_sec"); }).addClass("btn-primary");
		if (frm.doc.sablon) {
			frm.add_custom_button("Bu Şablondan Yeni Hesap", () => { frm.copy_doc(); });
		} else {
			frm.add_custom_button("Teklif Oluştur", () => { calistir("teklif_yap", "Quotation"); });
		}
		frm.add_custom_button("Fiyatları Güncelle", () => { calistir("fiyat_guncelle"); });
	},
	urun_sec(frm) {
		const adlar = grup_secenekleri(frm);
		const satirlar = [...(frm.doc.malzemeler || []), ...(frm.doc.iscilikler || [])];
		const d = new frappe.ui.Dialog({
			title: "Ürün Ekle",
			fields: [
				{ fieldname: "sablon", fieldtype: "Link", options: "Tabela Hesabi", label: "Ürün", reqd: 1,
					get_query: () => ({ filters: { sablon: 1, name: ["!=", frm.doc.name] } }) },
				{ fieldname: "grup", fieldtype: "Select", label: "Hangi parçalara", options: ["Tümü", ...adlar], default: "Tümü" },
				{ fieldname: "yerine", fieldtype: "Check", label: "Mevcut malzeme ve işçiliklerin yerine koy", default: satirlar.length && satirlar.every((s) => !s.grup) ? 1 : 0,
					description: "İşaretli değilse yeni kalemler var olanlara eklenir" },
			],
			primary_action_label: "Ekle",
			primary_action(v) {
				d.hide();
				const ekle = () => frappe.call({
					method: HESAP + "urun_ekle",
					args: { name: frm.doc.name, sablon: v.sablon, grup: v.grup === "Tümü" ? null : v.grup, yerine: v.yerine },
					freeze: true,
					freeze_message: "Malzeme yerleştiriliyor…",
					callback: () => frm.reload_doc(),
				});
				if (frm.is_dirty()) frm.save().then(ekle);
				else ekle();
			},
		});
		d.show();
	},
	svg_dosya(frm) {
		svg_goster(frm);
		if (!frm.doc.svg_dosya) return;
		if (!frm.doc.baslik) {
			const ad = decodeURIComponent(frm.doc.svg_dosya.split("/").pop()).replace(/\.svg$/i, "").replace(/_/g, " ");
			frm.set_value("baslik", ad);
		}
		setTimeout(() => frm.save(), 300);
	},
	svg_olcek(frm) {
		if (frm.doc.svg_dosya) frm.save();
	},
	...Object.fromEntries(
		["adet", "adet_basina", "en_cm", "boy_cm", "kar_adet", "kar_musteri", "kar_reklamci", "fiyat_tipi", "vergi_orani"].map((a) => [a, (frm) => anlik_hesap(frm)])
	),
});

const hesapla = (frm) => anlik_hesap(frm);
frappe.ui.form.on("Tabela Hesap Malzeme", {
	malzeme(frm, cdt, cdn) {
		if (locals[cdt][cdn].malzeme) anlik_hesap(frm);
	},
	uzunluk(frm, cdt, cdn) {
		locals[cdt][cdn].olcu = "Elle";
		anlik_hesap(frm);
	},
	grup: hesapla, olcu: hesapla, katsayi: hesapla, en: hesapla, fire: hesapla, malzemeler_remove: hesapla,
});
frappe.ui.form.on("Tabela Hesap Iscilik", {
	islem(frm, cdt, cdn) {
		if (locals[cdt][cdn].islem) anlik_hesap(frm);
	},
	miktar(frm, cdt, cdn) {
		locals[cdt][cdn].olcu = "Elle";
		anlik_hesap(frm);
	},
	grup: hesapla, olcu: hesapla, katsayi: hesapla, dakika: hesapla, kisi: hesapla, iscilikler_remove: hesapla,
});
frappe.ui.form.on("Tabela Hesap Fason", { tutar: hesapla, fasonlar_remove: hesapla });
frappe.ui.form.on("Tabela Hesap Grup", { dahil: hesapla });
