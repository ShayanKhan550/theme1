# Copyright (c) 2024, Your Company and Contributors
# License: GNU General Public License v3. See license.txt
#
# Override of webshop.webshop.shopping_cart.cart
# Place this file at: theme1/theme1/shopping_cart/cart.py
#
# Then register the override in theme1/hooks.py:
#
#   override_whitelisted_methods = {
#       "webshop.webshop.shopping_cart.cart.get_cart_quotation":     "theme1.theme1.shopping_cart.cart.get_cart_quotation",
#       "webshop.webshop.shopping_cart.cart.update_cart":            "theme1.theme1.shopping_cart.cart.update_cart",
#       "webshop.webshop.shopping_cart.cart.place_order":            "theme1.theme1.shopping_cart.cart.place_order",
#       "webshop.webshop.shopping_cart.cart.update_cart_address":    "theme1.theme1.shopping_cart.cart.update_cart_address",
#       "webshop.webshop.shopping_cart.cart.get_shipping_addresses":  "theme1.theme1.shopping_cart.cart.get_shipping_addresses",
#       "webshop.webshop.shopping_cart.cart.get_billing_addresses":   "theme1.theme1.shopping_cart.cart.get_billing_addresses",
#       "webshop.webshop.shopping_cart.cart.apply_coupon_code":      "theme1.theme1.shopping_cart.cart.apply_coupon_code",
#       "webshop.webshop.shopping_cart.cart.remove_coupon_code":     "theme1.theme1.shopping_cart.cart.remove_coupon_code",
#       "webshop.webshop.shopping_cart.cart.apply_shipping_rule":    "theme1.theme1.shopping_cart.cart.apply_shipping_rule",
#       "webshop.webshop.shopping_cart.cart.request_for_quotation":  "theme1.theme1.shopping_cart.cart.request_for_quotation",
#   }

import types

import frappe
import frappe.defaults
from frappe import _, throw
from frappe.contacts.doctype.address.address import get_address_display
from frappe.contacts.doctype.contact.contact import get_contact_name
from frappe.utils import cint, cstr, flt, get_fullname
from frappe.utils.nestedset import get_root_of

from webshop.webshop.doctype.webshop_settings.webshop_settings import (
    get_shopping_cart_settings,
)
from webshop.webshop.utils.product import get_web_item_qty_in_stock

# Re-export helpers that are not overridden so other code can still import from here
from webshop.webshop.shopping_cart.cart import (
    WebsitePriceListMissingError,
    guess_territory,
    get_address_territory,
    get_debtors_account,
    show_terms,
    get_shipping_rules,
    get_applicable_shipping_rules,
)

import uuid


COOKIE_NAME = "guest_cart_id"


# ─────────────────────────────────────────────
# MAIN ENTRY
# ─────────────────────────────────────────────

def get_cart_key():
    """
    Returns a stable unique key for cart.
    Logged-in users → user id
    Guest users → persistent UUID stored in cookie
    """
    if frappe.session.user != "Guest":
        return f"user::{frappe.session.user}-{_get_or_create_guest_id()}"

    return f"guest::{_get_or_create_guest_id()}"


# ─────────────────────────────────────────────
# GUEST HANDLING
# ─────────────────────────────────────────────

def _get_or_create_guest_id():
    request = frappe.local.request
    cookie_manager = frappe.local.cookie_manager

    # 1️⃣ Check existing cookie
    guest_id = request.cookies.get(COOKIE_NAME)

    if guest_id:
        return guest_id

    # 2️⃣ Generate new UUID
    guest_id = str(uuid.uuid4())

    # 3️⃣ Set cookie properly (works in website context)
    cookie_manager.set_cookie(
        COOKIE_NAME,
        guest_id,
        max_age=60 * 60 * 24 * 30  # 30 days
    )

    return guest_id
# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────
def _is_guest():
    return frappe.session.user in ("Guest", None, "")
# ---------------------------------------------------------------------------
# Core: _get_session_key + _get_cart  (replaces _get_cart_quotation)
# ---------------------------------------------------------------------------

def get_session_key():
    """
    Return a stable key to identify this browser session for cart lookups.

    - Logged-in users  : their email (frappe.session.user)
    - Guests           : a UUID stored in the 'guest_cart_key' browser cookie.
                         frappe.session.sid always returns the static string
                         "Guest" for unauthenticated requests, so it cannot be
                         used to distinguish between different guest browsers.
    """

    return get_cart_key() 



def _empty_cart_response():
    """
    Safe fallback shape returned when the cart cannot be loaded.
    Uses SimpleNamespace so that .items in Jinja templates is always our
    list — never the built-in dict.items() method that frappe._dict exposes.
    """
    return types.SimpleNamespace(
        name=None,
        items=[],
        total=0,
        grand_total=0,
        total_qty=0,
        coupon_code=None,
        shipping_rule=None,
        billing_address=None,
        shipping_address=None,
        billing_address_display=None,
        shipping_address_display=None,
        status="Open",
    )


class _CartItem:
    """
    Lightweight cart item object that mimics the Frappe Document API
    expected by webshop cart templates.

    Specifically implements get_formatted() which templates call as:
        {{ d.get_formatted('qty') }}
        {{ d.get_formatted('rate') }}
        {{ d.get_formatted('amount') }}

    Plain dicts, frappe._dict, and SimpleNamespace do NOT have this method,
    which causes 'NoneType object is not callable' in the Jinja sandbox.
    """

    # Fields that should be rendered as formatted currency strings
    _CURRENCY_FIELDS = {"rate", "amount", "discount_amount", "price_list_rate"}

    def __init__(self, data):
        self.__dict__.update(data)

    def get(self, key, default=None):
        return self.__dict__.get(key, default)

    def get_formatted(self, fieldname, currency=None):
        """
        Mimic Document.get_formatted() for numeric cart item fields.
          - Currency fields  → frappe.utils.fmt_money() formatted string
          - All other fields → plain numeric value (e.g. qty returns 3.0)
        """
        value = self.__dict__.get(fieldname, 0)
        try:
            if fieldname in self._CURRENCY_FIELDS:
                if not currency:
                    currency = frappe.defaults.get_defaults().get("currency", "")
                return frappe.utils.fmt_money(value, currency=currency)
            return flt(value)
        except Exception:
            return value


# ---------------------------------------------------------------------------
# Core: get_party  (guest-aware)
# ---------------------------------------------------------------------------

def get_party(user=None):
    """
    Return the Customer / Lead doc for *user*.
    For guests, return a lightweight stub so the rest of the cart logic
    keeps working without a real database party.
    """
    try:
        if not user:
            user = frappe.session.user

        if user == "Guest":
            return frappe._dict(
                {
                    "doctype": "Customer",
                    "name": "__guest__",
                    "customer_name": "Guest",
                    "customer_group": get_shopping_cart_settings().default_customer_group
                    or "All Customer Groups",
                    "territory": get_root_of("Territory"),
                }
            )

        # --- logged-in user ---
        contact_name = get_contact_name(user)
        party = None

        if contact_name:
            contact = frappe.get_doc("Contact", contact_name)
            if contact.links:
                party_doctype = contact.links[0].link_doctype
                party = contact.links[0].link_name

        cart_settings = frappe.get_cached_doc("Webshop Settings")
        debtors_account = ""

        if cart_settings.enable_checkout:
            debtors_account = get_debtors_account(cart_settings)

        if party:
            doc = frappe.get_doc(party_doctype, party)
            if doc.doctype in ["Customer", "Supplier"]:
                if not frappe.db.exists("Portal User", {"parent": doc.name, "user": user}):
                    try:
                        doc.append("portal_users", {"user": user})
                        doc.flags.ignore_permissions = True
                        doc.flags.ignore_mandatory = True
                        doc.save()
                    except Exception:
                        # Non-critical: portal user link failure should not block cart
                        frappe.log_error(frappe.get_traceback(), "get_party: Failed to append portal user")
            return doc

        elif not frappe.db.exists("Portal User", {"user": user}):
            if not cart_settings.enabled:
                frappe.local.flags.redirect_location = "/contact"
                raise frappe.Redirect

            customer = frappe.new_doc("Customer")
            fullname = get_fullname(user)
            customer.update(
                {
                    "customer_name": fullname,
                    "customer_type": "Individual",
                    "customer_group": get_shopping_cart_settings().default_customer_group,
                    "territory": get_root_of("Territory"),
                }
            )
            customer.append("portal_users", {"user": user})

            if debtors_account:
                customer.update(
                    {
                        "accounts": [
                            {"company": cart_settings.company, "account": debtors_account}
                        ]
                    }
                )

            customer.flags.ignore_mandatory = True
            customer.insert(ignore_permissions=True)

            contact = frappe.new_doc("Contact")
            contact.update(
                {
                    "first_name": fullname,
                    "email_ids": [{"email_id": user, "is_primary": 1}],
                }
            )
            contact.append("links", dict(link_doctype="Customer", link_name=customer.name))
            contact.flags.ignore_mandatory = True
            contact.insert(ignore_permissions=True)

            return customer

        else:
            customer = frappe.db.get_value("Portal User", {"user": user}, ["parent"])
            if frappe.db.exists("Customer", customer):
                return frappe.get_doc("Customer", customer)

    except frappe.Redirect:
        raise
    except Exception:
        frappe.log_error(frappe.get_traceback(), "get_party: Unexpected error")
        raise


# ---------------------------------------------------------------------------
# Core: _get_cart  (replaces _get_cart_quotation)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Core: _get_session_key + _get_cart  (replaces _get_cart_quotation)
# ---------------------------------------------------------------------------

def _get_cart():
    """
    Find an open cart for this session_key or create a new one.
    """
    
    session_key = get_session_key()
    existing = frappe.db.get_value(
        "Webshop Cart",
        {"session_key": session_key, "status": "Open"},
        "name"
    )
    # frappe.log_error(
    #         session_key,
    #         "Webshop Place Order existing session_key"
    #     ) 
    if existing:
        return frappe.get_doc("Webshop Cart", existing)

    cart = frappe.get_doc({
        "doctype": "Webshop Cart",
        "session_key": session_key,
        "status": "Open"
    })

    # 3️⃣ Update cart
    cart.user = frappe.session.user
    cart.customer = frappe.session.user 
    cart.customer_name = frappe.session.user  
    cart.save(ignore_permissions=True)
    return cart

def _get_carts():
    """
    Return the open Webshop Cart for the current user or guest session.
    Guest carts are tracked by session_key; logged-in carts by user field.
    """
    try:
        session_key = get_session_key()
        user = frappe.session.user

        if _is_guest():
            try:
                carts = frappe.get_all(
                    "Webshop Cart",
                    filters={"session_key": session_key, "status": "Open"},
                    order_by="modified desc",
                    limit=1,
                )
                if carts:
                    return frappe.get_doc("Webshop Cart", carts[0].name)
            except Exception:
                frappe.log_error(frappe.get_traceback(), "_get_cart: Failed to fetch guest cart")

            # No existing cart — create one
            try:
                cart = frappe.new_doc("Webshop Cart")
                cart.session_key = session_key
                cart.status = "Open"
                cart.flags.ignore_permissions = True
                cart.flags.ignore_mandatory = True
                cart.insert(ignore_permissions=True)
                frappe.db.commit()
                return cart
            except Exception:
                frappe.log_error(frappe.get_traceback(), "_get_cart: Failed to create guest cart")
                raise

        # --- logged-in user ---
        try:
            carts = frappe.get_all(
                "Webshop Cart",
                filters={"session_key": user, "status": "Open"},
                order_by="modified desc",
                limit=1,
            )
            if carts:
                return frappe.get_doc("Webshop Cart", carts[0].name)
        except Exception:
            frappe.log_error(frappe.get_traceback(), "_get_cart: Failed to fetch user cart")

        # No existing cart — create one
        try:
            cart = frappe.new_doc("Webshop Cart")
            cart.user = user
            cart.session_key = session_key
            cart.status = "Open"
            cart.flags.ignore_permissions = True
            cart.flags.ignore_mandatory = True
            cart.insert(ignore_permissions=True)
            frappe.db.commit()
            return cart
        except Exception:
            frappe.log_error(frappe.get_traceback(), "_get_cart: Failed to create user cart")
            raise

    except Exception:
        frappe.log_error(frappe.get_traceback(), "_get_cart: Unexpected error")
        raise


# ---------------------------------------------------------------------------
# set_cart_count
# ---------------------------------------------------------------------------

def set_cart_count(cart=None):
    try:
        if cint(frappe.db.get_singles_value("Webshop Settings", "enabled")):
            if not cart:
                cart = _get_cart()
            cart_count = cstr(cint(sum(i.qty for i in cart.get("items", [])))) if cart else "0"
            if hasattr(frappe.local, "cookie_manager"):
                frappe.local.cookie_manager.set_cookie("cart_count", cart_count)
    except Exception:
        # Non-critical: cookie failure should never break page rendering
        frappe.log_error(frappe.get_traceback(), "set_cart_count: Failed to set cart count cookie")


# ---------------------------------------------------------------------------
# _serialize_cart  +  _CartItem
# ---------------------------------------------------------------------------

def decorate_quotation_doc(doc):
	for d in doc.get("items", []):
		item_code = d.item_code
		fields = ["web_item_name", "thumbnail", "website_image", "description", "route"]

		# Variant Item
		if not frappe.db.exists("Website Item", {"item_code": item_code}):
			variant_data = frappe.db.get_values(
				"Item",
				filters={"item_code": item_code},
				fieldname=["variant_of", "item_name", "image"],
				as_dict=True,
			)[0]
			item_code = variant_data.variant_of
			fields = fields[1:]
			d.web_item_name = variant_data.item_name

			if variant_data.image:  # get image from variant or template web item
				d.thumbnail = variant_data.image
				fields = fields[2:]

		d.update(
			frappe.db.get_value(
				"Website Item", {"item_code": item_code}, fields, as_dict=True
			)
		)

		website_warehouse = frappe.get_cached_value(
			"Website Item", {"item_code": item_code}, "website_warehouse"
		)

		d.warehouse = website_warehouse

	return doc
def _serialize_cart(cart):
    """
    Convert a Webshop Cart doc into an object that mirrors the fields the
    templates previously expected from a decorated Quotation doc.

    Returns a SimpleNamespace so that doc.items in Jinja always resolves to
    our list, not the built-in dict.items() method.

    Each item is a _CartItem instance so that d.get_formatted('qty') etc.
    work without a real Frappe Document behind them.
    """
    try:
        items = []
        for item in cart.get("items", []):
            try: 
                items.append(
                    _CartItem(
                        {
                            "item_code": item.item_code,
                            "item_name": item.get("item_name") or item.item_code,
                            "qty": flt(item.qty),
                            "rate": flt(item.get("rate", 0)),
                            "amount": flt(
                                item.get("amount", flt(item.qty) * flt(item.get("rate", 0)))
                            ),
                            "discount_amount": flt(item.get("discount_amount", 0)),
                            "price_list_rate": flt(item.get("price_list_rate", 0)),
                            "additional_notes": item.get("additional_notes"),
                            "image": item.get("image"),
                            "web_item_name": (
                                item.get("web_item_name")
                                or item.get("item_name")
                                or item.item_code
                            ),
                        }
                    )
                )
            except Exception:
                frappe.log_error(
                    frappe.get_traceback(),
                    "_serialize_cart: Failed to serialize item"
                )
                continue

        total = sum(i.amount for i in items)

        return types.SimpleNamespace(
            name=cart.name,
            items=items,
            total=total,
            grand_total=total,
            total_qty=sum(i.qty for i in items),
            coupon_code=cart.get("coupon_code"),
            shipping_rule=cart.get("shipping_rule"),
            billing_address=cart.get("billing_address"),
            shipping_address=cart.get("shipping_address"),
            billing_address_display=cart.get("billing_address_display"),
            shipping_address_display=cart.get("shipping_address_display"),
            status=cart.get("status"),
        )

    except Exception:
        frappe.log_error(frappe.get_traceback(), "_serialize_cart: Failed to serialize cart")
        return _empty_cart_response()


# ---------------------------------------------------------------------------
# Whitelisted API methods
# ---------------------------------------------------------------------------

@frappe.whitelist(allow_guest=True)
def get_cart_quotation(doc=None):
    """
    Returns cart data in a shape compatible with the original quotation-based
    response so existing templates keep working.
    """
    try:
        party = get_party()
        cart = _get_cart()
        set_cart_count(cart) # Ensure cart count cookie is set on page load

        try:
            addresses = get_address_docs(party=party)
            if not cart.get("billing_address") and addresses:
                update_cart_address("billing", addresses[0].name)
        except Exception:
            frappe.log_error(frappe.get_traceback(), "get_cart_quotation: Failed to set default address")
            addresses = []

        try:
            shipping_addresses = get_shipping_addresses(party)
        except Exception:
            frappe.log_error(frappe.get_traceback(), "get_cart_quotation: Failed to fetch shipping addresses")
            shipping_addresses = []

        try:
            billing_addresses = get_billing_addresses(party)
        except Exception:
            frappe.log_error(frappe.get_traceback(), "get_cart_quotation: Failed to fetch billing addresses")
            billing_addresses = []

        try:
            shipping_rules = get_applicable_shipping_rules(party)
        except Exception:
            frappe.log_error(frappe.get_traceback(), "get_cart_quotation: Failed to fetch shipping rules")
            shipping_rules = []

        return {
            "doc": _serialize_cart(cart),
            "shipping_addresses": shipping_addresses,
            "billing_addresses": billing_addresses,
            "shipping_rules": shipping_rules,
            "cart_settings": frappe.get_cached_doc("Webshop Settings"),
        }

    except Exception:
        frappe.log_error(frappe.get_traceback(), "get_cart_quotation: Unexpected error")
        return {
            "doc": _empty_cart_response(),
            "shipping_addresses": [],
            "billing_addresses": [],
            "shipping_rules": [],
            "cart_settings": frappe.get_cached_doc("Webshop Settings"),
        }


@frappe.whitelist(allow_guest=True)
def get_shipping_addresses(party=None):
    try:
        if not party:
            party = get_party()
        addresses = get_address_docs(party=party)
        return [
            {
                "name": address.name,
                "title": address.address_title,
                "display": address.display,
            }
            for address in addresses
            if address.address_type == "Shipping"
        ]
    except Exception:
        frappe.log_error(frappe.get_traceback(), "get_shipping_addresses: Failed to fetch addresses")
        return []


@frappe.whitelist(allow_guest=True)
def get_billing_addresses(party=None):
    try:
        if not party:
            party = get_party()
        addresses = get_address_docs(party=party)
        return [
            {
                "name": address.name,
                "title": address.address_title,
                "display": address.display,
            }
            for address in addresses
            if address.address_type == "Billing"
        ]
    except Exception:
        frappe.log_error(frappe.get_traceback(), "get_billing_addresses: Failed to fetch addresses")
        return []


@frappe.whitelist(allow_guest=True)
def update_cart(item_code, qty, additional_notes=None, with_items=False):
    try:
        cart = _get_cart()
        qty = flt(qty)

        existing = next(
            (i for i in cart.get("items", []) if i.item_code == item_code), None
        )

        if qty == 0:
            if existing:
                cart.remove(existing)
        elif existing:
            existing.qty = qty
            existing.amount = qty * flt(existing.rate)
            existing.additional_notes = additional_notes
        else:
            item = frappe.get_doc("Item", item_code)
            cart.append(
                "items",
                {
                    "item_code": item_code,
                    "qty": qty,
                    "amount":  qty * flt(item.rate) if (item.rate) else 0,
                    "additional_notes": additional_notes,
                },
            )

        cart.flags.ignore_permissions = True
        cart.flags.ignore_mandatory = True
        cart.save()
        set_cart_count(cart)

        if cint(with_items):
            try:
                context = get_cart_quotation(cart)
                return {
                    "items": frappe.render_template(
                        "theme1/templates/includes/cart/cart_items.html", context
                    ),
                    "total": frappe.render_template(
                        "theme1/templates/includes/cart/cart_items_total.html", context
                    ),
                    "taxes_and_totals": frappe.render_template(
                        "theme1/templates/includes/cart/cart_payment_summary.html", context
                    ),
                }
            except Exception:
                frappe.log_error(frappe.get_traceback(), "update_cart: Failed to render cart templates")
                return {"name": cart.name}

        return {"name": cart.name}

    except frappe.ValidationError:
        raise
    except Exception:
        frappe.log_error(frappe.get_traceback(), "update_cart: Unexpected error")
        frappe.throw(_("Could not update cart. Please try again."))


@frappe.whitelist(allow_guest=True)
def update_cart_address(address_type, address_name):
    try:
        cart = _get_cart()

        try:
            address_doc = frappe.get_doc("Address", address_name).as_dict()
            address_display = get_address_display(address_doc)
        except Exception:
            frappe.log_error(frappe.get_traceback(), "update_cart_address: Failed to fetch address doc")
            frappe.throw(_("Could not load address {0}").format(address_name))

        address_result = None

        if address_type.lower() == "billing":
            cart.billing_address = address_name
            cart.billing_address_display = address_display
            if not cart.get("shipping_address"):
                cart.shipping_address = address_name
                cart.shipping_address_display = address_display
            try:
                address_result = next(
                    (a for a in get_billing_addresses() if a["name"] == address_name), None
                )
            except Exception:
                frappe.log_error(frappe.get_traceback(), "update_cart_address: Failed to resolve billing address result")

        elif address_type.lower() == "shipping":
            cart.shipping_address = address_name
            cart.shipping_address_display = address_display
            if not cart.get("billing_address"):
                cart.billing_address = address_name
                cart.billing_address_display = address_display
            try:
                address_result = next(
                    (a for a in get_shipping_addresses() if a["name"] == address_name), None
                )
            except Exception:
                frappe.log_error(frappe.get_traceback(), "update_cart_address: Failed to resolve shipping address result")

        else:
            frappe.throw(_("Invalid address type: {0}").format(address_type))

        cart.flags.ignore_permissions = True
        cart.flags.ignore_mandatory = True
        cart.save()

        try:
            context = get_cart_quotation(cart)
            context["address"] = address_result
            return {
                "taxes": frappe.render_template(
                    "templates/includes/order/order_taxes.html", context
                ),
                "address": frappe.render_template(
                    "templates/includes/cart/address_card.html", context
                ),
            }
        except Exception:
            frappe.log_error(frappe.get_traceback(), "update_cart_address: Failed to render address templates")
            return {"address": address_result}

    except frappe.ValidationError:
        raise
    except Exception:
        frappe.log_error(frappe.get_traceback(), "update_cart_address: Unexpected error")
        frappe.throw(_("Could not update address. Please try again."))


@frappe.whitelist(allow_guest=True)
def apply_shipping_rule(shipping_rule):
    try:
        cart = _get_cart()
        cart.shipping_rule = shipping_rule
        cart.flags.ignore_permissions = True
        cart.flags.ignore_mandatory = True
        cart.save()
        return get_cart_quotation(cart)
    except frappe.ValidationError:
        raise
    except Exception:
        frappe.log_error(frappe.get_traceback(), "apply_shipping_rule: Unexpected error")
        frappe.throw(_("Could not apply shipping rule. Please try again."))


@frappe.whitelist(allow_guest=True)
def request_for_quotation():
    try:
        cart = _get_cart()
        cart.flags.ignore_permissions = True
        cart.flags.ignore_mandatory = True

        if get_shopping_cart_settings().save_quotations_as_draft:
            cart.save()
        else:
            cart.status = "Ordered"
            cart.save()

        return cart.name

    except frappe.ValidationError:
        raise
    except Exception:
        frappe.log_error(frappe.get_traceback(), "request_for_quotation: Unexpected error")
        frappe.throw(_("Could not submit quotation request. Please try again."))


@frappe.whitelist(allow_guest=True)
def place_order():
    """
    Converts the Webshop Cart into a Sales Order.
    For guests: requires save_guest_info to have been called first.
    """
    try:
        cart = _get_cart()
        cart_settings = frappe.get_cached_doc("Webshop Settings")

        if _is_guest():
            guest_info = frappe.session.get("guest_checkout_info") or {}
            if not guest_info.get("email"):
                frappe.throw(_("Please provide your email address to complete the order."))

            try:
                customer = _get_or_create_guest_customer(guest_info)
            except Exception:
                frappe.log_error(frappe.get_traceback(), "place_order: Failed to create guest customer")
                frappe.throw(_("Could not process guest details. Please try again."))

            cart.user = guest_info["email"]
            cart.party = customer.name
            cart.flags.ignore_permissions = True
            cart.flags.ignore_mandatory = True
            cart.save()

        if not (cart.get("shipping_address") or cart.get("billing_address")):
            frappe.throw(_("Set Shipping Address or Billing Address"))

        # Use the Cart's native place_order if available, otherwise build manually
        if hasattr(cart, "place_order"):
            try:
                sales_order_name = cart.place_order()
            except Exception:
                frappe.log_error(
                    frappe.get_traceback(),
                    "place_order: Native cart.place_order() failed, trying fallback"
                )
                sales_order_name = _build_sales_order(cart, cart_settings)
        else:
            sales_order_name = _build_sales_order(cart, cart_settings)

        # Mark cart as ordered — non-critical since the SO is already created
        try:
            cart.status = "Ordered"
            cart.flags.ignore_permissions = True
            cart.flags.ignore_mandatory = True
            cart.save()
        except Exception:
            frappe.log_error(frappe.get_traceback(), "place_order: Failed to mark cart as Ordered")

        if _is_guest():
            frappe.session.pop("guest_checkout_info", None)

        if hasattr(frappe.local, "cookie_manager"):
            try:
                frappe.local.cookie_manager.delete_cookie("cart_count")
            except Exception:
                pass

        return sales_order_name

    except frappe.ValidationError:
        raise
    except Exception:
        frappe.log_error(frappe.get_traceback(), "place_order: Unexpected error")
        frappe.throw(_("Could not place order. Please try again or contact support."))


def _build_sales_order(cart, cart_settings):
    """
    Manually build and submit a Sales Order from a Webshop Cart.
    Used as a fallback when the Cart doc has no native place_order method.
    """
    try:
        so = frappe.new_doc("Sales Order")
        so.customer = cart.get("party") or get_party().name
        so.company = cart_settings.company
        so.order_type = "Shopping Cart"
        so.transaction_date = frappe.utils.nowdate()
        so.delivery_date = frappe.utils.add_days(frappe.utils.nowdate(), 7)
        so.shipping_address_name = cart.get("shipping_address")
        so.customer_address = cart.get("billing_address")

        for cart_item in cart.get("items", []):
            try:
                warehouse = frappe.get_cached_value(
                    "Website Item", {"item_code": cart_item.item_code}, "website_warehouse"
                )

                if not cint(cart_settings.allow_items_not_in_stock):
                    is_stock_item = frappe.db.get_value(
                        "Item", cart_item.item_code, "is_stock_item"
                    )
                    if is_stock_item:
                        item_stock = get_web_item_qty_in_stock(
                            cart_item.item_code, "website_warehouse"
                        )
                        if not cint(item_stock.in_stock):
                            throw(_("{0} Not in Stock").format(cart_item.item_code))
                        if cart_item.qty > item_stock.stock_qty:
                            throw(
                                _("Only {0} in Stock for item {1}").format(
                                    item_stock.stock_qty, cart_item.item_code
                                )
                            )

                so.append(
                    "items",
                    {
                        "item_code": cart_item.item_code,
                        "qty": cart_item.qty,
                        "warehouse": warehouse,
                        "additional_notes": cart_item.get("additional_notes"),
                    },
                )

            except frappe.ValidationError:
                raise
            except Exception:
                frappe.log_error(
                    frappe.get_traceback(),
                    "_build_sales_order: Failed to process item {0}".format(cart_item.item_code),
                )
                raise

        so.flags.ignore_permissions = True
        so.insert(ignore_permissions=True)
        so.submit()
        return so.name

    except frappe.ValidationError:
        raise
    except Exception:
        frappe.log_error(frappe.get_traceback(), "_build_sales_order: Failed to build Sales Order")
        raise


@frappe.whitelist(allow_guest=True)
def save_guest_info(first_name, last_name="", email="", phone="", company_name=""):
    """
    Call this endpoint from your checkout page before place_order.
    Stores guest contact details in the session so place_order can
    create a Customer record automatically.

    Example JS:
        frappe.call({
            method: "theme1.theme1.shopping_cart.cart.save_guest_info",
            args: { first_name: "John", last_name: "Doe", email: "john@example.com" }
        });
    """
    try:
        if not email:
            frappe.throw(_("Email is required for guest checkout"))

        frappe.session["guest_checkout_info"] = {
            "first_name": first_name,
            "last_name": last_name,
            "full_name": " ".join(filter(None, [first_name, last_name])),
            "email": email,
            "phone": phone,
            "company_name": company_name,
        }
        return {"status": "ok"}

    except frappe.ValidationError:
        raise
    except Exception:
        frappe.log_error(frappe.get_traceback(), "save_guest_info: Unexpected error")
        frappe.throw(_("Could not save guest information. Please try again."))


@frappe.whitelist(allow_guest=True)
def apply_coupon_code(applied_code, applied_referral_sales_partner):
    try:
        if not applied_code:
            frappe.throw(_("Please enter a coupon code"))

        coupon_list = frappe.get_all("Coupon Code", filters={"coupon_code": applied_code})
        if not coupon_list:
            frappe.throw(_("Please enter a valid coupon code"))

        coupon_name = coupon_list[0].name

        try:
            from erpnext.accounts.doctype.pricing_rule.utils import validate_coupon_code
            validate_coupon_code(coupon_name)
        except frappe.ValidationError:
            raise
        except Exception:
            frappe.log_error(frappe.get_traceback(), "apply_coupon_code: Coupon validation error")
            frappe.throw(_("Could not validate coupon code. Please try again."))

        frappe.db.commit()

        max_retries = 3
        retry_delay = 1

        for attempt in range(1, max_retries + 1):
            try:
                cart = _get_cart()
                cart.coupon_code = coupon_name
                cart.save(ignore_permissions=True)
                frappe.db.commit()
                break

            except frappe.QueryTimeoutError:
                frappe.db.rollback()
                if attempt == max_retries:
                    frappe.log_error(frappe.get_traceback(), "apply_coupon_code: Lock timeout after retries")
                    frappe.throw(_("Server is busy. Please try again in a moment."))
                import time
                time.sleep(retry_delay * attempt)

        if applied_referral_sales_partner:
            try:
                frappe.db.commit()
                sales_partner_list = frappe.get_all(
                    "Sales Partner",
                    filters={"referral_code": applied_referral_sales_partner},
                )
                if sales_partner_list:
                    cart = _get_cart()
                    cart.referral_sales_partner = sales_partner_list[0].name 
                    cart.save(ignore_permissions=True)
                    frappe.db.commit()
            except Exception:
                frappe.log_error(frappe.get_traceback(), "apply_coupon_code: Failed to apply referral partner")

        # ── Serialize SimpleNamespace → plain dict ────────────────────
        cart = _get_cart()
        return _serialize_cart_to_dict(cart)

    except frappe.ValidationError:
        raise
    except Exception:
        frappe.db.rollback()
        frappe.log_error(frappe.get_traceback(), "apply_coupon_code: Unexpected error")
        frappe.throw(_("Could not apply coupon code. Please try again."))


def _serialize_cart_to_dict(cart):
    """Convert cart SimpleNamespace / object to JSON-serializable dict."""

    def serialize_item(item):
        if hasattr(item, "__dict__"):
            return {k: v for k, v in vars(item).items() if _is_serializable(v)}
        return str(item)

    def _is_serializable(v):
        return isinstance(v, (str, int, float, bool, type(None)))

    items = []
    for item in (cart.items or []):
        items.append(serialize_item(item))

    return {
        "name":                     cart.name,
        "status":                   cart.status,
        "coupon_code":              cart.coupon_code,
        "items":                    items,
    }

@frappe.whitelist(allow_guest=True)
def remove_coupon_code():
    try:
        cart = _get_cart()
        cart.coupon_code = ""
        cart.referral_sales_partner = ""
        cart.save(ignore_permissions=True)
        frappe.db.commit()
        return _serialize_cart_to_dict(_get_cart())
    except Exception:
        frappe.log_error(frappe.get_traceback(), "remove_coupon_code: Unexpected error")
        frappe.throw(_("Could not remove coupon code. Please try again."))


# ---------------------------------------------------------------------------
# Address helpers  (guest-aware)
# ---------------------------------------------------------------------------

def get_address_docs(
    doctype=None,
    txt=None,
    filters=None,
    limit_start=0,
    limit_page_length=20,
    party=None,
):
    try:
        if not party:
            party = get_party()

        if not party or party.name == "__guest__":
            return []

        address_names = frappe.db.get_all(
            "Dynamic Link",
            fields=("parent",),
            filters=dict(
                parenttype="Address", link_doctype=party.doctype, link_name=party.name
            ),
        )

        out = []
        for a in address_names:
            try:
                address = frappe.get_doc("Address", a.parent)
                address.display = get_address_display(address.as_dict())
                out.append(address)
            except Exception:
                frappe.log_error(
                    frappe.get_traceback(),
                    "get_address_docs: Failed to load address {0}".format(a.parent),
                )
                continue

        return out

    except Exception:
        frappe.log_error(frappe.get_traceback(), "get_address_docs: Unexpected error")
        return []


# ---------------------------------------------------------------------------
# Internal: create a real Customer record for the guest at checkout time
# ---------------------------------------------------------------------------

def _get_or_create_guest_customer(guest_info):
    """
    Look up an existing Customer by email or create a new one.
    Also creates a linked Contact if needed.
    Returns the Customer doc.
    """
    try:
        email = guest_info.get("email")
        full_name = guest_info.get("full_name") or email
        phone = guest_info.get("phone") or ""
        company_name = guest_info.get("company_name") or ""

        cart_settings = frappe.get_cached_doc("Webshop Settings")

        # Try to find an existing Customer linked to this email
        try:
            existing_contact = frappe.db.get_value(
                "Contact Email", {"email_id": email}, "parent"
            )
            if existing_contact:
                contact = frappe.get_doc("Contact", existing_contact)
                for link in contact.links:
                    if link.link_doctype == "Customer":
                        return frappe.get_doc("Customer", link.link_name)
        except Exception:
            frappe.log_error(
                frappe.get_traceback(),
                "_get_or_create_guest_customer: Failed to look up existing contact",
            )

        # Create new Customer
        try:
            customer = frappe.new_doc("Customer")
            customer.update(
                {
                    "customer_name": company_name or full_name,
                    "customer_type": "Company" if company_name else "Individual",
                    "customer_group": cart_settings.default_customer_group
                    or "All Customer Groups",
                    "territory": get_root_of("Territory"),
                }
            )
            customer.flags.ignore_mandatory = True
            customer.insert(ignore_permissions=True)
        except Exception:
            frappe.log_error(
                frappe.get_traceback(),
                "_get_or_create_guest_customer: Failed to create Customer",
            )
            raise

        # Create Contact — non-critical if this fails since Customer is already saved
        try:
            contact = frappe.new_doc("Contact")
            contact.update(
                {
                    "first_name": guest_info.get("first_name") or full_name,
                    "last_name": guest_info.get("last_name") or "",
                    "email_ids": [{"email_id": email, "is_primary": 1}],
                    "phone_nos": [{"phone": phone, "is_primary_phone": 1}] if phone else [],
                }
            )
            contact.append("links", {"link_doctype": "Customer", "link_name": customer.name})
            contact.flags.ignore_mandatory = True
            contact.insert(ignore_permissions=True)
        except Exception:
            frappe.log_error(
                frappe.get_traceback(),
                "_get_or_create_guest_customer: Failed to create Contact for customer {0}".format(
                    customer.name
                ),
            )

        return customer

    except Exception:
        frappe.log_error(
            frappe.get_traceback(), "_get_or_create_guest_customer: Unexpected error"
        )
        raise
