import json

import frappe
from frappe import _
from frappe.utils import add_months, flt, getdate, nowdate

# Columns that hold amounts (used for totals / blank-row checks).
AMOUNT_FIELDS = (
	"opening",
	"invoiced",
	"credit_note",
	"paid",
	"je_adjustment",
	"other",
	"outstanding",
)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	set_default_filters(filters)
	validate_filters(filters)

	company_currency = frappe.get_cached_value("Company", filters.company, "default_currency")

	columns = get_columns()
	data = get_data(filters, company_currency)

	chart = get_chart(data)
	report_summary = get_report_summary(data, company_currency)

	if data:
		data.append(get_total_row(data, company_currency))

	return columns, data, None, chart, report_summary


# ----------------------------------------------------------------------
# Filters
# ----------------------------------------------------------------------
def parse_multi(value):
	"""MultiSelectList filters arrive as a list, a JSON string or a comma string."""
	if not value:
		return []
	if isinstance(value, (list, tuple, set)):
		return [v for v in value if v]
	if isinstance(value, str):
		value = value.strip()
		if value.startswith("["):
			try:
				return [v for v in json.loads(value) if v]
			except ValueError:
				pass
		return [v.strip() for v in value.split(",") if v.strip()]
	return [value]


def set_default_filters(filters):
	"""Prepared reports / auto-email runs can send empty filters; fill what the UI would."""
	filters.company = (
		filters.get("company")
		or frappe.defaults.get_user_default("Company")
		or frappe.db.get_single_value("Global Defaults", "default_company")
	)
	filters.to_date = getdate(filters.get("to_date") or nowdate())
	filters.from_date = getdate(filters.get("from_date") or add_months(filters.to_date, -1))

	filters.customer = parse_multi(filters.get("customer"))
	filters.cost_center = parse_multi(filters.get("cost_center"))
	filters.project = parse_multi(filters.get("project"))


def validate_filters(filters):
	if not filters.company:
		frappe.throw(_("Please select a Company"))
	if filters.from_date > filters.to_date:
		frappe.throw(_("From Date cannot be after To Date"))


# ----------------------------------------------------------------------
# Branch security (enforced here, the browser filter is only a convenience)
# ----------------------------------------------------------------------
def get_allowed_branches():
	"""Branches this user is restricted to via User Permission. Empty list = unrestricted."""
	user = frappe.session.user
	if user == "Administrator":
		return []
	return frappe.get_all(
		"User Permission",
		filters={"user": user, "allow": "Branch"},
		pluck="for_value",
	)


def resolve_branches(filters):
	allowed = get_allowed_branches()
	selected = filters.get("branch")

	if selected:
		if allowed and selected not in allowed:
			frappe.throw(
				_("You are not permitted to view Branch {0}").format(frappe.bold(selected)),
				frappe.PermissionError,
			)
		return [selected]

	return allowed


# ----------------------------------------------------------------------
# Columns
# ----------------------------------------------------------------------
def get_columns():
	return [
		{"label": _("Customer"), "fieldname": "party", "fieldtype": "Link", "options": "Customer", "width": 160},
		{"label": _("Customer Name"), "fieldname": "customer_name", "fieldtype": "Data", "width": 220},
		{"label": _("Customer Group"), "fieldname": "customer_group", "fieldtype": "Link", "options": "Customer Group", "width": 130},
		{"label": _("Territory"), "fieldname": "territory", "fieldtype": "Link", "options": "Territory", "width": 120},
		{"label": _("Opening Balance"), "fieldname": "opening", "fieldtype": "Currency", "options": "currency", "width": 140},
		{"label": _("Invoiced"), "fieldname": "invoiced", "fieldtype": "Currency", "options": "currency", "width": 140},
		{"label": _("Credit Note"), "fieldname": "credit_note", "fieldtype": "Currency", "options": "currency", "width": 140},
		{"label": _("Paid"), "fieldname": "paid", "fieldtype": "Currency", "options": "currency", "width": 140},
		{"label": _("JE Adjustment"), "fieldname": "je_adjustment", "fieldtype": "Currency", "options": "currency", "width": 140},
		{"label": _("Other Adjustments"), "fieldname": "other", "fieldtype": "Currency", "options": "currency", "width": 140},
		{"label": _("Outstanding"), "fieldname": "outstanding", "fieldtype": "Currency", "options": "currency", "width": 150},
		{"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 80, "hidden": 1},
	]


# ----------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------
def get_customers(filters, branches):
	"""Returns (customer_map, restricted). `restricted` tells whether to add party IN (...)."""
	customer_filters = {}
	if branches:
		customer_filters["custom_branch"] = ["in", branches]
	if filters.customer:
		customer_filters["name"] = ["in", filters.customer]
	if filters.get("customer_group"):
		customer_filters["customer_group"] = ["descendants of (inclusive)", filters.customer_group]
	if filters.get("territory"):
		customer_filters["territory"] = ["descendants of (inclusive)", filters.territory]

	customers = frappe.get_all(
		"Customer",
		filters=customer_filters,
		fields=["name", "customer_name", "customer_group", "territory"],
	)
	return {c.name: c for c in customers}, bool(customer_filters)


def get_receivable_accounts(filters, branches):
	accounts = frappe.get_all(
		"Account",
		filters={"company": filters.company, "account_type": "Receivable", "is_group": 0},
		fields=["name", "branch"],
	)
	if branches:
		# branch accounts of the selected/allowed branches, plus shared (blank-branch) accounts
		return [a.name for a in accounts if not a.branch or a.branch in branches]
	return [a.name for a in accounts]


def get_cost_centers_with_children(cost_centers):
	names = set()
	for cc in cost_centers:
		bounds = frappe.db.get_value("Cost Center", cc, ["lft", "rgt"])
		if not bounds:
			names.add(cc)
			continue
		lft, rgt = bounds
		names.update(
			frappe.get_all(
				"Cost Center",
				filters={"lft": [">=", lft], "rgt": ["<=", rgt]},
				pluck="name",
			)
		)
	return list(names)


def get_data(filters, company_currency):
	branches = resolve_branches(filters)

	customer_map, restricted = get_customers(filters, branches)
	if restricted and not customer_map:
		return []

	receivable_accounts = get_receivable_accounts(filters, branches)
	if not receivable_accounts:
		return []

	conditions = [
		"gle.company = %(company)s",
		"gle.is_cancelled = 0",
		"gle.party_type = 'Customer'",
		"gle.account IN %(accounts)s",
		"gle.posting_date <= %(to_date)s",
	]
	params = {
		"company": filters.company,
		"from_date": filters.from_date,
		"to_date": filters.to_date,
		"accounts": tuple(receivable_accounts),
	}

	if restricted:
		conditions.append("gle.party IN %(customers)s")
		params["customers"] = tuple(customer_map.keys())

	if filters.cost_center:
		conditions.append("gle.cost_center IN %(cost_centers)s")
		params["cost_centers"] = tuple(get_cost_centers_with_children(filters.cost_center))

	if filters.project:
		conditions.append("gle.project IN %(projects)s")
		params["projects"] = tuple(filters.project)

	# One pass over GL Entry: opening (before from_date) and every movement bucket after it.
	rows = frappe.db.sql(
		"""
		SELECT
			gle.party,
			SUM(CASE WHEN gle.posting_date < %(from_date)s
				THEN gle.debit - gle.credit ELSE 0 END) AS opening,
			SUM(CASE WHEN gle.posting_date >= %(from_date)s AND gle.voucher_type = 'Sales Invoice'
				THEN gle.debit ELSE 0 END) AS invoiced,
			SUM(CASE WHEN gle.posting_date >= %(from_date)s AND gle.voucher_type = 'Sales Invoice'
				THEN gle.credit ELSE 0 END) AS credit_note,
			SUM(CASE WHEN gle.posting_date >= %(from_date)s AND gle.voucher_type = 'Payment Entry'
				THEN gle.credit - gle.debit ELSE 0 END) AS paid,
			SUM(CASE WHEN gle.posting_date >= %(from_date)s AND gle.voucher_type = 'Journal Entry'
				THEN gle.debit - gle.credit ELSE 0 END) AS je_adjustment,
			SUM(CASE WHEN gle.posting_date >= %(from_date)s
				AND gle.voucher_type NOT IN ('Sales Invoice', 'Payment Entry', 'Journal Entry')
				THEN gle.debit - gle.credit ELSE 0 END) AS other
		FROM `tabGL Entry` gle
		WHERE {conditions}
		GROUP BY gle.party
		""".format(conditions=" AND ".join(conditions)),
		params,
		as_dict=True,
	)

	only_outstanding = filters.get("only_outstanding")
	data = []

	for r in rows:
		row = {
			"party": r.party,
			"opening": flt(r.opening),
			"invoiced": flt(r.invoiced),
			"credit_note": flt(r.credit_note),
			"paid": flt(r.paid),
			"je_adjustment": flt(r.je_adjustment),
			"other": flt(r.other),
			"currency": company_currency,
		}
		# every bucket is a signed part of the same sum, so the columns always reconcile
		row["outstanding"] = flt(
			row["opening"]
			+ row["invoiced"]
			- row["credit_note"]
			- row["paid"]
			+ row["je_adjustment"]
			+ row["other"]
		)

		if only_outstanding and not flt(row["outstanding"], 2):
			continue

		customer = customer_map.get(r.party)
		row["customer_name"] = customer.customer_name if customer else None
		row["customer_group"] = customer.customer_group if customer else None
		row["territory"] = customer.territory if customer else None
		data.append(row)

	data.sort(key=lambda d: (d.get("customer_name") or d["party"] or "").lower())
	return data


# ----------------------------------------------------------------------
# Total row, summary cards and chart
# ----------------------------------------------------------------------
def get_total_row(data, company_currency):
	total = {"party": None, "customer_name": _("Total"), "currency": company_currency, "is_total_row": 1}
	for field in AMOUNT_FIELDS:
		total[field] = flt(sum(flt(d.get(field)) for d in data))
	return total


def get_report_summary(data, company_currency):
	if not data:
		return []

	def total(field):
		return flt(sum(flt(d.get(field)) for d in data))

	outstanding = total("outstanding")
	return [
		{"value": total("opening"), "label": _("Opening Balance"), "datatype": "Currency", "currency": company_currency},
		{"value": total("invoiced") - total("credit_note"), "label": _("Net Invoiced"), "datatype": "Currency", "currency": company_currency},
		{"value": total("paid"), "label": _("Paid"), "datatype": "Currency", "currency": company_currency},
		{
			"value": outstanding,
			"label": _("Total Outstanding"),
			"datatype": "Currency",
			"currency": company_currency,
			"indicator": "Red" if outstanding > 0 else "Green",
		},
	]


def get_chart(data, limit=10):
	top = sorted(
		(d for d in data if flt(d.get("outstanding")) > 0),
		key=lambda d: d["outstanding"],
		reverse=True,
	)[:limit]
	if not top:
		return None

	return {
		"data": {
			"labels": [d.get("customer_name") or d["party"] for d in top],
			"datasets": [{"name": _("Outstanding"), "values": [d["outstanding"] for d in top]}],
		},
		"type": "bar",
		"fieldtype": "Currency",
	}
