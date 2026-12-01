// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

// frappe.query_reports["Advanced Customer ledger Summary"] = {
// 	"filters": [

// 	]
// };
// Wrapped in an IIFE so nothing leaks into the global scope
// (global names clash between custom report scripts on this bench).
(function () {
	const REPORT = "Advanced Customer ledger Summary";
	const DRILLDOWN_FIELDS = ["opening", "invoiced", "credit_note", "paid", "je_adjustment", "other", "outstanding"];

	frappe.query_reports[REPORT] = {
		filters: [
			{
				fieldname: "company",
				label: __("Company"),
				fieldtype: "Link",
				options: "Company",
				default: frappe.defaults.get_user_default("Company"),
				reqd: 1
			},
			{
				fieldname: "branch",
				label: __("Branch"),
				fieldtype: "Link",
				options: "Branch",
				get_query: function () {
					const allowed = frappe.boot.user_branches || [];
					// no restriction -> all branches, otherwise only the user's branches
					return allowed.length ? { filters: { name: ["in", allowed] } } : {};
				},
				on_change: function () {
					// a customer list picked for another branch is no longer valid
					const customers = frappe.query_report.get_filter_value("customer");
					if (customers && customers.length) {
						frappe.query_report.set_filter_value("customer", []);
					}
				}
			},
			{
				fieldname: "customer_group",
				label: __("Customer Group"),
				fieldtype: "Link",
				options: "Customer Group"
			},
			{
				fieldname: "territory",
				label: __("Territory"),
				fieldtype: "Link",
				options: "Territory"
			},
			{
				fieldname: "customer",
				label: __("Customers"),
				fieldtype: "MultiSelectList",
				get_data: function (txt) {
					const report = frappe.query_report;
					const branch = report.get_filter_value("branch");
					const group = report.get_filter_value("customer_group");
					const territory = report.get_filter_value("territory");

					const filters = {};
					if (branch) filters.custom_branch = branch;
					if (group) filters.customer_group = group;
					if (territory) filters.territory = territory;

					return frappe.db.get_link_options("Customer", txt, filters);
				}
			},
			{
				fieldname: "date_preset",
				label: __("Period"),
				fieldtype: "Select",
				options: ["", "This Month", "Last Month", "This Year", "Last Year"],
				on_change: function () {
					const preset = frappe.query_report.get_filter_value("date_preset");
					const range = get_preset_range(preset);
					if (range) {
						frappe.query_report.set_filter_value({
							from_date: range[0],
							to_date: range[1]
						});
					}
				}
			},
			{
				fieldname: "from_date",
				label: __("From Date"),
				fieldtype: "Date",
				default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
				reqd: 1
			},
			{
				fieldname: "to_date",
				label: __("To Date"),
				fieldtype: "Date",
				default: frappe.datetime.get_today(),
				reqd: 1
			},
			{
				fieldname: "cost_center",
				label: __("Cost Center"),
				fieldtype: "MultiSelectList",
				get_data: function (txt) {
					return frappe.db.get_link_options("Cost Center", txt, {
						company: frappe.query_report.get_filter_value("company")
					});
				}
			},
			{
				fieldname: "project",
				label: __("Project"),
				fieldtype: "MultiSelectList",
				get_data: function (txt) {
					return frappe.db.get_link_options("Project", txt, {
						company: frappe.query_report.get_filter_value("company")
					});
				}
			},
			{
				fieldname: "only_outstanding",
				label: __("Only Customers With Outstanding"),
				fieldtype: "Check",
				default: 0
			}
		],

		// Bold total row, and every amount (except the total row) opens the General Ledger
		// of that customer for the selected dates.
		formatter: function (value, row, column, data, default_formatter) {
			value = default_formatter(value, row, column, data);
			if (!data) return value;

			if (data.is_total_row) {
				return `<b>${value}</b>`;
			}

			if (DRILLDOWN_FIELDS.includes(column.fieldname) && data.party) {
				const party = encodeURIComponent(data.party).replace(/'/g, "%27");
				return `<a href="#" onclick='frappe.query_reports["${REPORT}"].open_general_ledger(decodeURIComponent("${party}")); return false;'>${value}</a>`;
			}

			return value;
		},

		open_general_ledger: function (party) {
			const report = frappe.query_report;
			frappe.route_options = {
				company: report.get_filter_value("company"),
				party_type: "Customer",
				party: [party],
				from_date: report.get_filter_value("from_date"),
				to_date: report.get_filter_value("to_date")
			};
			frappe.set_route("query-report", "General Ledger");
		},

		onload: function (report) {
			// Client side convenience only: the server re-checks branch permissions on every run.
			frappe.call({
				method: "frappe.client.get_list",
				args: {
					doctype: "User Permission",
					filters: { user: frappe.session.user, allow: "Branch" },
					fields: ["for_value"],
					limit_page_length: 0
				},
				callback: function (r) {
					const branches = (r.message || []).map((x) => x.for_value);
					frappe.boot.user_branches = branches;

					// exactly one branch -> select it and lock the field
					if (branches.length === 1) {
						report.set_filter_value("branch", branches[0]);

						const branch_filter = report.get_filter("branch");
						if (branch_filter) {
							branch_filter.df.read_only = 1;
							branch_filter.refresh();
						}
					}
					// no branch permission -> unrestricted, nothing to do
				},
				error: function () {
					frappe.boot.user_branches = frappe.boot.user_branches || [];
				}
			});
		}
	};

	function get_preset_range(preset) {
		const dt = frappe.datetime;
		switch (preset) {
			case "This Month":
				return [dt.month_start(), dt.month_end()];
			case "Last Month":
				return [dt.add_months(dt.month_start(), -1), dt.add_days(dt.month_start(), -1)];
			case "This Year":
				return [dt.year_start(), dt.year_end()];
			case "Last Year":
				return [dt.add_months(dt.year_start(), -12), dt.add_days(dt.year_start(), -1)];
			default:
				return null;
		}
	}
})();
