import json

import frappe
from frappe.model.mapper import get_mapped_doc
from frappe.utils import flt


def update_salesman_price(doc, method=None):
    total = 0
    for row in doc.get("items") or []:
        total += flt(row.get("salesman_price")) * flt(row.get("qty"))
    doc.custom_total_salesman_amount = total


@frappe.whitelist()
def get_last_transfer_rate(item_code, from_warehouse, to_warehouse):
    frappe.has_permission("Stock Entry", "read", throw=True)
    rate = frappe.db.sql(
        """
        SELECT sed.salesman_price
        FROM `tabStock Entry Detail` sed
        INNER JOIN `tabStock Entry` se ON se.name = sed.parent
        WHERE sed.item_code = %s
          AND se.from_warehouse = %s
          AND se.to_warehouse = %s
          AND se.stock_entry_type = 'Material Transfer'
          AND se.docstatus = 1
        ORDER BY se.posting_date DESC, se.posting_time DESC
        LIMIT 1
        """,
        (item_code, from_warehouse, to_warehouse),
        as_dict=True,
    )
    return rate[0].salesman_price if rate else 0


@frappe.whitelist()
def make_stock_entry_from_quotation(source_name, target_doc=None):
    frappe.has_permission("Quotation", "read", throw=True)
    frappe.has_permission("Stock Entry", "create", throw=True)

    def update_item(source, target, source_parent):
        target.item_code = source.item_code
        target.item_name = source.item_name
        target.description = source.description
        target.qty = source.qty
        target.uom = source.uom
        target.stock_uom = source.uom
        target.conversion_factor = 1

    return get_mapped_doc(
        "Quotation",
        source_name,
        {
            "Quotation": {"doctype": "Stock Entry", "validation": {"docstatus": ["=", 1]}},
            "Quotation Item": {
                "doctype": "Stock Entry Detail",
                "field_map": {"warehouse": "s_warehouse"},
                "postprocess": update_item,
            },
        },
        target_doc,
    )


@frappe.whitelist()
def get_quotation_items(quotations):
    frappe.has_permission("Quotation", "read", throw=True)
    if isinstance(quotations, str):
        quotations = json.loads(quotations)
    return frappe.get_all(
        "Quotation Item",
        filters={"parent": ["in", quotations]},
        fields=["parent", "item_code", "item_name", "qty", "uom", "rate"],
    )


@frappe.whitelist()
def get_sales_order_items(sales_orders):
    frappe.has_permission("Sales Order", "read", throw=True)
    if isinstance(sales_orders, str):
        sales_orders = json.loads(sales_orders)
    return frappe.get_all(
        "Sales Order Item",
        filters={"parent": ["in", sales_orders]},
        fields=[
            "parent", "item_code", "item_name", "qty", "uom", "stock_uom",
            "conversion_factor", "warehouse", "salesman_price", "rate",
        ],
    )
