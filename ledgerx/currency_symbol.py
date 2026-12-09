"""Frappe ships the Egyptian pound's symbol as the literal text "£ or ج.م" (two alternatives written as a sentence), so
every amount reads "9.238 ج.م or £". Pure rule: only that exact shipped text is replaced, a symbol the owner chose stays."""

SHIPPED = {"EGP": {"£ or ج.م", "ج.م or £"}}
ARABIC = {"EGP": "ج.م"}


def clean_symbol(code, symbol):
	"""The symbol to store instead, or None to leave the currency alone."""
	if (symbol or "").strip() in SHIPPED.get(code, ()):
		return ARABIC[code]
	return None


def apply():
	import frappe

	try:
		for code in SHIPPED:
			current = frappe.db.get_value("Currency", code, "symbol")
			new = clean_symbol(code, current)
			if new:
				frappe.db.set_value("Currency", code, "symbol", new, update_modified=False)
	except Exception:
		frappe.log_error("ledgerx: currency symbol fix failed")
