# theme1/www/orders.py
import frappe
from frappe import _

def get_context(context):
    # Read per_page from Webshop Settings
    try:
        webshop_settings = frappe.get_single("Webshop Settings")
        per_page = frappe.utils.cint(webshop_settings.get("products_per_page")) or 10
    except Exception:
        per_page = 10

    page = frappe.utils.cint(frappe.form_dict.get("page") or 1)
    if page < 1:
        page = 1

    customer = frappe.db.get_value("Customer", {"name": frappe.session.user}, "name") \
               or frappe.db.get_value("Customer", {"email_id": frappe.session.user}, "name")

    if not customer:
        frappe.throw(_("No customer account found for this user."), frappe.PermissionError)

    # Total count for pagination
    total_items = frappe.db.count("Sales Order", {
        "customer": customer,
        "docstatus": 1
    })

    total_pages = max(1, -(-total_items // per_page))  # ceiling division
    page        = min(page, total_pages)
    start       = (page - 1) * per_page

    orders = frappe.get_all(
        "Sales Order",
        filters={"customer": customer, "docstatus": 1},
        fields=[
            "name", "transaction_date", "grand_total",
            "currency", "status", "delivery_status", "billing_status"
        ],
        order_by="transaction_date desc",
        limit_start=start,
        limit_page_length=per_page
    )

    context.orders        = orders
    context.current_page  = page
    context.total_pages   = total_pages
    context.per_page      = per_page
    context.total_items   = total_items
    context.has_prev      = page > 1
    context.has_next      = page < total_pages
    context.prev_page     = page - 1
    context.next_page     = page + 1