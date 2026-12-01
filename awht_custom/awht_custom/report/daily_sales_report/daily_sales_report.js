// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt
frappe.query_reports["Daily Sales Report"] = {
    "filters": [
        {
            "fieldname": "user",
            "label": __("Owner"),
            "fieldtype": "Link",
            "options": "User",  // Link to the User doctype
           
        },
        {
            "fieldname": "branch",
            "label": __("Branch"),
            "fieldtype": "Link",
            "options": "Branch",  // Link to the Branch doctype
            
        },
        {
            "fieldname": "from_date",
            "label": __("From Date"),
            "fieldtype": "Date",
            "default": frappe.datetime.get_today()  // Default to today
        },
        {
            "fieldname": "to_date",
            "label": __("To Date"),
            "fieldtype": "Date",
            "default": frappe.datetime.get_today()  // Default to today
        }
    ]
}
