from urllib.parse import urlencode

import frappe
from frappe.utils import cint

from theme1.order_confirmation import get_receipt_order


def get_context(context):
    context.no_cache = 1
    context.show_sidebar = False

    order_name = frappe.form_dict.get("name")
    token = frappe.form_dict.get("token") or ""
    context.doc = get_receipt_order(order_name, token)
    if hasattr(context.doc, "set_indicator"):
        context.doc.set_indicator()

    context.title = f"Order {context.doc.name}"
    context.auto_print = cint(frappe.form_dict.get("print"))
    context.can_use_erpnext_print = frappe.session.user != "Guest" and frappe.has_permission(
        "Sales Order", "print", doc=context.doc
    )

    query = urlencode({"name": context.doc.name, "doctype": "Sales Order", "token": token})
    context.order_url = f"/order?{query}"
    context.print_receipt_url = f"{context.order_url}&print=1"
    context.erpnext_print_url = (
        f"/printview?{urlencode({'doctype': 'Sales Order', 'name': context.doc.name, 'format': 'Standard', 'no_letterhead': 0})}"
    )
