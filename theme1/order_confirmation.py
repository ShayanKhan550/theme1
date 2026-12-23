import hmac

import frappe
from frappe import _


RECEIPT_TOKEN_TTL = 60 * 60 * 24


def _receipt_cache_key(token):
    return f"webshop-order-receipt:{token}"


def create_receipt_token(order_name):
    token = frappe.generate_hash(length=32)
    frappe.cache.set_value(
        _receipt_cache_key(token),
        order_name,
        expires_in_sec=RECEIPT_TOKEN_TTL,
    )
    return token


def _token_allows_order(order_name, token):
    if not token:
        return False

    cached_order = frappe.cache.get_value(_receipt_cache_key(token))
    if isinstance(cached_order, bytes):
        cached_order = cached_order.decode()
    return bool(cached_order and hmac.compare_digest(str(cached_order), str(order_name)))


def get_receipt_order(order_name, token=None):
    if not order_name or not frappe.db.exists("Sales Order", order_name):
        frappe.throw(_("Order not found."), frappe.DoesNotExistError)

    order = frappe.get_doc("Sales Order", order_name)
    permitted = frappe.session.user != "Guest" and frappe.has_permission(
        "Sales Order",
        "read",
        doc=order,
    )
    if not permitted and not _token_allows_order(order.name, token):
        frappe.throw(_("You are not permitted to view this order."), frappe.PermissionError)

    _attach_website_item_details(order)
    return order


def _attach_website_item_details(order):
    item_codes = [item.item_code for item in order.items]
    variant_templates = {
        row.name: row.variant_of
        for row in frappe.get_all(
            "Item",
            filters={"name": ["in", item_codes]},
            fields=["name", "variant_of"],
        )
        if row.variant_of
    }
    website_codes = list(dict.fromkeys(item_codes + list(variant_templates.values())))
    website_items = frappe.get_all(
        "Website Item",
        filters={"item_code": ["in", website_codes], "published": 1},
        fields=["item_code", "route", "website_image"],
    )
    website_item_map = {row.item_code: row for row in website_items}

    for item in order.items:
        website_item = website_item_map.get(item.item_code)
        if not website_item and item.item_code in variant_templates:
            website_item = website_item_map.get(variant_templates[item.item_code])
        item.web_route = website_item.route if website_item else ""
        item.web_image = website_item.website_image if website_item else (item.image or "")
