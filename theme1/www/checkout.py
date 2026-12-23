no_cache = 1
import frappe
from theme1.cart import get_cart, get_session_key

def get_context(context):
    context.body_class = "checkout-page"

    try:
        cart_data = get_cart()

        items = cart_data.get("items", [])
        total = cart_data.get("total", 0)

        context.update({
            "cart_items": items,
            "cart_name": cart_data.get("cart"),
            "session_key": get_session_key(),
            "total": total,
            "grand_total": total,
            "formatted_total": frappe.utils.fmt_money(total),
            "formatted_grand_total": frappe.utils.fmt_money(total),
            "has_items": len(items) > 0,
            "item_count": sum(i.get("qty", 0) for i in items),
            "customer_email": "" if frappe.session.user == "Guest" else frappe.session.user,
        })

    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Cart Page Error")
        context.update({
            "cart_items": [],
            "cart_name": None,
            "session_key": None,
            "total": 0,
            "grand_total": 0,
            "formatted_grand_total": frappe.utils.fmt_money(0),
            "has_items": False,
            "item_count": 0,
            "customer_email": "" if frappe.session.user == "Guest" else frappe.session.user,
        })
