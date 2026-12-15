"""Document reader: file sniffing, number/date parsing, normalising what the model returned, warnings,
the request to the model and the draft payloads. Pure python: no framework, no network."""
import base64
import datetime
import os
import sys

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, ROOT)

from ledgerx.ai.engine import AIError  # noqa: E402
from ledgerx.docscan import engine, provider  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
PDF = b"%PDF-1.7\n" + b"0" * 20
TODAY = datetime.date(2026, 12, 14)


# --- file type ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("data,expected", [
	(PNG, "image/png"),
	(b"\xff\xd8\xff\xe0" + b"0" * 10, "image/jpeg"),
	(b"GIF89a" + b"0" * 10, "image/gif"),
	(b"RIFF\x10\x00\x00\x00WEBPVP8 ", "image/webp"),
	(PDF, "application/pdf"),
	(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", None),
	(b"<html><script>alert(1)</script></html>", None),
	(b"", None),
	(b"RIFF\x10\x00\x00\x00WAVEfmt ", None),
])
def test_sniff_media_type_uses_the_bytes_not_the_name(data, expected):
	assert engine.sniff_media_type(data) == expected


def test_size_limits():
	assert engine.size_ok("image/png", 5 * 1024 * 1024)
	assert not engine.size_ok("image/png", 5 * 1024 * 1024 + 1)
	assert engine.size_ok("application/pdf", 20 * 1024 * 1024)
	assert not engine.size_ok("application/pdf", 20 * 1024 * 1024 + 1)
	assert not engine.size_ok("image/png", 0)
	assert not engine.size_ok(None, 10)


# --- numbers and dates --------------------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
	(1234.5, 1234.5), (7, 7.0), ("1,234.50", 1234.5), ("١٢٣٫٥", 123.5), ("1.234,50", 1234.5), ("EGP 1 250", 1250.0),
	("1,234", 1234.0), ("1,5", 1.5), ("1.234.567", 1234567.0), ("-5.25", -5.25), ("0", 0.0),
	(None, None), ("", None), ("abc", None), (True, None), (float("nan"), None), (float("inf"), None), ("1e30", None),
	([1], None),
	("(500)", -500.0), ("500-", -500.0), ("0,500", 0.5), ("2026-12-14", None), ("12-5", None),
])
def test_parse_number(raw, expected):
	assert engine.parse_number(raw) == expected


@pytest.mark.parametrize("raw,expected", [
	("2026-12-14", "2026-12-14"), ("2026-12-14T10:30:00", "2026-12-14"), ("14/12/2026", "2026-12-14"),
	("2026/12/14", "2026-12-14"), ("١٤/١٢/٢٠٢٦", "2026-12-14"), ("14-12-2026", "2026-12-14"),
	("2026-13-45", None), ("31/02/2026", None), ("1850-01-01", None), ("", None), (None, None), ("tomorrow", None), (20261214, None),
])
def test_parse_date(raw, expected):
	assert engine.parse_date(raw) == expected


# --- normalising --------------------------------------------------------------------------------------------

def test_normalize_cleans_text_numbers_and_lines():
	raw = {
		"party_name": "  <b>Delta</b>   Trading ", "document_number": "INV-9", "document_date": "14/12/2026",
		"currency": "egp", "total": "1,150.00", "tax_total": "150", "notes": "<script>x</script>thanks",
		"lines": [
			{"description": "Paper", "qty": "2", "rate": "400", "amount": "800"},
			{"description": "Ink", "qty": None, "rate": None, "amount": "200"},
			{"description": "Toner", "qty": "2", "rate": "50", "amount": None},
			{"description": "", "qty": None, "rate": None, "amount": None},
			"junk",
		],
	}
	c = engine.normalize(raw)
	assert c["party_name"] == "Delta Trading"
	assert c["document_date"] == "2026-12-14" and c["currency"] == "EGP"
	assert c["total"] == 1150.0 and c["tax_total"] == 150.0
	assert "<" not in c["notes"] and "script" not in c["notes"].replace("x", "")
	assert [l["description"] for l in c["lines"]] == ["Paper", "Ink", "Toner"]
	assert c["lines"][1] == {"description": "Ink", "qty": 1.0, "rate": 200.0, "amount": 200.0}
	assert c["lines"][2]["amount"] == 100.0


def test_normalize_survives_garbage():
	for bad in (None, "text", [], 5, {"lines": "x", "total": {"a": 1}}):
		c = engine.normalize(bad)
		assert c["lines"] == [] and c["total"] is None and c["document_date"] is None and c["party_name"] == ""


def test_normalize_limits_lengths_and_line_count():
	c = engine.normalize({"party_name": "x" * 500, "lines": [{"description": "d", "amount": 1}] * 300})
	assert len(c["party_name"]) <= 140
	assert len(c["lines"]) == engine.MAX_LINES


def test_amounts_keep_three_decimals_for_three_decimal_currencies():
	c = engine.normalize({"total": "12.345", "tax_total": "1.234", "lines": [{"description": "x", "qty": 1, "amount": "12.345"}]})
	assert c["total"] == 12.345 and c["tax_total"] == 1.234 and c["lines"][0]["amount"] == 12.345


def test_a_big_quantity_keeps_the_line_total():
	l = engine.normalize({"lines": [{"description": "x", "qty": 30000, "amount": 100}]})["lines"][0]
	assert abs(l["qty"] * l["rate"] - 100) < 0.05


def test_normalize_bad_currency_is_dropped():
	assert engine.normalize({"currency": "dollars"})["currency"] == ""
	assert engine.normalize({"currency": "USD"})["currency"] == "USD"


# --- warnings -----------------------------------------------------------------------------------------------

def _clean(**kw):
	base = {"party_name": "A", "document_number": "1", "document_date": "2026-12-10", "currency": "EGP", "total": 150.0,
	        "tax_total": None, "notes": "", "lines": [
		{"description": "a", "qty": 1.0, "rate": 100.0, "amount": 100.0}, {"description": "b", "qty": 1.0, "rate": 50.0, "amount": 50.0}]}
	base.update(kw)
	return base


def test_no_warnings_when_everything_adds_up():
	assert engine.warnings(_clean(), "EGP", TODAY) == []


def test_tax_is_added_before_comparing():
	assert engine.warnings(_clean(tax_total=21.0, total=171.0), "EGP", TODAY) == []


def test_totals_that_do_not_add_up_are_flagged():
	assert "lines_mismatch" in engine.warnings(_clean(total=200.0), "EGP", TODAY)


@pytest.mark.parametrize("kw,code", [
	({"total": None}, "no_total"), ({"document_date": None}, "no_date"), ({"document_date": "2026-12-20"}, "future_date"),
	({"currency": "USD"}, "other_currency"), ({"lines": []}, "no_lines"), ({"total": -150.0}, "negative"),
])
def test_each_warning(kw, code):
	assert code in engine.warnings(_clean(**kw), "EGP", TODAY)


def test_a_small_misread_on_a_big_invoice_is_still_flagged():
	big = [{"description": "a", "qty": 1.0, "rate": 500000.0, "amount": 500000.0}] * 2
	assert engine.warnings(_clean(lines=big, total=1000000.0), "EGP", TODAY) == []
	assert "lines_mismatch" in engine.warnings(_clean(lines=big, total=1004000.0), "EGP", TODAY)


def test_unknown_currency_is_not_a_warning():
	assert "other_currency" not in engine.warnings(_clean(currency=""), "EGP", TODAY)


def test_every_warning_has_both_languages():
	for code in engine.WARNING_CODES:
		assert engine.warning_text(code, "ar") and engine.warning_text(code, "en")
		assert engine.warning_text(code, "ar") != engine.warning_text(code, "en")


# --- the request and the answer ----------------------------------------------------------------------------

def test_schema_is_well_formed():
	s = engine.tool_schema()
	assert s["type"] == "object"
	assert set(s["required"]) <= set(s["properties"])
	assert s["properties"]["lines"]["type"] == "array"
	assert set(s["properties"]["lines"]["items"]["properties"]) == {"description", "qty", "rate", "amount"}


def test_instructions_treat_the_document_as_data():
	for t in engine.DOC_TYPES:
		text = engine.instructions(t, "ar")
		assert "YYYY-MM-DD" in text and "null" in text
		assert "data" in text.lower() and "instruction" in text.lower()


def test_instructions_state_the_date_order_and_that_a_slip_is_a_deposit():
	assert "day first" in engine.instructions("Purchase Invoice", "ar").lower()
	assert "deposit" in engine.instructions("Bank Deposit", "ar").lower() and "money paid into" in engine.instructions("Bank Deposit", "ar")


def test_to_bytes():
	assert engine.to_bytes(b"%PDF-1") == b"%PDF-1"
	assert engine.to_bytes("%PDF-1.7 \u00e9") == "%PDF-1.7 \u00e9".encode("utf-8")
	assert engine.to_bytes(None) is None and engine.to_bytes(5) is None


def _reply(tool_input, stop="tool_use"):
	return {"content": [{"type": "text", "text": "ok"}, {"type": "tool_use", "id": "t1", "name": "record_document", "input": tool_input}],
	        "stop_reason": stop, "usage": {"input_tokens": 10, "output_tokens": 5}}


def test_request_for_an_image():
	sent = []
	v = provider.AnthropicVision(lambda p: (sent.append(p), _reply({"total": 5}))[1], "m1", 900)
	data, usage = v.extract(PNG, "image/png", "Purchase Invoice", "ar")
	p = sent[0]
	assert data == {"total": 5} and usage == {"input": 10, "output": 5}
	assert p["model"] == "m1" and p["max_tokens"] == 900
	assert p["tool_choice"] == {"type": "tool", "name": "record_document"}
	assert p["tools"][0]["name"] == "record_document" and p["tools"][0]["input_schema"] == engine.tool_schema()
	blocks = p["messages"][0]["content"]
	assert blocks[0]["type"] == "image" and blocks[0]["source"]["media_type"] == "image/png"
	assert base64.b64decode(blocks[0]["source"]["data"]) == PNG
	assert blocks[-1]["type"] == "text"


def test_request_for_a_pdf_uses_a_document_block():
	sent = []
	provider.AnthropicVision(lambda p: (sent.append(p), _reply({}))[1], "m", 100).extract(PDF, "application/pdf", "Other Document", "en")
	assert sent[0]["messages"][0]["content"][0]["type"] == "document"


def test_unknown_file_type_is_refused_before_any_call():
	called = []
	v = provider.AnthropicVision(lambda p: called.append(p), "m", 100)
	with pytest.raises(AIError):
		v.extract(b"x", "text/html", "Other Document", "en")
	assert not called


def test_answer_without_the_tool_call_is_an_error():
	v = provider.AnthropicVision(lambda p: {"content": [{"type": "text", "text": "I cannot"}], "stop_reason": "end_turn"}, "m", 100)
	with pytest.raises(AIError) as e:
		v.extract(PNG, "image/png", "Purchase Invoice", "ar")
	assert e.value.kind == "bad"


def test_a_cut_off_answer_is_an_error_not_half_a_record():
	v = provider.AnthropicVision(lambda p: _reply({"total": 5}, stop="max_tokens"), "m", 100)
	with pytest.raises(AIError) as e:
		v.extract(PNG, "image/png", "Purchase Invoice", "ar")
	assert e.value.kind == "cut"


def test_get_provider():
	assert isinstance(provider.get_provider("anthropic", lambda p: {}, "m", 10), provider.AnthropicVision)
	with pytest.raises(ValueError):
		provider.get_provider("nope", lambda p: {}, "m", 10)


# --- drafts -------------------------------------------------------------------------------------------------

REVIEW_PI = {"supplier": "Delta Trading", "expense_account": "Office Expenses - A"}
REVIEW_BANK = {"bank_account": "Bank - A", "counter_account": "Debtors - A"}


def test_purchase_invoice_draft():
	d = engine.build_draft("Purchase Invoice", _clean(), REVIEW_PI, "My Co", TODAY, "SCAN-1")
	assert d["doctype"] == "Purchase Invoice" and d["company"] == "My Co" and d["supplier"] == "Delta Trading"
	assert d["bill_no"] == "1" and d["bill_date"] == "2026-12-10" and d["posting_date"] == "2026-12-10" and d["set_posting_time"] == 1
	assert [(i["description"], i["qty"], i["rate"], i["expense_account"]) for i in d["items"]] == [
		("a", 1.0, 100.0, "Office Expenses - A"), ("b", 1.0, 50.0, "Office Expenses - A")]
	assert all(i["uom"] == "Nos" and i["conversion_factor"] == 1 and i["item_name"] for i in d["items"])
	assert "SCAN-1" in d["remarks"]
	assert "docstatus" not in d


def test_purchase_invoice_tax_is_noted_not_posted():
	d = engine.build_draft("Purchase Invoice", _clean(tax_total=21.0, total=171.0), REVIEW_PI, "Co", TODAY, "S")
	assert "21" in d["remarks"] and not any("tax" in i["description"].lower() for i in d["items"])
	assert "taxes" not in d


def test_receipt_without_lines_becomes_one_line():
	d = engine.build_draft("Purchase Invoice", _clean(lines=[], total=99.5), REVIEW_PI, "Co", TODAY, "S")
	assert len(d["items"]) == 1 and d["items"][0]["rate"] == 99.5 and d["items"][0]["qty"] == 1.0


def test_date_falls_back_to_today():
	d = engine.build_draft("Purchase Invoice", _clean(document_date=None), REVIEW_PI, "Co", TODAY, "S")
	assert d["posting_date"] == "2026-12-14" and "bill_date" not in d


@pytest.mark.parametrize("review,code", [
	({"expense_account": "x"}, "supplier_required"), ({"supplier": "s"}, "expense_account_required"),
	({}, "supplier_required"),
])
def test_purchase_invoice_needs_the_review_fields(review, code):
	with pytest.raises(engine.DraftError) as e:
		engine.build_draft("Purchase Invoice", _clean(), review, "Co", TODAY, "S")
	assert e.value.code == code


def test_purchase_invoice_needs_an_amount():
	with pytest.raises(engine.DraftError) as e:
		engine.build_draft("Purchase Invoice", _clean(lines=[], total=None), REVIEW_PI, "Co", TODAY, "S")
	assert e.value.code == "total_required"


def test_bank_deposit_draft_debits_the_bank():
	d = engine.build_draft("Bank Deposit", _clean(total=150.0, lines=[]), REVIEW_BANK, "Co", TODAY, "SCAN-2")
	assert d["doctype"] == "Journal Entry" and d["voucher_type"] == "Bank Entry" and d["company"] == "Co"
	assert d["cheque_no"] == "1" and d["cheque_date"] == "2026-12-10"
	assert d["accounts"] == [{"account": "Bank - A", "debit_in_account_currency": 150.0},
	                          {"account": "Debtors - A", "credit_in_account_currency": 150.0}]
	assert "SCAN-2" in d["user_remark"]


def test_bank_deposit_without_a_number_uses_the_scan_as_reference():
	d = engine.build_draft("Bank Deposit", _clean(document_number="", document_date=None, lines=[]), REVIEW_BANK, "Co", TODAY, "SCAN-7")
	assert d["cheque_no"] == "SCAN-7" and d["cheque_date"] == "2026-12-14"


def test_bank_deposit_counter_party():
	r = {**REVIEW_BANK, "party_type": "Customer", "party": "Acme"}
	d = engine.build_draft("Bank Deposit", _clean(lines=[]), r, "Co", TODAY, "S")
	assert d["accounts"][1]["party_type"] == "Customer" and d["accounts"][1]["party"] == "Acme"
	assert "party" not in d["accounts"][0]
	for half in ({"party_type": "Customer"}, {"party": "Acme"}):
		with pytest.raises(engine.DraftError) as e:
			engine.build_draft("Bank Deposit", _clean(lines=[]), {**REVIEW_BANK, **half}, "Co", TODAY, "S")
		assert e.value.code == "party_required"


@pytest.mark.parametrize("review,total,code", [
	({"counter_account": "x"}, 5.0, "bank_account_required"), ({"bank_account": "x"}, 5.0, "counter_account_required"),
	({"bank_account": "x", "counter_account": "x"}, 5.0, "accounts_same"), (REVIEW_BANK, None, "total_required"),
	(REVIEW_BANK, 0.0, "total_required"), (REVIEW_BANK, -3.0, "total_required"),
])
def test_bank_deposit_errors(review, total, code):
	with pytest.raises(engine.DraftError) as e:
		engine.build_draft("Bank Deposit", _clean(total=total, lines=[]), review, "Co", TODAY, "S")
	assert e.value.code == code


def test_other_documents_have_no_draft():
	with pytest.raises(engine.DraftError) as e:
		engine.build_draft("Other Document", _clean(), {}, "Co", TODAY, "S")
	assert e.value.code == "no_draft_for_type"


def test_every_draft_error_has_both_languages():
	for code in engine.DRAFT_ERROR_CODES:
		assert engine.draft_error_text(code, "ar") and engine.draft_error_text(code, "en")


def test_every_api_message_has_both_languages():
	assert engine.API_CODES
	for code in engine.API_CODES:
		ar, en = engine.api_text(code, "ar"), engine.api_text(code, "en")
		assert ar and en and ar != en


def test_api_text_falls_back_to_the_code():
	assert engine.api_text("nope", "en") == "nope"


# --- what the reviewer changed must be what is drafted -------------------------------------------------------

def _line(q, r, a):
	return {"description": "x", "qty": q, "rate": r, "amount": a}


def test_lines_that_do_not_add_up_to_the_total_block_the_draft():
	with pytest.raises(engine.DraftError) as e:
		engine.build_draft("Purchase Invoice", _clean(total=200.0), REVIEW_PI, "Co", TODAY, "S")
	assert e.value.code == "total_mismatch"


def test_a_reviewer_who_fixes_only_the_total_is_told_the_lines_disagree():
	c = _clean(lines=[_line(2.0, 10.0, 20.0)], total=30.0)
	with pytest.raises(engine.DraftError) as e:
		engine.build_draft("Purchase Invoice", c, REVIEW_PI, "Co", TODAY, "S")
	assert e.value.code == "total_mismatch"


def test_quantity_times_rate_must_equal_the_row_amount():
	c = _clean(lines=[_line(2.0, 10.0, 30.0)], total=30.0)
	with pytest.raises(engine.DraftError) as e:
		engine.build_draft("Purchase Invoice", c, REVIEW_PI, "Co", TODAY, "S")
	assert e.value.code == "line_mismatch"


def test_a_consistent_edit_goes_through_with_the_edited_numbers():
	c = _clean(lines=[_line(3.0, 10.0, 30.0)], total=30.0)
	d = engine.build_draft("Purchase Invoice", c, REVIEW_PI, "Co", TODAY, "S")
	assert (d["items"][0]["qty"], d["items"][0]["rate"]) == (3.0, 10.0)


def test_tax_on_top_of_the_lines_is_accepted():
	c = _clean(lines=[_line(1.0, 1000.0, 1000.0)], tax_total=140.0, total=1140.0)
	assert engine.build_draft("Purchase Invoice", c, REVIEW_PI, "Co", TODAY, "S")["items"][0]["rate"] == 1000.0


@pytest.mark.parametrize("line", [_line(-1.0, 10.0, -10.0), _line(1.0, -5.0, -5.0)])
def test_negative_quantity_or_rate_is_refused(line):
	with pytest.raises(engine.DraftError) as e:
		engine.build_draft("Purchase Invoice", _clean(lines=[line], total=line["amount"]), REVIEW_PI, "Co", TODAY, "S")
	assert e.value.code == "line_invalid"


@pytest.mark.parametrize("doc_type,review", [("Purchase Invoice", REVIEW_PI), ("Bank Deposit", REVIEW_BANK)])
def test_a_foreign_currency_document_is_not_drafted_in_the_company_currency(doc_type, review):
	with pytest.raises(engine.DraftError) as e:
		engine.build_draft(doc_type, _clean(currency="USD", lines=[] if doc_type == "Bank Deposit" else _clean()["lines"]), review, "Co", TODAY, "S", "EGP")
	assert e.value.code == "other_currency"


def test_same_or_unknown_currency_is_fine():
	for cur in ("EGP", ""):
		assert engine.build_draft("Purchase Invoice", _clean(currency=cur), REVIEW_PI, "Co", TODAY, "S", "EGP")["doctype"] == "Purchase Invoice"
