import re
from datetime import date

import frappe
from frappe import _
from frappe.utils import add_months, cint, date_diff, flt, getdate, today


MIN_SUGGESTION_SCORE = 65
DEFAULT_WINDOW_DAYS = 30
DEFAULT_TOLERANCE = 1.0
TEXT_STOP_WORDS = {
    "amount", "against", "and", "customer", "date", "entry", "from", "invoice",
    "journal", "no", "payment", "received", "sales", "sar", "the", "transaction",
}


def execute(filters=None):
    filters = frappe._dict(filters or {})
    _validate_filters(filters)
    jvs = _get_jvs(filters)
    payments = _get_payments(filters)
    _apply_direct_references(jvs, payments, filters)
    if cint(filters.get("show_suggestions", 1)):
        _match_suggestions(jvs, payments, filters)
    data = _build_rows(jvs, payments, filters)
    if cint(filters.get("only_exceptions")):
        data = [
            row for row in data
            if row.get("row_status") in (
                "Unreconciled", "Partially Reconciled", "Unallocated",
                "Partially Allocated", "Allocated Elsewhere",
            )
        ]
    currency = frappe.db.get_value("Company", filters.company, "default_currency") or "SAR"
    return _columns(), data, None, None, _summary(jvs, payments, currency)


def _validate_filters(filters):
    if not filters.get("company"):
        frappe.throw(_("Company is required"))
    filters.from_date = getdate(filters.get("from_date") or add_months(today(), -3))
    filters.to_date = getdate(filters.get("to_date") or today())
    if filters.from_date > filters.to_date:
        frappe.throw(_("From Date cannot be greater than To Date"))
    filters.match_window_days = cint(filters.get("match_window_days") or DEFAULT_WINDOW_DAYS)
    if filters.match_window_days < 0:
        frappe.throw(_("Match Window Days cannot be negative"))
    filters.amount_tolerance = flt(filters.get("amount_tolerance") or DEFAULT_TOLERANCE)
    if filters.amount_tolerance < 0:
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

    query = """
        SELECT je.name, je.posting_date, je.company, je.custom_branch AS branch,
               je.remark, jea.party AS customer, c.customer_name,
               SUM(jea.debit) AS debit, SUM(jea.credit) AS credit,
               GROUP_CONCAT(DISTINCT jea.account) AS accounts,
               GROUP_CONCAT(DISTINCT NULLIF(jea.reference_name, '')) AS jv_references,
               GROUP_CONCAT(DISTINCT NULLIF(jea.user_remark, '')) AS account_remarks
        FROM `tabJournal Entry` je
        INNER JOIN `tabJournal Entry Account` jea ON jea.parent = je.name
        LEFT JOIN `tabCustomer` c ON c.name = jea.party
        WHERE {conditions}
        GROUP BY je.name, je.posting_date, je.company, je.custom_branch, je.remark,
                 jea.party, c.customer_name
        ORDER BY je.posting_date, je.name
    """.format(conditions=" AND ".join(conditions))

    jvs = []
    for row in frappe.db.sql(query, params, as_dict=True):
        debit = flt(row.get("debit"))
        credit = flt(row.get("credit"))
        total = debit - credit
        jvs.append({
            "name": row.get("name"),
            "date": getdate(row.get("posting_date")),
            "company": row.get("company"),
            "branch": row.get("branch"),
            "customer": row.get("customer"),
            "customer_name": row.get("customer_name") or row.get("customer"),
            "debit": debit,
            "credit": credit,
            "total": total,
            "open": max(0.0, total),
            "accounts": row.get("accounts") or "",
            "reference": row.get("jv_references") or "",
            "remark": row.get("remark") or "",
            "account_remarks": row.get("account_remarks") or "",
            "matches": [],
            "matched_amount": 0.0,
            "text": " ".join(filter(None, [
                row.get("remark"), row.get("accounts"), row.get("jv_references"),
                row.get("account_remarks"),
            ])),
        })
    return jvs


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

    query = """
        SELECT pe.name, pe.posting_date, pe.company, pe.custom_branch AS branch,
               pe.party AS customer, c.customer_name, pe.paid_amount,
               pe.received_amount, pe.reference_no, pe.reference_date,
               pe.remarks
        FROM `tabPayment Entry` pe
        LEFT JOIN `tabCustomer` c ON c.name = pe.party
        WHERE {conditions}
        ORDER BY pe.posting_date, pe.name
    """.format(conditions=" AND ".join(conditions))

    rows = frappe.db.sql(query, params, as_dict=True)
    if not rows:
        return []

    references = _get_payment_references([row.get("name") for row in rows])
    payments = []
    for row in rows:
        amount = flt(row.get("paid_amount")) or flt(row.get("received_amount"))
        refs = references.get(row.get("name"), [])
        other_allocated = sum(
            flt(ref.get("allocated_amount")) for ref in refs
            if ref.get("reference_doctype") != "Journal Entry"
        )
        payments.append({
            "name": row.get("name"),
            "date": getdate(row.get("posting_date")),
            "company": row.get("company"),
            "branch": row.get("branch"),
            "customer": row.get("customer"),
            "customer_name": row.get("customer_name") or row.get("customer"),
            "amount": amount,
            "reference_no": row.get("reference_no") or "",
            "remarks": row.get("remarks") or "",
            "references": refs,
            "other_references": [
                "{0} {1}".format(ref.get("reference_doctype"), ref.get("reference_name"))
                for ref in refs if ref.get("reference_doctype") != "Journal Entry"
            ],
            "other_allocated": other_allocated,
            "unallocated": max(0.0, amount - other_allocated),
            "matches": [],
            "matched_jv": 0.0,
            "text": " ".join(filter(None, [
                row.get("reference_no"), row.get("remarks"), row.get("name"),
                " ".join(str(ref.get("reference_name") or "") for ref in refs),
            ])),
        })
    return payments


def _get_payment_references(names):
    rows = frappe.db.sql(
        """
        SELECT parent, reference_doctype, reference_name, allocated_amount
        FROM `tabPayment Entry Reference`
        WHERE parent IN %(names)s
        ORDER BY idx
        """,
        {"names": tuple(names)},
        as_dict=True,
    )
    result = {}
    for row in rows:
        result.setdefault(row.parent, []).append(row)
    return result


def _apply_direct_references(jvs, payments, filters):
    jv_map = {(jv["name"], jv["customer"]): jv for jv in jvs}
    for payment in payments:
        for ref in payment["references"]:
            if ref.get("reference_doctype") != "Journal Entry":
                continue
            jv = jv_map.get((ref.get("reference_name"), payment["customer"]))
            if not jv or jv["open"] <= filters.amount_tolerance:
                continue
            amount = min(flt(ref.get("allocated_amount")), jv["open"])
            if amount > filters.amount_tolerance:
                _add_match(payment, jv, amount, 100, "Direct Reference",
                           _("Payment Entry references this Journal Entry directly"))


def _match_suggestions(jvs, payments, filters):
    window = filters.match_window_days
    tolerance = filters.amount_tolerance
    for payment in sorted(payments, key=lambda row: (row["date"], row["name"])):
        if payment["unallocated"] <= tolerance or payment["other_allocated"] > tolerance:
            continue
        candidates = []
        for jv in jvs:
            if jv["customer"] != payment["customer"] or jv["company"] != payment["company"]:
                continue
            if jv["open"] <= tolerance:
                continue
            score, reason = _score_candidate(payment, jv, window, tolerance)
            if score >= MIN_SUGGESTION_SCORE:
                candidates.append((score, reason, jv))
        candidates.sort(key=lambda item: (-item[0], item[2]["date"], item[2]["name"]))
        for score, reason, jv in candidates:
            if payment["unallocated"] <= tolerance:
                break
            amount = min(payment["unallocated"], jv["open"])
            if amount <= tolerance:
                continue
            _add_match(payment, jv, amount, score, "AI Suggested", reason)


def _score_candidate(payment, jv, window, tolerance):
    if payment["customer"] != jv["customer"] or payment["company"] != jv["company"]:
        return 0, ""
    if payment["branch"] and jv["branch"] and payment["branch"] != jv["branch"]:
        return 0, ""

    days = (payment["date"] - jv["date"]).days
    if days < -window or days > window:
        return 0, ""

    score = 50
    reasons = [_("same customer")]
    if payment["branch"] and jv["branch"]:
        score += 8
        reasons.append(_("same branch"))

    if abs(payment["unallocated"] - jv["open"]) <= tolerance:
        score += 30
        reasons.append(_("exact amount"))
    elif payment["unallocated"] < jv["open"]:
        score += 20
        reasons.append(_("partial amount"))
    else:
        score += 12
        reasons.append(_("payment exceeds open JV"))

    if days >= 0:
        score += max(0, 10 - days // 5)
        reasons.append(_("{0} day(s) after JV").format(days))
    else:
        score += max(0, 6 - abs(days) // 5)
        reasons.append(_("{0} day(s) before JV").format(abs(days)))

    overlap = _text_overlap(payment["text"], jv["text"])
    if overlap:
        score += min(8, 2 + int(round(overlap * 8)))
        reasons.append(_("reference text overlap"))

    return min(98, int(round(score))), ", ".join(reasons)


def _text_overlap(left, right):
    left_tokens = _tokens(left)
    right_tokens = _tokens(right)
    if not left_tokens or not right_tokens:
        return 0
    return len(left_tokens & right_tokens) / max(len(left_tokens), len(right_tokens))


def _tokens(value):
    return {
        token for token in re.findall(r"[A-Za-z0-9\u0600-\u06FF]+", (value or "").lower())
        if len(token) > 1 and token not in TEXT_STOP_WORDS
    }


def _add_match(payment, jv, amount, confidence, match_type, reason):
    amount = min(amount, payment["unallocated"], jv["open"])
    if amount <= 0:
        return
    jv["open"] -= amount
    jv["matched_amount"] += amount
    payment["unallocated"] -= amount
    payment["matched_jv"] += amount
    match = {
        "payment": payment,
        "jv": jv,
        "amount": amount,
        "confidence": int(confidence),
        "match_type": match_type,
        "reason": reason,
    }
    jv["matches"].append(match)
    payment["matches"].append(match)


def _build_rows(jvs, payments, filters):
    today_date = getdate(today())
    rows = []
    seen_matches = set()

    for jv in sorted(jvs, key=lambda row: (row["customer"], row["date"], row["name"])):
        for match in jv["matches"]:
            key = (match["jv"]["name"], match["payment"]["name"], match["amount"])
            if key in seen_matches:
                continue
            seen_matches.add(key)
            rows.append(_match_row(jv, match, today_date))
        if not jv["matches"]:
            rows.append(_jv_row(jv, "Journal Entry", _jv_status(jv, filters), today_date))
        elif jv["open"] > filters.amount_tolerance:
            rows.append(_jv_row(jv, "Journal Entry", "Partially Reconciled", today_date))

    for payment in sorted(payments, key=lambda row: (row["customer"], row["date"], row["name"])):
        if not payment["matches"]:
            rows.append(_payment_row(payment, _payment_status(payment), today_date))
        elif payment["unallocated"] > filters.amount_tolerance:
            rows.append(_payment_row(payment, "Partially Allocated", today_date))

    rows.sort(key=lambda row: (
        row.get("customer") or "", row.get("row_date") or date.min,
        row.get("row_type") or "", row.get("voucher_name") or "",
    ))
    return rows


def _jv_row(jv, row_type, status, today_date):
    return {
        "row_type": row_type,
        "row_date": jv["date"],
        "customer": jv["customer"],
        "customer_name": jv["customer_name"],
        "branch": jv["branch"],
        "jv_date": jv["date"],
        "jv_name": jv["name"],
        "jv_account": jv["accounts"],
        "jv_reference": jv["reference"],
        "jv_debit": jv["debit"],
        "jv_credit": jv["credit"],
        "jv_open": jv["open"],
        "matched_amount": jv["matched_amount"],
        "row_status": status,
        "jv_status": status,
        "payment_status": "",
        "age_days": date_diff(today_date, jv["date"]),
        "reason": _("No matching unreferenced payment found within the match window")
        if not jv["matches"] else _("Partially matched against payments"),
    }


def _payment_row(payment, status, today_date):
    return {
        "row_type": "Payment Entry",
        "row_date": payment["date"],
        "customer": payment["customer"],
        "customer_name": payment["customer_name"],
        "branch": payment["branch"],
        "payment_date": payment["date"],
        "payment_name": payment["name"],
        "payment_reference": payment["reference_no"],
        "payment_references": ", ".join(payment["other_references"]),
        "payment_amount": payment["amount"],
        "payment_unallocated": payment["unallocated"],
        "matched_amount": payment["matched_jv"],
        "row_status": status,
        "jv_status": "",
        "payment_status": status,
        "age_days": date_diff(today_date, payment["date"]),
        "reason": _("No matching Journal Entry found") if not payment["matches"]
        else _("Partially allocated to Journal Entries"),
    }


def _match_row(jv, match, today_date):
    payment = match["payment"]
    return {
        "row_type": "Matched",
        "row_date": jv["date"],
        "customer": jv["customer"],
        "customer_name": jv["customer_name"],
        "branch": jv["branch"],
        "jv_date": jv["date"],
        "jv_name": jv["name"],
        "jv_account": jv["accounts"],
        "jv_reference": jv["reference"],
        "jv_debit": jv["debit"],
        "jv_credit": jv["credit"],
        "jv_open": jv["open"],
        "payment_date": payment["date"],
        "payment_name": payment["name"],
        "payment_reference": payment["reference_no"],
        "payment_references": ", ".join(payment["other_references"]),
        "payment_amount": payment["amount"],
        "payment_unallocated": payment["unallocated"],
        "matched_amount": match["amount"],
        "confidence": match["confidence"],
        "match_type": match["match_type"],
        "row_status": "Matched",
        "jv_status": _jv_status(jv, frappe._dict(amount_tolerance=DEFAULT_TOLERANCE)),
        "payment_status": _payment_status(payment),
        "age_days": date_diff(today_date, payment["date"]),
        "reason": match["reason"],
    }


def _jv_status(jv, filters):
    tolerance = flt(filters.get("amount_tolerance") or DEFAULT_TOLERANCE)
    if jv["total"] <= 0:
        return "Credit / No Receivable"
    if jv["open"] <= tolerance and jv["matched_amount"] > tolerance:
        return "Reconciled"
    if jv["matched_amount"] > tolerance:
        return "Partially Reconciled"
    return "Unreconciled"


def _payment_status(payment):
    if payment["matches"] and payment["unallocated"] <= DEFAULT_TOLERANCE:
        return "Allocated"
    if payment["matches"]:
        return "Partially Allocated"
    if payment["other_allocated"] > DEFAULT_TOLERANCE:
        return "Allocated Elsewhere"
    return "Unallocated"


def _summary(jvs, payments, currency):
    open_jvs = [jv for jv in jvs if jv["open"] > DEFAULT_TOLERANCE]
    open_amount = sum(jv["open"] for jv in open_jvs)
    payments_total = sum(payment["amount"] for payment in payments)
    matched_amount = sum(payment["matched_jv"] for payment in payments)
    unallocated = sum(payment["unallocated"] for payment in payments)
    suggested = [
        match for payment in payments for match in payment["matches"]
        if match["match_type"] == "AI Suggested"
    ]
    return [
        {"value": len(open_jvs), "label": _("Open JVs"), "datatype": "Int", "indicator": "Red"},
        {"value": open_amount, "label": _("JV Open Amount"), "datatype": "Currency",
         "currency": currency, "indicator": "Red"},
        {"value": len(payments), "label": _("Customer Payments"), "datatype": "Int",
         "indicator": "Blue"},
        {"value": payments_total, "label": _("Payment Amount"), "datatype": "Currency",
         "currency": currency, "indicator": "Blue"},
        {"value": matched_amount, "label": _("Matched to JVs"), "datatype": "Currency",
         "currency": currency, "indicator": "Green"},
        {"value": unallocated, "label": _("Unallocated Payments"), "datatype": "Currency",
         "currency": currency, "indicator": "Orange"},
        {"value": len(suggested), "label": _("AI Suggested Matches"), "datatype": "Int",
         "indicator": "Purple"},
    ]


def _columns():
    return [
        {"label": _("Track"), "fieldname": "row_type", "fieldtype": "Data", "width": 120},
        {"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link",
         "options": "Customer", "width": 160},
        {"label": _("Customer Name"), "fieldname": "customer_name", "fieldtype": "Data",
         "width": 190},
        {"label": _("Branch"), "fieldname": "branch", "fieldtype": "Link",
         "options": "Branch", "width": 130},
        {"label": _("JV Date"), "fieldname": "jv_date", "fieldtype": "Date", "width": 100},
        {"label": _("Journal Entry"), "fieldname": "jv_name", "fieldtype": "Link",
         "options": "Journal Entry", "width": 165},
        {"label": _("JV Account"), "fieldname": "jv_account", "fieldtype": "Data", "width": 200},
        {"label": _("JV Reference"), "fieldname": "jv_reference", "fieldtype": "Data",
         "width": 180},
        {"label": _("JV Debit"), "fieldname": "jv_debit", "fieldtype": "Currency",
         "width": 110},
        {"label": _("JV Credit"), "fieldname": "jv_credit", "fieldtype": "Currency",
         "width": 110},
        {"label": _("JV Open"), "fieldname": "jv_open", "fieldtype": "Currency", "width": 110},
        {"label": _("Payment Date"), "fieldname": "payment_date", "fieldtype": "Date",
         "width": 110},
        {"label": _("Payment Entry"), "fieldname": "payment_name", "fieldtype": "Link",
         "options": "Payment Entry", "width": 165},
        {"label": _("Payment Reference"), "fieldname": "payment_reference", "fieldtype": "Data",
         "width": 160},
        {"label": _("Other References"), "fieldname": "payment_references", "fieldtype": "Data",
         "width": 190},
        {"label": _("Payment Amount"), "fieldname": "payment_amount", "fieldtype": "Currency",
         "width": 120},
        {"label": _("Unallocated Payment"), "fieldname": "payment_unallocated",
         "fieldtype": "Currency", "width": 130},
        {"label": _("Matched Amount"), "fieldname": "matched_amount", "fieldtype": "Currency",
         "width": 120},
        {"label": _("AI Confidence"), "fieldname": "confidence", "fieldtype": "Int", "width": 100},
        {"label": _("Match Type"), "fieldname": "match_type", "fieldtype": "Data", "width": 130},
        {"label": _("Status"), "fieldname": "row_status", "fieldtype": "Data", "width": 145},
        {"label": _("JV Status"), "fieldname": "jv_status", "fieldtype": "Data", "width": 145},
        {"label": _("Payment Status"), "fieldname": "payment_status", "fieldtype": "Data",
         "width": 155},
        {"label": _("Age (Days)"), "fieldname": "age_days", "fieldtype": "Int", "width": 90},
        {"label": _("Why Matched"), "fieldname": "reason", "fieldtype": "Data", "width": 320},
    ]
