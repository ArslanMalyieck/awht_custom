frappe.query_reports["Customer Outstanding Report"] = {
    filters: [
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            reqd: 1
        },

        {
            fieldname: "branch",
            label: __("Branch"),
            fieldtype: "Link",
            options: "Branch",
            get_query: function () {

                // ✅ If no branch restriction → show all
                if (!frappe.boot.user_branches || frappe.boot.user_branches.length === 0) {
                    return {};
                }

                // ✅ Otherwise restrict
                return {
                    filters: {
                        name: ["in", frappe.boot.user_branches]
                    }
                };
            }
        },

        {
            fieldname: "customer",
            label: __("Customers"),
            fieldtype: "MultiSelectList",
            get_data: function (txt) {

                let branch = frappe.query_report.get_filter_value("branch");

                return frappe.db.get_link_options("Customer", txt, {
                    // ✅ If branch selected → filter
                    ...(branch ? { custom_branch: branch } : {})
                });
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
        }
    ],

    // ======================================================
    // ONLOAD (FIXED LOGIC)
    // ======================================================
    onload: function (report) {

        frappe.call({
            method: "frappe.client.get_list",
            args: {
                doctype: "User Permission",
                filters: {
                    user: frappe.session.user,
                    allow: "Branch"
                },
                fields: ["for_value"]
            },
            callback: function (r) {

                let branches = (r.message || []).map(x => x.for_value);

                // ✅ IMPORTANT FIX
                frappe.boot.user_branches = branches || [];

                // ✅ If only ONE branch → auto select
                if (branches.length === 1) {
                    report.set_filter_value("branch", branches[0]);

                    let branch_filter = report.get_filter("branch");
                    branch_filter.df.read_only = 1;
                    branch_filter.refresh();
                }

                // ❌ If NO branch → DO NOTHING (means ALL allowed)

                report.refresh();
            }
        });
    }
};
