import json
import re
from urllib.parse import urlsplit, urlunsplit

import frappe
from frappe.utils import get_url, strip_html_tags


DEFAULT_DESCRIPTION = (
    "Shop quality fashion and lifestyle products online with secure checkout, "
    "convenient delivery, and helpful customer support."
)

PRIVATE_ROUTES = {
    "cart",
    "customer_reviews",
    "checkout",
    "login",
    "logout",
    "my-account",
    "my-orders",
    "my_account",
    "order",
    "product-search",
    "search",
    "thank-you",
    "wishlist",
}

ROUTE_TITLES = {
    "": "Online Store",
    "storefront-home": "Online Store",
    "about": "About Us",
    "shop": "Shop All Products",
    "cart": "Your Cart",
    "checkout": "Checkout",
    "contact": "Contact Us",
    "faqs": "Frequently Asked Questions",
    "login": "Sign In",
    "my-account": "My Account",
    "my-orders": "My Orders",
    "my_account": "My Account",
    "privacy": "Privacy Policy",
    "shipping-and-returns": "Shipping and Returns",
    "support": "Customer Support",
    "terms": "Terms and Conditions",
    "thank-you": "Order Confirmed",
    "wishlist": "Wishlist",
}


def clean_text(value, limit=None):
    """Return compact, plain text suitable for metadata and structured data."""
    text = strip_html_tags(str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if limit and len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0].rstrip(".,;:-") + "…"
    return text


def absolute_url(value=""):
    if not value:
        return ""
    if str(value).startswith(("http://", "https://")):
        return str(value)
    return get_url(str(value))


def canonical_url(path):
    """Build a query-free canonical URL while preserving the configured origin."""
    path = (path or "").strip("/")
    if path == "storefront-home":
        path = ""
    url = get_url(path)
    parsed = urlsplit(url)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/", "", ""))


def json_for_html(value):
    """Serialize JSON-LD without allowing a value to close its script element."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def _site_name(context):
    name = clean_text(
        context.get("app_name")
        or frappe.db.get_single_value("Website Settings", "app_name")
    )
    if not name or name.lower() in {"frappe", "erpnext", "webshop"}:
        name = clean_text(
            frappe.db.get_value(
                "Website Item",
                {"published": 1, "brand": ["!=", ""]},
                "brand",
                order_by="modified desc",
            )
        ) or name
    return name or "Webshop"


def _site_image(context):
    return absolute_url(
        context.get("banner_image")
        or context.get("app_logo")
        or context.get("footer_logo")
    )


def _route_is_private(path):
    normalized = (path or "").strip("/").lower()
    first_segment = normalized.split("/", 1)[0]
    return normalized in PRIVATE_ROUTES or first_segment in PRIVATE_ROUTES


def update_website_context(context):
    """Finalize consistent SEO metadata for every Theme1 response."""
    path = (getattr(frappe.local, "path", None) or context.get("path") or "").strip("/")
    site_name = _site_name(context)
    canonical = canonical_url(path)
    tags = frappe._dict(context.get("metatags") or {})

    raw_title = clean_text(tags.get("title") or context.get("title") or ROUTE_TITLES.get(path))
    if path in {"", "storefront-home"} and raw_title.lower() in {"storefront home", "home"}:
        raw_title = ROUTE_TITLES["storefront-home"]
    elif path in ROUTE_TITLES and raw_title.lower().endswith(" page"):
        raw_title = ROUTE_TITLES[path]
    if not raw_title:
        raw_title = clean_text(path.replace("-", " ").replace("/", " - ").title()) or "Online Store"
    seo_title = raw_title if site_name.lower() in raw_title.lower() else f"{raw_title} | {site_name}"

    description = clean_text(
        tags.get("description")
        or context.get("description")
        or context.get("address")
        or DEFAULT_DESCRIPTION,
        160,
    )
    image = absolute_url(tags.get("image")) or _site_image(context)
    is_private = _route_is_private(path) or bool(context.get("seo_noindex"))

    # Remove Frappe's internal/general-purpose keys that should not render as
    # non-standard name="name" or name="url" tags.
    for nonstandard_key in ("name", "url", "custom_tag", "title", "image", "language"):
        tags.pop(nonstandard_key, None)
    tags.update(
        {
            "description": description,
            "robots": "noindex, nofollow" if is_private else "index, follow, max-image-preview:large",
            "og:title": seo_title,
            "og:description": description,
            "og:type": "product" if tags.get("og:type") == "product" else "website",
            "og:url": canonical,
            "og:site_name": site_name,
            "og:locale": (frappe.local.lang or "en").replace("-", "_"),
            "twitter:card": "summary_large_image" if image else "summary",
            "twitter:title": seo_title,
            "twitter:description": description,
        }
    )
    if image:
        tags.update({"og:image": image, "twitter:image": image})

    context.metatags = tags
    # Frappe assigns its own `canonical` value after website-context hooks run,
    # so keep the SEO value under a dedicated key used by the theme head.
    context.seo_canonical = canonical
    context.seo_title = seo_title
    context.title = seo_title

    if is_private:
        context.seo_json_ld = ""
        return

    graph = list(context.get("seo_schema_graph") or [])
    organization_id = f"{get_url().rstrip('/')}/#organization"
    website_id = f"{get_url().rstrip('/')}/#website"
    organization = {
        "@type": "Organization",
        "@id": organization_id,
        "name": site_name,
        "url": get_url().rstrip("/") + "/",
    }
    if _site_image(context):
        organization["logo"] = {"@type": "ImageObject", "url": _site_image(context)}

    webpage = {
        "@type": "WebPage",
        "@id": canonical + "#webpage",
        "url": canonical,
        "name": seo_title,
        "description": description,
        "isPartOf": {"@id": website_id},
        "about": {"@id": organization_id},
        "inLanguage": frappe.local.lang or "en",
    }
    if image:
        webpage["primaryImageOfPage"] = {"@type": "ImageObject", "url": image}

    graph[0:0] = [
        organization,
        {
            "@type": "WebSite",
            "@id": website_id,
            "url": get_url().rstrip("/") + "/",
            "name": site_name,
            "publisher": {"@id": organization_id},
            "inLanguage": frappe.local.lang or "en",
        },
        webpage,
    ]
    context.seo_json_ld = json_for_html({"@context": "https://schema.org", "@graph": graph})


def set_product_seo(website_item, context, variants):
    """Attach Product, Offer, and Breadcrumb schema to a Website Item page."""
    name = clean_text(website_item.web_item_name or website_item.item_name or website_item.item_code)
    description = clean_text(
        website_item.short_description
        or website_item.web_long_description
        or website_item.description,
        300,
    ) or f"Shop {name} online. View product details, available options, and current pricing."
    image = absolute_url(website_item.website_image)
    product_url = canonical_url(website_item.route)
    brand = clean_text(website_item.brand)

    if not variants:
        base_price = frappe.db.get_value(
            "Item Price",
            {"item_code": website_item.item_code, "selling": 1},
            ["price_list_rate", "currency"],
            as_dict=True,
            order_by="valid_from desc, modified desc",
        )
        is_stock_item = frappe.db.get_value("Item", website_item.item_code, "is_stock_item")
        stock_qty = sum(
            float(row.actual_qty or 0)
            for row in frappe.get_all(
                "Bin",
                filters={"item_code": website_item.item_code},
                fields=["actual_qty"],
            )
        )
        variants = [
            {
                "price": base_price.price_list_rate if base_price else None,
                "currency": base_price.currency if base_price else "",
                "available": not is_stock_item or stock_qty > 0,
            }
        ]

    priced_variants = [row for row in variants if row.get("price") not in (None, "")]
    prices = [float(row["price"]) for row in priced_variants]
    currency = next((row.get("currency") for row in priced_variants if row.get("currency")), "")
    available = any(row.get("available") for row in variants)

    product = {
        "@type": "Product",
        "@id": product_url + "#product",
        "name": name,
        "description": description,
        "url": product_url,
        "sku": website_item.item_code,
        "category": website_item.item_group,
        "mainEntityOfPage": {"@id": product_url + "#webpage"},
    }
    if image:
        product["image"] = [image]
    if brand:
        product["brand"] = {"@type": "Brand", "name": brand}
    if context.get("total_reviews") and context.get("average_rating"):
        product["aggregateRating"] = {
            "@type": "AggregateRating",
            "ratingValue": float(context.average_rating),
            "reviewCount": int(context.total_reviews),
            "bestRating": 5,
            "worstRating": 1,
        }

    if prices:
        if len(set(prices)) > 1:
            product["offers"] = {
                "@type": "AggregateOffer",
                "url": product_url,
                "priceCurrency": currency,
                "lowPrice": min(prices),
                "highPrice": max(prices),
                "offerCount": len(prices),
                "availability": "https://schema.org/InStock" if available else "https://schema.org/OutOfStock",
            }
        else:
            product["offers"] = {
                "@type": "Offer",
                "url": product_url,
                "priceCurrency": currency,
                "price": prices[0],
                "availability": "https://schema.org/InStock" if available else "https://schema.org/OutOfStock",
                "itemCondition": "https://schema.org/NewCondition",
            }

    breadcrumbs = [
        {"@type": "ListItem", "position": 1, "name": "Home", "item": get_url().rstrip("/") + "/"},
        {"@type": "ListItem", "position": 2, "name": "Shop", "item": absolute_url("/shop")},
    ]
    if website_item.item_group:
        breadcrumbs.append(
            {
                "@type": "ListItem",
                "position": 3,
                "name": website_item.item_group,
                "item": absolute_url(f"/shop?category={website_item.item_group}"),
            }
        )
    breadcrumbs.append(
        {"@type": "ListItem", "position": len(breadcrumbs) + 1, "name": name, "item": product_url}
    )

    context.metatags.update(
        {
            "title": name,
            "description": description,
            "image": image,
            "og:type": "product",
            "product:availability": "in stock" if available else "out of stock",
            "product:retailer_item_id": website_item.item_code,
        }
    )
    if brand:
        context.metatags["product:brand"] = brand
    if image:
        image_alt = clean_text(website_item.website_image_alt) or name
        context.metatags["og:image:alt"] = image_alt
        context.metatags["twitter:image:alt"] = image_alt
    if prices:
        context.metatags["product:price:amount"] = min(prices)
        context.metatags["product:price:currency"] = currency
    context.seo_schema_graph = [
        product,
        {"@type": "BreadcrumbList", "@id": product_url + "#breadcrumb", "itemListElement": breadcrumbs},
    ]
