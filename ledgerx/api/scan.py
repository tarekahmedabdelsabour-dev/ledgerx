"""Document reader endpoints: read a picture/PDF into fields, then make a DRAFT record from the reviewed fields.
Nothing here submits or posts anything, and every write goes through the Document API as the asking user."""
import json

import frappe
from frappe.utils import add_to_date, getdate, now_datetime, nowdate

from ledgerx.ai import client
from ledgerx.ai.engine import AIError, message
from ledgerx.docscan import engine, provider

SCAN = "LedgerX Document Scan"
SETTINGS = "LedgerX AI Settings"
LOG_TAG = "document_scan"
PER_MINUTE = 10
SCAN_MAX_TOKENS = 8000  # a long invoice is many lines; the chat default would cut it off
DEFAULT_LIMIT = 50  # used when the setting was never saved (a Single reads as empty until then)
DEFAULT_MODEL = "claude-sonnet-5-5"


def _lang():
	return "ar" if (frappe.local.lang or "ar").lower().startswith("ar") else "en"


def _gate(lang):
	"""(settings, key) when reading is switched on and this user may use it; otherwise a permission error."""
	s = frappe.get_single(SETTINGS)
	key = s.get_password("api_key", raise_exception=False)
	role_ok = not s.allowed_role or s.allowed_role in frappe.get_roles()
	if not (s.enabled and s.scan_enabled and key and role_ok):
		frappe.throw(engine.api_text("off", lang), frappe.PermissionError)
	return s, key


def _reads(since):
	return frappe.db.count("LedgerX AI Log", {"user": frappe.session.user, "tools_used": LOG_TAG, "creation": [">=", since]})


def _log(name, usage=None, error=""):
	"""One AI-log row per read. Written BEFORE the paid call (so parallel clicks and failures are counted), filled after."""
	try:
		row = frappe.get_doc({
			"doctype": "LedgerX AI Log", "user": frappe.session.user, "question": "[scan] %s" % name, "answer": "",
			"tools_used": LOG_TAG, "input_tokens": (usage or {}).get("input", 0), "output_tokens": (usage or {}).get("output", 0),
			"error": (error or "")[:500],
		}).insert(ignore_permissions=True)
		frappe.db.commit()
		return row.name
	except Exception:
		frappe.log_error(title="LedgerX document scan log")
		return None


def _log_done(log_name, usage=None, error=""):
	if not log_name:
		return
	try:
		frappe.db.set_value("LedgerX AI Log", log_name, {
			"input_tokens": (usage or {}).get("input", 0), "output_tokens": (usage or {}).get("output", 0), "error": (error or "")[:500],
		}, update_modified=False)
		frappe.db.commit()
	except Exception:
		frappe.log_error(title="LedgerX document scan log")


def _load_file(doc, lang):
	"""(bytes, media type) of the file attached to THIS scan; anything else is refused."""
	if not doc.file:
		frappe.throw(engine.api_text("no_file", lang))
	fname = frappe.db.get_value("File", {"file_url": doc.file, "attached_to_doctype": SCAN, "attached_to_name": doc.name}, "name")
	if not fname:
		frappe.throw(engine.api_text("file_missing", lang))
	data = engine.to_bytes(frappe.get_doc("File", fname).get_content())
	media_type = engine.sniff_media_type(data)
	if not media_type or not engine.size_ok(media_type, len(data)):
		frappe.throw(engine.api_text("bad_file", lang))
	return data, media_type


def _finish(doc, **values):
	doc.flags.scan_system = True
	doc.update(values)
	doc.save()
	frappe.db.commit()


@frappe.whitelist(methods=["POST"])
def read_document(name):
	"""Read the attached picture/PDF and fill the scan's fields. Returns {ok, warnings}."""
	lang = _lang()
	doc = frappe.get_doc(SCAN, name)
	doc.check_permission("write")
	s, key = _gate(lang)
	if doc.status == "Draft Created":
		frappe.throw(engine.api_text("already_done", lang))
	raw_limit = s.get("scan_daily_limit")
	limit = DEFAULT_LIMIT if raw_limit in (None, "") else int(raw_limit)  # 0 means no limit, an empty setting means the default
	if limit and _reads(nowdate()) >= limit:
		frappe.throw(engine.api_text("limit", lang))
	if _reads(add_to_date(now_datetime(), minutes=-1)) >= PER_MINUTE:
		frappe.throw(engine.api_text("busy", lang))
	data, media_type = _load_file(doc, lang)

	log_name = _log(name, None, "pending")
	keep = "Extracted" if doc.status == "Extracted" else "Failed"  # a failed re-read must not hide data already read
	reader = provider.get_provider("anthropic", client.make_post(key), s.model or DEFAULT_MODEL, SCAN_MAX_TOKENS)
	try:
		fields, usage = reader.extract(data, media_type, doc.document_type, lang)
	except AIError as e:
		_log_done(log_name, None, "%s %s" % (e.kind, e.detail))
		text = engine.api_text("too_long", lang) if e.kind == "cut" else message(e.kind, lang)
		_finish(doc, status=keep, error=text)
		return {"ok": False, "error": e.kind}
	except Exception:
		frappe.log_error(title="LedgerX document scan")
		_log_done(log_name, None, "unexpected")
		_finish(doc, status=keep, error=message("bad", lang))
		return {"ok": False, "error": "bad"}
	_log_done(log_name, usage)

	clean = engine.normalize(fields)
	company_currency = frappe.get_cached_value("Company", doc.company, "default_currency")
	codes = engine.warnings(clean, company_currency, getdate(nowdate()))
	values = {
		"party_name": clean["party_name"], "document_number": clean["document_number"], "document_date": clean["document_date"],
		"currency": clean["currency"], "total": clean["total"], "tax_total": clean["tax_total"], "notes": clean["notes"],
		"warnings": "\n".join(engine.warning_text(c, lang) for c in codes), "error": "",
		"raw_result": json.dumps(fields, ensure_ascii=False, default=str)[:100000], "status": "Extracted",
	}
	if doc.document_type == "Purchase Invoice" and not doc.supplier and clean["party_name"]:
		# a suggestion, only from suppliers this user may see, by exact name
		found = frappe.get_list("Supplier", filters={"supplier_name": clean["party_name"]}, pluck="name", limit_page_length=1)
		if found:
			values["supplier"] = found[0]
	doc.set("lines", [])
	for line in clean["lines"]:
		doc.append("lines", line)
	_finish(doc, **values)
	return {"ok": True, "warnings": codes}


def _party_account(supplier, company):
	"""The payable account ERPNext would pick for this supplier; None when it cannot tell (ERPNext then decides)."""
	try:
		from erpnext.accounts.party import get_party_account

		return get_party_account("Supplier", supplier, company)
	except Exception:
		return None


@frappe.whitelist(methods=["POST"])
def create_draft(name):
	"""Make the draft record from the reviewed fields. The draft is never submitted."""
	lang = _lang()
	doc = frappe.get_doc(SCAN, name)
	doc.check_permission("write")
	status = frappe.db.get_value(SCAN, name, "status", for_update=True)  # a double click cannot make two drafts
	if status == "Draft Created":
		frappe.throw(engine.api_text("already_done", lang))
	if status != "Extracted":
		frappe.throw(engine.api_text("read_first", lang))
	clean = engine.normalize({
		"party_name": doc.party_name, "document_number": doc.document_number,
		"document_date": str(doc.document_date) if doc.document_date else None, "currency": doc.currency,
		"total": doc.total, "tax_total": doc.tax_total, "notes": doc.notes,
		"lines": [{"description": r.description, "qty": r.qty, "rate": r.rate, "amount": r.amount} for r in doc.lines],
	})
	review = {
		"supplier": doc.supplier, "expense_account": doc.expense_account, "bank_account": doc.bank_account,
		"counter_account": doc.counter_account, "party_type": doc.party_type, "party": doc.party,
	}
	company_currency = frappe.get_cached_value("Company", doc.company, "default_currency")
	try:
		draft = engine.build_draft(doc.document_type, clean, review, doc.company, getdate(nowdate()), doc.name, company_currency)
	except engine.DraftError as e:
		frappe.throw(engine.draft_error_text(e.code, lang))
	if not frappe.has_permission(draft["doctype"], "create"):
		frappe.throw(engine.api_text("no_rights", lang), frappe.PermissionError)
	if draft["doctype"] == "Purchase Invoice":
		credit_to = _party_account(draft["supplier"], doc.company)
		if credit_to:
			draft["credit_to"] = credit_to
	new = frappe.get_doc(draft)
	new.insert()  # permissions are checked; docstatus stays 0 (draft)
	_finish(doc, status="Draft Created", created_doctype=new.doctype, created_name=new.name, error="")
	return {"doctype": new.doctype, "name": new.name, "tax_total": clean.get("tax_total") or 0}
