(() => {
const GET_QUOTATION_ITEMS = "awht_custom.operations.stock_entry.get_quotation_items";
const GET_LAST_TRANSFER_RATE = "awht_custom.operations.stock_entry.get_last_transfer_rate";

frappe.ui.form.on("Material Request", {
    refresh(frm) {
        add_quotation_button(frm);
    },
});

frappe.ui.form.on("Material Request Item", {
    item_code(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        if (frm.doc.material_request_type !== "Material Transfer") return;
        if (!row.item_code || !frm.doc.set_from_warehouse || !frm.doc.set_warehouse) return;

        frappe.call({
            method: GET_LAST_TRANSFER_RATE,
            args: {
                item_code: row.item_code,
                from_warehouse: frm.doc.set_from_warehouse,
                to_warehouse: frm.doc.set_warehouse,
            },
            callback(r) {
                if (r.message) {
                    frappe.model.set_value(cdt, cdn, "old_price", r.message);
                }
            },
        });
    },
});

function add_quotation_button(frm) {
    if (frm.doc.docstatus !== 0) return;
    if (frm.custom_buttons && frm.custom_buttons[__("Quotation")]) return;

    frm.add_custom_button(
        __("Quotation"),
        function () {
            new frappe.ui.form.MultiSelectDialog({
                doctype: "Quotation",
                target: frm,
                setters: {
                    quotation_to: "Customer",
                },
                date_field: "transaction_date",
                get_query() {
                    return {
                        filters: {
                            docstatus: 1,
                        },
                    };
                },
                action(selections) {
                    frappe.call({
                        method: GET_QUOTATION_ITEMS,
                        args: { quotations: selections },
                        callback(r) {
                            if (!r.message) return;
                            for (const item of r.message) {
                                const row = frm.add_child("items");
                                row.item_code = item.item_code;
                                row.qty = item.qty;
                                row.uom = item.uom;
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
