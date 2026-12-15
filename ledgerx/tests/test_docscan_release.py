"""Static checks on the document reader's framework side (no bench): endpoints, doctype, settings, strings."""
import ast
import csv
import json
import os

PKG = os.path.join(os.path.dirname(__file__), "..")


def _path(*p):
	return os.path.join(PKG, *p)


def _tree(*p):
	return ast.parse(open(_path(*p), encoding="utf-8").read())


def _funcs(tree):
	return {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}


def _doctype(name):
	return json.load(open(_path("ledgerx", "doctype", name, name + ".json"), encoding="utf-8"))


def test_both_endpoints_are_post_only_and_check_the_users_rights():
	fns = _funcs(_tree("api", "scan.py"))
	for name in ("read_document", "create_draft"):
		src = ast.unparse(fns[name])
		deco = ast.unparse(fns[name].decorator_list[0])
		assert 'methods=["POST"]' in deco or "methods=['POST']" in deco, name
		assert "check_permission('write')" in src, name


def test_nothing_is_submitted_or_posted():
	tree = _tree("api", "scan.py")
	calls = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
	strings = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
	assert not ({"submit", "cancel", "db_set", "set_value", "delete_doc"} & calls)
	assert "docstatus" not in strings
	src = open(_path("api", "scan.py"), encoding="utf-8").read()
	assert src.count("ignore_permissions") == 1  # only for the AI log row, below
	assert "ignore_permissions=True" in ast.unparse(_funcs(_tree("api", "scan.py"))["_log"])


def test_the_reader_only_opens_files_attached_to_that_scan():
	src = ast.unparse(_funcs(_tree("api", "scan.py"))["_load_file"])
	assert "attached_to_doctype" in src and "attached_to_name" in src


def test_draft_creation_cannot_run_twice():
	assert "for_update=True" in ast.unparse(_funcs(_tree("api", "scan.py"))["create_draft"])


def test_a_person_cannot_edit_the_system_fields():
	tree = _tree("ledgerx", "doctype", "ledgerx_document_scan", "ledgerx_document_scan.py")
	src = ast.unparse(tree)
	assert "scan_system" in src
	for f in ("status", "created_doctype", "created_name", "raw_result", "warnings", "error"):
		assert f in src


def test_the_api_sets_the_flag_before_saving():
	assert "flags.scan_system = True" in ast.unparse(_funcs(_tree("api", "scan.py"))["_finish"])


def test_doctype_permissions_and_fields():
	d = _doctype("ledgerx_document_scan")
	roles = {p["role"] for p in d["permissions"]}
	assert roles == {"Accounts User", "Accounts Manager", "System Manager"}
	assert [f["fieldname"] for f in d["fields"]] == d["field_order"]
	assert next(f for f in d["fields"] if f["fieldname"] == "document_type")["options"].split("\n") == ["Purchase Invoice", "Bank Deposit", "Other Document"]
	assert next(f for f in d["fields"] if f["fieldname"] == "status")["read_only"] == 1
	assert _doctype("ledgerx_document_scan_line")["istable"] == 1


def test_reading_is_off_until_an_administrator_switches_it_on():
	s = _doctype("ledgerx_ai_settings")
	f = {x["fieldname"]: x for x in s["fields"]}
	assert f["scan_enabled"]["default"] == "0" and f["scan_enabled"]["fieldtype"] == "Check"
	assert f["scan_daily_limit"]["fieldtype"] == "Int"
	assert [x["fieldname"] for x in s["fields"]] == s["field_order"]


def test_every_label_option_and_message_has_arabic():
	have = {r[0] for r in csv.reader(open(_path("translations", "ar.csv"), encoding="utf-8", newline="")) if len(r) >= 2}
	need = set()
	for name in ("ledgerx_document_scan", "ledgerx_document_scan_line"):
		d = _doctype(name)
		need.add(d["name"])
		for f in d["fields"]:
			for k in ("label", "description"):
				if f.get(k):
					need.add(f[k])
			if f["fieldtype"] == "Select":
				need.update(f["options"].split("\n"))
	for f in _doctype("ledgerx_ai_settings")["fields"]:
		if f["fieldname"] in ("scan_section", "scan_enabled", "scan_daily_limit"):
			need.update(x for x in (f.get("label"), f.get("description")) if x)
	js = open(_path("ledgerx", "doctype", "ledgerx_document_scan", "ledgerx_document_scan.js"), encoding="utf-8").read()
	import re

	need.update(re.findall(r'__\("([^"]+)"', js))
	missing = sorted(n for n in need if n not in have)
	assert not missing, missing
