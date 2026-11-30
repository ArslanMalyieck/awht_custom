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
            fieldname: "date_window",
            label: __("Nearby Date Window (Days)"),
            fieldtype: "Int",
            default: 30,
            description: __("Payment date must fall within this window of the JV date"),
        },
        {
            fieldname: "tolerance",
            label: __("Amount Tolerance (SAR)"),
            fieldtype: "Currency",
            default: 1,
        },
    ],

    formatter: function (value, row, column, data, default_formatter) {
        value = default_formatter(value, row, column, data);
        if (!data || column.fieldname !== "balance_status") return value;

        if (String(data.balance_status).startsWith("Receivable")) {
            return `<span class="indicator-pill red">${value}</span>`;
        }
        if (String(data.balance_status).startsWith("Payable")) {
            return `<span class="indicator-pill green">${value}</span>`;
        }
        return `<span class="indicator-pill blue">${value}</span>`;
    },
};
