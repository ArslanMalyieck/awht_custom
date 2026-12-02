(() => {
const GET_SALES_ORDER_ITEMS = "awht_custom.operations.stock_entry.get_sales_order_items";
const GET_LAST_TRANSFER_RATE = "awht_custom.operations.stock_entry.get_last_transfer_rate";

frappe.ui.form.on("Stock Entry", {
    refresh(frm) {
        add_sales_order_button(frm);
    },
});

frappe.ui.form.on("Stock Entry Detail", {
    item_code(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        if (frm.doc.stock_entry_type !== "Material Transfer") return;
        if (!row.item_code || !frm.doc.from_warehouse || !frm.doc.to_warehouse) return;

        frappe.call({
            method: GET_LAST_TRANSFER_RATE,
            args: {
                item_code: row.item_code,
                from_warehouse: frm.doc.from_warehouse,
                to_warehouse: frm.doc.to_warehouse,
            },
            callback(r) {
                if (r.message) {
                    frappe.model.set_value(cdt, cdn, "old_price", r.message);
                }
            },
        });
    },
});

function add_sales_order_button(frm) {
    if (frm.doc.docstatus !== 0) return;
    if (frm.custom_buttons && frm.custom_buttons[__("Sales Order")]) return;

    frm.add_custom_button(
        __("Sales Order"),
        function () {
            new frappe.ui.form.MultiSelectDialog({
                doctype: "Sales Order",
                target: frm,
                setters: {
                    customer: "",
                },
                date_field: "transaction_date",
                get_query() {
                    return {
                        filters: {
                            docstatus: 1,
                            status: ["not in", ["Closed", "Completed", "Cancelled"]],
                        },
                    };
                },
                action(selections) {
                    frappe.call({
                        method: GET_SALES_ORDER_ITEMS,
                        args: { sales_orders: selections },
                        callback(r) {
                            if (!r.message) return;
                            for (const item of r.message) {
                                const row = frm.add_child("items");
                                row.item_code = item.item_code;
                                row.item_name = item.item_name;
                                row.qty = item.qty;
                                row.uom = item.uom;
                                row.stock_uom = item.stock_uom;
                                row.salesman_price = item.salesman_price;
                                row.conversion_factor = item.conversion_factor || 1;
                                row.transfer_qty = flt(item.qty) * flt(item.conversion_factor || 1);
                                row.s_warehouse = item.warehouse || frm.doc.from_warehouse;
                            }
                            frm.refresh_field("items");
                        },
                    });
                    this.dialog.hide();
                },
            });
        },
        __("Get Items From")
    );
}
})();
