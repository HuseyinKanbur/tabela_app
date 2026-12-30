frappe.query_reports["Tabela Istasyon Doluluk"] = {
	formatter(value, row, column, data, default_formatter) {
		const yazi = default_formatter(value, row, column, data);
		if (!data || !/^g\d+$/.test(column.fieldname)) return yazi;
		const oran = data[column.fieldname] || 0;
		const renk = oran >= 95 ? "var(--red-600)" : oran >= 70 ? "var(--orange-600)" : "inherit";
		return `<span style="color:${renk}">${yazi}</span>`;
	},
};
