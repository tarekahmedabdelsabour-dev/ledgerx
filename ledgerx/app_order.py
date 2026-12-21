"""Order of the tiles on the home screen. Pure Python (no Frappe) so it can be tested.

Change it for your site without touching code:
    bench --site mysite.localhost set-config ledgerx_app_order '["erpnext","hrms","ledgerx_legal"]'
Apps you do not list come after the listed ones, in their usual order. Remove the setting to go back to the default:
    bench --site mysite.localhost set-config ledgerx_app_order null
"""

DEFAULT_ORDER = [
	"erpnext", "hrms", "ledgerx_employee", "ledgerx_sales", "crm", "ledgerx_legal", "ledgerx_trade", "ledgerx_laundry", "ledgerx_scanner", "ledgerx_fleet", "lending", "payment_network",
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
