frappe.listview_settings["Tabela Isi"] = {
	add_fields: ["durum", "teslim_tarihi", "yetismez"],
	onload(listview) {
		if (!frappe.user.has_role("Tabela Yonetici") && !frappe.user.has_role("System Manager")) return;
		listview.page.add_inner_button("Yeniden Planla", () => {
			frappe.call({
				method: "tabela_app.tabela.planlama.yeniden_planla",
				freeze: true,
				callback: (r) => {
					frappe.show_alert(`${r.message} iş planlandı`);
					listview.refresh();
				},
			});
		});
	},
	get_indicator(doc) {
		const acik = ["Planlandı", "Üretimde", "Beklemede"].includes(doc.durum);
		if (acik && doc.teslim_tarihi && doc.teslim_tarihi < frappe.datetime.get_today()) {
			return ["Gecikti", "red", `durum,=,${doc.durum}|teslim_tarihi,<,Today`];
		}
		if (acik && doc.yetismez) return ["Yetişmiyor", "orange", "yetismez,=,1"];
		const renk = {
			"Planlandı": "gray", "Üretimde": "blue", "Beklemede": "orange",
			"Montaja Hazır": "green", "Teslim Edildi": "darkgrey", "İptal": "darkgrey",
		}[doc.durum];
		return [doc.durum, renk, `durum,=,${doc.durum}`];
	},
};
