import frappe
from frappe.utils import flt


def execute(filters=None):
	if not filters:
		filters = {}

	columns = get_columns()
	data = get_data(filters)

	return columns, data


def get_columns():
	return [
		{
			"label": "Sales Order",
			"fieldname": "sales_order",
			"fieldtype": "Link",
			"options": "Sales Order",
			"width": 160,
		},
		{
			"label": "Date",
			"fieldname": "date",
			"fieldtype": "Date",
			"width": 100,
		},
		{
			"label": "Customer",
			"fieldname": "customer",
			"fieldtype": "Link",
			"options": "Customer",
			"width": 180,
		},
		{
			"label": "Item Code",
			"fieldname": "item_code",
			"fieldtype": "Link",
			"options": "Item",
			"width": 150,
		},
		{
			"label": "Item Name",
			"fieldname": "item_name",
			"fieldtype": "Data",
			"width": 200,
		},
		{
			"label": "Qty",
			"fieldname": "qty",
			"fieldtype": "Float",
			"width": 100,
		},
		{
			"label": "Delivered Qty",
			"fieldname": "delivered_qty",
			"fieldtype": "Float",
			"width": 120,
		},
		{
			"label": "Pending Qty",
			"fieldname": "pending_qty",
			"fieldtype": "Float",
			"width": 120,
		},
		{
			"label": "Rate",
			"fieldname": "rate",
			"fieldtype": "Currency",
			"width": 120,
		},
		{
			"label": "Amount",
			"fieldname": "amount",
			"fieldtype": "Currency",
			"width": 120,
		},
		{
			"label": "Project",
			"fieldname": "project",
			"fieldtype": "Link",
			"options": "Project",
			"width": 150,
		},
		{
			"label": "Territory",
			"fieldname": "territory",
			"fieldtype": "Link",
			"options": "Territory",
			"width": 150,
		},
		{
			"label": "Company",
			"fieldname": "company",
			"fieldtype": "Link",
			"options": "Company",
			"width": 150,
		},
	]


def get_conditions(filters):
	conditions = ""

	if filters.get("from_date"):
		conditions += " AND so.transaction_date >= %(from_date)s"

	if filters.get("to_date"):
		conditions += " AND so.transaction_date <= %(to_date)s"

	if filters.get("customer"):
		conditions += " AND so.customer = %(customer)s"

	if filters.get("company"):
		conditions += " AND so.company = %(company)s"

	if filters.get("item_code"):
		conditions += " AND soi.item_code = %(item_code)s"

	if filters.get("warehouse"):
		conditions += " AND soi.warehouse = %(warehouse)s"

	if filters.get("brand"):
		conditions += " AND i.brand = %(brand)s"

	if filters.get("item_group"):
		conditions += " AND i.item_group = %(item_group)s"

	if filters.get("mode_of_payment"):
		conditions += " AND so.mode_of_payment = %(mode_of_payment)s"

	return conditions


def get_data(filters):
	conditions = get_conditions(filters)

	data = frappe.db.sql(
		f"""
		SELECT
			so.name as sales_order,
			so.transaction_date as date,
			so.customer,
			soi.item_code,
			soi.item_name,
			soi.qty,
			soi.delivered_qty,
			(soi.qty - soi.delivered_qty) as pending_qty,
			soi.rate,
			soi.amount,
			so.project,
			so.territory,
			so.company
		FROM
			`tabSales Order` so
		JOIN
			`tabSales Order Item` soi
		ON
			soi.parent = so.name
		LEFT JOIN
			`tabItem` i
		ON
			i.name = soi.item_code
		WHERE
			so.docstatus = 1
			{conditions}
		ORDER BY
			so.transaction_date DESC
		""",
		filters,
		as_dict=1,
	)

	return data
