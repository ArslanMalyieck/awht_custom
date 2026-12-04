import frappe
from frappe import _
from frappe.utils import flt
from frappe.utils import flt, cint


def execute(filters=None):
    if not filters:
        filters = {}

    missing = [
        label
        for key, label in (
            ("company", _("Company")),
            ("customer", _("Customer")),
            ("from_date", _("From Date")),
            ("to_date", _("To Date")),
        )
        if not filters.get(key)
    ]
    if missing:
        frappe.throw(_("Please set filters: {0}").format(", ".join(missing)))

    columns = get_columns()
    data = []

    opening_balance = get_opening_balance(filters)
    running_balance = opening_balance

    # Opening Balance Row
    data.append({
        "posting_date": filters.from_date,
        "voucher_type": "Opening Balance",
        "voucher_no": "",
        "debit": 0,
        "credit": 0,
        "balance": running_balance
    })

    gl_entries = get_gl_entries(filters)

    for row in gl_entries:
        running_balance += flt(row.debit) - flt(row.credit)

        data.append({
            "posting_date": row.posting_date,
            "voucher_type": get_display_voucher_type(row),
            "voucher_no": row.voucher_no,
            "debit": row.debit,
            "credit": row.credit,
            "balance": running_balance
        })

    return columns, data


# -------------------------
# Voucher Type Display
# -------------------------
def get_display_voucher_type(row):
    if row.voucher_type == "Sales Invoice" and cint(row.get("is_return")) == 1:
        return _("Credit Note")
    return row.voucher_type


# -------------------------
# Columns
# -------------------------
def get_columns():
    return [
        {
            "label": _("Date / التاريخ"),
            "fieldname": "posting_date",
            "fieldtype": "Date",
            "width": 110
        },
        {
            "label": _("Voucher Type / نوع القيد"),
            "fieldname": "voucher_type",
            "width": 150
        },
        {
            "label": _("Voucher No / رقم القيد"),
            "fieldname": "voucher_no",
            "fieldtype": "Dynamic Link",
            "options": "voucher_type",
            "width": 180
        },
        {
            "label": _("Debit / مدين"),
            "fieldname": "debit",
            "fieldtype": "Currency",
            "width": 120
        },
        {
            "label": _("Credit / دائن"),
            "fieldname": "credit",
            "fieldtype": "Currency",
            "width": 120
        },
        {
            "label": _("Balance / الرصيد"),
            "fieldname": "balance",
            "fieldtype": "Currency",
            "width": 130
        }
    ]


# -------------------------
# Shared condition builders
# -------------------------
def get_branch_condition(filters):
    if filters.get("branch"):
        return """
            AND c.custom_branch = %(branch)s
            AND (a.branch = %(branch)s OR IFNULL(a.branch, '') = '')
        """
    return ""


def get_credit_note_condition(filters):
    # Credit Notes are Sales Invoices with is_return = 1.
    # Excluded by default; included only when checkbox is checked.
    if not filters.get("include_credit_notes"):
        return """
            AND NOT (ge.voucher_type = 'Sales Invoice' AND IFNULL(si.is_return, 0) = 1)
        """
    return ""


# -------------------------
# Opening Balance
# -------------------------
def get_opening_balance(filters):
    branch_condition = get_branch_condition(filters)
    credit_note_condition = get_credit_note_condition(filters)

    result = frappe.db.sql("""
        SELECT
            IFNULL(SUM(ge.debit - ge.credit), 0)
        FROM `tabGL Entry` ge
        INNER JOIN `tabCustomer` c ON c.name = ge.party
        LEFT JOIN `tabAccount` a ON a.name = ge.account
        LEFT JOIN `tabSales Invoice` si
            ON si.name = ge.voucher_no AND ge.voucher_type = 'Sales Invoice'
        WHERE
            ge.party_type = 'Customer'
            AND ge.party = %(customer)s
            AND ge.company = %(company)s
            AND ge.posting_date < %(from_date)s
            AND ge.docstatus = 1
            AND ge.is_cancelled = 0
            {branch_condition}
            {credit_note_condition}
    """.format(
        branch_condition=branch_condition,
        credit_note_condition=credit_note_condition
    ), filters)

    return flt(result[0][0]) if result else 0


# -------------------------
# GL Entries
# -------------------------
def get_gl_entries(filters):
    branch_condition = get_branch_condition(filters)
    credit_note_condition = get_credit_note_condition(filters)

    return frappe.db.sql("""
        SELECT
            ge.posting_date,
            ge.voucher_type,
            ge.voucher_no,
            ge.debit,
            ge.credit,
            si.is_return AS is_return
        FROM `tabGL Entry` ge
        INNER JOIN `tabCustomer` c ON c.name = ge.party
        LEFT JOIN `tabAccount` a ON a.name = ge.account
        LEFT JOIN `tabSales Invoice` si
            ON si.name = ge.voucher_no AND ge.voucher_type = 'Sales Invoice'
        WHERE
            ge.party_type = 'Customer'
            AND ge.party = %(customer)s
            AND ge.company = %(company)s
            AND ge.posting_date BETWEEN %(from_date)s AND %(to_date)s
            AND ge.docstatus = 1
            AND ge.is_cancelled = 0
            {branch_condition}
            {credit_note_condition}
        ORDER BY ge.posting_date, ge.creation
    """.format(
        branch_condition=branch_condition,
        credit_note_condition=credit_note_condition
    ), filters, as_dict=1)
