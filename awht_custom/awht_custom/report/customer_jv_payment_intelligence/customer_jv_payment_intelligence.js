frappe.query_reports["Customer JV Payment Intelligence"] = {
    filters: [
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            default: frappe.defaults.get_user_default("Company"),
            reqd: 1,
        },
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            default: frappe.datetime.add_months(frappe.datetime.get_today(), -3),
            reqd: 1,
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            default: frappe.datetime.get_today(),
            reqd: 1,
        },
        {
            fieldname: "customer",
            label: __("Customer"),
            fieldtype: "Link",
            options: "Customer",
        },
        {
            fieldname: "branch",
            label: __("Branch"),
            fieldtype: "Link",
            options: "Branch",
        },
        {
            fieldname: "match_window_days",
            label: __("Match Window (Days)"),
            fieldtype: "Int",
            default: 30,
            description: __("Maximum date gap for suggested JV-to-payment matches"),
        },
        {
            fieldname: "amount_tolerance",
            label: __("Amount Tolerance"),
            fieldtype: "Currency",
            default: 1,
            description: __("Rounding tolerance for amount matching"),
        },
        {
            fieldname: "show_suggestions",
            label: __("Show AI Suggested Matches"),
            fieldtype: "Check",
            default: 1,
        },
        {
            fieldname: "only_exceptions",
            label: __("Only Unreconciled / Partial Rows"),
            fieldtype: "Check",
            default: 0,
        },
    ],

    formatter: function (value, row, column, data, default_formatter) {
        value = default_formatter(value, row, column, data);
        if (!data) return value;

        if (column.fieldname === "confidence" && data.confidence) {
            const color = data.confidence >= 90 ? "green" : data.confidence >= 75 ? "orange" : "gray";
            return `<span class="indicator-pill ${color}">${value}</span>`;
        }
        if (column.fieldname === "row_status") {
            const colors = {
                Reconciled: "green",
                Allocated: "green",
                "Partially Reconciled": "orange",
                "Partially Allocated": "orange",
                Unallocated: "red",
                Unreconciled: "red",
                "Allocated Elsewhere": "gray",
                "Credit / No Receivable": "blue",
                Matched: "blue",
            };
            return `<span class="indicator-pill ${colors[data.row_status] || "gray"}">${value}</span>`;
        }
        return value;
    },
};
