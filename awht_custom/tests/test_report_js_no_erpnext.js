const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const report_dir = path.join(__dirname, "..", "awht_custom", "report");
const reports = [
	"general_ledger/general_ledger.js",
	"branch_wise_customer_balances/branch_wise_customer_balances.js",
	"customer_balance_with_customer/customer_balance_with_customer.js",
	"customer_balannces/customer_balannces.js",
	"stock_balance_awht/stock_balance_awht.js",
	"stock_ledger_awht/stock_ledger_awht.js",
];

test("report filters load without the ERPNext globals being ready", () => {
	for (const relative of reports) {
		const context = {
			frappe: {
				query_reports: {},
				boot: { docs: [], party_account_types: { Customer: "Receivable", Supplier: "Payable" } },
				db: { get_link_options: () => [] },
				defaults: { get_user_default: () => "Test Company", get_default: () => "Test Company" },
				datetime: { get_today: () => "2026-12-01", add_months: () => "2026-09-01" },
				utils: { escape_html: (value) => value },
			},
			__: (value) => value,
			console,
		};
		const file = path.join(report_dir, relative);
		vm.runInNewContext(fs.readFileSync(file, "utf8"), context, { filename: relative });
		assert.ok(context.frappe.query_reports);
	}
});
