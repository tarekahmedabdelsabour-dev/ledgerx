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
	assert len(boot.DEFAULT_ORDER) == len(set(boot.DEFAULT_ORDER))
