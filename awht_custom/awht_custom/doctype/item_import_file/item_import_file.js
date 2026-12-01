// Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("Item Import File", {
	 refresh: function(frm) {
        // add a button to queue the import
        if (frm.doc.file && frm.doc.status !== 'Processing' && frm.doc.status !== 'Queued') {
            frm.add_custom_button(__('Start Import (Background)'), function() {
                frappe.call({
                    method: "awht_custom.awht_custom.doctype.item_import_file.item_import_file.enqueue_import",
                    args: { docname: frm.doc.name },
                    freeze: true,
                    callback: function(r) {
                        if (!r.exc) {
                            frappe.msgprint(__('Import queued. Check progress below.'));
                            frm.reload_doc();
                        }
                    }
                });
            }, __("Actions"));
        }

        // show error file link if exists
        if (frm.doc.error_file) {
            frm.set_value("error_file", frm.doc.error_file);
        }
    }
});

// subscribe to realtime channel (on the page)
frappe.realtime.on('item_import_progress', function(data) {
    // Only update when docname matches
    var dn = data.docname;
    // find open form frame and update if matches
    if (cur_frm && cur_frm.docname === dn) {
        var msg = data.message || "";
        var perc = data.progress || 0;
        cur_frm.dashboard.add_progress(__('Import progress'), perc);
        cur_frm.page.set_title(`${cur_frm.docname} — ${perc}%`);
        cur_frm.set_value('log', msg);
    }
});
