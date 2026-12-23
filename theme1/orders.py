import frappe


def update_orders_context(context):
    """Use the storefront account layout for the customer Sales Order list only."""
    path = (getattr(frappe.local, "path", None) or context.get("path") or "").strip("/")

    if path != "orders" or context.get("doctype") != "Sales Order":
        return None

    return {
        "template": "theme1/templates/pages/orders.html",
        "show_sidebar": False,
        "no_breadcrumbs": True,
        "title": "My Orders",
    }
