from urllib.parse import urlencode

import frappe

from theme1.order_confirmation import get_receipt_order


def get_context(context):
    context.no_cache = 1
    context.show_sidebar = False

    order_name = frappe.form_dict.get("name")
    token = frappe.form_dict.get("token") or ""
    context.doc = get_receipt_order(order_name, token)
    context.title = "Order confirmed"

    receipt_query = urlencode(
        {"name": context.doc.name, "doctype": "Sales Order", "token": token}
    )
    context.order_url = f"/order?{receipt_query}"
    context.print_receipt_url = f"{context.order_url}&print=1"
