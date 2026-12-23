import frappe
from webshop.webshop.doctype.website_item.website_item import make_website_item

def onload(doc, method=None):
    """Tell the form if a Website Item already exists — prevents duplicate publish calls."""
    doc.set_onload(
        "website_item_exists",
        frappe.db.exists("Website Item", {"item_code": doc.item_code})
    )


def validate(doc, method=None):
    pass
    # if doc.shop_on_whatsapp:
    #     if not doc.whatsapp_product_url:
    #         frappe.throw(
    #             frappe._("WhatsApp Product URL is required when 'Shop on WhatsApp' is enabled."),
    #             title=frappe._("Missing URL")
    #         )
    #     if not doc.whatsapp_product_url.startswith(("http://", "https://")):
    #         frappe.throw(
    #             frappe._("WhatsApp Product URL must be a valid URL starting with http:// or https://"),
    #             title=frappe._("Invalid URL")
    #         )

def after_bulk_item_update(doc, method=None):
    """
    Auto-publish Website Item when 'Publish in Website' is checked on Item save.
    """
    if not doc.publish_in_website:
        return

    # Already has a Website Item — skip
    if frappe.db.exists("Website Item", {"item_code": doc.item_code}):
        return

    try:
        result = make_website_item(doc.as_dict(), save=True)
        frappe.msgprint(
            msg=frappe._("Website Item <b>{0}</b> created successfully.").format(result[1]),
            title=frappe._("Published"),
            indicator="green",
            alert=True  # Shows as a toast, not a blocking popup
        )
    except Exception as e:
        frappe.log_error(
            title="Auto Publish Website Item Failed",
            message=frappe.get_traceback()
        )
        frappe.msgprint(
            msg=frappe._("Failed to publish Website Item: {0}").format(str(e)),
            title=frappe._("Publish Failed"),
            indicator="red"
        )

def after_save(doc, method=None):
    """
    Auto-publish Website Item when 'Publish in Website' is checked on Item save.
    """ 
    if not doc.publish_in_website:
        return

    # Already has a Website Item — skip
    if frappe.db.exists("Website Item", {"item_code": doc.item_code}):
        return

    try:
        result = make_website_item(doc.as_dict(), save=True)
        frappe.msgprint(
            msg=frappe._("Website Item <b>{0}</b> created successfully.").format(result[1]),
            title=frappe._("Published"),
            indicator="green",
            alert=True  # Shows as a toast, not a blocking popup
        )
    except Exception as e:
        frappe.log_error(
            title="Auto Publish Website Item Failed",
            message=frappe.get_traceback()
        )
        frappe.msgprint(
            msg=frappe._("Failed to publish Website Item: {0}").format(str(e)),
            title=frappe._("Publish Failed"),
            indicator="red"
        )