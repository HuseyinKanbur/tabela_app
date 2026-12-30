const HESAP = "tabela_app.tabela.doctype.tabela_hesabi.tabela_hesabi.";

frappe.ui.form.on("Tabela Hesabi", {
	setup(frm) {
		frm.set_query("malzeme", "malzemeler", () => ({ filters: { pasif: 0 } }));
	},
	refresh(frm) {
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
		if (frm.doc.sablon) {
			frm.add_custom_button("Bu Şablondan Yeni Hesap", () => { frm.copy_doc(); }).addClass("btn-primary");
		} else {
			frm.add_custom_button("Reçete (BOM) Oluştur", () => { calistir("recete_yap", "BOM"); });
			frm.add_custom_button("Teklif Oluştur", () => { calistir("teklif_yap", "Quotation"); });
			if (!frm.doc.is_karti) frm.add_custom_button("İş Kartı Aç", () => { calistir("is_karti_ac", "Tabela Isi"); });
		}
		frm.add_custom_button("Fiyatları Güncelle", () => { calistir("fiyat_guncelle"); });
	},
});
