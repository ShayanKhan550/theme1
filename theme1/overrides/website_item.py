import frappe
from frappe import _
from webshop.webshop.doctype.website_item.website_item import WebsiteItem as BaseWebsiteItem
from webshop.webshop.doctype.item_review.item_review import get_item_reviews
from webshop.webshop.shopping_cart.cart import _set_price_list, get_party
from webshop.webshop.variant_selector.item_variants_cache import ItemVariantsCacheManager
from webshop.webshop.doctype.override_doctype.item_group import get_parent_item_groups, invalidate_cache_for
from frappe.website.doctype.website_slideshow.website_slideshow import get_slideshow
from erpnext.utilities.product import get_price
from theme1.seo import set_product_seo


def format_price(amount, currency=None):
    if amount in (None, ""):
        return ""

    symbol = "Rs" if (currency or "").upper() in ("PKR", "RS", "RS.") else (currency or "")
    return f"{symbol} {float(amount):,.2f}".strip()


class WebsiteItem(BaseWebsiteItem):
    website = frappe._dict(
        page_title_field="web_item_name",
        condition_field="published",
        template="theme1/templates/generators/item/item.html",
        no_cache=1,
    )

    def get_context(self, context):
        # Start with original context
        context = super().get_context(context)

        # ─────────────────────────────
        # Get all variants of the product
        # ─────────────────────────────
        template_code = self.item_code

        # Step 1: Fetch all variant items
        variants_raw = frappe.get_all(
            "Item",
            filters={"variant_of": template_code, "disabled": 0},
            fields=["name", "item_name", "image", "is_stock_item"]
        )
        variant_codes = [v["name"] for v in variants_raw]

        stock_qty_map = {code: 0.0 for code in variant_codes}
        if variant_codes:
            for stock_row in frappe.get_all(
                "Bin",
                filters={"item_code": ["in", variant_codes]},
                fields=["item_code", "actual_qty"],
            ):
                stock_qty_map[stock_row.item_code] += frappe.utils.flt(stock_row.actual_qty)

        # Step 2: Fetch Website Items for variants (images + routes)
        website_variants = frappe.get_all(
            "Website Item",
            filters={"item_code": ["in", variant_codes], "published": 1},
            fields=["item_code", "website_image", "route"]
        )
        website_variant_map = {w["item_code"]: w for w in website_variants}

        # Step 3: Fetch prices for all variants
        prices = frappe.get_all(
            "Item Price",
            filters={"item_code": ["in", variant_codes], "price_list": "Standard Selling"},
            fields=["item_code", "price_list_rate", "currency"]
        )
        price_map = {p["item_code"]: p for p in prices}

        # Step 4: Fetch variant attributes
        # e.g. { "ITEM-001-RED-M": { "Colour": "Red", "Size": "M" } }
        variant_attrs = frappe.get_all(
            "Item Variant Attribute",
            filters={"parent": ["in", variant_codes]},
            fields=["parent", "attribute", "attribute_value"]
        )
        variant_attr_map = {}
        for va in variant_attrs:
            variant_attr_map.setdefault(va["parent"], {})[va["attribute"]] = va["attribute_value"]

        # Step 5: Build full variant list
        all_variants = []
        for v in variants_raw:
            v_code = v["name"]
            v_price = price_map.get(v_code, {})
            w_item = website_variant_map.get(v_code, {})
            attrs = variant_attr_map.get(v_code, {})
            price_str = format_price(v_price.get("price_list_rate"), v_price.get("currency"))
            stock_qty = stock_qty_map.get(v_code, 0.0)
            available = not v.get("is_stock_item") or stock_qty > 0

            all_variants.append({
                "item_code": v_code,
                "item_name": v.get("item_name"),
                "attributes": attrs,
                "image": w_item.get("website_image") or v.get("image"),
                "route": w_item.get("route") or "",
                "price": v_price.get("price_list_rate"),
                "currency": v_price.get("currency") or "",
                "price_str": price_str,
                "formatted_price": price_str,
                "stock_qty": stock_qty,
                "available": available,
            })

        # Step 6: Build attribute options map
        # e.g. { "Size": ["S", "M", "L"], "Colour": ["Red", "Blue"] }
        attr_options = {}
        for v in all_variants:
            for attr_name, attr_val in v["attributes"].items():
                options = attr_options.setdefault(attr_name, [])
                if attr_val not in options:
                    options.append(attr_val)
        attr_options = {k: sorted(v) for k, v in attr_options.items()}

        # Step 7: Build attribute → variant_code lookup for JS
        # e.g. { "Colour:Red|Size:M": "ITEM-001-RED-M" }
        attribute_variant_map = {}
        for v in all_variants:
            if v["attributes"]:
                key = "|".join(
                    f"{k}:{v['attributes'][k]}"
                    for k in sorted(v["attributes"].keys())
                )
                attribute_variant_map[key] = v["item_code"]

        # ─────────────────────────────
        # Inject into context
        # ─────────────────────────────
        context.all_variants        = all_variants           # full list
        context.attr_options        = attr_options           # { "Size": [...] }
        context.attribute_variant_map = attribute_variant_map  # for JS switching
        context.variant_price_map   = {                      # prices for JS
            v["item_code"]: {
                "price": v["price"],
                "currency": v["currency"],
                "price_str": v["price_str"],
                "formatted_price": v["formatted_price"],
            }
            for v in all_variants
        }
        context.variant_stock_map = {
            v["item_code"]: {
                "available": v["available"],
                "stock_qty": v["stock_qty"],
            }
            for v in all_variants
        }
        context.product_available = any(v["available"] for v in all_variants)
        context.wished = (
            frappe.session.user != "Guest"
            and frappe.db.exists(
                "Wishlist Item",
                {"parent": frappe.session.user, "item_code": template_code},
            )
        )

        # Keep the final product-detail section useful even when recommendations
        # have not been curated manually. Fall back to other published products
        # from the same item group.
        if not context.get("recommended_items"):
            context.recommended_items = frappe.get_all(
                "Website Item",
                filters={
                    "name": ["!=", self.name],
                    "item_group": self.item_group,
                    "published": 1,
                },
                fields=[
                    "item_code",
                    "route",
                    "web_item_name as website_item_name",
                    "website_image as website_item_thumbnail",
                ],
                order_by="modified desc",
                limit=4,
            )
        if not context.get("recommended_items"):
            context.recommended_items = frappe.get_all(
                "Website Item",
                filters={"name": ["!=", self.name], "published": 1},
                fields=[
                    "item_code",
                    "route",
                    "web_item_name as website_item_name",
                    "website_image as website_item_thumbnail",
                ],
                order_by="modified desc",
                limit=4,
            )
        for related_item in context.get("recommended_items") or []:
            if related_item.get("price_info"):
                continue
            related_price = frappe.get_all(
                "Item Price",
                filters={"item_code": related_item.item_code, "selling": 1},
                fields=["price_list_rate", "currency"],
                order_by="valid_from desc, modified desc",
                limit=1,
            )
            if related_price:
                related_item.price_info = frappe._dict(
                    formatted_price=format_price(
                        related_price[0].price_list_rate,
                        related_price[0].currency,
                    )
                )
        # Complete product social metadata and schema.org structured data.
        set_product_seo(self, context, all_variants)
        context.custom_footer = _("Thank you for visiting our enhanced webshop!") 

        # ------------------------------------------------------
        # 1️⃣1️⃣ Safe Tabs Handling (FIXED ERROR)
        # ------------------------------------------------------
        # tabs = context.get("tabs")

        # if not isinstance(tabs, list):
        #     tabs = []

        # tabs.append({
        #     "title": _("Promotions"),
        #     "content": "<p>Check out our latest offers!</p>"
        # })

        # context["tabs"] = tabs

        return context

    def validate(self):
        super().validate()
