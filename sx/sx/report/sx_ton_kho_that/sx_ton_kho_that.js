// Báo cáo "Tồn kho thật" (D262): tồn sổ − nợ lô chờ. Số liệu: sx_ton_kho_that.py.
frappe.query_reports["SX Ton Kho That"] = {
	filters: [
		{ fieldname: "warehouse", label: __("Kho"), fieldtype: "Link", options: "Warehouse" },
		{ fieldname: "item_code", label: __("Mã hàng"), fieldtype: "Link", options: "Item" },
		{ fieldname: "item_group", label: __("Nhóm hàng"), fieldtype: "Link", options: "Item Group" },
		{ fieldname: "chi_no", label: __("Chỉ mã đang nợ lô chờ"), fieldtype: "Check", default: 0 },
	],
	onload(report) {
		report.page.set_title("Tồn kho thật");
	},
	formatter(value, row, column, data, default_formatter) {
		const o = default_formatter(value, row, column, data);
		if (column.fieldname === "ton_that" && data && data.ton_that < 0) {
			return `<span style="color: var(--red-600, #c0392b); font-weight: 700">${o}</span>`;
		}
		return o;
	},
};
