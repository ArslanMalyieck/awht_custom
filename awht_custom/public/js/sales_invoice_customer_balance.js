(() => {
const OUTSTANDING_METHOD = "awht_custom.operations.sales_invoice.get_customer_outstanding";
const PRICE_LIST_METHOD = "awht_custom.operations.sales_invoice.get_or_create_customer_price_list";
const RECREATE_PRICE_METHOD = "awht_custom.operations.sales_invoice.recreate_item_price";

frappe.ui.form.on("Sales Invoice", {
    onload(frm) {
        refresh_customer_outstanding(frm);
    },

    custom_branch(frm) {
        refresh_customer_outstanding(frm);
    },

    customer(frm) {
        apply_customer_price_list(frm);
        refresh_customer_outstanding(frm);
    },
});

frappe.ui.form.on("Sales Invoice Item", {
    rate(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        if (!row.item_code || !frm.doc.selling_price_list) return;
        frappe.call({
            method: RECREATE_PRICE_METHOD,
            args: {
                item_code: row.item_code,
                price_list: frm.doc.selling_price_list,
                rate: row.rate,
                uom: row.uom,
            },
        });
    },
});

function refresh_customer_outstanding(frm) {
    if (!frm.doc.customer || !frm.doc.company) {
        frm.set_value("custom_outstanding", 0);
        return;
    }

    const customer = frm.doc.customer;
    const branch = frm.doc.custom_branch;
    frappe.call({
        method: OUTSTANDING_METHOD,
        args: {
            customer,
            company: frm.doc.company,
            branch,
        },
        callback(r) {
            if (frm.doc.customer !== customer || frm.doc.custom_branch !== branch) return;
            if (!r.exc && r.message !== undefined) {
                frm.set_value("custom_outstanding", r.message);
            }
        },
    });
}

function apply_customer_price_list(frm) {
    if (!frm.doc.customer) return;

    frappe.call({
        method: PRICE_LIST_METHOD,
        args: { customer: frm.doc.customer },
        callback(r) {
            if (!r.message) return;
            frm.set_value("selling_price_list", r.message);
            frm.set_query("selling_price_list", () => ({
                filters: { name: r.message },
            }));
        },
    });
}
})();
