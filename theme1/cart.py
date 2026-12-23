import frappe
from frappe import _
from frappe.utils import nowdate, flt 
import uuid


COOKIE_NAME = "guest_cart_id"


def _get_order_company():
    company = frappe.db.get_single_value("Webshop Settings", "company")
    company = company or frappe.defaults.get_user_default("Company")
    company = company or frappe.db.get_single_value("Global Defaults", "default_company")
    if not company or not frappe.db.exists("Company", company):
        frappe.throw(_("Please configure a valid company in Webshop Settings."))
    return company


def _is_usable_warehouse(warehouse, company):
    if not warehouse:
        return False

    details = frappe.db.get_value(
        "Warehouse",
        warehouse,
        ["company", "is_group", "disabled"],
        as_dict=True,
    )
    return bool(
        details
        and details.company == company
        and not details.is_group
        and not details.disabled
    )


def _get_item_order_warehouse(item_code, company):
    """Resolve an active leaf warehouse for an item in the webshop company."""
    variant_of = frappe.db.get_value("Item", item_code, "variant_of")
    item_codes = [item_code]
    if variant_of:
        item_codes.append(variant_of)

    for code in item_codes:
        website_warehouse = frappe.db.get_value(
            "Website Item",
            {"item_code": code, "published": 1},
            "website_warehouse",
        )
        if _is_usable_warehouse(website_warehouse, company):
            return website_warehouse

    for code in item_codes:
        default_warehouse = frappe.db.get_value(
            "Item Default",
            {"parent": code, "company": company},
            "default_warehouse",
        )
        if _is_usable_warehouse(default_warehouse, company):
            return default_warehouse

    stocked_warehouse = frappe.db.sql(
        """
        SELECT bin.warehouse
        FROM `tabBin` bin
        INNER JOIN `tabWarehouse` warehouse ON warehouse.name = bin.warehouse
        WHERE bin.item_code = %(item_code)s
          AND bin.actual_qty > 0
          AND warehouse.company = %(company)s
          AND warehouse.is_group = 0
          AND warehouse.disabled = 0
        ORDER BY bin.actual_qty DESC, bin.modified DESC
        LIMIT 1
        """,
        {"item_code": item_code, "company": company},
    )
    if stocked_warehouse:
        return stocked_warehouse[0][0]

    fallback_warehouse = frappe.db.get_value(
        "Warehouse",
        {"company": company, "is_group": 0, "disabled": 0},
        "name",
        order_by="is_rejected_warehouse asc, modified desc",
    )
    if fallback_warehouse:
        return fallback_warehouse

    frappe.throw(
        _("No active warehouse is available for item {0} in company {1}.").format(
            frappe.bold(item_code),
            frappe.bold(company),
        )
    )



@frappe.whitelist(allow_guest=True)
def get_whatsapp_settings():
    number = frappe.db.get_single_value("Webshop Settings", "whatsapp_number")
    return {"whatsapp_number": number or ""}

@frappe.whitelist(allow_guest=True)
def get_item_whatsapp_status(item_code):
    from frappe.utils import cint
    result = frappe.db.get_value(
        "Item",
        item_code,
        ["shop_on_whatsapp", "whatsapp_product_url"],
        as_dict=True
    )
    return {
        "shop_on_whatsapp": cint(result.shop_on_whatsapp),
        "whatsapp_product_url": result.whatsapp_product_url or ""
    }

@frappe.whitelist(allow_guest=True)
def get_items_whatsapp_status(item_codes):
    import json
    from frappe.utils import cint
    codes = json.loads(item_codes) if isinstance(item_codes, str) else item_codes
    results = frappe.get_all(
        "Item",
        filters={"name": ["in", codes]},
        fields=["name", "shop_on_whatsapp", "whatsapp_product_url"]
    )
    return {
        row["name"]: {
            "shop_on_whatsapp": cint(row["shop_on_whatsapp"]),
            "whatsapp_product_url": row["whatsapp_product_url"] or ""
        }
        for row in results
    }

@frappe.whitelist(allow_guest=True)
def get_variant(template, selected_variant):
    """
    Returns variant info for selected variant code
    """
    if not selected_variant:
        return None

    doc = frappe.get_doc("Item", selected_variant)
    price_doc = frappe.db.get_value(
        "Item Price",
        {"item_code": doc.name, "price_list": "Standard Selling"},
        ["price_list_rate", "currency"],
        as_dict=True
    )

    return {
        "name": doc.name,
        "price": price_doc.price_list_rate if price_doc else 0,
        "currency": price_doc.currency if price_doc else "",
        "image": doc.image or doc.website_image,
        "route": doc.route
    }


# @frappe.whitelist(allow_guest=True)
# def add_to_cart(item_code, qty=1):
#     """
#     Adds a specific variant/item to session cart
#     """
#     cart = frappe.session.get("webshop_cart", {})
#     cart[item_code] = cart.get(item_code, 0) + int(qty)
#     frappe.session["webshop_cart"] = cart
#     frappe.db.commit()
#     return {"success": True, "cart_count": sum(cart.values())}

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


def get_or_create_cart(session_key):
    """
    Find an open cart for this session_key or create a new one.
    """
    existing = frappe.db.get_value(
        "Webshop Cart",
        {"session_key": session_key, "status": "Open"},
        "name"
    )
    # frappe.log_error(
    #         existing,
    #         "Webshop Place Order existing cart check"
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


def _get_available_stock(item_code):
    """Return aggregate Bin stock, or None when the item is not stock-managed."""
    if not frappe.get_cached_value("Item", item_code, "is_stock_item"):
        return None

    return sum(
        flt(row.actual_qty)
        for row in frappe.get_all(
            "Bin",
            filters={"item_code": item_code},
            fields=["actual_qty"],
        )
    )


def _validate_cart_quantity(item_code, qty):
    available_qty = _get_available_stock(item_code)
    if available_qty is None or qty <= available_qty:
        return

    if available_qty <= 0:
        frappe.throw(_("{0} is out of stock").format(item_code))

    frappe.throw(
        _("Only {0} units of {1} are currently available").format(
            frappe.utils.fmt_money(available_qty, currency=""),
            item_code,
        )
    )


# ─────────────────────────────────────────────
# ADD TO CART
# ─────────────────────────────────────────────

@frappe.whitelist(allow_guest=True)
def addtocarts(item_code, qty=1, uom=None, additional_notes=""):
    session_key = get_session_key()
    qty = flt(qty)

    if qty <= 0:
        frappe.throw(_("Quantity must be greater than 0"))

    item = frappe.get_doc("Item", item_code)
    rate = get_item_price(item_code)

    cart = get_or_create_cart(session_key)
    existing_qty = sum(flt(row.qty) for row in cart.get("items", []) if row.item_code == item_code)
    _validate_cart_quantity(item_code, existing_qty + qty)

    found = False
    for row in cart.get("items", []):
        if row.item_code == item_code:
            row.qty = flt(row.qty) + qty
            row.amount = row.qty * flt(row.rate)
            found = True
            break

    if not found:
        cart.append("items", {
            "item_code": item_code,
            "item_name": item.item_name,
            "additional_notes": additional_notes,
            "description": item.description,
            "qty": qty,
            "uom": uom or item.stock_uom,
            "rate": rate,
            "amount": qty * rate
        })

    cart.save(ignore_permissions=True)
    frappe.db.commit()

    return {"cart": cart.name, "items": get_cart_items(cart)}

@frappe.whitelist(allow_guest=True)
def add_to_cart(item_code, qty=1, uom=None, additional_notes=""):
    session_key = get_session_key()
    qty = flt(qty)

    if qty <= 0:
        frappe.throw(_("Quantity must be greater than 0"))

    item = frappe.get_doc("Item", item_code)
    rate = get_item_price(item_code)

    cart = get_or_create_cart(session_key)
    existing_qty = sum(flt(row.qty) for row in cart.get("items", []) if row.item_code == item_code)
    _validate_cart_quantity(item_code, existing_qty + qty)

    found = False
    for row in cart.get("items", []):
        if row.item_code == item_code:
            row.qty = flt(row.qty) + qty
            row.amount = row.qty * flt(row.rate)
            found = True
            break

    if not found:
        cart.append("items", {
            "item_code": item_code,
            "item_name": item.item_name,
            "additional_notes": additional_notes,
            "description": item.description,
            "qty": qty,
            "uom": uom or item.stock_uom,
            "rate": rate,
            "amount": qty * rate
        })

    # Calculate totals
    net_total = sum(flt(row.amount) for row in cart.get("items", []))
    tax_amount = 0  # TODO: add your tax calculation logic here
    grand_total = net_total + tax_amount

    cart.net_total = net_total
    cart.grand_total = grand_total

    cart.save(ignore_permissions=True)
    frappe.db.commit()

    return {"cart": cart.name, "items": get_cart_items(cart)}
# ─────────────────────────────────────────────
# UPDATE CART ITEM
# ─────────────────────────────────────────────

@frappe.whitelist(allow_guest=True)
def update_cart_item(item_code, qty, additional_notes=None):
    session_key = get_session_key()
    qty = flt(qty)

    cart = frappe.db.get_value(
        "Webshop Cart",
        {"session_key": session_key, "status": "Open"},
        "name"
    )
    if not cart:
        frappe.throw(_("No active cart found"))

    cart_doc = frappe.get_doc("Webshop Cart", cart)

    if qty > 0:
        _validate_cart_quantity(item_code, qty)

    rows_to_keep = []
    for row in cart_doc.get("items", []):
        if row.item_code == item_code:
            if qty > 0:
                row.qty = qty
                if additional_notes is not None:
                    row.additional_notes = additional_notes
                if flt(row.rate) <= 0:
                    row.rate = get_item_price(row.item_code)
                row.amount = qty * flt(row.rate)
                rows_to_keep.append(row)
            # else: qty <= 0 means remove
        else:
            rows_to_keep.append(row)

    cart_doc.set("items", rows_to_keep)
    net_total = sum(flt(row.amount) for row in cart_doc.get("items", []))
    cart_doc.net_total = net_total
    cart_doc.grand_total = net_total
    cart_doc.save(ignore_permissions=True)
    frappe.db.commit()

    return {"cart": cart_doc.name, "items": get_cart_items(cart_doc)}


# ─────────────────────────────────────────────
# GET CART
# ─────────────────────────────────────────────

@frappe.whitelist(allow_guest=True)
def get_cart():
    """
    Return the current session's open cart with all items and formatted totals.
    """
    session_key = get_session_key()

    cart_name = frappe.db.get_value(
        "Webshop Cart",
        {"session_key": session_key, "status": "Open"},
        "name"
    )
    if not cart_name:
        return {
            "cart": None,
            "items": [],
            "total": 0,
            "formatted_total": frappe.utils.fmt_money(0),
            "grand_total": 0,
            "formatted_grand_total": frappe.utils.fmt_money(0),
            "item_count": 0,
            "has_items": False,
        }

    cart_doc = frappe.get_doc("Webshop Cart", cart_name)
    items = get_cart_items(cart_doc)

    total = sum(i["amount"] for i in items)
    item_count = int(sum(i["qty"] for i in items))

    return {
        "cart": cart_name,
        "items": items,
        "total": total,
        "formatted_total": frappe.utils.fmt_money(total),
        "grand_total": total,
        "formatted_grand_total": frappe.utils.fmt_money(total),
        "item_count": item_count,
        "has_items": item_count > 0,
    }


# ─────────────────────────────────────────────
# CLEAR CART
# ─────────────────────────────────────────────

@frappe.whitelist(allow_guest=True)
def clear_cart():
    """Remove all items from the session cart."""
    session_key = get_session_key()

    cart_name = frappe.db.get_value(
        "Webshop Cart",
        {"session_key": session_key, "status": "Open"},
        "name"
    )
    if not cart_name:
        return {"message": "No active cart"}

    cart_doc = frappe.get_doc("Webshop Cart", cart_name)
    cart_doc.set("items", [])
    cart_doc.save(ignore_permissions=True)
    frappe.db.commit()

    return {"message": "Cart cleared"}


# ─────────────────────────────────────────────
# PLACE ORDER → CREATE & SUBMIT QUOTATION
# ─────────────────────────────────────────────
import frappe
from frappe import _
from frappe.utils import nowdate

@frappe.whitelist(allow_guest=True)
def ensure_user(email, first_name=None, last_name=None):
    """
    If the session is Guest, create a new User with the given email.
    Returns the user name (email) of the existing or created user.
    """
    if frappe.session.user != "Guest":
        return frappe.session.user

    # Check if user already exists
    user = frappe.db.get_value("User", {"email": email})
    if user:
        return user

    # Create new user
    user_doc = frappe.get_doc({
        "doctype": "User",
        "email": email,
        "first_name": first_name or email.split("@")[0],
        "last_name": last_name or "",
        "enabled": 1,
        "send_welcome_email": 1,  # optional, sends signup email
        "roles": [{"role": "Customer"}]  # or any default role
    })
    user_doc.insert(ignore_permissions=True)
    frappe.db.commit()

    return user_doc.name

@frappe.whitelist(allow_guest=True)
def place_order(customer=None, customer_name=None, email=None,
                first_name=None, last_name=None, address=None,
                city=None, postal_code=None, phone=None, payment_method=None):

    try:
        session_key = get_session_key()

        # ─────────────────────────────
        # Get Cart
        # ─────────────────────────────
        cart_name = frappe.db.get_value(
            "Webshop Cart",
            {"session_key": session_key, "status": "Open"},
            "name"
        )

        if not cart_name:
            frappe.throw("Your cart is empty or not found")

        cart_doc = frappe.get_doc("Webshop Cart", cart_name)

        if not cart_doc.items:
            frappe.throw("Cart is empty")

        if not email:
            frappe.throw("Email is required")

        full_name = f"{first_name or ''} {last_name or ''}".strip() or email.split("@")[0]

        # ─────────────────────────────
        # 1️⃣ Resolve or Create User
        # ─────────────────────────────
        if not frappe.db.exists("User", email):
            user_doc = frappe.get_doc({
                "doctype": "User",
                "email": email,
                "first_name": first_name or full_name,
                "last_name": last_name or "",
                "enabled": 1,
                "send_welcome_email": 0
            })
            user_doc.insert(ignore_permissions=True)

        if frappe.session.user == "Guest":
            frappe.set_user(email)

        # ─────────────────────────────
        # 2️⃣ Resolve or Create Customer
        # ─────────────────────────────
        resolved_customer = frappe.db.get_value(
            "Customer",
            {"customer_name": full_name},
            "name"
        )

        if not resolved_customer:
            customer_doc = frappe.get_doc({
                "doctype": "Customer",
                "customer_name": customer_name or full_name,
                "customer_type": "Individual",
                "mobile_no": phone
            })
            customer_doc.insert(ignore_permissions=True)
            resolved_customer = customer_doc.name

        # ─────────────────────────────
        # 3️⃣ Resolve or Create Contact (ERPNext Standard)
        # ─────────────────────────────
        contact = frappe.db.get_value(
            "Contact",
            {"email_id": email},
            "name"
        )

        if not contact:
            contact_doc = frappe.get_doc({
                "doctype": "Contact",
                "first_name": first_name or full_name,
                "last_name": last_name or "",
                "email_id": email,
                "mobile_no": phone,
                "links": [{
                    "link_doctype": "Customer",
                    "link_name": resolved_customer
                }]
            })
            contact_doc.insert(ignore_permissions=True)
            contact = contact_doc.name

        # ─────────────────────────────
        # 4️⃣ Resolve or Create Address
        # ─────────────────────────────
        address_name = None

        # Get existing address linked to this Customer
        existing_address = frappe.db.sql("""
            SELECT addr.name
            FROM `tabAddress` addr
            INNER JOIN `tabDynamic Link` dl
                ON dl.parent = addr.name
                AND dl.parenttype = 'Address'
                AND dl.link_doctype = 'Customer'
                AND dl.link_name = %s
            WHERE addr.address_type = 'Shipping'
            ORDER BY addr.is_primary_address DESC
            LIMIT 1
        """, (resolved_customer,), as_dict=True)

        if existing_address:
            address_name = existing_address[0].name

        elif address or city or postal_code:
            addr_doc = frappe.get_doc({
                "doctype": "Address",
                "address_title": resolved_customer,
                "address_type": "Shipping",
                "address_line1": address,
                "city": city,
                "pincode": postal_code,
                "country": "Pakistan",
                "phone": phone,
                "is_primary_address": 1,
                "links": [{
                    "link_doctype": "Customer",
                    "link_name": resolved_customer
                }]
            })
            addr_doc.insert(ignore_permissions=True)
            address_name = addr_doc.name

        # ─────────────────────────────
        # 5️⃣ Prepare Quotation Items
        # ─────────────────────────────
        company = _get_order_company()
        quotation_items = []
        item_warehouses = {}

        for row in cart_doc.get("items", []):
            item_doc = frappe.get_doc("Item", row.item_code)
            warehouse = _get_item_order_warehouse(row.item_code, company)
            item_warehouses[row.item_code] = warehouse

            quotation_items.append({
                "item_code": row.item_code,
                "item_name": row.item_name,
                "qty": row.qty,
                "uom": row.uom or item_doc.stock_uom,
                "stock_uom": item_doc.stock_uom,
                "conversion_factor": 1,
                "rate": row.rate,
                "warehouse": warehouse,
            })

        # Resolve taxes_and_charges dynamically — default template for company
        taxes_and_charges = frappe.db.get_value(
            "Sales Taxes and Charges Template",
            {"is_default": 1, "disabled": 0, "company": company},
            "name"
        )
        # ─────────────────────────────
        # 6️⃣ Create Quotation
        # ─────────────────────────────
        quotation = frappe.get_doc({
            "doctype": "Quotation",
            "quotation_to": "Customer",
            "party_name": resolved_customer,
            "transaction_date": nowdate(),
            "order_type": "Shopping Cart",
            "company": company,
            "coupon_code": cart_doc.coupon_code,
            "taxes_and_charges": taxes_and_charges,
            "customer_address": address_name,
            "shipping_address_name": address_name,
            "items": quotation_items
        })
        if taxes_and_charges:
            quotation.set_taxes()
        quotation.insert(ignore_permissions=True)
        quotation.submit()

        # ─────────────────────────────
        # 7️⃣ Create Sales Order
        # ─────────────────────────────
        from erpnext.selling.doctype.quotation.quotation import _make_sales_order

        sales_order = _make_sales_order(
            quotation.name,
            target_doc=None,
            ignore_permissions=True,
            args=None
        )

        sales_order.customer_address = address_name
        sales_order.shipping_address_name = address_name

        for item in sales_order.items:
            item.warehouse = item_warehouses.get(item.item_code) or _get_item_order_warehouse(
                item.item_code,
                company,
            )

        sales_order.insert(ignore_permissions=True)
        sales_order.submit()

        # ─────────────────────────────
        # 8️⃣ Update Cart
        # ─────────────────────────────
        cart_doc.status = "Ordered"
        cart_doc.quotation = quotation.name
        cart_doc.sales_order = sales_order.name
        cart_doc.save(ignore_permissions=True)

        frappe.db.commit()

        # ─────────────────────────────
        # 9️⃣ Send WhatsApp Notification
        # ─────────────────────────────
        try:
            send_whatsapp_order_notification(
                sales_order_name=sales_order.name,
                phone=phone,
                payment_method=payment_method
            )
        except Exception:
            frappe.log_error(frappe.get_traceback(), "WhatsApp Notification Error")

        from theme1.order_confirmation import create_receipt_token

        receipt_token = create_receipt_token(sales_order.name)

        return {
            "success": True,
            "quotation": quotation.name,
            "name": sales_order.name,
            "doctype": "Sales Order",
            "receipt_token": receipt_token,
        }
    
    except Exception as exc:
        frappe.db.rollback()
        frappe.log_error(frappe.get_traceback(), "Webshop Place Order Error")
        message = _("We could not complete your order. Please try again.")
        if isinstance(exc, frappe.ValidationError):
            message = frappe.utils.strip_html(str(exc)) or message
        return {"success": False, "message": message}
    

def send_whatsapp_order_notification(sales_order_name, phone, payment_method):
    import requests

    settings = frappe.get_single("Webshop Settings")
    api_token = settings.get_password("whatsapp_api_token")
    phone_id = settings.whatsapp_phone_id
    to_number = settings.whatsapp_number

    if not all([api_token, phone_id, to_number]):
        frappe.log_error("WhatsApp API credentials missing in Webshop Settings", "WhatsApp Notification")
        return

    # ── Fetch full Sales Order from ERPNext ──────────────────────────
    so = frappe.get_doc("Sales Order", sales_order_name)

    # ── Customer & Address ───────────────────────────────────────────
    customer_name  = so.customer
    order_date     = frappe.utils.formatdate(str(so.transaction_date), "dd MMM yyyy")
    delivery_date  = frappe.utils.formatdate(str(so.delivery_date), "dd MMM yyyy") if so.delivery_date else "N/A"
    currency       = so.currency or "PKR"

    shipping_address = ""
    if so.shipping_address_name:
        addr = frappe.get_doc("Address", so.shipping_address_name)
        parts = filter(None, [
            addr.address_line1,
            addr.address_line2,
            addr.city,
            addr.pincode,
            addr.country
        ])
        shipping_address = ", ".join(parts)

    # ── Items ────────────────────────────────────────────────────────
    items_text = ""
    for i, row in enumerate(so.items, start=1):
        line_total = row.qty * row.rate
        items_text += (
            f"  {i}. {row.item_name}\n"
            f"     Qty: {int(row.qty)} | Rate: {currency} {row.rate:,.0f} | "
            f"Total: {currency} {line_total:,.0f}\n"
        )

    # ── Totals ───────────────────────────────────────────────────────
    net_total    = so.net_total or 0
    grand_total  = so.grand_total or 0
    taxes_total  = grand_total - net_total

    # ── Build Message ────────────────────────────────────────────────
    message = (
        f"🛒 *New Order Received!*\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📋 *Sales Order:* {so.name}\n"
        f"📅 *Date:* {order_date}\n"
        f"🚚 *Delivery Date:* {delivery_date}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 *Customer:* {customer_name}\n"
        f"📞 *Phone:* {phone or 'N/A'}\n"
        f"📍 *Shipping Address:*\n"
        f"   {shipping_address or 'N/A'}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🧾 *Order Items:*\n"
        f"{items_text}"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 *Net Total:*   {currency} {net_total:,.0f}\n"
        f"🧾 *Taxes:*       {currency} {taxes_total:,.0f}\n"
        f"💰 *Grand Total:* {currency} {grand_total:,.0f}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n" 
        f"📦 *Status:* {so.status}\n"
    )

    # ── Send via Meta Cloud API ───────────────────────────────────────
    url = f"https://graph.facebook.com/v19.0/{phone_id}/messages"

    payload = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "text",
        "text": {
            "body": message
        }
    }

    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }

    try:
        response = requests.post(url, json=payload, headers=headers)
        response.raise_for_status()
        frappe.logger().info(f"WhatsApp notification sent for {sales_order_name}")
    except Exception:
        frappe.log_error(frappe.get_traceback(), "WhatsApp Order Notification Failed")

@frappe.whitelist(allow_guest=True)
def _place_order(customer=None, customer_name=None, email=None,
                first_name=None, last_name=None, address=None,
                city=None, postal_code=None, phone=None, payment_method=None):

    try:
        session_key = get_session_key()

        # ─────────────────────────────
        # Get Cart
        # ─────────────────────────────
        cart_name = frappe.db.get_value(
            "Webshop Cart",
            {"session_key": session_key, "status": "Open"},
            "name"
        )

        if not cart_name:
            frappe.throw(_("Your cart is empty or not found"))

        cart_doc = frappe.get_doc("Webshop Cart", cart_name)

        if not cart_doc.items:
            frappe.throw(_("Cart is empty"))

        # ─────────────────────────────
        # Validate Email
        # ─────────────────────────────
        if not email:
            frappe.throw(_("Email is required"))

        # ─────────────────────────────
        # Resolve or Create User
        # ─────────────────────────────
        user = frappe.db.get_value("User", {"email": email})

        if not user:
            full_name = f"{first_name or ''} {last_name or ''}".strip() or email.split("@")[0]

            user_doc = frappe.get_doc({
                "doctype": "User",
                "email": email,
                "first_name": first_name or full_name,
                "last_name": last_name or "",
                "enabled": 1,
                "send_welcome_email": 0
            })
            user_doc.insert(ignore_permissions=True)

        if frappe.session.user == "Guest":
            frappe.set_user(email)

        # ─────────────────────────────
        # Resolve or Create Customer
        # ─────────────────────────────
        resolved_customer = frappe.db.get_value("Customer", {"email_id": email}, "name")

        if not resolved_customer:
            customer_doc = frappe.get_doc({
                "doctype": "Customer",
                "customer_name": customer_name or f"{first_name or ''} {last_name or ''}".strip() or email.split("@")[0],
                "email_id": email,
                "customer_type": "Individual",
                "mobile_no": phone
            })
            customer_doc.insert(ignore_permissions=True)
            resolved_customer = customer_doc.name

        # ─────────────────────────────
        # Resolve or Create Address
        # ─────────────────────────────
        address_name = None

        if address or city or postal_code:

            existing_address = frappe.db.get_value(
                "Address",
                {
                    "address_line1": address,
                    "city": city,
                    "pincode": postal_code
                },
                "name"
            )

            if existing_address:
                address_name = existing_address
            else:
                addr_doc = frappe.get_doc({
                    "doctype": "Address",
                    "address_title": resolved_customer,
                    "address_type": "Shipping",
                    "address_line1": address,
                    "city": city,
                    "pincode": postal_code,
                    "country": "Pakistan",
                    "phone": phone,
                    "links": [{
                        "link_doctype": "Customer",
                        "link_name": resolved_customer
                    }]
                })
                addr_doc.insert(ignore_permissions=True)
                address_name = addr_doc.name

        # ─────────────────────────────
        # Prepare Quotation Items
        # ─────────────────────────────
        company = _get_order_company()
        quotation_items = []
        item_warehouses = {}
        for row in cart_doc.get("items", []):
            item_doc = frappe.get_doc("Item", row.item_code)

            uom = row.uom or item_doc.stock_uom
            warehouse = _get_item_order_warehouse(row.item_code, company)
            item_warehouses[row.item_code] = warehouse

            quotation_items.append({
                "item_code": row.item_code,
                "item_name": row.item_name,
                "qty": row.qty,
                "uom": uom,
                "stock_uom": item_doc.stock_uom,
                "conversion_factor": 1,
                "rate": row.rate,
                "warehouse": warehouse
            })

        # ─────────────────────────────
        # Create Quotation
        # ─────────────────────────────
        quotation = frappe.get_doc({
            "doctype": "Quotation",
            "quotation_to": "Customer",
            "party_name": resolved_customer,
            "transaction_date": nowdate(),
            "order_type": "Shopping Cart",
            "company": company,
            "customer_address": address_name,
            "shipping_address_name": address_name,
            "items": quotation_items
        })

        quotation.insert(ignore_permissions=True)
        quotation.submit()

        # ─────────────────────────────
        # Create Sales Order
        # ─────────────────────────────
        from erpnext.selling.doctype.quotation.quotation import _make_sales_order

        sales_order = _make_sales_order(
            quotation.name,
            target_doc=None,
            ignore_permissions=True,
            args=None
        )

        sales_order.customer_address = address_name
        sales_order.shipping_address_name = address_name

        for item in sales_order.items:
            item.warehouse = item_warehouses.get(item.item_code) or _get_item_order_warehouse(
                item.item_code,
                company,
            )

        sales_order.insert(ignore_permissions=True)
        sales_order.submit()

        # ─────────────────────────────
        # Update Cart
        # ─────────────────────────────
        cart_doc.status = "Ordered"
        cart_doc.quotation = quotation.name
        cart_doc.sales_order = sales_order.name
        cart_doc.save(ignore_permissions=True)

        frappe.db.commit()

        return {
            "success": True,
            "quotation": quotation.name,
            "name": sales_order.name,
            "doctype": "Sales Order"
        }

    except Exception:
        frappe.db.rollback()
        frappe.log_error(frappe.get_traceback(), "Webshop Place Order Error")
        return {"success": False, "message": "Order failed. Check error log."}


@frappe.whitelist(allow_guest=True)
def placeorder(customer=None, customer_name=None, email=None):
    """
    Convert the session cart into a submitted ERPNext Quotation.
    If customer does not exist, create a new Customer.
    """

    try:
        session_key = get_session_key()

        # ─────────────────────────────
        # Get Cart
        # ─────────────────────────────
        cart_name = frappe.db.get_value(
            "Webshop Cart",
            {"session_key": session_key, "status": "Open"},
            "name"
        )

        if not cart_name:
            frappe.throw(_("Your cart is empty or not found"))

        cart_doc = frappe.get_doc("Webshop Cart", cart_name)

        if not cart_doc.get("items"):
            frappe.throw(_("Cart is empty"))

        # ─────────────────────────────
        # Resolve Customer
        # ─────────────────────────────
        resolved_customer = customer
        customer_email = email or frappe.session.user

        if not resolved_customer and customer_email != "Guest":
            resolved_customer = frappe.db.get_value(
                "Customer",
                {"email_id": customer_email},
                "name"
            )

            # Create customer if not exists
            if not resolved_customer:
                customer_doc = frappe.get_doc({
                    "doctype": "Customer",
                    "customer_name": customer_name or customer_email.split("@")[0],
                    "email_id": customer_email,
                    "customer_type": "Individual",
                })
                customer_doc.insert(ignore_permissions=True)
                resolved_customer = customer_doc.name

        # ─────────────────────────────
        # Prepare Quotation Items (SAFE UOM FIX)
        # ─────────────────────────────
        company = _get_order_company()
        quotation_items = []
        item_warehouses = {}

        for row in cart_doc.get("items", []):
            item_doc = frappe.get_doc("Item", row.item_code)

            uom = row.uom or item_doc.stock_uom
            warehouse = _get_item_order_warehouse(row.item_code, company)
            item_warehouses[row.item_code] = warehouse

            quotation_items.append({
                "item_code": row.item_code,
                "item_name": row.item_name,
                "qty": row.qty,
                "uom": uom,
                "stock_uom": item_doc.stock_uom,
                "conversion_factor": 1,
                "rate": row.rate,
                "warehouse": warehouse
            })

        # ─────────────────────────────
        # Create Quotation
        # ─────────────────────────────
        quotation = frappe.get_doc({
            "doctype": "Quotation",
            "quotation_to": "Customer" if resolved_customer else "Lead",
            "party_name": resolved_customer or customer_name or frappe.session.user,
            "transaction_date": nowdate(),
            "order_type": "Shopping Cart",
            "company": company,
            "items": quotation_items,
        })

        quotation.insert(ignore_permissions=True)
        quotation.submit()

        from erpnext.selling.doctype.quotation.quotation import _make_sales_order

        sales_order = _make_sales_order(quotation.name, target_doc=None, ignore_permissions=True, args=None)

        # Ensure warehouse is set for all items
        for item in sales_order.items:
            item.warehouse = item_warehouses.get(item.item_code) or _get_item_order_warehouse(
                item.item_code,
                company,
            )

        sales_order.insert(ignore_permissions=True)
        sales_order.submit()

        # ─────────────────────────────
        # Update Cart
        # ─────────────────────────────
        cart_doc.status = "Ordered"
        cart_doc.quotation = quotation.name
        cart_doc.sales_order = sales_order.name
        cart_doc.save(ignore_permissions=True)

        frappe.db.commit()

        return {
            "success": True,
            "quotation": quotation.name,
            "sales_order": sales_order.name,
            "grand_total": quotation.grand_total,
            "formatted_grand_total": frappe.utils.fmt_money(quotation.grand_total),
            "status": quotation.status
        }

    except Exception as e:
        frappe.db.rollback()

        # Log full error for developer
        frappe.log_error(
            frappe.get_traceback(),
            "Webshop Place Order Error"
        ) 
        return {
            "success": False,
            "message": str(e)
        }



# ─────────────────────────────────────────────
# GET CART COUNT
# ─────────────────────────────────────────────

@frappe.whitelist(allow_guest=True)
def get_cart_count():
    """
    Returns the total qty and unique item count in the current session cart.
    """
    session_key = get_session_key()

    cart_name = frappe.db.get_value(
        "Webshop Cart",
        {"session_key": session_key, "status": "Open"},
        "name"
    )
    if not cart_name:
        return {"count": 0, "items": 0, "unique_items": 0}

    result = frappe.db.sql(
        """
        SELECT COALESCE(SUM(qty), 0) as total_qty, COUNT(*) as unique_items
        FROM `tabWebshop Cart Item`
        WHERE parent = %s
        """,
        cart_name,
        as_dict=True
    )

    return {
        "count": int(result[0].total_qty) if result else 0,
        "items": int(result[0].total_qty) if result else 0,
        "unique_items": int(result[0].unique_items) if result else 0
    }


# ─────────────────────────────────────────────
# INTERNAL UTILITIES
# ─────────────────────────────────────────────

def get_cart_items(cart_doc):
    """
    Serialize cart items to a list of dicts.
    Includes formatted currency fields and item image for template use.
    """
    items = []
    for row in cart_doc.get("items", []):
        rate   = flt(row.rate)
        qty    = flt(row.qty)
        if rate <= 0:
            rate = get_item_price(row.item_code)
        amount = flt(row.amount) or (rate * qty)

        # Fetch item image from Website Item first, then fall back through variant/template Item images.
        image = frappe.db.get_value("Website Item", {"item_code": row.item_code}, "website_image")
        if not image:
            image = frappe.db.get_value("Item", row.item_code, "image")

        template = frappe.db.get_value("Item", row.item_code, "variant_of")
        if not image and template:
            image = frappe.db.get_value("Website Item", {"item_code": template}, "website_image")
        if not image and template:
            image = frappe.db.get_value("Item", template, "image")
        image = image or ""
        route = frappe.db.get_value(
            "Website Item",
            {"item_code": row.item_code},
            "route"
        )

        if not route:
            if template:
                item_code = frappe.db.get_value("Item", template, "item_code")
                route = frappe.db.get_value(
                    "Website Item",
                    {"item_code": item_code},
                    "route"
                )

        items.append({
            # Raw values
            "item_code": row.item_code,
            "item_name": row.item_name,
            "description": row.description,
            "additional_notes": row.additional_notes,
            "route": route,
            "qty": qty,
            "uom": row.uom,
            "rate": rate,
            "amount": amount,
            # Formatted for display
            "formatted_rate": frappe.utils.fmt_money(rate),
            "formatted_amount": frappe.utils.fmt_money(amount),
            # Image
            "image": image,
        })
    return items


def get_item_price(item_code, price_list="Standard Selling"):
    """
    Fetch item rate from Item Price.
    Falls back to the lowest variant price for template items.
    """
    rate = frappe.db.get_value(
        "Item Price",
        {"item_code": item_code, "price_list": price_list, "selling": 1},
        "price_list_rate"
    )
    if rate:
        return flt(rate)

    variants = frappe.get_all(
        "Item",
        filters={"variant_of": item_code, "disabled": 0},
        pluck="name",
    )
    if variants:
        variant_rate = frappe.db.sql(
            """
            SELECT MIN(price_list_rate)
            FROM `tabItem Price`
            WHERE item_code IN %(variants)s
                AND price_list = %(price_list)s
                AND selling = 1
            """,
            {"variants": variants, "price_list": price_list},
        )
        if variant_rate and variant_rate[0][0]:
            return flt(variant_rate[0][0])

    return flt(rate)
# ─────────────────────────────────────────────
# REMOVE ITEM FROM CART
# ─────────────────────────────────────────────

@frappe.whitelist(allow_guest=True)
def remove_from_cart(item_code):
    """
    Remove a specific item from the current session cart.
    """
    session_key = get_session_key()

    cart_name = frappe.db.get_value(
        "Webshop Cart",
        {"session_key": session_key, "status": "Open"},
        "name"
    )
    if not cart_name:
        frappe.throw(_("No active cart found"))

    cart_doc = frappe.get_doc("Webshop Cart", cart_name)

    # Keep all items except the one to remove
    rows_to_keep = [row for row in cart_doc.get("items", []) if row.item_code != item_code]

    cart_doc.set("items", rows_to_keep)
    cart_doc.save(ignore_permissions=True)
    frappe.db.commit()

    return {
        "cart": cart_doc.name,
        "items": get_cart_items(cart_doc),
        "message": _("Item removed from cart")
    }
