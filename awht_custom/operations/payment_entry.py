import frappe
from frappe.utils import flt


@frappe.whitelist()
def get_last_payment_details(party_type, party, company):
    frappe.has_permission("Payment Entry", "read", throw=True)
    if not party or not party_type or not company:
        return {}
    last_payment = frappe.db.sql(
        """
        SELECT pe.paid_amount, pe.mode_of_payment, pe.posting_date
        FROM `tabPayment Entry` pe
        WHERE pe.party_type = %s
          AND pe.party = %s
          AND pe.company = %s
          AND pe.docstatus = 1
        ORDER BY pe.posting_date DESC, pe.creation DESC
        LIMIT 1
        """,
        (party_type, party, company),
        as_dict=True,
    )
    return last_payment[0] if last_payment else {}


@frappe.whitelist()
def get_user_branch_context(company):
    branches = frappe.get_all(
        "User Permission",
        filters={"user": frappe.session.user, "allow": "Branch"},
        pluck="for_value",
    )
    branches = list(set(branches))
    return {
        "branches": branches,
        "is_multi_branch": len(branches) > 1,
        "has_head_office": "HeadOffice" in branches,
    }


@frappe.whitelist()
def get_paid_from_account(company, branch):
    frappe.has_permission("Account", "read", throw=True)
    if not branch:
        return None
    branch = branch.strip()
    account = frappe.db.sql(
        """
        SELECT name
        FROM `tabAccount`
        WHERE company=%s
          AND account_type='Receivable'
          AND LOWER(name) LIKE %s
        ORDER BY
            CASE WHEN LOWER(name) LIKE %s THEN 0 ELSE 1 END,
            name ASC
        LIMIT 1
        """,
        (company, f"%{branch.lower()}%", f"debtors {branch.lower()}%"),
        as_dict=True,
    )
    return account[0].name if account else None


@frappe.whitelist()
def get_customer_outstanding(customer, company, branch=None):
    frappe.has_permission("Customer", "read", throw=True)
    frappe.has_permission("GL Entry", "read", throw=True)
    if not customer or not company:
        return 0.0
    query = """
        SELECT ROUND(SUM(gle.debit - gle.credit), 2)
        FROM `tabGL Entry` AS gle
        JOIN `tabAccount` AS acc ON gle.account = acc.name
        WHERE gle.party_type = 'Customer'
          AND gle.party = %s
          AND gle.company = %s
          AND gle.is_cancelled = 0
    """
    if branch:
        query += " AND acc.branch = %s"
        result = frappe.db.sql(query, (customer, company, branch))
    else:
        result = frappe.db.sql(query, (customer, company))
    return flt(result[0][0]) if result and result[0][0] is not None else 0.0
