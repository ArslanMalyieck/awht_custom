import frappe
from frappe.utils import flt


@frappe.whitelist()
def get_or_create_customer_price_list(customer):
    frappe.has_permission("Customer", "write", throw=True)
    frappe.has_permission("Price List", "create", throw=True)
    customer_doc = frappe.get_doc("Customer", customer)
    if customer_doc.default_price_list:
        return customer_doc.default_price_list
    price_list = frappe.new_doc("Price List")
    price_list.price_list_name = f"PL-{customer}"
    price_list.selling = 1
    price_list.enabled = 1
    price_list.save(ignore_permissions=True)
    customer_doc.default_price_list = price_list.name
    customer_doc.save(ignore_permissions=True)
    return price_list.name


@frappe.whitelist()
def recreate_item_price(item_code, price_list, rate, uom=None):
    frappe.has_permission("Item", "read", throw=True)
    frappe.has_permission("Item Price", "create", throw=True)
    frappe.has_permission("Item Price", "delete", throw=True)
    filters = {"item_code": item_code, "price_list": price_list}
    if uom:
        filters["uom"] = uom
    for name in frappe.get_all("Item Price", filters=filters, pluck="name"):
        frappe.delete_doc("Item Price", name, force=1)
    item_price = frappe.new_doc("Item Price")
    item_price.item_code = item_code
    item_price.price_list = price_list
    item_price.price_list_rate = rate
    item_price.uom = uom
    item_price.selling = 1
    item_price.save(ignore_permissions=True)
    return item_price.name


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
