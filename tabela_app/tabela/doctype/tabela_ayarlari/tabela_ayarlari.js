frappe.ui.form.on("Tabela Ayarlari", {
	setup(frm) {
		frm.set_query("varsayilan_urun", () => ({ filters: { sablon: 1 } }));
	},
	refresh(frm) {
		if (!frm.doc.fiyat_dosyasi) return;
		frm.add_custom_button("Fiyatları Yükle", () => {
			if (frm.is_dirty()) {
				frappe.msgprint("Önce kaydedin.");
				return;
			}
			frappe.confirm("Dosyadaki fiyatlar mevcut fiyatların üzerine yazılacak. Devam edilsin mi?", () => {
				frappe.call({
					method: "tabela_app.tabela.doctype.tabela_ayarlari.tabela_ayarlari.fiyat_yukle",
					freeze: true,
					callback: (r) => {
						frappe.msgprint(r.message);
						frm.reload_doc();
					},
				});
			});
		});
	},
});
