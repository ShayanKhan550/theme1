import frappe


def _get_descendant_groups(item_group):
    if not frappe.db.exists("Item Group", item_group):
        return [item_group]

    group = frappe.get_cached_doc("Item Group", item_group)
    descendants = frappe.get_all(
        "Item Group",
        filters={"lft": [">", group.lft], "rgt": ["<", group.rgt]},
        pluck="name",
    ) if group.lft and group.rgt else []
    return [item_group, *descendants]


def _get_categories(items):
    groups = []
    if frappe.db.exists("Item Group", "Clothing"):
        groups.extend(
            frappe.get_all(
                "Item Group",
                filters={"parent_item_group": "Clothing", "is_group": 1},
                fields=["name", "item_group_name", "image"],
                order_by="lft asc",
            )
        )

    if frappe.db.exists("Item Group", "All Item Groups"):
        top_groups = frappe.get_all(
            "Item Group",
            filters={
                "parent_item_group": "All Item Groups",
                "is_group": 1,
                "name": ["!=", "Clothing"],
            },
            fields=["name", "item_group_name", "image"],
            order_by="lft asc",
        )
        existing = {group.name for group in groups}
        groups.extend(group for group in top_groups if group.name not in existing)

    if not groups:
        groups = frappe.get_all(
            "Item Group",
            filters={"show_in_website": 1, "is_group": 1},
            fields=["name", "item_group_name", "image"],
            order_by="lft asc",
        )

    categories = []
    for group in groups:
        descendants = set(_get_descendant_groups(group.name))
        matching_items = [item for item in items if item.item_group in descendants]
        image = group.image or next(
            (item.image for item in matching_items if item.image),
            None,
        )
        categories.append(
            frappe._dict(
                name=group.name,
                title=group.item_group_name or group.name,
                count=len(matching_items),
                image=image,
            )
        )

    return categories


def get_context(context):
    items = frappe.get_all(
        "Website Item",
        filters={"published": 1},
        fields=["item_code", "item_name", "route", "website_image as image", "item_group"],
        order_by="modified desc",
    )

    context.categories = _get_categories(items)
    context.total_categories = len(context.categories)
    context.no_cache = 1
