# Copyright (c) 2021, Frappe Technologies Pvt. Ltd. and Contributors
# License: GNU General Public License v3. See license.txt

no_cache = 1

from theme1.theme1.shopping_cart.cart import get_cart_quotation 
import frappe
import json
from frappe.utils import flt
from types import SimpleNamespace
from theme1.cart import get_cart


def get_context(context):
	context.body_class = "product-page"
	cart = get_cart()

	if cart.get("has_items"):
		items = []
		for item in cart.get("items", []):
			items.append(frappe._dict({
				"name": item.get("item_code"),
				"item_code": item.get("item_code"),
				"item_name": item.get("item_name"),
				"description": item.get("description"),
				"additional_notes": item.get("additional_notes"),
				"route": item.get("route"),
				"qty": flt(item.get("qty")),
				"uom": item.get("uom"),
				"rate": flt(item.get("rate")),
				"amount": flt(item.get("amount")),
				"formatted_rate": item.get("formatted_rate"),
				"formatted_amount": item.get("formatted_amount"),
				"thumbnail": item.get("image"),
				"is_free_item": False,
				"web_item_name": item.get("item_name"),
			}))

		context.doc = SimpleNamespace(
			name=cart.get("cart"),
			items=items,
			taxes=[],
			coupon_code="",
			terms="",
			total=cart.get("formatted_total"),
			grand_total=cart.get("formatted_grand_total"),
			total_qty=cart.get("item_count"),
		)
		context.cart_items_json = json.dumps([
			{
				"item_code": item.item_code,
				"item_name": item.item_name,
				"qty": item.qty,
				"rate": item.rate,
				"amount": item.amount,
			}
			for item in items
		])
		context.cart_settings = frappe.get_cached_doc("Webshop Settings")
		return

	context.update(get_cart_quotation())
	context.cart_items_json = json.dumps([
		{
			"item_code": item.item_code,
			"item_name": item.item_name,
			"qty": flt(item.qty),
			"rate": flt(item.rate),
			"amount": flt(item.amount),
		}
		for item in context.doc.items
	])
