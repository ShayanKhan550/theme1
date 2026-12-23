import json
import os
import frappe


def ensure_module_definition():
	"""Ensure legacy sites can synchronize this app's standard schema."""
	if frappe.db.exists("Module Def", "Theme1"):
		return

	frappe.get_doc(
		{
			"doctype": "Module Def",
			"module_name": "Theme1",
			"app_name": "theme1",
		}
	).insert(ignore_permissions=True)


def after_install():
	"""Register and activate the editable Website Theme after installation."""
	ensure_module_definition()
	_sync_website_theme(activate=True)


def _sync_website_theme(activate=False):
	"""Use App Manager's theme manager if installed, otherwise configure Frappe native theme."""
	if "app_manager" in frappe.get_installed_apps():
		from app_manager.theme_manager import register_theme_app

		register_theme_app("theme1", activate=activate)
		return

	# Standalone native ERPNext / Frappe installation fallback
	manifest_path = os.path.abspath(
		os.path.join(frappe.get_app_path("theme1"), "..", "..", ".frappe-theme.json")
	)
	if not os.path.exists(manifest_path):
		manifest_path = os.path.abspath(
			os.path.join(frappe.get_app_path("theme1"), "..", ".frappe-theme.json")
		)

	manifest = {}
	if os.path.exists(manifest_path):
		try:
			with open(manifest_path, encoding="utf-8") as f:
				manifest = json.load(f)
		except Exception:
			pass

	theme_name = manifest.get("theme", "Theme1")
	module_name = manifest.get("module", "Theme1")
	home_page = manifest.get("home_page", "storefront-home")

	if not frappe.db.exists("Website Theme", theme_name):
		doc = frappe.new_doc("Website Theme")
		doc.theme = theme_name
		doc.module = module_name
		doc.custom = 1
		doc.insert(ignore_permissions=True)

	if activate:
		ws = frappe.get_single("Website Settings")
		ws.website_theme = theme_name
		if home_page:
			ws.home_page = home_page
		ws.ignore_validate = True
		ws.save(ignore_permissions=True)

	frappe.clear_cache()


def before_uninstall():
	"""Remove only the Website Theme record managed by this app."""
	if "app_manager" in frappe.get_installed_apps():
		from app_manager.theme_manager import unregister_theme_app

		unregister_theme_app("theme1")
	else:
		if frappe.db.exists("Website Theme", "Theme1"):
			ws = frappe.get_single("Website Settings")
			if ws.website_theme == "Theme1":
				ws.website_theme = "Standard"
				if ws.home_page == "storefront-home":
					ws.home_page = ""
				ws.ignore_validate = True
				ws.save(ignore_permissions=True)
			frappe.delete_doc("Website Theme", "Theme1", ignore_permissions=True)

	frappe.clear_cache()
