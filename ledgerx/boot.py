"""Put the LedgerX identity on every app shown in the desk - installed now or added later.

Frappe v16 draws the sidebar header logo, the sidebar subtitle and the tiles on the home screen
from `frappe.boot.app_data`, one entry per installed app, each with the title and logo that app
declares for itself (ERPNext's "E", HRMS's own mark, ...). This hook runs after `app_data` is built
(frappe/boot.py: load_desktop_data runs before the boot_session hooks) and rewrites what is
*displayed*. Routes, permissions and each app's dock are untouched, so app updates keep working.

Nothing here lists apps one by one: any app installed later gets the LedgerX logo automatically.
"""

import frappe

from ledgerx import __version__

BRAND = "LedgerX"
ICON_V = __version__  # tied to the version so a changed tile is fetched again, never read from the browser cache
MARK = f"/assets/ledgerx/images/ledgerx-mark.svg?v={ICON_V}"

# Apps whose displayed *name* is replaced. ERPNext is the product the customer sees as LedgerX; HRMS
# becomes "LedgerX HR" (shown as "الموارد البشرية" in Arabic) and Lending "LedgerX Lending" ("الإقراض والتمويل"), see translations/ar.csv. Other apps
# (Framework, CRM, ...) keep their own names so the tiles stay distinguishable.
RENAMED_APPS = {"erpnext": BRAND, "hrms": f"{BRAND} HR", "lending": f"{BRAND} Lending"}

# Apps that keep their own logo. Empty = every app gets the LedgerX mark.
# Example: KEEP_LOGO_APPS = ("frappe",) leaves the Framework tile with its generic icon.
KEEP_LOGO_APPS = ()

# Every module gets the LedgerX tile with its own glyph (public/images/apps/<file>); any other app gets the plain mark.
APP_ICONS = {
	"erpnext": "accounting", "crm": "crm", "hrms": "hr", "lending": "lending",
	"ledgerx_fleet": "fleet", "ledgerx_sales": "sales", "payment_network": "payments", "ledgerx_hotels": "hotels", "ledgerx_showroom": "showroom", "ledgerx_education": "education", "ledgerx_realestate": "realestate", "ledgerx_manufacturing": "factory", "ledgerx_research": "research", "ledgerx_pharmacy": "pharmacy", "ledgerx_malls": "malls", "ledgerx_tax": "einvoicing", "ledgerx_store": "store", "ledgerx_hospital": "hospital", "ledgerx_legal": "legal", "ledgerx_trade": "trade", "ledgerx_laundry": "laundry", "ledgerx_restaurant": "restaurant", "ledgerx_employee": "employee", "ledgerx_scanner": "scanner", "ledgerx_qr": "qr", "ledgerx_mobile": "mobile",
	"insights": "insights", "raven": "raven", "frappe": "framework",
}


def extend_bootinfo(bootinfo):
	try:
		from ledgerx import excel_compat

		excel_compat.patch()  # catches modules imported after start-up
	except Exception:
		pass

	try:
		from ledgerx import meet

		bootinfo["ledgerx_meet"] = {
			"enabled": 1 if (frappe.session.user != "Guest" and meet.enabled()) else 0,
			"chat": 1 if (frappe.session.user != "Guest" and "raven" in frappe.get_installed_apps()) else 0,
		}
	except Exception:
		bootinfo["ledgerx_meet"] = {"enabled": 0, "chat": 0}

	for app in bootinfo.get("app_data") or []:
		name = app.get("app_name")

		if name in RENAMED_APPS:
			app["app_title"] = RENAMED_APPS[name]

		if name not in KEEP_LOGO_APPS:
			icon = APP_ICONS.get(name)
			app["app_logo_url"] = f"/assets/ledgerx/images/apps/{icon}.svg?v={ICON_V}" if icon else MARK

	_brand_apps_screen()

	# The icon-grid home screen draws Desktop Icon rows, not app_data: give every module's tile (and a workspace
	# tile that stands for the module itself) the same LedgerX tile, whatever logo the row was created with.
	for ic in bootinfo.get("desktop_icons") or []:
		icon = APP_ICONS.get(ic.get("app"))
		if icon and ic.get("app") not in KEEP_LOGO_APPS and (ic.get("icon_type") == "App" or not ic.get("parent_icon")):
			ic["logo_url"] = f"/assets/ledgerx/images/apps/{icon}.svg?v={ICON_V}"

	_add_insights_tile(bootinfo)
	_apply_order(bootinfo)
	_translate_tile_titles(bootinfo)


def _brand_apps_screen():
	"""The setup wizard's welcome screen and the apps page draw `apps_data`, a second list of the same apps.
	Frappe builds it *after* the boot hooks run (frappe/sessions.py), so there is nothing to edit here yet:
	instead the function that builds it is wrapped, once, wherever it was imported. Never blocks the page."""
	try:
		import sys

		import frappe.apps as frappe_apps

		from ledgerx.app_order import rebrand_entries, wrap_app_list

		original = frappe_apps.get_apps
		if getattr(original, "_ledgerx_wrapped", False):
			return

		def brand(entries):
			rebrand_entries(
				entries, name="name", title="title", logo="logo",
				renamed=RENAMED_APPS, icons=APP_ICONS, mark=MARK, version=ICON_V, keep=KEEP_LOGO_APPS,
			)

		wrapped = wrap_app_list(original, brand)
		for module in list(sys.modules.values()):
			try:
				if getattr(module, "get_apps", None) is original:
					module.get_apps = wrapped
			except Exception:
				pass
	except Exception:
		pass


AR_TILE_TITLES = {"Raven": "الدردشة", "Insights": "التحليلات", "Frappe Framework": "الإطار"}


def _translate_tile_titles(bootinfo):
	"""Raven and Insights ship English-only names; show Arabic ones to Arabic users. Never blocks the page."""
	try:
		if not str(frappe.local.lang or "").startswith("ar"):
			return
		for a in bootinfo.get("app_data") or []:
			if a.get("app_title") in AR_TILE_TITLES:
				a["app_title"] = AR_TILE_TITLES[a["app_title"]]
		for i in bootinfo.get("desktop_icons") or []:
			if i.get("label") in ("Raven", "Insights"):
				i["label"] = AR_TILE_TITLES[i["label"]]
	except Exception:
		pass


def _apply_order(bootinfo):
	"""Put the home-screen tiles in LedgerX's order (see app_order.py); never blocks the page."""
	try:
		from ledgerx.app_order import DEFAULT_ORDER, order_items

		order = frappe.conf.get("ledgerx_app_order") or DEFAULT_ORDER
		apps = bootinfo.get("app_data")
		if apps:
			apps[:] = order_items(apps, "app_name", order)
			for i, a in enumerate(apps, start=1):
				a["sequence_id"] = i
		icons = bootinfo.get("desktop_icons")
		if icons:
			top = [i for i in icons if not i.get("parent_icon")]
			rest = [i for i in icons if i.get("parent_icon")]
			label_app = {"Insights": "insights", "Raven": "raven"}
			for i in top:
				if not i.get("app") and i.get("label") in label_app:
					i["_ord_app"] = label_app[i["label"]]
				else:
					i["_ord_app"] = i.get("app")
			top = order_items(top, "_ord_app", order)
			for n, i in enumerate(top, start=1):
				i["idx"] = n
				i.pop("_ord_app", None)
			bootinfo["desktop_icons"] = top + rest
	except Exception:
		pass


def _add_insights_tile(bootinfo):
	"""Frappe drops a plain link tile unless it leads to a workspace sidebar, so Insights (a separate
	app with its own /insights page) never reaches the home grid by itself. Add its tile here, after
	Frappe's own filtering, for users who can actually open Insights."""
	try:
		if frappe.session.user == "Guest" or "insights" not in frappe.get_installed_apps():
			return
		allowed = {"System Manager", "Insights Admin", "Insights User"}
		if not allowed.intersection(frappe.get_roles()):
			return

		# Default Apps screen: it is built from app_data, and only entries with on_apps_screen are drawn.
		apps = bootinfo.get("app_data")
		if apps is not None:
			entry = next((a for a in apps if a.get("app_name") == "insights"), None)
			if entry is None:
				entry = frappe._dict(app_name="insights", app_title="Insights", dock=[], desk_route="")
				apps.append(entry)
			entry["on_apps_screen"] = True
			entry["app_route"] = entry.get("app_route") or "/insights"
			entry["app_title"] = entry.get("app_title") or "Insights"
			entry["sequence_id"] = entry.get("sequence_id") or 900
			entry["app_logo_url"] = f"/assets/ledgerx/images/apps/insights.svg?v={ICON_V}"

		# Arrangeable icon grid (only when the site uses it).
		if "desktop_icons" not in bootinfo:
			return
		icons = bootinfo["desktop_icons"] or []
		if any((i.get("label") == "Insights") for i in icons):
			return
		icons.append(frappe._dict(
			label="Insights", link="/insights", link_type="External", icon_type="Link",
			logo_url=f"/assets/ledgerx/images/apps/insights.svg?v={ICON_V}", hidden=0, standard=0, idx=9999, name="Insights", parent_icon=None,
		))
		bootinfo["desktop_icons"] = icons
	except Exception:
		pass



_INSIGHTS_PATCHED = False
_SHIPPED_TITLES = {"erpnext": "LedgerX", "hrms": f"{BRAND} HR"}
_SHIPPED_LOGOS = {
	"erpnext": "/assets/ledgerx/images/apps/accounting.svg",
	"hrms": "/assets/ledgerx/images/apps/hr.svg",
}


def patch_insights_titles(*args, **kwargs):
	"""Insights labels each shipped dashboard with the title and logo its source app declares ("ERPNext",
	"Frappe HR"). Make it ask LedgerX's names instead. Runs on each request, patches once per process."""
	global _INSIGHTS_PATCHED
	if _INSIGHTS_PATCHED:
		return
	try:
		from insights import standard
	except Exception:
		return  # Insights not installed
	original_title, original_logo = standard.app_title, standard.app_logo_url

	def app_title(app):
		return _SHIPPED_TITLES.get(app) or original_title(app)

	def app_logo_url(app):
		return _SHIPPED_LOGOS.get(app) or original_logo(app)

	standard.app_title, standard.app_logo_url = app_title, app_logo_url
	_INSIGHTS_PATCHED = True
