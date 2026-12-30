frappe.query_reports["Tabela Is Karliligi"] = {
	filters: [
		{ fieldname: "baslangic", label: "Başlangıç", fieldtype: "Date", default: frappe.datetime.add_months(frappe.datetime.get_today(), -3) },
		{ fieldname: "bitis", label: "Bitiş", fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "durum", label: "Durum", fieldtype: "Select", options: "\nPlanlandı\nÜretimde\nBeklemede\nMontaja Hazır\nTeslim Edildi" },
	],
};
