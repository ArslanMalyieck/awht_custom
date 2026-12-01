frappe.query_reports["SOA AWHT"] = {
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
            reqd: 0,
            on_change: function(report) {
                report.set_filter_value("customer", "");
                report.refresh();
            }
        },
        {
            fieldname: "customer",
            label: __("Customer"),
            fieldtype: "Link",
            options: "Customer",
            reqd: 1,
            get_query: function() {
                let branch = frappe.query_report.get_filter_value("branch");
                if (branch) {
                    return { filters: { custom_branch: branch } };
                }
                return {};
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
            fieldname: "include_credit_notes",
            label: __("Include Credit Notes"),
            fieldtype: "Check",
            default: 1
        }
    ],
    onload: function(report) {
        report.page.set_title(__("Statement of Account"));
    }
};
