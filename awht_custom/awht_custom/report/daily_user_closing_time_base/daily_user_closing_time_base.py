import frappe
from frappe import _
from frappe.utils import flt, formatdate


# ======================================================
# DATE / TIME CONDITION BUILDER
# ======================================================
def get_date_time_condition(from_date, to_date, from_time=None, to_time=None, alias=None):
	prefix = f"{alias}." if alias else ""

	if from_time and to_time:
		return (
			f"{prefix}creation BETWEEN %s AND %s",
			(f"{from_date} {from_time}", f"{to_date} {to_time}")
		)

	return (
		f"{prefix}posting_date BETWEEN %s AND %s",
		(from_date, to_date)
	)


# ======================================================
# COLUMNS
# ======================================================
def get_columns():
	return [
		{"label": _("Description"), "fieldname": "label", "fieldtype": "Data", "width": 350},
		{"label": _("Amount"), "fieldname": "amount", "fieldtype": "Currency", "width": 160},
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
	from_time = filters.get("from_time")
	to_time = filters.get("to_time")
	company = filters.get("company")

	branches = resolve_branches(filters)

	# HEADER
	data.append(section_row(f"DAILY CLOSING - {formatdate(from_date)}"))

	# ==================================================
	# TOTAL PROCEED
	# ==================================================
	total_proceed = get_total_proceed(branches, from_date, to_date, from_time, to_time)
	data.append(value_row("TOTAL COLLECTION OF THE DAY", total_proceed, bold=True))

	# ==================================================
	# PAYMENTS BREAKDOWN
	# ==================================================
	payments = get_payments_by_mode(branches, from_date, to_date, from_time, to_time)
	add_section(data, "PAYMENTS BREAKDOWN",
				[value_row(p.mode_of_payment, p.amount) for p in payments])

	# ==================================================
	# SALES
	# ==================================================
	sales_total = get_sales_total(branches, from_date, to_date, from_time, to_time)
	sales_vat = get_sales_vat(branches, from_date, to_date, from_time, to_time)
	sales_payments = get_sales_payments_by_mode(branches, from_date, to_date, from_time, to_time)

	data.append(blank_row())
	data.append(section_row("SALES OF THE DAY"))
	data.append(value_row("Total Sales", sales_total, bold=True))

	if sales_vat:
		data.append(value_row("VAT on Sales", sales_vat, bold=True))

	add_section(data, "SALES PAYMENTS",
				[value_row(p.mode_of_payment, p.amount) for p in sales_payments])

	# ==================================================
	# SALES RETURNS
	# ==================================================
	sales_return_total = get_sales_return_total(branches, from_date, to_date, from_time, to_time)
	sales_return_vat = get_sales_return_vat(branches, from_date, to_date, from_time, to_time)
	sales_return_payments = get_sales_return_payments_by_mode(branches, from_date, to_date, from_time, to_time)

	if sales_return_total or sales_return_vat or sales_return_payments:
		data.append(blank_row())
		data.append(section_row("SALES RETURNS"))

		if sales_return_total:
			data.append(value_row("Total Sales Return", sales_return_total, bold=True))

		if sales_return_vat:
			data.append(value_row("VAT on Sales Return", sales_return_vat, bold=True))

		add_section(data, "SALES RETURN PAYMENTS",
					[value_row(p.mode_of_payment, p.amount) for p in sales_return_payments])

	# ==================================================
	# EXPENSES
	# ==================================================
	expense_data = get_expenses_by_account(branches, from_date, to_date, from_time, to_time)

	expenses = expense_data.rows
	expense_claims = expense_data.expense_claims
	total_expense = expense_data.total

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

		add_section(data, "EXPENSE PAYMENTS",
					[value_row(p.mode_of_payment, p.amount) for p in expense_payments])

	# ==================================================
	# NET CASH
	# ==================================================
	total_sales_payments = sum(flt(p.amount) for p in sales_payments)
	total_expense_payments = sum(flt(p.amount) for p in expense_payments)
	net_cash = total_sales_payments - total_expense_payments

	data.append(blank_row())
	data.append(value_row("NET CASH IN HAND (Received - Paid)", net_cash, bold=True))

	# ==================================================
	# FINAL CASH / BANK POSITION
	# ==================================================
	sales_cash, sales_bank = split_cash_bank_by_mop(sales_payments)
	expense_cash, expense_bank = split_cash_bank_by_mop(expense_payments)
	return_cash, return_bank = split_cash_bank_by_mop(sales_return_payments)

	final_cash = sales_cash - expense_cash - return_cash
	final_bank = sales_bank - expense_bank - return_bank

	data.append(blank_row())
	data.append(section_row("FINAL POSITION"))
	data.append(value_row("TOTAL CASH AFTER DEDUCTIONS", final_cash, bold=True))
	data.append(value_row("TOTAL BANK AFTER DEDUCTIONS", final_bank, bold=True))

	return columns, data


# ======================================================
# BRANCH
# ======================================================
def resolve_branches(filters):
	if filters.get("branch"):
		return [filters.get("branch")]

	if frappe.session.user == "Administrator":
		return [b.name for b in frappe.get_all("Branch")]

	return [d.for_value for d in frappe.get_all(
		"User Permission",
		filters={"user": frappe.session.user, "allow": "Branch"},
		fields=["for_value"]
	)]


def in_clause(values):
	return ", ".join(["%s"] * len(values))


# ======================================================
# PAYMENT ENTRY
# ======================================================
def get_total_proceed(branches, from_date, to_date, from_time=None, to_time=None):
	if not branches:
		return 0

	condition, values = get_date_time_condition(from_date, to_date, from_time, to_time)

	return frappe.db.sql(f"""
		SELECT SUM(paid_amount)
		FROM `tabPayment Entry`
		WHERE docstatus = 1
		AND payment_type = 'Receive'
		AND custom_branch IN ({in_clause(branches)})
		AND {condition}
	""", tuple(branches) + values)[0][0] or 0


def get_payments_by_mode(branches, from_date, to_date, from_time=None, to_time=None):
	if not branches:
		return []

	condition, values = get_date_time_condition(from_date, to_date, from_time, to_time)
	# frappe.msgprint(frappe.as_json(condition))
	# frappe.msgprint(frappe.as_json(values))

	return frappe.db.sql(f"""
		SELECT mode_of_payment, SUM(paid_amount) AS amount
		FROM `tabPayment Entry`
		WHERE docstatus = 1
		AND payment_type = 'Receive'
		AND custom_branch IN ({in_clause(branches)})
		AND {condition}
		GROUP BY mode_of_payment
	""", tuple(branches) + values, as_dict=True)


# ======================================================
# SALES
# ======================================================
def get_sales_total(branches, from_date, to_date, from_time=None, to_time=None):
	if not branches:
		return 0

	condition, values = get_date_time_condition(from_date, to_date, from_time, to_time)

	return frappe.db.sql(f"""
		SELECT SUM(total)
		FROM `tabSales Invoice`
		WHERE docstatus = 1
		AND is_return = 0
		AND custom_branch IN ({in_clause(branches)})
		AND {condition}
	""", tuple(branches) + values)[0][0] or 0


def get_sales_vat(branches, from_date, to_date, from_time=None, to_time=None):
	if not branches:
		return 0

	condition, values = get_date_time_condition(from_date, to_date, from_time, to_time, "si")

	return frappe.db.sql(f"""
		SELECT SUM(sit.tax_amount)
		FROM `tabSales Taxes and Charges` sit
		INNER JOIN `tabSales Invoice` si ON si.name = sit.parent
		WHERE si.docstatus = 1
		AND si.is_return = 0
		AND si.custom_branch IN ({in_clause(branches)})
		AND {condition}
	""", tuple(branches) + values)[0][0] or 0


def get_sales_payments_by_mode(branches, from_date, to_date, from_time=None, to_time=None):
	if not branches:
		return []

	condition, values = get_date_time_condition(from_date, to_date, from_time, to_time)

	return frappe.db.sql(f"""
		SELECT pe.mode_of_payment, SUM(pe.paid_amount) AS amount
		FROM `tabPayment Entry` pe
		WHERE pe.docstatus = 1
		AND pe.payment_type = 'Receive'
		AND pe.party_type = 'Customer'
		AND pe.custom_branch IN ({in_clause(branches)})
		AND {condition}
		GROUP BY pe.mode_of_payment
	""", tuple(branches) + values, as_dict=True)


# ======================================================
# EXPENSE CLAIM
# ======================================================
def get_expenses_by_account(branches, from_date, to_date, from_time=None, to_time=None):
	expenses = {}
	expense_claims = set()

	if not branches:
		return frappe._dict({
			"rows": [],
			"total": 0,
			"expense_claims": [],
		})

	condition, values = get_date_time_condition(from_date, to_date, from_time, to_time, "ec")

	rows = frappe.db.sql(f"""
		SELECT ec.name AS expense_claim,
			ecd.amount,
			eca.default_account
		FROM `tabExpense Claim` ec
		INNER JOIN `tabExpense Claim Detail` ecd ON ecd.parent = ec.name
		LEFT JOIN `tabExpense Claim Type` ect ON ect.name = ecd.expense_type
		LEFT JOIN `tabExpense Claim Account` eca ON eca.parent = ect.name
		WHERE ec.docstatus = 1
		AND ec.custom_branch IN ({in_clause(branches)})
		AND {condition}
	""", tuple(branches) + values, as_dict=True)

	for r in rows:
		expense_claims.add(r.expense_claim)
		label = r.default_account or "Expense"
		expenses.setdefault(label, 0)
		expenses[label] += flt(r.amount)

	return frappe._dict({
		"rows": [frappe._dict({"expense_account": k, "amount": v})
				for k, v in expenses.items()],
		"total": sum(expenses.values()),
		"expense_claims": list(expense_claims)
	})


def get_expense_vat(expense_claims):
	if not expense_claims:
		return 0

	return flt(frappe.db.sql("""
		SELECT SUM(tax_amount)
		FROM `tabExpense Taxes and Charges`
		WHERE parent IN %s
	""", [tuple(expense_claims)])[0][0] or 0)

def get_sales_return_total(branches, from_date, to_date, from_time=None, to_time=None):

	if not branches:
		return 0

	condition, values = get_date_time_condition(
		from_date, to_date, from_time, to_time, "si"
	)

	return frappe.db.sql(f"""
		SELECT SUM(si.grand_total)
		FROM `tabSales Invoice` si
		WHERE si.docstatus = 1
		AND si.is_return = 1
		AND si.custom_branch IN ({in_clause(branches)})
		AND {condition}
	""", tuple(branches) + values)[0][0] or 0
def get_sales_return_vat(branches, from_date, to_date, from_time=None, to_time=None):

	if not branches:
		return 0

	condition, values = get_date_time_condition(
		from_date, to_date, from_time, to_time, "si"
	)

	return frappe.db.sql(f"""
		SELECT SUM(stc.tax_amount)
		FROM `tabSales Taxes and Charges` stc
		INNER JOIN `tabSales Invoice` si ON si.name = stc.parent
		WHERE si.docstatus = 1
		AND si.is_return = 1
		AND si.custom_branch IN ({in_clause(branches)})
		AND {condition}
	""", tuple(branches) + values)[0][0] or 0
def get_sales_return_payments_by_mode(branches, from_date, to_date, from_time=None, to_time=None):

	if not branches:
		return []

	condition, values = get_date_time_condition(
		from_date, to_date, from_time, to_time, "pe"
	)

	return frappe.db.sql(f"""
		SELECT pe.mode_of_payment,
			SUM(per.allocated_amount) AS amount
		FROM `tabPayment Entry Reference` per
		INNER JOIN `tabPayment Entry` pe ON pe.name = per.parent
		INNER JOIN `tabSales Invoice` si ON si.name = per.reference_name
		WHERE pe.docstatus = 1
		AND per.reference_doctype = 'Sales Invoice'
		AND si.is_return = 1
		AND si.custom_branch IN ({in_clause(branches)})
		AND {condition}
		GROUP BY pe.mode_of_payment
	""", tuple(branches) + values, as_dict=True)
def get_expense_payments_by_mode(expense_claims):
	if not expense_claims:
		return []

	return frappe.db.sql("""
		SELECT pe.mode_of_payment,
			SUM(per.allocated_amount) AS amount
		FROM `tabPayment Entry Reference` per
		INNER JOIN `tabPayment Entry` pe ON pe.name = per.parent
		WHERE pe.docstatus = 1
		AND per.reference_doctype = 'Expense Claim'
		AND per.reference_name IN %s
		GROUP BY pe.mode_of_payment
	""", [tuple(expense_claims)], as_dict=True)


# ======================================================
# UI HELPERS
# ======================================================
def section_row(title):
	return {"label": f"<b>{title}</b>", "amount": ""}


def value_row(label, amount, bold=False):
	return {"label": f"<b>{label}</b>" if bold else label,
			"amount": flt(amount)}


def blank_row():
	return {"label": "", "amount": ""}


def add_section(data, title, rows):
	if rows:
		data.append(blank_row())
		data.append(section_row(title))
		data.extend(rows)


def split_cash_bank_by_mop(rows):
	cash = 0
	bank = 0

	for r in rows or []:
		mop_type = frappe.db.get_value("Mode of Payment", r.mode_of_payment, "type")

		if mop_type == "Cash":
			cash += flt(r.amount)
		else:
			bank += flt(r.amount)

	return cash, bank
