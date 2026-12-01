// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Expense Claim Summary"] = {
	"filters": [
		{
			fieldname: "company",
			label: "Company",
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1
		},
		{
			fieldname: "branch",
			label: "Branch",
			fieldtype: "Link",
			options: "Branch"
		},
		{
			fieldname: "from_date",
			label: "From Date",
			fieldtype: "Date",
			default: frappe.datetime.month_start(),
			reqd: 1
		},
		{
			fieldname: "to_date",
			label: "To Date",
			fieldtype: "Date",
			default: frappe.datetime.month_end(),
			reqd: 1
		},
		{
			fieldname: "expense_claim_type",
			label: "Expense Claim Type",
			fieldtype: "Link",
			options: "Expense Claim Type"
		},
		{
			fieldname: "created_by",
			label: "Created By",
			fieldtype: "Link",
			options: "User"
		},
		{
			fieldname: "voucher_no",
			label: "Voucher No",
			fieldtype: "Link",
			options: "Expense Claim",
			// get_query: function () {
			// 	let f = frappe.query_report.get_filter_values();
			// 	let filters = {docstatus: 1};
			// 	if (f.company) filters.company = f.company;
			// 	if (f.from_date) filters.posting_date = [">=", f.from_date];
			// 	if (f.to_date) filters.posting_date = ["<=", f.to_date];
			// 	return { filters: filters };
			// }
		}
	],
 
	"formatter": function (value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && data.description && data.description.includes("TOTAL")) {
			value = `<b>${value}</b>`;
		}
		if (data && data.description && data.description.includes("VARIANCE")) {
			let color = (flt(data.amount_after_vat) === 0) ? "green" : "red";
			value = `<b style="color:${color}">${value}</b>`;
		}
		return value;
	}
};
 