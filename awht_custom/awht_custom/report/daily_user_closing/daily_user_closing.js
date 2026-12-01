frappe.query_reports["Daily User Closing"] = {
    filters: [
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            default: frappe.datetime.get_today(),
            reqd: 1
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            default: frappe.datetime.get_today(),
            reqd: 1
        },
        // {
        //     fieldname: "from_time",
        //     label: __("From Time"),
        //     fieldtype: "Time"
        // },
        // {
        //     fieldname: "to_time",
        //     label: __("To Time"),
        //     fieldtype: "Time"
        // },
        {
            fieldname: "branch",
            label: __("Branch"),
            fieldtype: "Link",
            options: "Branch"
        }
    ]
};
