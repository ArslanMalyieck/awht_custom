# Copyright (c) 2026
# Expense Claim Analysis - Script Report
# Reconciles 100% with Expense Claim documents and General Ledger

import frappe
from frappe.utils import flt
from collections import defaultdict


def execute(filters=None):
    filters = filters or {}
    columns = get_columns()
    data = get_data(filters)
    return columns, data


def get_columns():
    return [
        {"label": "Posting Date", "fieldname": "posting_date", "fieldtype": "Date", "width": 95},
        {"label": "Voucher No", "fieldname": "voucher_no", "fieldtype": "Link", "options": "Expense Claim", "width": 130},
        {"label": "Employee", "fieldname": "employee", "fieldtype": "Link", "options": "Employee", "width": 100},
        {"label": "Employee Name", "fieldname": "employee_name", "fieldtype": "Data", "width": 140},
        {"label": "Expense Claim Type", "fieldname": "expense_claim_type", "fieldtype": "Link", "options": "Expense Claim Type", "width": 150},
        {"label": "Account", "fieldname": "account", "fieldtype": "Link", "options": "Account", "width": 170},
        {"label": "Amount Before VAT", "fieldname": "amount_before_vat", "fieldtype": "Currency", "width": 130},
        {"label": "VAT Amount", "fieldname": "vat_amount", "fieldtype": "Currency", "width": 110},
        {"label": "Amount After VAT", "fieldname": "amount_after_vat", "fieldtype": "Currency", "width": 130},
        {"label": "Description", "fieldname": "description", "fieldtype": "Data", "width": 220},
        {"label": "Branch", "fieldname": "branch", "fieldtype": "Link", "options": "Branch", "width": 100},
        {"label": "Created By", "fieldname": "created_by", "fieldtype": "Data", "width": 140},
    ]


def get_conditions(filters):
    conditions = ""
    if filters.get("company"):
        conditions += " AND ec.company = %(company)s"
    if filters.get("from_date"):
        conditions += " AND ec.posting_date >= %(from_date)s"
    if filters.get("to_date"):
        conditions += " AND ec.posting_date <= %(to_date)s"
    if filters.get("branch"):
        conditions += " AND ec.custom_branch = %(branch)s"
    if filters.get("expense_claim_type"):
        conditions += " AND ecd.expense_type = %(expense_claim_type)s"
    if filters.get("created_by"):
        conditions += " AND ec.owner = %(created_by)s"
    if filters.get("voucher_no"):
        conditions += " AND ec.name = %(voucher_no)s"
    return conditions


def get_data(filters):
    conditions = get_conditions(filters)

    rows = frappe.db.sql(f"""
        SELECT
            ec.name AS voucher_no,
            ec.posting_date,
            ec.employee,
            ec.employee_name,
            ec.custom_branch AS branch,
            ec.owner AS created_by,
            ec.total_claimed_amount,
            ec.total_sanctioned_amount,
            ec.total_taxes_and_charges,
            ec.grand_total,
            ecd.name AS detail_name,
            ecd.expense_type,
            ecd.description,
            ecd.default_account AS expense_account,
            ecd.amount,
            ecd.sanctioned_amount
        FROM `tabExpense Claim` ec
        INNER JOIN `tabExpense Claim Detail` ecd ON ecd.parent = ec.name
        WHERE ec.docstatus = 1 {conditions}
        ORDER BY ec.posting_date, ec.name, ecd.idx
    """, filters, as_dict=1)

    data = []
    voucher_rows = defaultdict(list)
    for r in rows:
        voucher_rows[r.voucher_no].append(r)

    for voucher_no, vrows in voucher_rows.items():
        header = vrows[0]

        # base = amount used to prorate tax; falls back to sanctioned/sum if claimed total is 0
        base_total = flt(header.total_claimed_amount)
        if not base_total:
            base_total = sum(flt(r.amount) for r in vrows)

        tax_total = flt(header.total_taxes_and_charges)
        allocated_vat = 0.0

        for i, r in enumerate(vrows):
            line_amount = flt(r.amount)

            if base_total:
                line_vat = flt(tax_total * line_amount / base_total, 2)
            else:
                line_vat = 0.0

            # last line absorbs rounding difference so the voucher's VAT sums to
            # exactly total_taxes_and_charges (guarantees 100% reconciliation)
            if i == len(vrows) - 1:
                line_vat = flt(tax_total - allocated_vat, 2)
            allocated_vat += line_vat

            data.append({
                "posting_date": header.posting_date,
                "voucher_no": voucher_no,
                "employee": header.employee,
                "employee_name": header.employee_name,
                "expense_claim_type": r.expense_type,
                "account": r.expense_account,
                "amount_before_vat": line_amount,
                "vat_amount": line_vat,
                "amount_after_vat": flt(line_amount + line_vat, 2),
                "description": r.description,
                "branch": header.branch,
                "created_by": header.created_by,
            })

    data.extend(get_reconciliation_rows(data))
    return data


def get_reconciliation_rows(data):
    """Appends Report / Document / GL totals + variance so any mismatch is
    immediately visible. Variance should always read 0.00."""
    if not data:
        return []

    voucher_list = list({d["voucher_no"] for d in data})

    report_before_vat = sum(flt(d["amount_before_vat"]) for d in data)
    report_vat = sum(flt(d["vat_amount"]) for d in data)
    report_after_vat = sum(flt(d["amount_after_vat"]) for d in data)

    doc_totals = frappe.db.sql("""
        SELECT
            SUM(total_claimed_amount),
            SUM(total_taxes_and_charges),
            SUM(grand_total)
        FROM `tabExpense Claim`
        WHERE name IN %(vouchers)s
    """, {"vouchers": voucher_list})[0]

    gl_debit_total = frappe.db.sql("""
        SELECT SUM(debit)
        FROM `tabGL Entry`
        WHERE voucher_type = 'Expense Claim'
        AND voucher_no IN %(vouchers)s
        AND is_cancelled = 0
    """, {"vouchers": voucher_list})[0][0] or 0

    doc_before_vat = flt(doc_totals[0])
    doc_vat = flt(doc_totals[1])
    doc_after_vat = flt(doc_totals[2])
    gl_total = flt(gl_debit_total)

    return [
        {},
        {
            "description": "REPORT TOTAL",
            "amount_before_vat": report_before_vat,
            "vat_amount": report_vat,
            "amount_after_vat": report_after_vat,
        },
        {
            "description": "EXPENSE CLAIM DOCUMENT TOTAL",
            "amount_before_vat": doc_before_vat,
            "vat_amount": doc_vat,
            "amount_after_vat": doc_after_vat,
        },
        {
            "description": "GENERAL LEDGER TOTAL (Debit)",
            "amount_after_vat": gl_total,
        },
        {
            "description": "VARIANCE — Report vs Document",
            "amount_after_vat": flt(report_after_vat - doc_after_vat, 2),
        },
        {
            "description": "VARIANCE — Report vs General Ledger",
            "amount_after_vat": flt(report_after_vat - gl_total, 2),
        },
    ]
