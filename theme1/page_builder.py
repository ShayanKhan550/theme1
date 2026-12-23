import frappe


MANAGED_CONTENT_PAGES = {
    "about": "about-page",
    "support": "support-page",
    "terms": "terms-page",
    "privacy": "privacy-page",
    "contact": "contact-page",
    "faqs": "faqs-page",
    "shipping_and_returns": "shipping-returns-page",
}


def clear_storefront_home_cache(doc=None, method=None):
    """Refresh the Page Builder homepage whenever a real review changes."""
    from frappe.website.utils import clear_cache

    clear_cache("storefront-home")


def set_managed_page_context(context, page_key):
    """Render a Desk-managed Web Page inside an existing themed public route."""
    from frappe.website.doctype.web_page.web_page import get_web_blocks_html

    page_name = MANAGED_CONTENT_PAGES.get(page_key)
    if not page_name or not frappe.db.exists("Web Page", page_name):
        raise frappe.DoesNotExistError(f"Managed page is not configured: {page_key}")

    page = frappe.get_doc("Web Page", page_name)
    output = get_web_blocks_html(page.page_blocks)
    context.page_builder_html = output.html
    context.page_builder_scripts = output.scripts
    context.page_builder_styles = output.styles
    context.title = page.title
    context.metatags = {
        "title": page.meta_title or page.title,
        "description": page.meta_description or "",
        "image": page.meta_image or "",
    }
    context.no_cache = 1
    return context


def _format_price(amount, currency=None):
    if amount in (None, ""):
        return ""

    symbol = "Rs" if (currency or "").upper() in ("PKR", "RS", "RS.") else (currency or "")
    return f"{symbol} {float(amount):,.2f}".strip()


def get_storefront_product(website_item_name):
    """Return product-card data for a Website Item selected in Page Builder."""
    if not website_item_name or not frappe.db.exists("Website Item", website_item_name):
        return None

    website_item = frappe.get_cached_doc("Website Item", website_item_name)
    item_code = website_item.item_code
    variants_raw = frappe.get_all(
        "Item",
        filters={"variant_of": item_code, "disabled": 0},
        fields=["name", "item_name", "image", "is_stock_item"],
        order_by="name asc",
    )
    variant_codes = [variant.name for variant in variants_raw]
    sellable_codes = [item_code] + variant_codes

    prices = frappe.get_all(
        "Item Price",
        filters={"item_code": ["in", sellable_codes], "price_list": "Standard Selling"},
        fields=["item_code", "price_list_rate", "currency"],
    )
    prices = [price for price in prices if price.price_list_rate not in (None, "")]
    price_map = {price.item_code: price for price in prices}

    stock_qty_map = {code: 0.0 for code in sellable_codes}
    if sellable_codes:
        for stock_row in frappe.get_all(
            "Bin",
            filters={"item_code": ["in", sellable_codes]},
            fields=["item_code", "actual_qty"],
        ):
            stock_qty_map[stock_row.item_code] += frappe.utils.flt(stock_row.actual_qty)

    website_variants = frappe.get_all(
        "Website Item",
        filters={"item_code": ["in", variant_codes]},
        fields=["item_code", "website_image", "route"],
    ) if variant_codes else []
    website_variant_map = {variant.item_code: variant for variant in website_variants}

    variant_attr_rows = frappe.get_all(
        "Item Variant Attribute",
        filters={"parent": ["in", variant_codes]},
        fields=["parent", "attribute", "attribute_value"],
    ) if variant_codes else []
    variant_attr_map = {}
    for row in variant_attr_rows:
        if row.attribute and row.attribute_value:
            variant_attr_map.setdefault(row.parent, {})[row.attribute] = row.attribute_value

    variants = []
    attribute_options = {}
    for variant in variants_raw:
        variant_price = price_map.get(variant.name)
        website_variant = website_variant_map.get(variant.name) or {}
        attributes = variant_attr_map.get(variant.name, {})
        available = not variant.is_stock_item or stock_qty_map.get(variant.name, 0) > 0

        for attribute, value in attributes.items():
            options = attribute_options.setdefault(attribute, [])
            if value not in options:
                options.append(value)

        variants.append(
            frappe._dict(
                item_code=variant.name,
                name=variant.item_name,
                attributes=attributes,
                image=website_variant.get("website_image") or variant.image,
                route=website_variant.get("route") or "",
                price=variant_price.price_list_rate if variant_price else None,
                currency=variant_price.currency if variant_price else "",
                price_str=(
                    _format_price(variant_price.price_list_rate, variant_price.currency)
                    if variant_price else ""
                ),
                stock_qty=stock_qty_map.get(variant.name, 0),
                available=available,
            )
        )

    variants.sort(
        key=lambda variant: (
            not variant.available,
            variant.price in (None, ""),
            frappe.utils.flt(variant.price),
            variant.item_code,
        )
    )
    attribute_options = {
        attribute: sorted(options)
        for attribute, options in attribute_options.items()
    }

    parent_is_stock_item = bool(frappe.db.get_value("Item", item_code, "is_stock_item"))
    available = (
        any(variant.available for variant in variants)
        if variants
        else (not parent_is_stock_item or stock_qty_map.get(item_code, 0) > 0)
    )

    priced_variants = [
        variant for variant in variants
        if variant.available and variant.price not in (None, "")
    ] or [variant for variant in variants if variant.price not in (None, "")]
    price = (
        min(priced_variants, key=lambda variant: frappe.utils.flt(variant.price))
        if priced_variants else price_map.get(item_code)
    )

    wished = (
        frappe.session.user != "Guest"
        and frappe.db.exists(
            "Wishlist Item",
            {"parent": frappe.session.user, "item_code": item_code},
        )
    )

    return frappe._dict(
        item_code=item_code,
        item_name=website_item.item_name,
        web_item_name=getattr(website_item, "web_item_name", None) or website_item.item_name,
        route=website_item.route or "",
        image=website_item.website_image,
        item_group=website_item.item_group,
        price=price.get("price", price.get("price_list_rate")) if price else None,
        currency=price.get("currency") if price else "",
        price_str=(
            price.get("price_str")
            or _format_price(price.get("price", price.get("price_list_rate")), price.get("currency"))
            if price else ""
        ),
        badge="",
        available=available,
        wished=bool(wished),
        has_variants=bool(variant_codes),
        attributes=attribute_options,
        variants=variants,
    )


def get_storefront_category(item_group_name):
    """Return category-card data for an Item Group selected in Page Builder."""
    if not item_group_name or not frappe.db.exists("Item Group", item_group_name):
        return None

    group = frappe.get_cached_doc("Item Group", item_group_name)
    group_names = [group.name]
    if group.lft and group.rgt:
        group_names.extend(
            frappe.get_all(
                "Item Group",
                filters={"lft": [">", group.lft], "rgt": ["<", group.rgt]},
                pluck="name",
            )
        )

    count = frappe.db.count(
        "Website Item",
        filters={"published": 1, "item_group": ["in", group_names]},
    )
    image = group.image
    if not image:
        image = frappe.db.get_value(
            "Website Item",
            {"published": 1, "item_group": ["in", group_names], "website_image": ["is", "set"]},
            "website_image",
        )

    return frappe._dict(
        name=group.name,
        title=group.item_group_name or group.name,
        image=image,
        count=count,
    )


def get_storefront_reviews(limit=3):
    """Return the newest real product reviews for published Website Items."""
    if not frappe.db.get_single_value("Webshop Settings", "enable_reviews"):
        return []

    limit = max(1, min(frappe.utils.cint(limit or 3), 12))
    rows = frappe.get_all(
        "Item Review",
        fields=[
            "name",
            "website_item",
            "user",
            "customer",
            "review_title",
            "comment",
            "rating",
            "published_on",
            "creation",
        ],
        order_by="creation desc",
        limit=limit * 3,
    )

    reviews = []
    for row in rows:
        website_item = frappe.db.get_value(
            "Website Item",
            {"name": row.website_item, "published": 1},
            ["item_name", "route"],
            as_dict=True,
        )
        if not website_item:
            continue

        reviewer = row.customer
        if not reviewer and row.user and row.user != "Guest":
            reviewer = frappe.db.get_value("User", row.user, "full_name")
        reviewer = reviewer or "Verified Customer"
        rating = max(0, min(round(frappe.utils.flt(row.rating) * 5), 5))

        reviews.append(
            frappe._dict(
                name=reviewer,
                avatar=frappe.utils.get_abbr(reviewer),
                rating=rating,
                title=row.review_title or "",
                text=row.comment or row.review_title or "",
                published_on=row.published_on or frappe.utils.formatdate(row.creation),
                product_name=website_item.item_name,
                product_url=f"/{website_item.route}" if website_item.route else "",
            )
        )
        if len(reviews) >= limit:
            break

    return reviews
