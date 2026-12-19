import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = os.path.join(ROOT, "public", "css", "ledgerx_odoo.css")


def _css():
	with open(CSS, encoding="utf-8") as f:
		return f.read()


def _rules():
	text = re.sub(r"/\*.*?\*/", "", _css(), flags=re.S)
	for chunk in text.split("}"):
		if "{" not in chunk:
			continue
		sel, body = chunk.split("{", 1)
		yield sel.strip(), body


def test_loads_after_the_main_theme_and_is_versioned():
	src = open(os.path.join(ROOT, "hooks.py"), encoding="utf-8").read()
	main = src.index("ledgerx.css?v={app_version}")
	odoo = src.index("ledgerx_odoo.css?v={app_version}")
	assert odoo > main, "the layer must load after ledgerx.css so it wins on equal specificity"


def test_every_rule_is_light_theme_only():
	"""Dark mode is not restyled: every selector starts from the light theme root."""
	bad = [s for s, _ in _rules() if not s.startswith("@") for one in s.split(",")
		if not one.strip().startswith('html[data-theme="light"]')]
	assert not bad, bad[:3]


def test_no_print_no_important_no_navigation():
	text = _css()
	assert "@media print" not in text
	assert "!important" not in text
	sels = " ".join(s for s, _ in _rules())
	# the top bar, page header and home menu stay as Frappe draws them
	for part in (".navbar", ".page-head", ".desktop", ".body-sidebar", ".layout-side-section"):
		assert part not in sels, part


def test_the_look_is_there():
	sels = " ".join(s for s, _ in _rules())
	assert ".form-tabs-list" in sels and ".nav-link.active" in sels      # tabs: solid active block
	assert ".section-head" in sels                                       # grey section bands
	assert ".form-control" in sels                                       # underline-only fields
	assert ".btn" in sels                                                # squarish buttons


def test_inputs_leave_table_cells_alone():
	"""Grid cells are small boxed inputs; an underline-only style makes rows unreadable."""
	for sel, _ in _rules():
		if ".form-control" in sel:
			assert ":not(.grid-row *)" in sel, sel


def test_select_keeps_its_arrow():
	"""`background: transparent` is a shorthand that removes a select's arrow image."""
	for _, body in _rules():
		assert not re.search(r"(^|;)\s*background\s*:\s*transparent", body)
