"""Order of the tiles on the home screen. Pure Python (no Frappe) so it can be tested.

Change it for your site without touching code:
    bench --site mysite.localhost set-config ledgerx_app_order '["erpnext","hrms","ledgerx_legal"]'
Apps you do not list come after the listed ones, in their usual order. Remove the setting to go back to the default:
    bench --site mysite.localhost set-config ledgerx_app_order null
"""

import functools

DEFAULT_ORDER = [
	"erpnext", "hrms", "ledgerx_employee", "ledgerx_sales", "crm", "ledgerx_legal", "ledgerx_trade", "ledgerx_laundry", "ledgerx_restaurant", "ledgerx_scanner", "ledgerx_qr", "ledgerx_mobile", "ledgerx_fleet", "lending", "payment_network",
	"ledgerx_tax", "ledgerx_store", "ledgerx_hotels", "ledgerx_hospital", "ledgerx_pharmacy", "ledgerx_education",
	"ledgerx_realestate", "ledgerx_malls", "ledgerx_manufacturing", "ledgerx_showroom", "ledgerx_research",
	"insights", "raven", "frappe",
]


def order_items(items, key, order):
	"""Stable sort: items whose items[key] is in `order` first, in that order; the rest keep their original order."""
	if not order:
		return list(items)
	rank = {name: i for i, name in enumerate(order)}
	big = len(rank)
	return sorted(items, key=lambda it: rank.get(it.get(key), big))


def rebrand_entries(entries, *, name, title, logo, renamed, icons, mark, version, keep):
	"""Give each app entry the LedgerX title and tile (pure; mutates `entries`). `name`/`title`/`logo` are the
	key names of that list: Frappe's boot uses app_name/app_title/app_logo_url for the home screen but
	name/title/logo for the setup wizard's intro. Anything that is not a dict is skipped."""
	for entry in entries or []:
		if not isinstance(entry, dict):
			continue
		app = entry.get(name)
		if not app:
			continue
		if app in renamed:
			entry[title] = renamed[app]
		if app not in keep:
			icon = icons.get(app)
			entry[logo] = f"/assets/ledgerx/images/apps/{icon}.svg?v={version}" if icon else mark


def wrap_app_list(original, brand):
	"""Return a drop-in for Frappe's `get_apps` whose result has been passed through `brand(entries)`.
	Branding trouble never costs the page (the list is returned as it was); errors raised by `original`
	itself are not swallowed. The wrapper is marked so it is never wrapped twice."""

	@functools.wraps(original)  # inspect.signature then shows Frappe the original's parameters, not **kwargs
	def get_apps(*args, **kwargs):
		entries = original(*args, **kwargs)
		try:
			brand(entries)
		except Exception:
			pass
		return entries

	get_apps._ledgerx_wrapped = True
	_mirror_whitelist(original, get_apps)
	return get_apps


def _mirror_whitelist(original, wrapper):
	"""Frappe only serves functions it has in `frappe.whitelisted`. `get_apps` is called over HTTP by the app
	switcher, so the stand-in must be listed with the same rights (guests, xss-safe, allowed methods) as the
	function it replaces, or the desk answers "not permitted: ledgerx.app_order.get_apps is not in the whitelist"."""
	try:
		import frappe

		if original not in frappe.whitelisted:
			return
		frappe.whitelisted.add(wrapper)
		if original in frappe.guest_methods:
			frappe.guest_methods.add(wrapper)
		if original in frappe.xss_safe_methods:
			frappe.xss_safe_methods.add(wrapper)
		methods = frappe.allowed_http_methods_for_whitelisted_func.get(original)
		if methods is not None:
			frappe.allowed_http_methods_for_whitelisted_func[wrapper] = methods
	except Exception:
		pass
