# theme1/www/shop.py

import frappe

no_cache = 1


def format_price(amount, currency=None):
    if amount in (None, ""):
        return ""

    symbol = "Rs" if (currency or "").upper() in ("PKR", "RS", "RS.") else (currency or "")
    return f"{symbol} {float(amount):,.2f}".strip()


def get_price_filter_value(param_name):
    value = frappe.form_dict.get(param_name)
    if value in (None, ""):
        return None

    value = frappe.utils.flt(value)
    return value if value >= 0 else None


def get_selected_attribute_filters():
    selected_filters = {}
    for attr in frappe.db.get_all("Item Attribute", filters={"disabled": 0}, pluck="attribute_name"):
        param_name = attr.lower()
        value = frappe.form_dict.get(param_name)
        if value:
            selected_filters[attr] = value

    return selected_filters


def get_available_attribute_filters(items):
    item_codes = [i.get("item_code") or i.get("name") for i in items if i.get("item_code") or i.get("name")]
    if not item_codes:
        return {}

    variant_codes = frappe.get_all(
        "Item",
        filters={"variant_of": ["in", item_codes], "disabled": 0},
        pluck="name",
    )

    attribute_rows = frappe.get_all(
        "Item Variant Attribute",
        filters={"parent": ["in", item_codes + variant_codes]},
        fields=["attribute", "attribute_value"],
    )

    used_values = {}
    for row in attribute_rows:
        if row.attribute and row.attribute_value:
            used_values.setdefault(row.attribute, set()).add(row.attribute_value)

    if not used_values:
        return {}

    attribute_order = frappe.db.get_all(
        "Item Attribute",
        filters={"disabled": 0, "attribute_name": ["in", list(used_values)]},
        fields=["name", "attribute_name"],
        order_by="idx asc, attribute_name asc",
    )

    attribute_filters = {}
    for attr in attribute_order:
        values = frappe.db.get_all(
            "Item Attribute Value",
            filters={"parent": attr.name, "attribute_value": ["in", list(used_values[attr.attribute_name])]},
            fields=["attribute_value", "abbr"],
            order_by="idx asc",
        )
        known_values = {value.attribute_value for value in values}
        for value in sorted(used_values[attr.attribute_name] - known_values):
            values.append({"attribute_value": value, "abbr": ""})

        if values:
            attribute_filters[attr.attribute_name] = values

    return attribute_filters


def get_item_group_filter_values(category):
    if not frappe.db.exists("Item Group", category):
        return [category]

    groups = [category]
    pending = [category]
    while pending:
        children = frappe.get_all(
            "Item Group",
            filters={"parent_item_group": ["in", pending]},
            pluck="name",
        )
        children = [child for child in children if child not in groups]
        groups.extend(children)
        pending = children

    return groups


def get_top_item_group(item_group, root_group="Clothing"):
    current = item_group
    seen = set()

    while current and current not in seen:
        seen.add(current)
        parent = frappe.db.get_value("Item Group", current, "parent_item_group")
        if parent == root_group:
            return current
        current = parent

    return item_group


def get_category_options():
    used_groups = frappe.get_all(
        "Website Item",
        filters={"published": 1, "item_group": ["is", "set"]},
        pluck="item_group",
        distinct=True,
    )
    if not used_groups:
        return ["All"]

    root_group = "Clothing" if frappe.db.exists("Item Group", "Clothing") else None
    if not root_group:
        return ["All"] + sorted(used_groups)

    top_groups = list(
        dict.fromkeys(
            get_top_item_group(group, root_group)
            for group in used_groups
            if group
        )
    )

    group_order = frappe.get_all(
        "Item Group",
        filters={"name": ["in", top_groups]},
        fields=["name", "creation"],
        order_by="creation asc",
    )
    options = [group.name for group in group_order]

    return ["All"] + options


def get_template_display_price_map(items):
    template_codes = [i["name"] for i in items]
    if not template_codes:
        return {}

    variants = frappe.get_all(
        "Item",
        filters={"variant_of": ["in", template_codes], "disabled": 0},
        fields=["name", "variant_of"],
    )
    variant_codes = [v["name"] for v in variants]
    all_codes = template_codes + variant_codes

    prices = frappe.get_all(
        "Item Price",
        filters={"item_code": ["in", all_codes], "price_list": "Standard Selling"},
        fields=["item_code", "price_list_rate", "currency"],
    )
    price_map = {p["item_code"]: p for p in prices}

    variants_by_template = {}
    for variant in variants:
        variants_by_template.setdefault(variant["variant_of"], []).append(variant["name"])

    display_price_map = {}
    for template_code in template_codes:
        display_price = price_map.get(template_code)
        variant_prices = [
            price_map.get(variant_code)
            for variant_code in variants_by_template.get(template_code, [])
            if price_map.get(variant_code)
            and price_map.get(variant_code).get("price_list_rate") not in (None, "")
        ]

        if variant_prices:
            display_price = min(
                variant_prices,
                key=lambda price: frappe.utils.flt(price.get("price_list_rate")),
            )

        display_price_map[template_code] = display_price or {}

    return display_price_map


def get_template_price_options_map(items):
    template_codes = [i["name"] for i in items]
    if not template_codes:
        return {}

    variants = frappe.get_all(
        "Item",
        filters={"variant_of": ["in", template_codes], "disabled": 0},
        fields=["name", "variant_of"],
    )
    variant_codes = [v["name"] for v in variants]
    all_codes = template_codes + variant_codes

    prices = frappe.get_all(
        "Item Price",
        filters={"item_code": ["in", all_codes], "price_list": "Standard Selling"},
        fields=["item_code", "price_list_rate"],
    )
    price_map = {
        p["item_code"]: frappe.utils.flt(p["price_list_rate"])
        for p in prices
        if p.get("price_list_rate") not in (None, "")
    }

    price_options_map = {template_code: [] for template_code in template_codes}
    for template_code in template_codes:
        if template_code in price_map:
            price_options_map[template_code].append(price_map[template_code])

    for variant in variants:
        variant_price = price_map.get(variant["name"])
        if variant_price is not None:
            price_options_map.setdefault(variant["variant_of"], []).append(variant_price)

    return price_options_map


def filter_items_by_price(items, min_price=None, max_price=None):
    if min_price is None and max_price is None:
        return items

    price_options_map = get_template_price_options_map(items)
    filtered_items = []

    for item in items:
        prices = price_options_map.get(item["name"], [])
        if not prices:
            continue

        has_price_in_range = any(
            (min_price is None or price >= min_price)
            and (max_price is None or price <= max_price)
            for price in prices
        )
        if has_price_in_range:
            filtered_items.append(item)

    return filtered_items


def get_price_bounds(items):
    price_options_map = get_template_price_options_map(items)
    prices = [
        price
        for price_options in price_options_map.values()
        for price in price_options
    ]

    if not prices:
        return {"min": None, "max": None}

    return {"min": min(prices), "max": max(prices)}


def get_template_stock_map(template_codes, variants):
    stock_map = {code: False for code in template_codes}
    if not template_codes:
        return stock_map

    item_to_template = {code: code for code in template_codes}
    for variant in variants:
        item_to_template[variant["name"]] = variant["variant_of"]

    non_stock_items = frappe.get_all(
        "Item",
        filters={
            "name": ["in", list(item_to_template)],
            "disabled": 0,
            "is_stock_item": 0,
        },
        pluck="name",
    )
    for item_code in non_stock_items:
        template_code = item_to_template.get(item_code)
        if template_code:
            stock_map[template_code] = True

    item_stock_qty_map = get_item_stock_qty_map(item_to_template)
    for item_code, actual_qty in item_stock_qty_map.items():
        if actual_qty <= 0:
            continue

        template_code = item_to_template.get(item_code)
        if template_code:
            stock_map[template_code] = True

    return stock_map


def get_item_stock_qty_map(item_codes):
    item_codes = list(item_codes or [])
    stock_qty_map = {code: 0.0 for code in item_codes}
    if not item_codes:
        return stock_qty_map

    for row in frappe.get_all(
        "Bin",
        filters={"item_code": ["in", item_codes]},
        fields=["item_code", "actual_qty"],
    ):
        stock_qty_map[row.item_code] += frappe.utils.flt(row.actual_qty)

    return stock_qty_map


def sort_items_by_display_price(items, descending=False):
    display_price_map = get_template_display_price_map(items)

    def price_sort_key(item):
        price = display_price_map.get(item["name"], {}).get("price_list_rate")
        has_no_price = price in (None, "")
        return (has_no_price, frappe.utils.flt(price))

    return sorted(items, key=price_sort_key, reverse=descending)


def get_filtered_items(
    category=None,
    attribute_filters=None,
    order_by="creation desc",
    min_price=None,
    max_price=None,
    search=None,
):
    # Base filter
    filters = [["Item", "published_in_website", "=", 1]]

    if category and category.lower() not in ("all", ""):
        filters.append(["Item", "item_group", "in", get_item_group_filter_values(category)])

    or_filters = None
    if search:
        search_pattern = f"%{search}%"
        or_filters = [
            ["Item", "item_name", "like", search_pattern],
            ["Item", "item_code", "like", search_pattern],
        ]

    all_items = frappe.get_all(
        "Item",
        filters=filters,
        or_filters=or_filters,
        fields=["*"],
        order_by=order_by,
    )

    attribute_filters = attribute_filters or {}

    if not attribute_filters:
        item_codes = [i["name"] for i in all_items]
        website_items = frappe.get_all(
            "Website Item",
            filters={"item_code": ["in", item_codes]},
            fields=["*"]
        )
        website_item_map = {w["item_code"]: w for w in website_items}
        for item in all_items:
            item["website_data"] = website_item_map.get(item["name"], {})
        return filter_items_by_price(all_items, min_price, max_price)

    # Get variants matching ALL selected attributes (AND logic)
    matched_variants = None
    for attribute, value in attribute_filters.items():
        matching = set(frappe.get_all(
            "Item Variant Attribute",
            filters={"attribute": attribute, "attribute_value": value},
            pluck="parent"
        ))
        matched_variants = matching if matched_variants is None else matched_variants.intersection(matching)

    if not matched_variants:
        return []

    parent_templates = set(frappe.get_all(
        "Item",
        filters={"name": ["in", list(matched_variants)]},
        pluck="variant_of"
    ))

    filtered_items = [item for item in all_items if item["name"] in parent_templates]
    filtered_items = filter_items_by_price(filtered_items, min_price, max_price)

    filtered_codes = [i["name"] for i in filtered_items]
    website_items = frappe.get_all(
        "Website Item",
        filters={"item_code": ["in", filtered_codes]},
        fields=["*"]
    )
    website_item_map = {w["item_code"]: w for w in website_items}

    for item in filtered_items:
        website_data = website_item_map.get(item["name"], {})
        item["website_data"] = website_data
        item["route"] = website_data.get("route") or ""
        item["website_image"] = website_data.get("website_image") or item.get("image") or ""

    return filtered_items


def get_context(context):
    try:
        # ─────────────────────────────
        # URL params
        # ─────────────────────────────
        category = frappe.form_dict.get("category")
        sort     = frappe.form_dict.get("sort") or "Newest"
        selected_attribute_filters = get_selected_attribute_filters()
        selected_min_price = get_price_filter_value("min_price")
        selected_max_price = get_price_filter_value("max_price")
        search = frappe.utils.cstr(frappe.form_dict.get("q") or "").strip()[:100]
        availability = frappe.utils.cstr(frappe.form_dict.get("availability") or "").strip()
        if availability not in ("in_stock", "out_of_stock"):
            availability = ""
        page     = frappe.utils.cint(frappe.form_dict.get("page") or 1)
        if page < 1:
            page = 1

        context.sort_options = ["Newest", "Oldest", "Name: A-Z", "Name: Z-A", "Price: Low to High", "Price: High to Low"]
        context.selected_sort = sort if sort in context.sort_options else "Newest"

        # ─────────────────────────────
        # Show all products on /shop (avoid hiding items on page 2)
        # ─────────────────────────────
        per_page = 100

        # ─────────────────────────────
        # Categories
        # ─────────────────────────────
        try:
            context.category_options = get_category_options()
        except Exception as e:
            frappe.log_error(str(e), "Shop Page - Fetch Item Groups")
            context.category_options = ["All"]

        if not category or category.lower() in ("all", ""):
            category = "All"
        context.selected_category = category

        # ─────────────────────────────
        # Sorting
        # ─────────────────────────────
        price_sort_descending = False
        if context.selected_sort == "Newest":
            order_by = "modified desc"
        elif context.selected_sort == "Oldest":
            order_by = "creation asc"
        elif context.selected_sort == "Name: Z-A":
            order_by = "item_name desc"
        elif context.selected_sort == "Price: Low to High":
            order_by = "modified desc"
        elif context.selected_sort == "Price: High to Low":
            order_by = "modified desc"
            price_sort_descending = True
        else:
            order_by = "item_name asc"

        context.selected_fabric = frappe.form_dict.get("fabric") or ""
        context.selected_colour = frappe.form_dict.get("colour") or ""
        context.selected_size   = frappe.form_dict.get("size") or ""
        context.selected_min_price = "" if selected_min_price is None else selected_min_price
        context.selected_max_price = "" if selected_max_price is None else selected_max_price
        context.selected_search = search
        context.selected_availability = availability

        # ─────────────────────────────
        # Step 1: Fetch all matching templates (full unsliced list)
        # ─────────────────────────────
        unpriced_templates = get_filtered_items(
            category=category,
            attribute_filters=selected_attribute_filters,
            order_by=order_by,
            search=search,
        )
        context.price_bounds = get_price_bounds(unpriced_templates)
        all_templates = filter_items_by_price(
            unpriced_templates,
            min_price=selected_min_price,
            max_price=selected_max_price,
        )
        if availability and all_templates:
            all_template_codes = [item["item_code"] for item in all_templates]
            all_variants = frappe.get_all(
                "Item",
                filters={"variant_of": ["in", all_template_codes], "disabled": 0},
                fields=["name", "variant_of"],
            )
            availability_map = get_template_stock_map(all_template_codes, all_variants)
            show_in_stock = availability == "in_stock"
            all_templates = [
                item for item in all_templates
                if availability_map.get(item["item_code"], False) == show_in_stock
            ]
        if context.selected_sort in ("Price: Low to High", "Price: High to Low"):
            all_templates = sort_items_by_display_price(
                all_templates,
                descending=price_sort_descending,
            )
        context.attribute_filters = get_available_attribute_filters(all_templates)
        active_filters = []
        if category != "All":
            active_filters.append({"param": "category", "label": category})
        if search:
            active_filters.append({"param": "q", "label": f'Search: “{search}”'})
        if availability:
            active_filters.append({
                "param": "availability",
                "label": "In stock" if availability == "in_stock" else "Out of stock",
            })
        if selected_min_price is not None or selected_max_price is not None:
            minimum = format_price(selected_min_price, "PKR") if selected_min_price is not None else "Any"
            maximum = format_price(selected_max_price, "PKR") if selected_max_price is not None else "Any"
            active_filters.append({"param": "price", "label": f"Price: {minimum} – {maximum}"})
        for attribute, value in selected_attribute_filters.items():
            active_filters.append({"param": attribute.lower(), "label": f"{attribute}: {value}"})
        context.active_filters = active_filters
        context.active_filter_count = len(active_filters)

        # ─────────────────────────────
        # Pagination calculations
        # ─────────────────────────────
        total_items  = len(all_templates)
        total_pages  = max(1, -(-total_items // per_page))  # ceiling division
        page         = min(page, total_pages)               # clamp to valid range
        start        = (page - 1) * per_page
        end          = start + per_page
        templates    = all_templates[start:end]             # slice for current page

        context.current_page  = page
        context.total_pages   = total_pages
        context.per_page      = per_page
        context.total_items   = total_items
        context.has_prev      = page > 1
        context.has_next      = page < total_pages
        context.prev_page     = page - 1
        context.next_page     = page + 1

        # ─────────────────────────────
        # Step 2: Variants for current page only
        # ─────────────────────────────
        template_codes = [t["item_code"] for t in templates]

        variants = frappe.get_all(
            "Item",
            filters={"variant_of": ["in", template_codes], "disabled": 0},
            fields=["*"]
        )
        variant_codes = [v["name"] for v in variants]

        # ─────────────────────────────
        # Step 3: Website Item info for variants
        # ─────────────────────────────
        website_variants = frappe.get_all(
            "Website Item",
            filters={"item_code": ["in", variant_codes]},
            fields=["*"]
        )
        website_variant_map = {w["item_code"]: w for w in website_variants}

        # ─────────────────────────────
        # Step 4: Prices (templates + variants)
        # ─────────────────────────────
        all_codes = template_codes + variant_codes
        prices = frappe.get_all(
            "Item Price",
            filters={"item_code": ["in", all_codes], "price_list": "Standard Selling"},
            fields=["item_code", "price_list_rate", "currency"]
        )
        price_map = {p["item_code"]: p for p in prices}

        # ─────────────────────────────
        # Step 5: Item Variant Attributes
        # ─────────────────────────────
        variant_attrs = frappe.get_all(
            "Item Variant Attribute",
            filters={"parent": ["in", variant_codes]},
            fields=["parent", "attribute", "attribute_value"]
        )
        variant_attr_map = {}
        for va in variant_attrs:
            variant_attr_map.setdefault(va["parent"], {})[va["attribute"]] = va["attribute_value"]

        variant_stock_qty_map = get_item_stock_qty_map(variant_codes)

        # ─────────────────────────────
        # Step 6: Build variants map
        # ─────────────────────────────
        variants_by_template   = {}
        attributes_by_template = {}

        for t_code in template_codes:
            variant_info = []
            attr_map     = {}

            template_doc = frappe.get_doc("Item", t_code)
            for attr in template_doc.attributes or []:
                name = attr.get("attribute")
                val  = attr.get("default_value") or None
                if name:
                    if val:
                        attr_map.setdefault(name, set()).add(val)
                    else:
                        attr_map.setdefault(name, set())

            for v in variants:
                if v["variant_of"] != t_code:
                    continue

                attrs        = variant_attr_map.get(v["name"], {})
                v_price_info = price_map.get(v["name"], {})
                stock_qty    = variant_stock_qty_map.get(v["name"], 0.0)
                available    = not v.get("is_stock_item") or stock_qty > 0

                for k, val in attrs.items():
                    attr_map.setdefault(k, set()).add(val)

                variant_info.append({
                    "item_code":  v["name"],
                    "name":       v.get("item_name"),
                    "attributes": attrs,
                    "image":      website_variant_map.get(v["name"], {}).get("website_image") or v.get("image"),
                    "route":      website_variant_map.get(v["name"], {}).get("route") or "",
                    "price":      v_price_info.get("price_list_rate"),
                    "currency":   v_price_info.get("currency"),
                    "price_str":  format_price(v_price_info.get("price_list_rate"), v_price_info.get("currency")),
                    "stock_qty":  stock_qty,
                    "available":  available,
                })

            variant_info.sort(key=lambda variant: (
                not variant.get("available"),
                variant.get("price") in (None, ""),
                frappe.utils.flt(variant.get("price")),
                variant.get("item_code"),
            ))
            variants_by_template[t_code]   = variant_info
            attributes_by_template[t_code] = {k: sorted(list(v)) for k, v in attr_map.items()}

        stock_map = get_template_stock_map(template_codes, variants)

        # ─────────────────────────────
        # Step 7: Build products list
        # ─────────────────────────────
        wished_items = set()
        if frappe.session.user != "Guest" and template_codes:
            wished_items = set(frappe.get_all(
                "Wishlist Item",
                filters={"parent": frappe.session.user, "item_code": ["in", template_codes]},
                pluck="item_code",
            ))

        website_item_routes = frappe.get_all(
            "Website Item",
            filters={"item_code": ["in", template_codes]},
            fields=["item_code", "route", "web_item_name", "website_image"]
        )
        wi_route_map = {wi["item_code"]: wi["route"] for wi in website_item_routes}
        wi_name_map  = {wi["item_code"]: wi["web_item_name"] for wi in website_item_routes}
        wi_image_map = {wi["item_code"]: wi["website_image"] for wi in website_item_routes}

        products = []
        for t in templates:
            t_code     = t["item_code"]
            v_list     = variants_by_template.get(t_code, [])
            attrib     = attributes_by_template.get(t_code, {})
            has_variants = bool(v_list)

            price_info = price_map.get(t_code, {})
            display_price_info = price_info
            if has_variants:
                priced_variants = [
                    variant for variant in v_list
                    if variant.get("price") not in (None, "")
                ]
                if priced_variants:
                    lowest_variant = min(priced_variants, key=lambda variant: float(variant.get("price") or 0))
                    display_price_info = {
                        "price_list_rate": lowest_variant.get("price"),
                        "currency": lowest_variant.get("currency"),
                    }

            price_str  = format_price(
                display_price_info.get("price_list_rate"),
                display_price_info.get("currency"),
            )
            route      = wi_route_map.get(t_code) or t.get("route") or ""
            web_name   = wi_name_map.get(t_code) or t.get("item_name") or ""
            web_image  = wi_image_map.get(t_code) or t.get("website_image") or ""

            products.append({
                "item_code":    t_code,
                "item_name":    t.get("item_name"),
                "web_item_name": web_name,
                "route":        route,
                "image":        web_image,
                "item_group":   t.get("item_group"),
                "price":        display_price_info.get("price_list_rate"),
                "price_str":    price_str,
                "currency":     display_price_info.get("currency"),
                "badge":        "",
                "has_variants": has_variants,
                "available":    stock_map.get(t_code, False),
                "wished":       t_code in wished_items,
                "attributes":   attrib,
                "variants":     v_list
            })

        context.products  = products
        context.price_map = {
            code: {
                "price_list_rate": info.get("price_list_rate"),
                "currency":        info.get("currency") or "",
                "price_str":       format_price(info.get("price_list_rate"), info.get("currency"))
            }
            for code, info in price_map.items()
        }

    except Exception as e:
        frappe.log_error(str(e), "Shop Page - get_context")
        context.products          = []
        context.price_map         = {}
        context.category_options  = ["All"]
        context.sort_options      = ["Newest", "Oldest", "Name: A-Z", "Name: Z-A", "Price: Low to High", "Price: High to Low"]
        context.selected_sort     = "Newest"
        context.selected_category = "All"
        context.attribute_filters = {}
        context.selected_fabric   = ""
        context.selected_colour   = ""
        context.selected_size     = ""
        context.selected_min_price = ""
        context.selected_max_price = ""
        context.selected_search    = ""
        context.selected_availability = ""
        context.active_filters     = []
        context.active_filter_count = 0
        context.price_bounds       = {"min": None, "max": None}
        context.current_page      = 1
        context.total_pages       = 1
        context.per_page          = 12
        context.total_items       = 0
        context.has_prev          = False
        context.has_next          = False
        context.prev_page         = 1
        context.next_page         = 1
