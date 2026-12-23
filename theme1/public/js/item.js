frappe.ui.form.on('Item', {

    refresh(frm) {
        toggle_whatsapp_url(frm);
    },

    shop_on_whatsapp(frm) {
        toggle_whatsapp_url(frm);

        if (!frm.doc.shop_on_whatsapp) {
            frm.set_value("whatsapp_product_url", "");
        }
    },

    publish_in_website(frm) {
        if (!frm.doc.publish_in_website && frm.doc.website_item_name) {
            frappe.msgprint({
                message: __("Unchecking this will not delete the existing Website Item. Disable it manually from the Website Item form."),
                title: __("Note"),
                indicator: "orange"
            });
        }
    },

    after_save(frm) {
        toggle_whatsapp_url(frm);

        // After savedocs completes — auto publish Website Item
        if (frm.doc.publish_in_website) {
            const already_published = frm.doc.__onload?.website_item_exists;

            if (!already_published) {
                frappe.call({
                    method: "webshop.webshop.doctype.website_item.website_item.make_website_item",
                    args: {
                        doc: frm.doc,
                    },
                    freeze: true,
                    freeze_message: __("Publishing Item ..."),
                    callback(result) {
                        if (result.message) {
                            frappe.msgprint({
                                message: __("Website Item {0} has been created.", [
                                    repl('<a href="/app/website-item/%(item_encoded)s" class="strong">%(item)s</a>', {
                                        item_encoded: encodeURIComponent(result.message[0]),
                                        item: result.message[1]
                                    })
                                ]),
                                title: __("Published"),
                                indicator: "green"
                            });
                            frm.reload_doc();
                        }
                    },
                    error(err) {
                        // Already published — silently reload
                        if (err.exc_type === "AlreadyPublished") {
                            frm.reload_doc();
                        }
                    }
                });
            }
        }
    }

});

function toggle_whatsapp_url(frm) {
    frm.toggle_display("whatsapp_product_url", frm.doc.shop_on_whatsapp == 1);
    frm.toggle_reqd("whatsapp_product_url", frm.doc.shop_on_whatsapp == 1);
}