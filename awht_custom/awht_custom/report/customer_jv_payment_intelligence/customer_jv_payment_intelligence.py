from datetime import date
from itertools import combinations

import frappe
from frappe import _
from frappe.utils import add_months, cint, date_diff, flt, getdate, today


DEFAULT_WINDOW_DAYS = 30
DEFAULT_TOLERANCE = 1.0
MAX_GROUP_SIZE = 3
MAX_GROUP_CANDIDATES = 30


def execute(filters=None):
    filters = frappe._dict(filters or {})
    _validate_filters(filters)
    jvs = _get_jvs(filters)
    payments = _get_payments(filters)
    matches, unmatched_payments = _match_payments(jvs, payments, filters)
    rows = _rows(matches, jvs, unmatched_payments)
    currency = frappe.db.get_value("Company", filters.company, "default_currency") or "SAR"
    return _columns(), rows, None, None, _summary(jvs, matches, unmatched_payments, currency)


def _validate_filters(filters):
    if not filters.get("company"):
        frappe.throw(_("Company is required"))
    filters.from_date = getdate(filters.get("from_date") or add_months(today(), -3))
    filters.to_date = getdate(filters.get("to_date") or today())
    if filters.from_date > filters.to_date:
        frappe.throw(_("From Date cannot be greater than To Date"))
    filters.date_window = cint(filters.get("date_window") or DEFAULT_WINDOW_DAYS)
    if filters.date_window < 0:
        frappe.throw(_("Nearby Date Window cannot be negative"))
    filters.tolerance = flt(filters.get("tolerance") or DEFAULT_TOLERANCE)
    if filters.tolerance < 0:
        frappe.throw(_("Amount Tolerance cannot be negative"))


def _get_jvs(filters):
    conditions = [
        "je.docstatus = 1",
        "je.company = %(company)s",
        "je.posting_date BETWEEN %(from_date)s AND %(to_date)s",
        "jea.party_type = 'Customer'",
        "IFNULL(jea.party, '') != ''",
    ]
    params = {
        "company": filters.company,
        "from_date": filters.from_date,
        "to_date": filters.to_date,
    }
    if filters.get("customer"):
        conditions.append("jea.party = %(customer)s")
        params["customer"] = filters.customer
    if filters.get("branch"):
        conditions.append("je.custom_branch = %(branch)s")
        params["branch"] = filters.branch

    rows = frappe.db.sql(
        """
        SELECT je.name, je.posting_date, je.company, je.custom_branch AS branch,
               jea.party AS customer, c.customer_name,
               SUM(jea.debit) AS debit, SUM(jea.credit) AS credit,
               GROUP_CONCAT(DISTINCT jea.account) AS account,
               GROUP_CONCAT(DISTINCT NULLIF(jea.reference_name, '')) AS reference
        FROM `tabJournal Entry` je
        INNER JOIN `tabJournal Entry Account` jea ON jea.parent = je.name
        LEFT JOIN `tabCustomer` c ON c.name = jea.party
        WHERE {conditions}
        GROUP BY je.name, je.posting_date, je.company, je.custom_branch,
                 jea.party, c.customer_name
        ORDER BY je.posting_date, je.name
        """.format(conditions=" AND ".join(conditions)),
        params,
        as_dict=True,
    )
    result = []
    for row in rows:
        amount = flt(row.get("debit")) - flt(row.get("credit"))
        if amount <= flt(filters.tolerance):
            continue
        result.append({
            "name": row.get("name"),
            "date": getdate(row.get("posting_date")),
            "company": row.get("company"),
            "branch": row.get("branch"),
            "customer": row.get("customer"),
            "customer_name": row.get("customer_name") or row.get("customer"),
            "amount": amount,
            "account": row.get("account") or "",
            "reference": row.get("reference") or "",
        })
    return result


def _get_payments(filters):
    conditions = [
        "pe.docstatus = 1",
        "pe.company = %(company)s",
        "pe.payment_type = 'Receive'",
        "pe.party_type = 'Customer'",
        "IFNULL(pe.party, '') != ''",
        "pe.posting_date BETWEEN %(from_date)s AND %(to_date)s",
    ]
    params = {
        "company": filters.company,
        "from_date": filters.from_date,
        "to_date": filters.to_date,
    }
    if filters.get("customer"):
        conditions.append("pe.party = %(customer)s")
        params["customer"] = filters.customer
    if filters.get("branch"):
        conditions.append("pe.custom_branch = %(branch)s")
        params["branch"] = filters.branch

    rows = frappe.db.sql(
        """
        SELECT pe.name, pe.posting_date, pe.company, pe.custom_branch AS branch,
               pe.party AS customer, c.customer_name, pe.paid_amount,
               pe.received_amount, pe.reference_no
        FROM `tabPayment Entry` pe
        LEFT JOIN `tabCustomer` c ON c.name = pe.party
        WHERE {conditions}
        ORDER BY pe.posting_date, pe.name
        """.format(conditions=" AND ".join(conditions)),
        params,
        as_dict=True,
    )
    references = _payment_references([row.get("name") for row in rows])
    result = []
    for row in rows:
        if references.get(row.get("name")):
            continue
        amount = flt(row.get("paid_amount")) or flt(row.get("received_amount"))
        if amount <= flt(filters.tolerance):
            continue
        result.append({
            "name": row.get("name"),
            "date": getdate(row.get("posting_date")),
            "company": row.get("company"),
            "branch": row.get("branch"),
            "customer": row.get("customer"),
            "customer_name": row.get("customer_name") or row.get("customer"),
            "amount": amount,
            "reference_no": row.get("reference_no") or "",
        })
    return result


def _payment_references(names):
    if not names:
        return {}
    rows = frappe.db.sql(
        """
        SELECT parent, reference_doctype, reference_name
        FROM `tabPayment Entry Reference`
        WHERE parent IN %(names)s
          AND IFNULL(reference_doctype, '') != ''
          AND IFNULL(reference_name, '') != ''
        """,
        {"names": tuple(names)},
        as_dict=True,
    )
    result = {}
    for row in rows:
        result.setdefault(row.parent, []).append(row)
    return result


def _match_payments(jvs, payments, filters):
    used = set()
    matches = []
    for jv in sorted(jvs, key=lambda row: (row["date"], row["name"])):
        candidates = []
        for index, payment in enumerate(payments):
            if index in used or payment["customer"] != jv["customer"]:
                continue
            if payment["company"] != jv["company"]:
                continue
            if payment["branch"] and jv["branch"] and payment["branch"] != jv["branch"]:
                continue
            days = abs((payment["date"] - jv["date"]).days)
            if days > filters.date_window:
                continue
            if payment["amount"] > jv["amount"] + filters.tolerance:
                continue
            candidates.append((days, index, payment))

        single = next(
            (candidate for candidate in sorted(candidates)
             if abs(candidate[2]["amount"] - jv["amount"]) <= filters.tolerance),
            None,
        )
        if single:
            used.add(single[1])
            matches.append(_match(jv, [single[2]], single[0], "Single"))
            continue

        group = _find_group(candidates, jv["amount"], filters)
        if group:
            for _, index, _ in group:
                used.add(index)
            days = max(item[0] for item in group)
            matches.append(_match(jv, [item[2] for item in group], days, "Group"))
            continue

    unmatched = [payment for index, payment in enumerate(payments) if index not in used]
    return matches, unmatched


def _find_group(candidates, target, filters):
    ordered = sorted(candidates)[:MAX_GROUP_CANDIDATES]
    best = None
    for size in range(2, MAX_GROUP_SIZE + 1):
        for group in combinations(ordered, size):
            total = sum(item[2]["amount"] for item in group)
            if abs(total - target) > filters.tolerance:
                continue
            max_days = max(item[0] for item in group)
            candidate = (max_days, size, group)
            if best is None or candidate[:2] < best[:2]:
                best = candidate
        if best:
            return best[2]
    return None


def _match(jv, payments, days, kind):
    return {
        "jv": jv,
        "payments": payments,
        "amount": sum(payment["amount"] for payment in payments),
        "days": days,
        "kind": kind,
    }


def _rows(matches, jvs, unmatched_payments):
    matched_jvs = {match["jv"]["name"] for match in matches}
    rows = []
    for match in matches:
        jv = match["jv"]
        rows.append({
            "customer": jv["customer"],
            "date": jv["date"],
            "jv_name": jv["name"],
            "jv_amount": jv["amount"],
            "payments": _payment_text(match["payments"]),
            "matched_amount": match["amount"],
            "balance_status": _matched_status(match),
            "_sort_date": jv["date"],
        })

    for jv in jvs:
        if jv["name"] in matched_jvs:
            continue
        rows.append({
            "customer": jv["customer"],
            "date": jv["date"],
            "jv_name": jv["name"],
            "jv_amount": jv["amount"],
            "payments": _("No unreferenced payment nearby"),
            "matched_amount": 0,
            "balance_status": _("Receivable {0} • Unmatched").format(_money(jv["amount"])),
            "_sort_date": jv["date"],
        })

    for payment in unmatched_payments:
        rows.append({
            "customer": payment["customer"],
            "date": payment["date"],
            "jv_name": "",
            "jv_amount": 0,
            "payments": _payment_text([payment]),
            "matched_amount": payment["amount"],
            "balance_status": _("Payable {0} • Unapplied receipt").format(_money(payment["amount"])),
            "_sort_date": payment["date"],
        })

    rows.sort(key=lambda row: (
        row["customer"] or "", row["_sort_date"] or date.min,
        row["jv_name"] or "", row["payments"] or "",
    ))
    for row in rows:
        row.pop("_sort_date", None)
    return rows


def _payment_text(payments):
    return " + ".join(
        "{0} ({1}): {2}".format(
            payment["name"], payment["date"].strftime("%d-%m-%Y"), _money(payment["amount"])
        )
        for payment in payments
    )


def _matched_status(match):
    if match["kind"] == "Group":
        note = _("group of {0}, max {1} day(s)").format(len(match["payments"]), match["days"])
    else:
        note = _("single, {0} day(s)").format(match["days"])
    return _("Matched • {0}").format(note)


def _money(value):
    return "{:,.2f}".format(flt(value))


def _summary(jvs, matches, unmatched_payments, currency):
    total_receivable = sum(jv["amount"] for jv in jvs)
    matched = sum(match["amount"] for match in matches)
    unapplied = sum(payment["amount"] for payment in unmatched_payments)
    net = total_receivable - matched - unapplied
    return [
        {"value": total_receivable, "label": _("Total Receivable"), "datatype": "Currency",
         "currency": currency, "indicator": "Red"},
        {"value": matched, "label": _("Matched Payments"), "datatype": "Currency",
         "currency": currency, "indicator": "Green"},
        {"value": unapplied, "label": _("Unapplied Receipts"), "datatype": "Currency",
         "currency": currency, "indicator": "Orange"},
        {"value": abs(net), "label": _("Net Receivable") if net >= 0 else _("Net Payable"),
         "datatype": "Currency", "currency": currency,
         "indicator": "Red" if net >= 0 else "Green"},
    ]


def _columns():
    return [
        {"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link",
         "options": "Customer", "width": 220},
        {"label": _("Date"), "fieldname": "date", "fieldtype": "Date", "width": 100},
        {"label": _("Debtor JV"), "fieldname": "jv_name", "fieldtype": "Link",
         "options": "Journal Entry", "width": 190},
        {"label": _("JV Receivable (SAR)"), "fieldname": "jv_amount", "fieldtype": "Currency",
         "width": 140},
        {"label": _("Payment(s)"), "fieldname": "payments", "fieldtype": "Data", "width": 460},
        {"label": _("Matched Amount (SAR)"), "fieldname": "matched_amount",
         "fieldtype": "Currency", "width": 160},
        {"label": _("Balance / Status"), "fieldname": "balance_status", "fieldtype": "Data",
         "width": 260},
    ]
