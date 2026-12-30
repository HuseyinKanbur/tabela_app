const TABELA_BITEN = ["Tamamlandı", "Atlandı"];

frappe.ui.form.on("Tabela Isi", {
	refresh(frm) {
		frm.set_df_property("asamalar", "cannot_add_rows", true);
		frm.set_df_property("asamalar", "cannot_delete_rows", true);
		const kutu = $(frm.fields_dict.islemler.wrapper).empty();
		if (frm.is_new() || !frm.perm[0].write) return;
		// Düğmeler kartın üstünde durur; telefonda menüye saklanmaz
		const satir_ici = $('<div style="display:flex;flex-wrap:wrap;gap:10px"></div>').appendTo(kutu);
		const dugme = (etiket, islev, ana) =>
			$('<button type="button" class="btn"></button>')
				.addClass(ana ? "btn-primary" : "btn-default")
				.css({ minHeight: "48px", fontSize: "16px", flex: ana ? "1 1 100%" : "1 1 auto" })
				.text(etiket)
				.on("click", () => { islev(); })
				.appendTo(satir_ici);

		const d = frm.doc;
		if (["Teslim Edildi", "İptal"].includes(d.durum)) return;
		const no = (a) => a.grup || a.idx;
		const acik = (d.asamalar || []).filter((a) => !TABELA_BITEN.includes(a.durum));
		const ilk = Math.min(...acik.map(no));
		const sira = acik.filter((a) => no(a) === ilk);
		const yonetici = frappe.user.has_role("Tabela Yonetici") || frappe.user.has_role("System Manager");
		const calistir = (islem, asama, ek = {}) => {
			if (frm.is_dirty()) {
				frappe.msgprint("Önce değişiklikleri kaydedin.");
				return;
			}
			frappe.call({
				method: "tabela_app.tabela.doctype.tabela_isi.tabela_isi.asama_islemi",
				args: { name: d.name, islem, asama, ...ek },
				freeze: true,
				callback: () => frm.reload_doc(),
			});
		};

		if (d.durum === "Montaja Hazır") {
			if (yonetici) dugme("Teslim Edildi", () => calistir("Teslim"), true);
			return;
		}
		if (d.durum === "Beklemede") {
			dugme("Devam Et", () => calistir("Devam"), true);
			return;
		}

		sira.forEach((a) => {
			const ek = sira.length > 1 ? `: ${a.asama}` : "";
			if (a.durum === "Devam Ediyor") {
				dugme(a.fason ? `Fasondan Geldi: ${a.asama}` : `Bitir: ${a.asama}`, () => calistir("Bitir", a.asama), true);
				if (!a.fason) dugme(`Durdur${ek}`, () => calistir("Durdur", a.asama));
			} else {
				dugme(a.fason ? `Fasona Gönder: ${a.asama}` : `Başla: ${a.asama}`, () => calistir("Başla", a.asama), true);
			}
			if (yonetici) {
				dugme(`Aşamayı Atla${ek}`, () => {
					frappe.confirm(`${a.asama} aşaması atlansın mı?`, () => calistir("Atla", a.asama));
				});
			}
		});
		if (sira.length) {
			dugme("Beklemeye Al", () => {
				frappe.prompt(
					[{ fieldname: "neden", fieldtype: "Small Text", label: "Neden bekliyor?", reqd: 1 }],
					(v) => calistir("Beklet", null, { neden: v.neden }),
					"Beklemeye Al"
				);
			});
		}
	},
});
