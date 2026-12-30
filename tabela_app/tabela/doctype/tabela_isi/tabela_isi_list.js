frappe.listview_settings["Tabela Isi"] = {
	add_fields: ["durum", "teslim_tarihi"],
	get_indicator(doc) {
		const acik = ["Planlandı", "Üretimde", "Beklemede"].includes(doc.durum);
		if (acik && doc.teslim_tarihi && doc.teslim_tarihi < frappe.datetime.get_today()) {
			return ["Gecikti", "red", `durum,=,${doc.durum}|teslim_tarihi,<,Today`];
		}
		const renk = {
			"Planlandı": "gray", "Üretimde": "blue", "Beklemede": "orange",
			"Montaja Hazır": "green", "Teslim Edildi": "darkgrey", "İptal": "darkgrey",
		}[doc.durum];
		return [doc.durum, renk, `durum,=,${doc.durum}`];
	},
};
