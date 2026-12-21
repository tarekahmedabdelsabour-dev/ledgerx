import os

from ledgerx.app_order import rebrand_entries

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICONS = {"erpnext": "accounting", "hrms": "hr"}
RENAMED = {"erpnext": "LedgerX", "hrms": "LedgerX HR"}
MARK = "/assets/ledgerx/images/ledgerx-mark.svg"


def _entries():
	return [
		{"name": "erpnext", "logo": "/assets/erpnext/images/erpnext-logo.svg", "title": "ERPNext"},
		{"name": "hrms", "logo": "/assets/hrms/images/frappe-hr-logo.svg", "title": "Frappe HR"},
		{"name": "other_app", "logo": "/assets/x/y.svg", "title": "Other"},
	]


def _run(entries, keep=()):
	rebrand_entries(entries, name="name", title="title", logo="logo", renamed=RENAMED, icons=ICONS, mark=MARK, version="9.9", keep=keep)
	return {e["name"]: e for e in entries}


def test_wizard_intro_logos_and_titles_are_ledgerx():
	out = _run(_entries())
	assert out["erpnext"]["logo"] == "/assets/ledgerx/images/apps/accounting.svg?v=9.9"
	assert out["hrms"]["logo"] == "/assets/ledgerx/images/apps/hr.svg?v=9.9"
	assert out["erpnext"]["title"] == "LedgerX" and out["hrms"]["title"] == "LedgerX HR"


def test_unknown_app_gets_the_plain_mark_and_keeps_its_title():
	out = _run(_entries())
	assert out["other_app"]["logo"] == MARK and out["other_app"]["title"] == "Other"


def test_kept_apps_are_left_alone_and_odd_entries_do_not_break():
	out = _run(_entries(), keep=("hrms",))
	assert out["hrms"]["logo"] == "/assets/hrms/images/frappe-hr-logo.svg"
	rebrand_entries([{"no_name": 1}, None, "x"], name="name", title="title", logo="logo", renamed=RENAMED, icons=ICONS, mark=MARK, version="1", keep=())
	rebrand_entries(None, name="name", title="title", logo="logo", renamed=RENAMED, icons=ICONS, mark=MARK, version="1", keep=())


def test_boot_applies_it_to_the_setup_wizard_intro_data():
	src = open(os.path.join(PKG, "boot.py"), encoding="utf-8").read()
	assert 'bootinfo.get("apps_data")' in src and "rebrand_entries(" in src
