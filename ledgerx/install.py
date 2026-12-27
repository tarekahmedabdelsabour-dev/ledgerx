"""Apply LedgerX branding to the single-doctype settings that control the visible identity.

Runs after install and after every migrate. It is idempotent and only writes fields that
actually exist on the installed Frappe version, so it is safe across minor Frappe changes.
"""

import os

import frappe

from ledgerx import __version__

# The version rides on every path: the paths are stored in the settings records, and a browser keeps
# an unchanged URL (and so the old logo) for days after the file itself changed.
LOGO = f"/assets/ledgerx/images/ledgerx-logo.svg?v={__version__}"
MARK = f"/assets/ledgerx/images/ledgerx-mark.svg?v={__version__}"
FAVICON = f"/assets/ledgerx/images/ledgerx-favicon.svg?v={__version__}"

BRANDING = {
	"Website Settings": {
		"app_name": "LedgerX",
		"app_logo": LOGO,
		"splash_image": LOGO,
		"favicon": FAVICON,
		"title_prefix": "LedgerX",
		"footer_powered": "",
		"copyright": "LedgerX",
		"show_language_picker": 1,  # Arabic / English switch on the login page
	},
	"Navbar Settings": {
		"app_logo": MARK,
	},
	# ERPNext writes its own name here on install ("Login to ERPNext", e-mail subjects...) and ships a
	# "Sent via ERPNext" footer for every outgoing e-mail.
	"System Settings": {
		"app_name": "LedgerX",
		"disable_standard_email_footer": 1,
	},
}


PRINT_STYLE = "LedgerX"
BASE_PRINT_STYLE = "Redesign"  # Frappe's default; LedgerX = a copy of it + the watermark


def after_install():
	apply_branding()
	ensure_help_menu()
	ensure_employee_documents()
	apply_print_style()
	remove_videos()


def after_migrate():
	apply_translation_overrides()
	apply_branding()
	ensure_help_menu()
	ensure_employee_documents()
	apply_print_style()
	remove_videos()
	fix_page_roles()
	ensure_insights_icon()
	apply_app_logos()
	translate_insights_titles()
	grant_insights_admin()
	from ledgerx.currency_symbol import apply as fix_currency_symbols

	fix_currency_symbols()


# Pages whose permission role was once wrong. Frappe only writes a Page's roles when the page is first created, so an old
# site keeps the old row after an update: this fixes it on every migrate (idempotent, never aborts the migrate).
PAGE_ROLE_FIXES = {"ledgerx-meet": ("System User", "Desk User")}


# Logos of apps that draw their own screens (Insights, Raven) and cannot be themed from outside: the LedgerX
# tile replaces the picture file in the app's public folder (first time: the original is kept as <file>.orig).
# target (relative to the app's public folder, "*" allowed)  ->  source in ledgerx/public/images/brand|apps
APP_LOGO_FILES = {
	"insights": {
		"frontend/favicon.png": "brand/insights-192.png",
		"frontend/insights-logo.png": "brand/insights-192.png",
		"frontend/assets/insights-logo-new-*.svg": "apps/insights.svg",
	},
	"raven": {
		"raven_logo.svg": "apps/raven.svg",
		"favicon.ico": "brand/raven-192.png",
		"manifest/favicon.svg": "apps/raven.svg",
		"manifest/favicon-96x96.png": "brand/raven-96.png",
		"manifest/favicon-32x32.png": "brand/raven-32.png",
		"manifest/favicon-16x16.png": "brand/raven-16.png",
	},
}


def apply_app_logos():
	"""Put the LedgerX tile on Insights and Raven (tab icon and in-app logo). Safe on every migrate; by hand:
	    bench --site <site> execute ledgerx.install.apply_app_logos
	Re-run after updating those apps (their update restores the original pictures). Returns what changed."""
	import glob
	import shutil

	changed = []
	try:
		mine = frappe.get_app_path("ledgerx", "public", "images")
		for app, files in APP_LOGO_FILES.items():
			if app not in frappe.get_installed_apps():
				continue
			base = frappe.get_app_path(app, "public")
			for target, source in files.items():
				src = os.path.join(mine, source)
				if not os.path.exists(src):
					continue
				for path in glob.glob(os.path.join(base, target)):
					try:
						if os.path.exists(path) and open(path, "rb").read() == open(src, "rb").read():
							continue
						if not os.path.exists(path + ".orig") and os.path.exists(path):
							shutil.copy2(path, path + ".orig")
						shutil.copyfile(src, path)
						changed.append(f"{app}:{os.path.relpath(path, base)}")
					except Exception:
						frappe.log_error(title=f"LedgerX: logo not replaced ({path})")
		changed += _swap_inlined_insights_logo()
	except Exception:
		frappe.log_error(title="LedgerX: apply_app_logos")
	return changed or "nothing to change"


def _swap_data_uri_logo(text, new_url):
	"""Replace every inlined SVG data: address that holds the dark #1C2925 Insights tile with `new_url`.
	The address sits inside a JS string; the quote char just before it is the delimiter (the SVG itself uses
	single quotes, so a plain pattern would cut it short). Returns the new text."""
	import base64
	from urllib.parse import unquote

	marker = "data:image/svg+xml"
	out, pos = [], 0
	while True:
		i = text.find(marker, pos)
		if i < 0:
			out.append(text[pos:])
			break
		delim = text[i - 1] if i > 0 and text[i - 1] in "\"'`" else None
		end = text.find(delim, i) if delim else -1
		if end < 0:
			out.append(text[pos : i + len(marker)])
			pos = i + len(marker)
			continue
		uri = text[i:end]
		head, _, body = uri.partition(",")
		try:
			body = base64.b64decode(body + "=" * (-len(body) % 4)).decode("utf-8", "ignore") if ";base64" in head else unquote(body)
		except Exception:
			body = ""
		if "1C2925" in body.upper():
			out.append(text[pos:i] + new_url)
		else:
			out.append(text[pos:end])
		pos = end
	return "".join(out)


def grant_insights_admin():
	"""Insights shows Workbooks, Data Sources and Settings only to users who hold the "Insights Admin" or
	"Insights User" role; a System Manager without it sees the Dashboards list alone. Give every enabled System
	Manager the Insights Admin role (adds only, never removes). By hand:
	    bench --site <site> execute ledgerx.install.grant_insights_admin"""
	given = []
	try:
		if "insights" not in frappe.get_installed_apps() or not frappe.db.exists("Role", "Insights Admin"):
			return "insights not installed"
		users = frappe.get_all("Has Role", filters={"role": "System Manager", "parenttype": "User"}, pluck="parent")
		for u in set(users) | {"Administrator"}:
			if u in ("Guest",) or not frappe.db.exists("User", u):
				continue
			if frappe.db.get_value("User", u, "enabled") and not frappe.db.exists(
				"Has Role", {"parent": u, "parenttype": "User", "role": "Insights Admin"}
			):
				frappe.get_doc("User", u).add_roles("Insights Admin")
				given.append(u)
		frappe.db.commit()
	except Exception:
		frappe.log_error(title="LedgerX: grant_insights_admin")
	return f"Insights Admin given to: {', '.join(given) or 'nobody (already had it)'}"


# The dashboards ERPNext / HRMS ship, English title -> Arabic. Shown by ledgerx.insights_titles while the
# user's language is Arabic; the stored titles stay English (so switching to English really switches).
INSIGHTS_TITLES_AR = {
	"Assets": "الأصول", "Attendance": "الحضور والانصراف", "Business Overview": "نظرة عامة على الأعمال",
	"Buying": "المشتريات", "Employee Lifecycle": "دورة حياة الموظف", "Expense Claims": "مطالبات المصروفات",
	"Human Resource": "الموارد البشرية", "Payroll": "الرواتب", "Receivables": "الذمم المدينة",
	"Recruitment": "التوظيف", "Selling": "المبيعات", "Stock": "المخزون",
}


def translate_insights_titles():
	"""Undo the earlier version of this step, which wrote the Arabic titles into the database: put the English
	shipped titles back (only where the title is exactly the Arabic one we wrote). The Arabic is now shown on
	the fly, so the language switch works. Safe to run any number of times."""
	back = {ar: en for en, ar in INSIGHTS_TITLES_AR.items()}
	changed = 0
	try:
		if "insights" not in frappe.get_installed_apps():
			return "insights not installed"
		for dt in ("Insights Dashboard v3", "Insights Workbook"):
			if not frappe.db.exists("DocType", dt):
				continue
			for row in frappe.get_all(dt, fields=["name", "title"]):
				if row.title in back:
					frappe.db.set_value(dt, row.name, "title", back[row.title], update_modified=False)
					changed += 1
		frappe.db.commit()
	except Exception:
		frappe.log_error(title="LedgerX: translate_insights_titles")
	return f"{changed} titles put back to English"


def _rename_insights_sources(text):
	"""The dashboard cards of Insights name their source app from a fixed table in its script
	(erpnext -> "ERPNext", hrms -> "Frappe HR"); show the LedgerX names instead."""
	import re

	text = re.sub(r"(erpnext\s*:\s*)([\"'`])ERPNext\2", r"\1\2LedgerX\2", text)
	return re.sub(r"(hrms\s*:\s*)([\"'`])Frappe HR\2", r"\1\2LedgerX HR\2", text)


def _swap_inlined_insights_logo():
	"""Insights' sidebar logo is a tiny SVG that the build inlined into its JavaScript (Login, Workbook,
	GeneralSettings, main ...) as a data: address, so there is no picture file to replace. Point those addresses
	at the LedgerX tile. The first time, the original script is kept as <file>.orig."""
	import glob
	import shutil

	if "insights" not in frappe.get_installed_apps():
		return []
	new = "/assets/ledgerx/images/apps/insights.svg"
	done = []
	for path in glob.glob(os.path.join(frappe.get_app_path("insights", "public", "frontend"), "assets", "*.js")):
		try:
			text = open(path, encoding="utf-8").read()
			if "1c2925" not in text.lower() and "MUMyOTI1" not in text and "Frappe HR" not in text:
				continue
			out = _swap_data_uri_logo(text, new)
			out = _rename_insights_sources(out)
			if out != text:
				if not os.path.exists(path + ".orig"):
					shutil.copy2(path, path + ".orig")
				open(path, "w", encoding="utf-8").write(out)
				done.append(f"insights:{os.path.basename(path)} (sidebar logo)")
		except Exception:
			frappe.log_error(title=f"LedgerX: Insights logo in {path}")
	return done


def ensure_insights_icon():
	"""Give the Insights app a tile on the apps screen.

	Insights ships no Desktop Icon, so it never shows up on the home grid. Creates one tile (owned by Administrator)
	when Insights is installed. The tile opens Insights' workspace sidebar when it exists, else the /insights page.
	An existing tile with the label "Insights" is corrected to the same target. Safe on every migrate; by hand:
	    bench --site <site> execute ledgerx.install.ensure_insights_icon
	"""
	try:
		if "insights" not in frappe.get_installed_apps() or not frappe.db.exists("DocType", "Desktop Icon"):
			return "insights not installed"
		if frappe.db.exists("DocType", "Workspace Sidebar") and frappe.db.exists("Workspace Sidebar", "Insights"):
			target = {"link_type": "Workspace Sidebar", "link_to": "Insights", "link": None}
		else:
			target = {"link_type": "External", "link_to": None, "link": "/insights"}
		fields = {"label": "Insights", "icon_type": "Link", "logo_url": "/assets/ledgerx/images/ledgerx-mark.svg",
		          "standard": 0, "hidden": 0, **target}
		name = frappe.db.get_value("Desktop Icon", {"label": "Insights"}, "name")
		if name:
			icon = frappe.get_doc("Desktop Icon", name)
			icon.update(fields)
			icon.save(ignore_permissions=True)
			result = "updated"
		else:
			frappe.get_doc({"doctype": "Desktop Icon", **fields}).insert(ignore_permissions=True)
			result = "created"
		frappe.db.commit()
		frappe.clear_cache()
		return f"{result} ({target['link_type']})"
	except Exception:
		frappe.log_error(title="LedgerX: Insights icon")
		return "failed (see Error Log)"


def fix_page_roles():
	try:
		for page, (bad, good) in PAGE_ROLE_FIXES.items():
			if not frappe.db.exists("Page", page):
				continue
			if frappe.db.exists("Has Role", {"parenttype": "Page", "parent": page, "role": bad}):
				if frappe.db.exists("Has Role", {"parenttype": "Page", "parent": page, "role": good}):
					frappe.db.delete("Has Role", {"parenttype": "Page", "parent": page, "role": bad})
				else:
					frappe.db.set_value("Has Role", {"parenttype": "Page", "parent": page, "role": bad}, "role", good)
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="ledgerx: could not fix page roles")


EMPLOYEE_DOC_TYPES = [
	# (name, required, has_expiry)
	("شهادة الميلاد", 1, 0),
	("بطاقة الرقم القومي", 1, 1),
	("المؤهل الدراسي", 1, 0),
	("موقف الخدمة العسكرية", 0, 0),
	("صحيفة الحالة الجنائية", 0, 1),
	("عقد العمل", 1, 0),
	("شهادة الخبرة", 0, 0),
	("الشهادة الصحية", 0, 1),
	("جواز السفر", 0, 1),
	("رخصة القيادة", 0, 1),
	("التأمينات الاجتماعية", 0, 0),
	("صور شخصية", 0, 0),
	("مستند آخر", 0, 0),
]


def ensure_employee_documents():
	"""Employee file: a Documents tab (birth certificate, qualification, military status...) on Employee.

	The employee photo is Employee's own image field (click the picture at the top of the form).
	"""
	try:
		if not frappe.db.exists("DocType", "Employee File"):
			return
		for name, required, has_expiry in EMPLOYEE_DOC_TYPES:
			if not frappe.db.exists("Employee Document Type", name):
				frappe.get_doc(
					{"doctype": "Employee Document Type", "type_name": name, "required": required, "has_expiry": has_expiry}
				).insert(ignore_permissions=True)

		meta = frappe.get_meta("Employee")
		if meta.has_field("lx_documents"):
			return
		last = [d.fieldname for d in meta.fields if d.fieldname][-1]
		for i, field in enumerate(
			[
				{"fieldname": "lx_documents_tab", "fieldtype": "Tab Break", "label": "Employee Documents"},
				{"fieldname": "lx_documents", "fieldtype": "Table", "label": "Documents", "options": "Employee File"},
			]
		):
			frappe.get_doc(
				{"doctype": "Custom Field", "dt": "Employee", "insert_after": last, **field}
			).insert(ignore_permissions=True)
			last = field["fieldname"]
		frappe.clear_cache(doctype="Employee")
	except Exception:
		frappe.log_error(title="LedgerX: employee documents")


DOCS_ITEM = "LedgerX Docs"


def ensure_help_menu():
	"""Help menu: LedgerX documentation first, the external standard links hidden."""
	try:
		ns = frappe.get_doc("Navbar Settings")
		changed = False
		found = None
		for row in ns.help_dropdown or []:
			if row.item_label == DOCS_ITEM:
				found = row
			elif not row.hidden and (row.route or "").startswith("http"):
				row.hidden = 1
				changed = True
		if not found:
			ns.append(
				"help_dropdown",
				{"item_label": DOCS_ITEM, "item_type": "Route", "route": "/docs", "is_standard": 0, "hidden": 0},
			)
			changed = True
		elif found.route != "/docs" or found.hidden:
			found.route, found.hidden = "/docs", 0
			changed = True
		if changed:
			ns.flags.ignore_permissions = True
			ns.save()
	except Exception:
		frappe.log_error(title="LedgerX: help menu")


def apply_translation_overrides():
	try:
		from ledgerx.translation_overrides import apply

		apply()
	except Exception:
		frappe.log_error(title="LedgerX: translation overrides")


def apply_branding():
	for doctype, values in BRANDING.items():
		try:
			meta = frappe.get_meta(doctype)
			for fieldname, value in values.items():
				if meta.has_field(fieldname):
					frappe.db.set_single_value(doctype, fieldname, value)
		except Exception:
			# Branding must never block an install or a migrate.
			frappe.log_error(title=f"LedgerX: could not apply branding to {doctype}")

	frappe.clear_cache()


def apply_print_style():
	"""Create/refresh the "LedgerX" Print Style: Frappe's default style plus the watermark.

	The record is rebuilt from public/css/ledgerx_print.css on every migrate, so editing that
	file and migrating is enough. It becomes the active style only if the site is still on the
	default one - a style the user picked on purpose is never overwritten.
	"""
	try:
		path = frappe.get_app_path("ledgerx", "public", "css", "ledgerx_print.css")
		with open(path, encoding="utf-8") as f:
			watermark_css = f.read()

		base_css = frappe.db.get_value("Print Style", BASE_PRINT_STYLE, "css") or ""
		css = f"{base_css}\n\n{watermark_css}"

		if frappe.db.exists("Print Style", PRINT_STYLE):
			doc = frappe.get_doc("Print Style", PRINT_STYLE)
			doc.css = css
			doc.disabled = 0
			doc.save(ignore_permissions=True)
		else:
			frappe.get_doc(
				{
					"doctype": "Print Style",
					"print_style_name": PRINT_STYLE,
					"css": css,
					"standard": 0,
					"disabled": 0,
				}
			).insert(ignore_permissions=True)

		current = frappe.db.get_single_value("Print Settings", "print_style")
		if current in (None, "", BASE_PRINT_STYLE):
			frappe.db.set_single_value("Print Settings", "print_style", PRINT_STYLE)
	except Exception:
		# Never block an install or a migrate because of a cosmetic feature.
		frappe.log_error(title="LedgerX: could not apply the print watermark style")

	frappe.clear_cache()


VIDEO_COLUMNS = {"Onboarding Step": ("video_url", "intro_video_url")}


def remove_videos():
	"""No explanation videos anywhere: empty the video links that apps ship on their onboarding steps.

	Standard onboarding steps come back from the app's files whenever an app update touches them, so
	this runs on every migrate, not just once. The player itself, the list-view "Watch Video"
	help and the Video doctype are switched off separately (ledgerx.js, ledgerx.permissions).
	"""
	try:
		for doctype, fields in VIDEO_COLUMNS.items():
			meta = frappe.get_meta(doctype)
			for fieldname in fields:
				if meta.has_field(fieldname):
					frappe.db.sql(
						f"update `tab{doctype}` set `{fieldname}` = '' where ifnull(`{fieldname}`, '') != ''"
					)
		frappe.db.commit()
	except Exception:
		frappe.log_error(title="LedgerX: could not remove onboarding videos")

	frappe.clear_cache()
