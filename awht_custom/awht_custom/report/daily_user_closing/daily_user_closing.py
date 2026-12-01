import frappe
from frappe import _
from frappe.utils import flt, formatdate


# ======================================================
# COLUMNS (MUST BE ON TOP)
# ======================================================
def get_columns():
    return [
        {
            "label": _("Description"),
            "fieldname": "label",
            "fieldtype": "Data",
            "width": 350
        },
        {
            "label": _("Amount"),
            "fieldname": "amount",
            "fieldtype": "Currency",
            "width": 160
        }
    ]


# ======================================================
# MAIN EXECUTE
# ======================================================
def execute(filters=None):
    filters = filters or {}
    columns = get_columns()
    data = []

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    branches = resolve_branches(filters)

    # -------------------------------
    # HEADER
    # -------------------------------
    data.append(section_row(f"DAILY CLOSING - {formatdate(from_date)}"))

    # -------------------------------
    # TOTAL PROCEED
    # -------------------------------
    total_proceed = get_total_proceed(branches, from_date, to_date)
    data.append(value_row("TOTAL COllECTION OF THE DAY", total_proceed, bold=True))

    # -------------------------------
    # PAYMENTS RECEIVED
    # -------------------------------
    payments = get_payments_by_mode(branches, from_date, to_date)
    add_section(
        data,
        "PAYMENTS BREAKDOWN",
        [value_row(p.mode_of_payment, p.amount) for p in payments]
    )

    # -------------------------------
    # EXPENSES
    # -------------------------------
    # expenses = get_expenses_by_account(branches, from_date, to_date)
    # total_expense = sum(flt(e.amount) for e in expenses)
    # vat_on_expense = get_expense_vat(branches, from_date, to_date)
    # expense_payments = get_expense_payments_by_mode(branches, from_date, to_date)

    # if expenses or vat_on_expense or expense_payments:
    #     data.append(blank_row())
    #     data.append(section_row("EXPENSES OF THE DAY"))

    #     for e in expenses:
    #         data.append(value_row(e.expense_account, e.amount))

    #     if total_expense:
    #         data.append(value_row("Total Expense Of The Day", total_expense, bold=True))

    #     if vat_on_expense:
    #         data.append(value_row("VAT On Expenses", vat_on_expense, bold=True))

    #     if expense_payments:
    #         data.append(blank_row())
    #         data.append(section_row("EXPENSE PAYMENTS"))
    #         for p in expense_payments:
    #             data.append(value_row(p.mode_of_payment, p.amount))
    expense_data = get_expenses_by_account(branches, from_date, to_date)

    expenses = expense_data.rows
    total_expense = expense_data.total
    expense_claims = expense_data.expense_claims

    vat_on_expense = get_expense_vat(expense_claims)
    expense_payments = get_expense_payments_by_mode(expense_claims)

    if expenses or vat_on_expense or expense_payments:
        data.append(blank_row())
        data.append(section_row("RECORDED EXPENSES OF THE DAY"))

        for e in expenses:
            data.append(value_row(e.expense_account, e.amount))

        if total_expense:
            data.append(value_row("Total Expense Of The Day", total_expense, bold=True))

        if vat_on_expense:
            data.append(value_row("VAT On Expenses", vat_on_expense, bold=True))

        if expense_payments:
            data.append(blank_row())
            data.append(section_row("EXPENSE PAYMENTS"))

            for p in expense_payments:
                data.append(value_row(p.mode_of_payment, p.amount))


    # -------------------------------
    # SALES SUMMARY
    # -------------------------------
    sales_total = get_sales_total(branches, from_date, to_date)
    sales_vat = get_sales_vat(branches, from_date, to_date)
    sales_payments = get_sales_payments_by_mode(branches, from_date, to_date)

    data.append(blank_row())
    data.append(section_row("SALES OF THE DAY"))
    data.append(value_row("Total Sales", sales_total, bold=True))

    if sales_vat:
        data.append(value_row("VAT on Sales", sales_vat, bold=True))

    if sales_payments:
        data.append(blank_row())
        data.append(section_row("SALES PAYMENTS"))
        for p in sales_payments:
            data.append(value_row(p.mode_of_payment, p.amount))
    # -------------------------------
    # SALES RETURNS
    # -------------------------------
    sales_return_total = get_sales_return_total(branches, from_date, to_date)
    sales_return_vat = get_sales_return_vat(branches, from_date, to_date)
    sales_return_payments = get_sales_return_payments_by_mode(branches, from_date, to_date)

    if sales_return_total or sales_return_vat or sales_return_payments:
        data.append(blank_row())
        data.append(section_row("SALES RETURNS"))

        if sales_return_total:
            data.append(value_row("Total Sales Return", sales_return_total, bold=True))

        if sales_return_vat:
            data.append(value_row("VAT on Sales Return", sales_return_vat, bold=True))

        if sales_return_payments:
            data.append(blank_row())
            data.append(section_row("SALES RETURN PAYMENTS"))
            for p in sales_return_payments:
                data.append(value_row(p.mode_of_payment, p.amount))

    # -------------------------------
    # JOURNAL SALES (IS_SALE)
    # -------------------------------
    journal_sales = get_sales_journal_entries(branches, from_date, to_date)

    if journal_sales:
        data.append(blank_row())
        data.append(section_row("JOURNAL SALES (IS SALE)"))

        for je in journal_sales:
            label = (
                f"JE: {je.journal_entry} | "
                f"{je.party_type}: {je.party}"
            )
            data.append(value_row(label, je.debit_amount))

            payments = get_payments_against_journal(je.journal_entry)
            for p in payments:
                data.append(
                    value_row(
                        f"↳ Paid via {p.mode_of_payment}",
                        p.amount
                    )
                )


    # -------------------------------
    # NET CASH
    # -------------------------------
    # net_cash = calculate_net_cash(branches, from_date, to_date)
    # data.append(blank_row())
    # data.append(value_row("NET CASH IN HAND", net_cash, bold=True))
    # -------------------------------
    # NET CASH (Simple Logic)
    # -------------------------------

    sales_payments = get_sales_payments_by_mode(branches, from_date, to_date)
    expense_payments = get_expense_payments_by_mode(expense_claims)

    total_sales_payments = 0
    total_expense_payments = 0

    if sales_payments:
        for p in sales_payments:
            total_sales_payments += p.amount

    if expense_payments:
        for p in expense_payments:
            total_expense_payments += p.amount

    net_cash = total_sales_payments - total_expense_payments

    data.append(blank_row())
    data.append(value_row("NET CASH IN HAND(Total Received - Total Paid)", net_cash, bold=True))
    # ======================================================
    # FINAL CASH & BANK POSITION (DYNAMIC MOP)
    # ======================================================

    company = filters.get("company")

    # SALES PAYMENTS
    sales_payments = get_sales_payments_by_mode(branches, from_date, to_date)
    sales_cash, sales_bank = split_cash_bank_by_mop(sales_payments, company)

    # EXPENSE PAYMENTS
    expense_payments = get_expense_payments_by_mode(expense_claims)
    expense_cash, expense_bank = split_cash_bank_by_mop(expense_payments, company)

    # SALES RETURN PAYMENTS
    sales_return_payments = get_sales_return_payments_by_mode(branches, from_date, to_date)
    return_cash, return_bank = split_cash_bank_by_mop(sales_return_payments, company)

    # FINAL TOTALS
    total_cash_after_deductions = sales_cash - expense_cash - return_cash
    total_bank_after_deductions = sales_bank - expense_bank - return_bank

    # DISPLAY
    data.append(blank_row())
    data.append(section_row("FINAL POSITION"))

    data.append(
        value_row(
            "TOTAL CASH AFTER DEDUCTIONS",
            total_cash_after_deductions,
            bold=True
        )
    )

    data.append(
        value_row(
            "TOTAL BANK AFTER DEDUCTIONS",
            total_bank_after_deductions,
            bold=True
        )
    )


    return columns, data


# ======================================================
# BRANCH RESOLUTION
# ======================================================
def resolve_branches(filters):
    if filters.get("branch"):
        return [filters.get("branch")]

    if frappe.session.user == "Administrator":
        return [b.name for b in frappe.get_all("Branch")]

    return [
        d.for_value for d in frappe.get_all(
            "User Permission",
            filters={"user": frappe.session.user, "allow": "Branch"},
            fields=["for_value"]
        )
    ]


def in_clause(values):
    if not values:
        return "'__none__'"
    return ", ".join(["%s"] * len(values))


# ======================================================
# PAYMENTS / PROCEED
# ======================================================
def get_total_proceed(branches, from_date, to_date):
    if not branches:
        return 0

    return frappe.db.sql(f"""
        SELECT SUM(paid_amount)
        FROM `tabPayment Entry`
        WHERE docstatus = 1
          AND payment_type = 'Receive'
          AND custom_branch IN ({in_clause(branches)})
          AND posting_date BETWEEN %s AND %s
    """, tuple(branches) + (from_date, to_date))[0][0] or 0


def get_payments_by_mode(branches, from_date, to_date):
    if not branches:
        return []

    return frappe.db.sql(f"""
        SELECT mode_of_payment, SUM(paid_amount) AS amount
        FROM `tabPayment Entry`
        WHERE docstatus = 1
          AND payment_type = 'Receive'
          AND custom_branch IN ({in_clause(branches)})
          AND posting_date BETWEEN %s AND %s
        GROUP BY mode_of_payment
    """, tuple(branches) + (from_date, to_date), as_dict=True)


# ======================================================
# EXPENSES
# ======================================================
# def get_expenses_by_account(branches, from_date, to_date):
#     if not branches:
#         return []

#     return frappe.db.sql(f"""
#         SELECT
#             COALESCE(eca.default_account, ecd.expense_type) AS expense_account,
#             SUM(ecd.amount) AS amount
#         FROM `tabExpense Claim Detail` ecd
#         INNER JOIN `tabExpense Claim` ec ON ec.name = ecd.parent
#         LEFT JOIN `tabExpense Claim Type` ect ON ect.name = ecd.expense_type
#         LEFT JOIN `tabExpense Claim Account` eca
#             ON eca.parent = ect.name AND eca.parenttype = 'Expense Claim Type'
#         WHERE ec.docstatus = 1
#           AND ec.custom_branch IN ({in_clause(branches)})
#           AND ec.posting_date BETWEEN %s AND %s
#         GROUP BY expense_account
#     """, tuple(branches) + (from_date, to_date), as_dict=True)


def get_expenses_by_account(branches, from_date, to_date):
    expenses = {}
    expense_claims = set()

    rows = frappe.db.sql("""
        SELECT
            ec.name AS expense_claim,
            ec.owner,
            ec.custom_branch,
            ecd.amount,
            eca.default_account
        FROM `tabExpense Claim` ec
        INNER JOIN `tabExpense Claim Detail` ecd
            ON ecd.parent = ec.name
        LEFT JOIN `tabExpense Claim Type` ect
            ON ect.name = ecd.expense_type
        LEFT JOIN `tabExpense Claim Account` eca
            ON eca.parent = ect.name
        WHERE ec.docstatus = 1
          AND DATE(ec.posting_date) BETWEEN %s AND %s
    """, (from_date, to_date), as_dict=True)

    for r in rows:
        # ------------------------------
        # Resolve branch
        # ------------------------------
        resolved_branch = r.custom_branch
        if not resolved_branch:
            user_branches = get_user_branches(r.owner)
            resolved_branch = user_branches[0] if len(user_branches) == 1 else "ALL"

        if branches and resolved_branch != "ALL" and resolved_branch not in branches:
            continue

        expense_claims.add(r.expense_claim)

        label = f"{r.default_account} ({resolved_branch})"
        expenses.setdefault(label, 0)
        expenses[label] += flt(r.amount)

    return frappe._dict({
        "rows": [
            frappe._dict({"expense_account": k, "amount": v})
            for k, v in expenses.items()
        ],
        "total": sum(expenses.values()),
        "expense_claims": list(expense_claims)
    })

# def get_expense_vat(branches, from_date, to_date):
#     if not branches:
#         return 0

#     return frappe.db.sql(f"""
#         SELECT SUM(tax_amount)
#         FROM `tabExpense Taxes and Charges`
#         WHERE parent IN (
#             SELECT name
#             FROM `tabExpense Claim`
#             WHERE docstatus = 1
#               AND custom_branch IN ({in_clause(branches)})
#               AND posting_date BETWEEN %s AND %s
#         )
#     """, tuple(branches) + (from_date, to_date))[0][0] or 0

def get_expense_vat(expense_claims):
    if not expense_claims:
        return 0

    return flt(frappe.db.sql("""
        SELECT SUM(tax_amount)
        FROM `tabExpense Taxes and Charges`
        WHERE parent IN %s
    """, [tuple(expense_claims)])[0][0] or 0)


# def get_expense_payments_by_mode(branches, from_date, to_date):
#     if not branches:
#         return []

#     return frappe.db.sql(f"""
#         SELECT pe.mode_of_payment, SUM(pe.paid_amount) AS amount
#         FROM `tabPayment Entry` pe
#         WHERE pe.docstatus = 1
#           AND pe.payment_type = 'Pay'
#           AND pe.custom_branch IN ({in_clause(branches)})
#           AND pe.posting_date BETWEEN %s AND %s
#         GROUP BY pe.mode_of_payment
#     """, tuple(branches) + (from_date, to_date), as_dict=True)

def get_expense_payments_by_mode(expense_claims):
    if not expense_claims:
        return []

    return frappe.db.sql("""
        SELECT
            pe.mode_of_payment,
            SUM(per.allocated_amount) AS amount
        FROM `tabPayment Entry Reference` per
        INNER JOIN `tabPayment Entry` pe
            ON pe.name = per.parent
        WHERE pe.docstatus = 1
          AND per.reference_doctype = 'Expense Claim'
          AND per.reference_name IN %s
        GROUP BY pe.mode_of_payment
    """, [tuple(expense_claims)], as_dict=True)

# ======================================================
# SALES
# ======================================================
def get_sales_total(branches, from_date, to_date):
    if not branches:
        return 0

    return frappe.db.sql(f"""
        SELECT SUM(total)
        FROM `tabSales Invoice`
        WHERE docstatus = 1
          AND is_return = 0
          AND custom_branch IN ({in_clause(branches)})
          AND posting_date BETWEEN %s AND %s
    """, tuple(branches) + (from_date, to_date))[0][0] or 0


def get_sales_vat(branches, from_date, to_date):
    if not branches:
        return 0

    return frappe.db.sql(f"""
        SELECT SUM(sit.tax_amount)
        FROM `tabSales Taxes and Charges` sit
        INNER JOIN `tabSales Invoice` si ON si.name = sit.parent
        WHERE si.docstatus = 1
          AND si.is_return = 0
          AND si.custom_branch IN ({in_clause(branches)})
          AND si.posting_date BETWEEN %s AND %s
    """, tuple(branches) + (from_date, to_date))[0][0] or 0


def get_sales_payments_by_mode(branches, from_date, to_date):
    if not branches:
        return []

    return frappe.db.sql(f"""
        SELECT pe.mode_of_payment, SUM(pe.paid_amount) AS amount
        FROM `tabPayment Entry` pe
        WHERE pe.docstatus = 1
          AND pe.payment_type = 'Receive'
          AND pe.party_type = 'Customer'
          AND pe.custom_branch IN ({in_clause(branches)})
          AND pe.posting_date BETWEEN %s AND %s
        GROUP BY pe.mode_of_payment
    """, tuple(branches) + (from_date, to_date), as_dict=True)
def get_sales_return_total(branches, from_date, to_date):
    if not branches:
        return 0

    return frappe.db.sql(f"""
        SELECT SUM(total)
        FROM `tabSales Invoice`
        WHERE docstatus = 1
          AND is_return = 1
          AND custom_branch IN ({in_clause(branches)})
          AND posting_date BETWEEN %s AND %s
    """, tuple(branches) + (from_date, to_date))[0][0] or 0
def get_sales_return_vat(branches, from_date, to_date):
    if not branches:
        return 0

    return frappe.db.sql(f"""
        SELECT SUM(sit.tax_amount)
        FROM `tabSales Taxes and Charges` sit
        INNER JOIN `tabSales Invoice` si ON si.name = sit.parent
        WHERE si.docstatus = 1
          AND si.is_return = 1
          AND si.custom_branch IN ({in_clause(branches)})
          AND si.posting_date BETWEEN %s AND %s
    """, tuple(branches) + (from_date, to_date))[0][0] or 0
def get_sales_return_payments_by_mode(branches, from_date, to_date):
    if not branches:
        return []

    return frappe.db.sql(f"""
        SELECT pe.mode_of_payment, SUM(pe.paid_amount) AS amount
        FROM `tabPayment Entry` pe
        WHERE pe.docstatus = 1
          AND pe.payment_type = 'Pay'
          AND pe.party_type = 'Customer'
          AND pe.custom_branch IN ({in_clause(branches)})
          AND pe.posting_date BETWEEN %s AND %s
          AND EXISTS (
              SELECT 1
              FROM `tabPayment Entry Reference` per
              WHERE per.parent = pe.name
                AND per.reference_doctype = 'Sales Invoice'
          )
        GROUP BY pe.mode_of_payment
    """, tuple(branches) + (from_date, to_date), as_dict=True)

def get_sales_journal_entries(branches, from_date, to_date):
    if not branches:
        return []

    return frappe.db.sql(f"""
        SELECT
            je.name AS journal_entry,
            je.posting_date,
            jea.party_type,
            jea.party,
            jea.account,
            SUM(jea.debit) AS debit_amount
        FROM `tabJournal Entry` je
        INNER JOIN `tabJournal Entry Account` jea
            ON jea.parent = je.name
        WHERE je.docstatus = 1
          AND je.is_sale = 1
          AND jea.debit > 0
          AND je.custom_branch IN ({in_clause(branches)})
          AND je.posting_date BETWEEN %s AND %s
        GROUP BY je.name, jea.party, jea.account
    """, tuple(branches) + (from_date, to_date), as_dict=True)
def get_payments_against_journal(journal_entry):
    return frappe.db.sql("""
        SELECT
            pe.mode_of_payment,
            SUM(per.allocated_amount) AS amount
        FROM `tabPayment Entry Reference` per
        INNER JOIN `tabPayment Entry` pe
            ON pe.name = per.parent
        WHERE pe.docstatus = 1
          AND per.reference_doctype = 'Journal Entry'
          AND per.reference_name = %s
        GROUP BY pe.mode_of_payment
    """, journal_entry, as_dict=True)

# ======================================================
# NET CASH
# ======================================================
# def calculate_net_cash(branches, from_date, to_date):
#     return (
#         get_cash_received(branches, from_date, to_date)
#         - get_cash_expense(branches, from_date, to_date)
#         - get_cash_returns(branches, from_date, to_date)
#     )
def calculate_net_cash(branches, from_date, to_date):
    # -----------------------------
    # SALES PAYMENTS (CASH)
    # -----------------------------
    Sales_payment_info = 0
    sales_payments = get_sales_payments_by_mode(branches, from_date, to_date)
    sales_vat = get_sales_vat(branches, from_date, to_date)
    for pay in sales_payments:
        Sales_payment_info+=pay.amount
    cash_sales_payment = sum_by_mode(sales_payments, "Cash")

    # -----------------------------
    # EXPENSE PAYMENTS (CASH)
    # -----------------------------
    expense_data = get_expenses_by_account(branches, from_date, to_date)
    expenses = expense_data.rows
    total_expense = expense_data.total
    expense_claims = expense_data.expense_claims

    vat_on_expense = get_expense_vat(expense_claims)
    
    total_expense = expense_data.get("total", 0)
    expense_payments = get_expense_payments_by_mode(expense_data.expense_claims)
    expense_payment_total = sum(flt(p.amount) for p in expense_payments)
    cash_expense_payment = sum_by_mode(expense_payments, "Cash")

    # -----------------------------
    # SALES RETURN PAYMENTS (CASH)
    # -----------------------------
    sales_return_total = get_sales_return_total(branches, from_date, to_date)
    sales_return_vat = get_sales_return_vat(branches, from_date, to_date)
    
    sales_return_payments = get_sales_return_payments_by_mode(
        branches, from_date, to_date
    )
    cash_sales_return = sum_by_mode(sales_return_payments, "Cash")

    # -----------------------------
    # JOURNAL SALES & PAYMENTS
    # -----------------------------
    journal_sales = get_sales_journal_entries(branches, from_date, to_date)
    journal_sales_total = sum(flt(j.debit_amount) for j in journal_sales)

    journal_payment_total = 0
    for je in journal_sales:
        payments = get_payments_against_journal(je.journal_entry)
        journal_payment_total += sum(flt(p.amount) for p in payments)
        # journal_payment_total += sum_by_mode(payments, "Cash")

    # -----------------------------
    # SALES TOTAL
    # -----------------------------
    sales_total = get_sales_total(branches, from_date, to_date)

    # -----------------------------
    # FINAL NET CASH
    # -----------------------------
    

    net_cash = (
        cash_sales_payment
        - cash_expense_payment
        - vat_on_expense
        - cash_sales_return
        - journal_payment_total
        + sales_total
        + sales_vat
        + journal_sales_total
    )

    return net_cash

def sum_by_mode(rows, mode="Cash"):
    return sum(flt(r.amount) for r in rows if r.mode_of_payment == mode)


def get_cash_received(branches, from_date, to_date):
    return frappe.db.sql(f"""
        SELECT SUM(paid_amount)
        FROM `tabPayment Entry`
        WHERE docstatus = 1
          AND payment_type = 'Receive'
          AND mode_of_payment = 'Cash'
          AND custom_branch IN ({in_clause(branches)})
          AND posting_date BETWEEN %s AND %s
    """, tuple(branches) + (from_date, to_date))[0][0] or 0


def get_cash_expense(branches, from_date, to_date):
    return frappe.db.sql(f"""
        SELECT SUM(paid_amount)
        FROM `tabPayment Entry`
        WHERE docstatus = 1
          AND payment_type = 'Pay'
          AND mode_of_payment = 'Cash'
          AND custom_branch IN ({in_clause(branches)})
          AND posting_date BETWEEN %s AND %s
    """, tuple(branches) + (from_date, to_date))[0][0] or 0


def get_cash_returns(branches, from_date, to_date):
    return frappe.db.sql(f"""
        SELECT SUM(grand_total)
        FROM `tabSales Invoice`
        WHERE docstatus = 1
          AND is_return = 1
          AND custom_branch IN ({in_clause(branches)})
          AND posting_date BETWEEN %s AND %s
    """, tuple(branches) + (from_date, to_date))[0][0] or 0


# ======================================================
# UI HELPERS
# ======================================================
def section_row(title):
    return {"label": f"<b>{title}</b>", "amount": ""}


def value_row(label, amount, bold=False):
    return {
        "label": f"<b>{label}</b>" if bold else label,
        "amount": flt(amount)
    }


def blank_row():
    return {"label": "", "amount": ""}

def get_user_branches(user):
    return [
        d.for_value for d in frappe.get_all(
            "User Permission",
            filters={
                "user": user,
                "allow": "Branch"
            },
            fields=["for_value"]
        )
    ]

def add_section(data, title, rows):
    if rows:
        data.append(blank_row())
        data.append(section_row(title))
        data.extend(rows)
def split_cash_bank_by_mop(rows, company=None):
    cash = 0.0
    bank = 0.0
    mop_cache = {}

    for r in rows or []:
        mop = r.mode_of_payment
        amount = flt(r.amount)

        if not mop:
            bank += amount
            continue

        if mop not in mop_cache:
            classification = "Bank"  # default safe value

            # 1️⃣ Primary: Mode of Payment.type
            mop_type = frappe.db.get_value(
                "Mode of Payment",
                mop,
                "type"
            )

            if mop_type in ("Cash", "Bank"):
                classification = mop_type

            else:
                # 2️⃣ Fallback: infer from default account
                default_account = frappe.db.get_value(
                    "Mode of Payment",
                    mop,
                    "default_account"
                )

                if default_account:
                    account_type = frappe.db.get_value(
                        "Account",
                        default_account,
                        "account_type"
                    )

                    if account_type == "Cash":
                        classification = "Cash"

            mop_cache[mop] = classification

        if mop_cache[mop] == "Cash":
            cash += amount
        else:
            bank += amount

    return cash, bank
