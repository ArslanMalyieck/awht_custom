import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
    filters = frappe._dict(filters or {})

    if not filters.get("company"):
        filters.company = frappe.db.get_single_value("Global Defaults", "default_company")

    if isinstance(filters.get("customer"), str):
        filters.customer = [c for c in filters.customer.split(",") if c]

    columns = get_columns()
    data = get_data(filters)

    return columns, data


def get_columns():
    return [
        {"label": _("Customer"), "fieldname": "party", "fieldtype": "Link", "options": "Customer", "width": 200},
        {"label": _("Customer Name"), "fieldname": "customer_name", "width": 220},
        {"label": _("Opening Balance"), "fieldname": "opening", "fieldtype": "Currency", "width": 150},
        {"label": _("Invoiced"), "fieldname": "invoiced", "fieldtype": "Currency", "width": 150},
        {"label": _("Credit Note"), "fieldname": "credit_note", "fieldtype": "Currency", "width": 150},
        {"label": _("Paid"), "fieldname": "paid", "fieldtype": "Currency", "width": 150},
        {"label": _("JE Adjustment"), "fieldname": "je_adjustment", "fieldtype": "Currency", "width": 150},
        {"label": _("Outstanding"), "fieldname": "outstanding", "fieldtype": "Currency", "width": 160},
        {"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 100},
    ]


def get_data(filters):
    company_currency = frappe.get_cached_value("Company", filters.company, "default_currency")

    # -------------------------
    # Customer filter (branch based)
    # -------------------------
    customer_filters = {}
    if filters.get("branch"):
        customer_filters["custom_branch"] = filters.branch
    if filters.get("customer"):
        customer_filters["name"] = ["in", filters.customer]

    customers = frappe.get_all("Customer", filters=customer_filters, fields=["name", "customer_name"])
    if not customers:
        return []

    customer_names = [c.name for c in customers]
    customer_map = {c.name: c.customer_name for c in customers}

    # -------------------------
    # Receivable accounts — branch filtered same as SOA AWHT
    # (branch selected -> account.branch = branch OR blank; else all)
    # -------------------------
    all_receivable = frappe.get_all(
        "Account",
        filters={"company": filters.company, "account_type": "Receivable"},
        fields=["name", "branch"]
    )

    if filters.get("branch"):
        receivable_accounts = [
            a.name for a in all_receivable
            if a.branch == filters.branch or not a.branch
        ]
    else:
        receivable_accounts = [a.name for a in all_receivable]

    if not receivable_accounts:
        return []

    params = {
        "company": filters.company,
        "from_date": filters.from_date,
        "to_date": filters.to_date,
        "accounts": tuple(receivable_accounts),
        "customers": tuple(customer_names)
    }

    opening = frappe.db.sql("""
        SELECT party, SUM(debit - credit) AS opening
        FROM `tabGL Entry`
        WHERE company = %(company)s
          AND account IN %(accounts)s
          AND party_type = 'Customer'
          AND party IN %(customers)s
          AND is_cancelled = 0
          AND posting_date < %(from_date)s
        GROUP BY party
    """, params, as_dict=True)

    activity = frappe.db.sql("""
        SELECT
            party,
            SUM(CASE WHEN voucher_type='Sales Invoice' AND debit>0 THEN debit ELSE 0 END) AS invoiced,
            SUM(CASE WHEN voucher_type='Sales Invoice' AND credit>0 THEN credit ELSE 0 END) AS credit_note,
            SUM(CASE WHEN voucher_type='Payment Entry' AND credit>0 THEN credit ELSE 0 END) AS paid,
            SUM(CASE WHEN voucher_type='Journal Entry' THEN (debit - credit) ELSE 0 END) AS je_adjustment,
            SUM(debit - credit) AS net_movement
        FROM `tabGL Entry`
        WHERE company = %(company)s
          AND account IN %(accounts)s
          AND party_type = 'Customer'
          AND party IN %(customers)s
          AND is_cancelled = 0
          AND posting_date BETWEEN %(from_date)s AND %(to_date)s
        GROUP BY party
    """, params, as_dict=True)

    result = {}

    def init(p):
        if p not in result:
            result[p] = {
                "party": p, "opening": 0, "invoiced": 0, "credit_note": 0,
                "paid": 0, "je_adjustment": 0, "outstanding": 0
            }

    for r in opening:
        init(r.party)
        result[r.party]["opening"] = flt(r.opening)

    for r in activity:
        init(r.party)
        result[r.party]["invoiced"] = flt(r.invoiced)
        result[r.party]["credit_note"] = flt(r.credit_note)
        result[r.party]["paid"] = flt(r.paid)
        result[r.party]["je_adjustment"] = flt(r.je_adjustment)
        result[r.party]["outstanding"] = flt(result[r.party]["opening"]) + flt(r.net_movement)

    data = []
    for party, d in result.items():
        d["customer_name"] = customer_map.get(party)
        d["currency"] = company_currency
        data.append(d)

    return data
