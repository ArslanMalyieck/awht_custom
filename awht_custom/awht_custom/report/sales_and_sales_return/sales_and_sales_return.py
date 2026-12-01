import frappe
from frappe import _

def execute(filters=None):
    filters = filters or {}
    columns = get_columns()
    data = get_data(filters)
    return columns, data


def get_columns():
    return [
        {"label": "Bill No", "fieldname": "name", "fieldtype": "Link", "options": "Sales Invoice", "width": 150},
        {"label": "Bill Date", "fieldname": "posting_date", "fieldtype": "Date", "width": 120},
        {"label": "Customer", "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 180},
        {"label": "Tax ID", "fieldname": "tax_id", "fieldtype": "Data", "width": 150},
        {"label": "Grand Total", "fieldname": "total", "fieldtype": "Currency", "width": 150},
        {"label": "Total Discount", "fieldname": "discount_amount", "fieldtype": "Currency", "width": 150},
        {"label": "Net Total", "fieldname": "net_total", "fieldtype": "Currency", "width": 150},
        
        {"label": "Invoice Type", "fieldname": "invoice_type", "fieldtype": "Data", "width": 130},
        {"label": "VAT Amount", "fieldname": "vat_amount", "fieldtype": "Currency", "width": 150},
        {"label": "Sum of VAT + Net Total", "fieldname": "grand_total", "fieldtype": "Currency", "width": 150},
    ]


def get_conditions(filters):
    conditions = " WHERE si.docstatus = 1 "

    if filters.get("from_date"):
        conditions += " AND si.posting_date >= %(from_date)s"

    if filters.get("to_date"):
        conditions += " AND si.posting_date <= %(to_date)s"

    if filters.get("customer"):
        conditions += " AND si.customer = %(customer)s"

    if filters.get("custom_branch"):
        conditions += " AND si.custom_branch = %(custom_branch)s"

    if filters.get("invoice_type"):
        if filters.get("invoice_type") == "Sale":
            conditions += " AND si.is_return = 0"
        elif filters.get("invoice_type") == "Return":
            conditions += " AND si.is_return = 1"

    return conditions


def get_data(filters):
    conditions = get_conditions(filters)

    data = frappe.db.sql(f"""
        SELECT
            si.name,
            si.posting_date,
            si.customer,
            c.tax_id,
            CASE 
                WHEN si.is_return = 1 THEN -si.total
                ELSE si.total
            END as total,

            CASE 
                WHEN si.is_return = 1 THEN -si.net_total
                ELSE si.net_total
            END as net_total,

            si.discount_amount,

            CASE 
                WHEN si.is_return = 1 THEN 'Return'
                ELSE 'Sale'
            END as invoice_type,

            CASE 
                WHEN si.is_return = 1 THEN -si.total_taxes_and_charges
                ELSE si.total_taxes_and_charges
            END as vat_amount,

            CASE 
                WHEN si.is_return = 1 THEN -si.grand_total
                ELSE si.grand_total
            END as grand_total

        FROM `tabSales Invoice` si
        LEFT JOIN `tabCustomer` c ON si.customer = c.name

        {conditions}

        ORDER BY si.posting_date DESC
    """, filters, as_dict=1)

    return data