
import frappe
from frappe import _

def get_context(context):
    if frappe.session.user == "Guest":
        frappe.local.response["type"] = "redirect"
        frappe.local.response["location"] = "/login"
        return

    # User Profile Info
    context.user = frappe.get_doc("User", frappe.session.user)
    
    # Recent Orders (Sales Orders)
    context.orders = frappe.get_list("Sales Order",
        filters={"customer_name": frappe.session.user, "docstatus": 1},
        fields=["name", "transaction_date", "grand_total", "status", "currency"],
        order_by="transaction_date desc",
        limit=5
    )

    # Saved Addresses (Address linked to User or Customer)
    # This is a bit complex in standard Frappe, simplifying to show count or link
    context.address_count = frappe.db.count("Address", filters={"email_id": frappe.session.user})

    return context
