// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.query_reports["Sales and Sales Return"] = {
	
    "filters": [

        {
            "fieldname": "from_date",
            "label": "From Date",
            "fieldtype": "Date",
            "reqd": 0
        },
        {
            "fieldname": "to_date",
            "label": "To Date",
            "fieldtype": "Date",
            "reqd": 0
        },
        {
            "fieldname": "customer",
            "label": "Customer",
            "fieldtype": "Link",
            "options": "Customer",
            "reqd": 0
        },
        {
            "fieldname": "custom_branch",
            "label": "Custom Branch",
            "fieldtype": "Link",
            "options": "Branch",  // change if your doctype name is different
            "reqd": 0
        },
        {
            "fieldname": "invoice_type",
            "label": "Invoice Type",
            "fieldtype": "Select",
            "options": "\nSale\nReturn",
            "default": "",
            "reqd": 0
        }

    ]
};
