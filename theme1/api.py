import frappe


@frappe.whitelist(allow_guest=True)
def get_wishlist_count():
    """Return the signed-in user's current wishlist count."""
    if frappe.session.user == "Guest":
        return {"items": 0}

    return {
        "items": frappe.db.count(
            "Wishlist Item",
            filters={"parent": frappe.session.user},
        )
    }
