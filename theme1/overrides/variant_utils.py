import frappe
from frappe import _
from webshop.webshop.variant_selector.item_variants_cache import ItemVariantsCacheManager
from webshop.webshop.variant_selector.utils import ( 
    get_item_attributes,
)

@frappe.whitelist(allow_guest=True)
def get_attributes_and_values(item_code):
    """
    Custom override of get_attributes_and_values
    """

    item_cache = ItemVariantsCacheManager(item_code)
    item_variants_data = item_cache.get_item_variants_data()
    attributes = get_item_attributes(item_code)
    attribute_list = [a.attribute for a in attributes]
    valid_options = {}
    for code, attribute, attribute_value in item_variants_data:
        if attribute in attribute_list:
            valid_options.setdefault(attribute, set()).add(attribute_value)

    attributes = [a for a in attributes if valid_options.get(a.attribute)]

    item_attribute_values = frappe.db.get_all(
        "Item Attribute Value",
        ["parent", "attribute_value", "idx"],
        order_by="parent asc, idx asc"
    )

    ordered_attribute_value_map = frappe._dict()
    for iv in item_attribute_values:
        ordered_attribute_value_map.setdefault(iv.parent, []).append(iv.attribute_value)


    for attr_name in attribute_list:
        if attr_name not in ordered_attribute_value_map:
            numeric_list = sorted(
                [i for i in valid_options.get(attr_name, []) if i.replace(".", "").isnumeric()],
                key=float
            )
            ordered_attribute_value_map[attr_name] = numeric_list

    # Build values

    for attr in attributes:
        valid_attribute_values = valid_options.get(attr.attribute, [])
        ordered_values = ordered_attribute_value_map.get(attr.attribute, [])
        attr["values"] = [v for v in ordered_values if v in valid_attribute_values]

    return attributes
