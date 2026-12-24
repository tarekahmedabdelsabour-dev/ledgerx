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


def test_wrapped_get_apps_returns_branded_entries_and_is_marked():
	from ledgerx.app_order import wrap_app_list

	calls = []

	def original(*args, **kwargs):
		calls.append((args, kwargs))
		return _entries()

	wrapped = wrap_app_list(original, lambda entries: rebrand_entries(entries, name="name", title="title", logo="logo", renamed=RENAMED, icons=ICONS, mark=MARK, version="9.9", keep=()))
	out = {e["name"]: e for e in wrapped(1, x=2)}
	assert calls == [((1,), {"x": 2})]
	assert out["erpnext"]["logo"].endswith("accounting.svg?v=9.9") and out["erpnext"]["title"] == "LedgerX"
	assert wrapped._ledgerx_wrapped is True


def test_wrapper_never_breaks_the_page():
	from ledgerx.app_order import wrap_app_list

	def boom(entries):
		raise RuntimeError("x")

	assert wrap_app_list(lambda: None, boom)() is None
	assert wrap_app_list(lambda: [{"name": "a"}], boom)() == [{"name": "a"}]
	failing = wrap_app_list(lambda: (_ for _ in ()).throw(ValueError("real error")), boom)
	try:
		failing()
		raise AssertionError("the original's own errors must not be swallowed")
	except ValueError:
		pass


def test_boot_wraps_get_apps_because_apps_data_is_built_after_the_boot_hooks():
	src = open(os.path.join(PKG, "boot.py"), encoding="utf-8").read()
	assert "wrap_app_list(" in src and "sys.modules" in src
	assert 'bootinfo.get("apps_data")' not in src  # it does not exist yet when this hook runs


def test_the_wrapper_is_whitelisted_exactly_like_the_function_it_replaces():
	"""Frappe's HTTP layer refuses any function that is not in frappe.whitelisted ("not in the whitelist"):
	the app switcher calls frappe.apps.get_apps over HTTP and gets our wrapper."""
	import sys
	import types

	from ledgerx.app_order import wrap_app_list

	fake = types.ModuleType("frappe")
	original = lambda: [{"name": "a"}]  # noqa: E731
	other = lambda: None  # noqa: E731
	fake.whitelisted = {original, other}
	fake.guest_methods = {original}
	fake.xss_safe_methods = {original}
	fake.allowed_http_methods_for_whitelisted_func = {original: ("GET", "QUERY"), other: ("POST",)}
	saved = sys.modules.get("frappe")
	sys.modules["frappe"] = fake
	try:
		wrapped = wrap_app_list(original, lambda e: None)
	finally:
		if saved is None:
			sys.modules.pop("frappe", None)
		else:
			sys.modules["frappe"] = saved
	assert wrapped in fake.whitelisted and wrapped in fake.guest_methods and wrapped in fake.xss_safe_methods
	assert fake.allowed_http_methods_for_whitelisted_func[wrapped] == ("GET", "QUERY")


def test_a_function_that_was_never_whitelisted_stays_unlisted():
	import sys
	import types

	from ledgerx.app_order import wrap_app_list

	fake = types.ModuleType("frappe")
	fake.whitelisted = set()
	fake.guest_methods = set()
	fake.xss_safe_methods = set()
	fake.allowed_http_methods_for_whitelisted_func = {}
	saved = sys.modules.get("frappe")
	sys.modules["frappe"] = fake
	try:
		wrapped = wrap_app_list(lambda: [], lambda e: None)
	finally:
		if saved is None:
			sys.modules.pop("frappe", None)
		else:
			sys.modules["frappe"] = saved
	assert wrapped not in fake.whitelisted


def test_the_wrapper_shows_frappe_the_same_parameters_as_the_original():
	"""Frappe passes an HTTP call only the arguments the function declares (inspect.signature). A wrapper that
	declares **kwargs makes it pass everything, including 'cmd', and get_apps() fails on it."""
	import inspect

	from ledgerx.app_order import wrap_app_list

	def original():
		return [{"name": "a"}]

	wrapped = wrap_app_list(original, lambda e: None)
	assert list(inspect.signature(wrapped).parameters) == []
	assert wrapped() == [{"name": "a"}]

	def with_args(a, b=2):
		return a + b

	assert list(inspect.signature(wrap_app_list(with_args, lambda e: None)).parameters) == ["a", "b"]
