from ledgerx import app_order as boot


def test_listed_apps_come_first_in_the_given_order_rest_keep_their_order():
	items = [{"app": "x"}, {"app": "raven"}, {"app": "erpnext"}, {"app": "y"}, {"app": "hrms"}]
	out = boot.order_items(items, "app", ["erpnext", "hrms", "raven"])
	assert [i["app"] for i in out] == ["erpnext", "hrms", "raven", "x", "y"]


def test_missing_key_and_empty_order_are_safe():
	items = [{"app": "b"}, {"label": "no app"}, {"app": "a"}]
	assert boot.order_items(items, "app", []) == items
	assert [i.get("app") for i in boot.order_items(items, "app", ["a"])] == ["a", "b", None]


def test_default_order_lists_legal_and_every_app_once():
	assert "ledgerx_legal" in boot.DEFAULT_ORDER
	assert "ledgerx_trade" in boot.DEFAULT_ORDER
	assert "ledgerx_laundry" in boot.DEFAULT_ORDER
	assert "ledgerx_employee" in boot.DEFAULT_ORDER
	assert "ledgerx_scanner" in boot.DEFAULT_ORDER
	assert len(boot.DEFAULT_ORDER) == len(set(boot.DEFAULT_ORDER))


def test_tile_logo_urls_follow_the_app_version_so_a_changed_icon_is_not_served_from_cache():
	import os

	src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "boot.py"), encoding="utf-8").read()
	assert "?v=1.9.54" not in src and "?v={ICON_V}" in src and "ICON_V = __version__" in src


def test_the_employee_portal_has_its_tile_icon():
	import os

	root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	assert '"ledgerx_employee": "employee"' in open(os.path.join(root, "boot.py"), encoding="utf-8").read()
	assert os.path.exists(os.path.join(root, "public", "images", "apps", "employee.svg"))


def test_scanner_app_has_its_icon_and_mapping():
	import os

	root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	assert '"ledgerx_scanner": "scanner"' in open(os.path.join(root, "boot.py"), encoding="utf-8").read()
	assert os.path.exists(os.path.join(root, "public", "images", "apps", "scanner.svg"))


def test_qr_app_has_its_icon_mapping_and_place_in_the_order():
	import os

	root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	assert '"ledgerx_qr": "qr"' in open(os.path.join(root, "boot.py"), encoding="utf-8").read()
	assert os.path.exists(os.path.join(root, "public", "images", "apps", "qr.svg"))
	assert "ledgerx_qr" in boot.DEFAULT_ORDER


def test_mobile_app_has_its_icon_mapping_and_place_in_the_order():
	import os

	root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	assert '"ledgerx_mobile": "mobile"' in open(os.path.join(root, "boot.py"), encoding="utf-8").read()
	svg = open(os.path.join(root, "public", "images", "apps", "mobile.svg"), encoding="utf-8").read()
	assert svg.startswith("<svg") and 'aria-label="Mobile Apps"' in svg
	assert "ledgerx_mobile" in boot.DEFAULT_ORDER
	assert boot.DEFAULT_ORDER.index("ledgerx_mobile") == boot.DEFAULT_ORDER.index("ledgerx_qr") + 1


def test_restaurant_tile_has_its_own_icon_and_a_place_after_the_laundry():
	import os
	root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	assert '"ledgerx_restaurant": "restaurant"' in open(os.path.join(root, "boot.py"), encoding="utf-8").read()
	svg = open(os.path.join(root, "public", "images", "apps", "restaurant.svg"), encoding="utf-8").read()
	assert svg.startswith("<svg") and 'aria-label="Restaurants"' in svg
	assert "ledgerx_restaurant" in boot.DEFAULT_ORDER
	assert boot.DEFAULT_ORDER.index("ledgerx_restaurant") == boot.DEFAULT_ORDER.index("ledgerx_laundry") + 1
