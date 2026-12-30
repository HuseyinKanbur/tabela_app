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

		const satir = (d.asamalar || []).find((a) => !["Tamamlandı", "Atlandı"].includes(a.durum));
		const yonetici = frappe.user.has_role("Tabela Yonetici") || frappe.user.has_role("System Manager");
		const calistir = (islem, ek = {}) => {
			if (frm.is_dirty()) {
				frappe.msgprint("Önce değişiklikleri kaydedin.");
				return;
			}
			frappe.call({
				method: "tabela_app.tabela.doctype.tabela_isi.tabela_isi.asama_islemi",
				args: { name: d.name, islem, asama: satir && satir.asama, ...ek },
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
		if (!satir) return;

		if (satir.durum === "Devam Ediyor") {
			dugme(`Bitir: ${satir.asama}`, () => calistir("Bitir"), true);
			dugme("Durdur", () => calistir("Durdur"));
		} else {
			dugme(`Başla: ${satir.asama}`, () => calistir("Başla"), true);
		}
		dugme("Beklemeye Al", () =>
			frappe.prompt(
				[{ fieldname: "neden", fieldtype: "Small Text", label: "Neden bekliyor?", reqd: 1 }],
				(v) => calistir("Beklet", { neden: v.neden }),
				"Beklemeye Al"
			)
		);
		if (yonetici) {
			dugme("Aşamayı Atla", () =>
				frappe.confirm(`${satir.asama} aşaması atlansın mı?`, () => calistir("Atla"))
			);
		}
	},
});
