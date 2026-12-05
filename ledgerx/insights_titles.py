"""Arabic titles for the dashboards ERPNext / HRMS ship to Insights, shown only while the user's language is Arabic.

The titles stay English in the database. Insights' answers (/api/method/insights.api.*) are rewritten on the way
out: a "title" or "workbook_title" that is exactly one of the shipped English titles becomes the Arabic one. A
title you renamed yourself is never touched. Must never break a response.
"""
import json

import frappe


def _titles():
	from ledgerx.install import INSIGHTS_TITLES_AR

	return INSIGHTS_TITLES_AR


def translate_payload(obj, table):
	"""Return `obj` with shipped titles replaced (in place for dicts / lists)."""
	if isinstance(obj, dict):
		for k, v in obj.items():
			if k in ("title", "workbook_title") and isinstance(v, str) and v in table:
				obj[k] = table[v]
			else:
				translate_payload(v, table)
	elif isinstance(obj, list):
		for v in obj:
			translate_payload(v, table)
	return obj


def after_request(response=None, request=None):
	try:
		if response is None or request is None or not (request.path or "").startswith("/api/method/insights."):
			return
		if str(getattr(frappe.local, "lang", "") or "").lower()[:2] != "ar":
			return
		if "application/json" not in (response.headers.get("Content-Type") or "") or getattr(response, "direct_passthrough", False):
			return
		data = response.get_data()
		if len(data) > 5 * 1024 * 1024:
			return
		payload = json.loads(data)
		new = json.dumps(translate_payload(payload, _titles()), ensure_ascii=False)
		response.set_data(new.encode("utf-8"))
	except Exception:
		pass
