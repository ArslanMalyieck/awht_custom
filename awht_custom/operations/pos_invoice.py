import frappe
from frappe import _
from frappe.utils import flt
from erpnext.accounts.doctype.pos_invoice.pos_invoice import (
    POSInvoice,
    ProductBundleStockValidationError,
    get_product_bundle_stock_availability,
    get_stock_availability,
)


class AWHT_POSInvoice(POSInvoice):
    def validate_stock_availablility(self):
        if self.is_return:
            return
        if self.docstatus.is_draft() and not frappe.db.get_value(
            "POS Profile", self.pos_profile, "validate_stock_on_save"
        ):
            return

        for row in self.get("items"):
            if not row.serial_and_batch_bundle:
                if frappe.db.exists("Product Bundle", row.item_code):
                    availability, is_stock_item, is_negative_stock_allowed = (
                        get_product_bundle_stock_availability(
                            row.item_code, row.warehouse, row.stock_qty
                        )
                    )
                else:
                    availability, is_stock_item, is_negative_stock_allowed = get_stock_availability(
                        row.item_code, row.warehouse
                    )

                if is_negative_stock_allowed:
                    continue

                if isinstance(availability, list):
                    error_messages = []
                    for item in availability:
                        if flt(item["available"]) < flt(item["required"]):
                            error_messages.append(
                                _("<li>Packed Item {0}: Required {1}, Available {2}</li>").format(
                                    frappe.bold(item["item_code"]),
                                    frappe.bold(flt(item["required"], 2)),
                                    frappe.bold(flt(item["available"], 2)),
                                )
                            )
                    if error_messages:
                        frappe.throw(
                            _(
                                "<b>Row #{0}:</b> Bundle {1} in warehouse {2} has insufficient packed items:<br>"
                                "<div style='margin-top: 15px;'><ul style='line-height: 0.8;'>{3}</ul></div>"
                            ).format(
                                row.idx,
                                frappe.bold(row.item_code),
                                frappe.bold(row.warehouse),
                                "<br>".join(error_messages),
                            ),
                            title=_("Insufficient Stock for Product Bundle Items"),
                            exc=ProductBundleStockValidationError,
                        )
                else:
                    item_code, warehouse = frappe.bold(row.item_code), frappe.bold(row.warehouse)
                    if is_stock_item and flt(availability) <= 0:
                        frappe.msgprint(
                            _("Row #{0}: Item {1} has no stock in warehouse {2}.").format(
                                row.idx, item_code, warehouse
                            ),
                            title=_("Item Out of Stock"),
                            indicator="red",
                        )
                    elif is_stock_item and flt(availability) < flt(row.stock_qty):
                        frappe.throw(
                            _("Row #{0}: Item {1} in warehouse {2}: Available {3}, Needed {4}.").format(
                                row.idx,
                                item_code,
                                warehouse,
                                frappe.bold(flt(availability, 2)),
                                frappe.bold(flt(row.stock_qty, 2)),
                            ),
                            title=_("Insufficient Stock"),
                        )
