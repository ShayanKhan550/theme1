app_name = "theme1"
app_title = "Theme1"
app_publisher = "M haroon Abbas"
app_description = "Frappe webshop Theme"
app_email = "walkin.logic@gmail.com"
app_license = "mit"

required_apps = ["webshop"]

jinja = {
    "methods": [
        "theme1.page_builder.get_storefront_product",
        "theme1.page_builder.get_storefront_category",
        "theme1.page_builder.get_storefront_reviews",
    ],
}

update_website_context = [
    "theme1.seo.update_website_context",
    "theme1.orders.update_orders_context",
]

doc_events = {
    "Item": {
        "onload": "theme1.overrides.item.onload",
        "validate": "theme1.overrides.item.validate",
        "after_save": "theme1.overrides.item.after_save",
        "on_update": "theme1.overrides.item.after_bulk_item_update",
    },
    "Item Review": {
        "after_insert": "theme1.page_builder.clear_storefront_home_cache",
        "on_update": "theme1.page_builder.clear_storefront_home_cache",
        "after_delete": "theme1.page_builder.clear_storefront_home_cache",
    },
}

doctype_js = {
    "Item": "public/js/item.js",
}

override_whitelisted_methods = {
    "webshop.webshop.shopping_cart.cart.get_cart_quotation": "theme1.theme1.shopping_cart.cart.get_cart_quotation",
    "webshop.webshop.shopping_cart.cart.update_cart": "theme1.theme1.shopping_cart.cart.update_cart",
    "webshop.webshop.shopping_cart.cart.place_order": "theme1.theme1.shopping_cart.cart.place_order",
    "webshop.webshop.shopping_cart.cart.update_cart_address": "theme1.theme1.shopping_cart.cart.update_cart_address",
    "webshop.webshop.shopping_cart.cart.get_shipping_addresses": "theme1.theme1.shopping_cart.cart.get_shipping_addresses",
    "webshop.webshop.shopping_cart.cart.get_billing_addresses": "theme1.theme1.shopping_cart.cart.get_billing_addresses",
    "webshop.webshop.shopping_cart.cart.apply_coupon_code": "theme1.theme1.shopping_cart.cart.apply_coupon_code",
    "webshop.webshop.shopping_cart.cart.remove_coupon_code": "theme1.theme1.shopping_cart.cart.remove_coupon_code",
    "webshop.webshop.shopping_cart.cart.apply_shipping_rule": "theme1.theme1.shopping_cart.cart.apply_shipping_rule",
    "webshop.webshop.shopping_cart.cart.request_for_quotation": "theme1.theme1.shopping_cart.cart.request_for_quotation",
    "webshop.webshop.variant_selector.utils.get_attributes_and_values": "theme1.overrides.variant_utils.get_attributes_and_values",
}

override_doctype_class = {
    "Website Item": "theme1.overrides.website_item.WebsiteItem",
}

fixtures = [
    {
        "dt": "Custom Field",
        "filters": [
            [
                "name",
                "in",
                [
                    "Item-publish_in_website",
                    "Item-published_in_website",
                    "Item-shop_on_whatsapp",
                    "Item-whatsapp_product_url",
                    "Webshop Settings-whatsapp_number",
                    "Webshop Settings-whatsapp_api_token",
                    "Webshop Settings-whatsapp_phone_id",
                ],
            ],
        ],
    },
    {
        "dt": "Web Page",
        "filters": [
            [
                "name",
                "in",
                [
                    "storefront-home",
                    "about-page",
                    "support-page",
                    "terms-page",
                    "privacy-page",
                    "contact-page",
                    "shipping-returns-page",
                    "faqs-page",
                ],
            ],
        ],
    },
]

after_install = "theme1.install.after_install"
before_migrate = "theme1.install.ensure_module_definition"
before_uninstall = "theme1.install.before_uninstall"
