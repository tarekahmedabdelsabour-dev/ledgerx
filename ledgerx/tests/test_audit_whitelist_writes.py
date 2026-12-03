"""Audit 2: every @frappe.whitelist() function that writes must (a) be POST-only and (b) check permission.

Static AST analysis (no bench). Scope: all LedgerX repos (see audit_common).

WRITE  = a call to .db_set / .set_value / .save / .insert / .submit / .cancel / .delete / .delete_doc / .rename_doc,
         in the function itself or (one or more levels) in a same-file helper it calls.
CHECK  = one of
         * a call to a name in audit_allowlists.PERMISSION_HELPERS (frappe.has_permission, doc.check_permission,
           frappe.only_for, ...) or to a same-file helper that contains one;
         * `raise frappe.PermissionError` / frappe.throw(..., frappe.PermissionError);
         * a role gate: frappe.get_roles(...) / frappe.session.user compared in an `if` that ends in throw/raise
           (accepted loosely: any use of get_roles or `has_role` in the function);
         * Document-API writes (save/insert/submit/cancel/delete) WITHOUT ignore_permissions=True: Frappe itself
           checks permission there, so they count as checked unless the permission bypass is switched on.
         db_set / set_value / delete_doc(ignore_permissions) / rename_doc bypass the check and need an explicit CHECK.
POST   = decorator has methods=["POST"] (or PUT/DELETE only).

Exemptions live in audit_allowlists.py with a reason each.
"""
import ast
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import audit_allowlists as al  # noqa: E402
import audit_common as ac  # noqa: E402

WRITE_ATTRS = {"db_set", "set_value", "save", "insert", "submit", "cancel", "delete", "delete_doc", "rename_doc"}
SELF_CHECKING_WRITES = {"save", "insert", "submit", "cancel", "delete"}  # Document API: checks perms unless ignored
ROLE_HELPERS = {"get_roles", "has_role"}


def _call_name(node):
	f = node.func
	if isinstance(f, ast.Attribute):
		return f.attr
	if isinstance(f, ast.Name):
		return f.id
	return None


def _bypasses(call):
	"""True when a call passes ignore_permissions=True."""
	for kw in call.keywords:
		if kw.arg == "ignore_permissions" and not (isinstance(kw.value, ast.Constant) and kw.value.value in (False, 0, None)):
			return True
	return False


def _flags_bypass(fn):
	"""`doc.flags.ignore_permissions = True` anywhere in the function."""
	for n in ast.walk(fn):
		if isinstance(n, ast.Assign):
			for t in n.targets:
				if isinstance(t, ast.Attribute) and t.attr == "ignore_permissions":
					return True
	return False


def _is_whitelisted(fn):
	return any("whitelist" in ast.unparse(d) for d in fn.decorator_list)


def _is_post_only(fn):
	for d in fn.decorator_list:
		if isinstance(d, ast.Call) and "whitelist" in ast.unparse(d.func):
			for kw in d.keywords:
				if kw.arg == "methods":
					try:
						methods = {str(m).upper() for m in ast.literal_eval(kw.value)}
					except Exception:
						return False
					return bool(methods) and "GET" not in methods
	return False


class Facts:
	"""What a single function body does (own statements only; helper calls resolved by the caller)."""

	def __init__(self, fn):
		self.writes = []        # (lineno, attr, self_checked)
		self.checks = False
		self.calls = set()
		bypass_all = _flags_bypass(fn)
		for n in ast.walk(fn):
			if isinstance(n, ast.Raise) and n.exc is not None and "PermissionError" in ast.unparse(n.exc):
				self.checks = True
			if not isinstance(n, ast.Call):
				continue
			name = _call_name(n)
			if not name:
				continue
			self.calls.add(name)
			if name in al.PERMISSION_HELPERS or name in ROLE_HELPERS:
				# has_permission(..., throw=False) used as a plain boolean is still the author's gate; accept.
				self.checks = True
			if name == "throw" and "PermissionError" in ast.unparse(n):
				self.checks = True
			if name in al.EXTRA_WRITERS:
				self.writes.append((n.lineno, name, True))  # saves via Document.save: permission-checked by Frappe
			if name in WRITE_ATTRS:
				if name == "set_value" and "cache" in ast.unparse(n.func):
					continue  # frappe.cache.set_value is the cache, not the database
				# frappe.db.set_value / doc.db_set are never self-checked; Document API is, unless bypassed
				self_checked = name in SELF_CHECKING_WRITES and not _bypasses(n) and not bypass_all
				self.writes.append((n.lineno, name, self_checked))


def analyse_source(src, rel="<mem>"):
	"""Return list of (rel, function, lineno, problem) for one source text."""
	try:
		tree = ast.parse(src)
	except SyntaxError:
		return []
	funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
	facts = {name: Facts(fn) for name, fn in funcs.items()}

	def resolve(name, seen=None):
		"""(writes, checks) of a function including same-file helpers it calls."""
		seen = seen or set()
		if name in seen or name not in facts:
			return [], False
		seen.add(name)
		f = facts[name]
		writes, checks = list(f.writes), f.checks
		for c in f.calls:
			if c in funcs and c != name:
				w, k = resolve(c, seen)
				writes += w
				checks = checks or k
		return writes, checks

	problems = []
	for name, fn in funcs.items():
		if not _is_whitelisted(fn):
			continue
		key = f"{rel}:{name}"
		writes, checks = resolve(name)
		if not writes:
			continue
		unchecked = [w for w in writes if not w[2]]
		kinds = ", ".join(sorted({w[1] for w in writes}))
		if not _is_post_only(fn) and key not in al.GET_WRITE_OK:
			problems.append((rel, name, fn.lineno, f"writes ({kinds}) but is not methods=[\"POST\"]"))
		if unchecked and not checks and key not in al.WRITE_WITHOUT_CHECK_OK:
			kinds_u = ", ".join(sorted({w[1] for w in unchecked}))
			problems.append((rel, name, fn.lineno, f"writes ({kinds_u}) with no permission check"))
	return problems


def writers_of(src):
	"""Names of whitelisted functions in `src` that write (directly or through same-file helpers)."""
	tree = ast.parse(src)
	funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
	facts = {k: Facts(v) for k, v in funcs.items()}

	def writes(name, seen):
		if name in seen or name not in facts:
			return False
		seen.add(name)
		return bool(facts[name].writes) or any(writes(c, seen) for c in facts[name].calls if c in funcs)

	return {n for n, fn in funcs.items() if _is_whitelisted(fn) and writes(n, set())}


def collect():
	problems, scanned, whitelisted = [], 0, 0
	for repo, path, pkg in ac.repos():
		for p in ac.iter_files(path, ".py"):
			try:
				src = open(p, encoding="utf-8").read()
			except Exception:
				continue
			if "whitelist" not in src:
				continue
			scanned += 1
			rel = os.path.relpath(p, path)
			whitelisted += src.count("@frappe.whitelist")
			for r, fn, line, why in analyse_source(src, rel):
				problems.append((repo, r, fn, line, why))
	return problems, scanned, whitelisted


def format_problems(problems):
	return "\n".join(f"  {repo} | {rel}:{line} | {fn} | {why}" for repo, rel, fn, line, why in sorted(problems))


# ---------------------------------------------------------------- tests
def test_scan_is_not_vacuous():
	_p, files, wl = collect()
	assert files > 20 and wl > 100, f"scanned {files} files / {wl} whitelisted functions: discovery is broken"


def test_whitelisted_writers_are_post_only_and_permission_checked():
	problems, files, wl = collect()
	assert not problems, (
		f"{len(problems)} whitelisted function(s) write without POST-only or without a permission check "
		f"(scanned {wl} whitelisted functions in {files} files):\n" + format_problems(problems)
	)


def _p(src):
	return [(fn, why) for _r, fn, _l, why in analyse_source(src, "t.py")]


def test_analyser_flags_unchecked_get_writer():
	src = "@frappe.whitelist()\ndef f(n):\n\tfrappe.db.set_value('X', n, 'a', 1)\n"
	whys = [w for _f, w in _p(src)]
	assert any("not methods" in w for w in whys) and any("no permission check" in w for w in whys)


def test_analyser_accepts_post_with_check():
	src = ("@frappe.whitelist(methods=['POST'])\ndef f(n):\n\tfrappe.only_for('System Manager')\n"
	       "\tfrappe.db.set_value('X', n, 'a', 1)\n")
	assert _p(src) == []


def test_analyser_document_api_is_self_checked_unless_bypassed():
	ok = "@frappe.whitelist(methods=['POST'])\ndef f():\n\td = frappe.new_doc('X')\n\td.insert()\n"
	bad = "@frappe.whitelist(methods=['POST'])\ndef f():\n\td = frappe.new_doc('X')\n\td.insert(ignore_permissions=True)\n"
	bad2 = "@frappe.whitelist(methods=['POST'])\ndef f():\n\td = frappe.new_doc('X')\n\td.flags.ignore_permissions = True\n\td.save()\n"
	assert _p(ok) == []
	assert [w for _f, w in _p(bad)] == ["writes (insert) with no permission check"]
	assert [w for _f, w in _p(bad2)] == ["writes (save) with no permission check"]


def test_analyser_follows_same_file_helpers():
	writer = ("def _w(n):\n\tfrappe.db.set_value('X', n, 'a', 1)\n"
	          "@frappe.whitelist(methods=['POST'])\ndef f(n):\n\t_w(n)\n")
	checked = ("def _chk():\n\tfrappe.only_for('Sales Manager')\n"
	           "def _w(n):\n\tfrappe.db.set_value('X', n, 'a', 1)\n"
	           "@frappe.whitelist(methods=['POST'])\ndef f(n):\n\t_chk()\n\t_w(n)\n")
	assert [w for _f, w in _p(writer)] == ["writes (set_value) with no permission check"]
	assert _p(checked) == []


def test_analyser_ignores_readers_and_non_whitelisted():
	assert _p("@frappe.whitelist()\ndef f():\n\treturn frappe.get_all('X')\n") == []
	assert _p("def f(n):\n\tfrappe.db.set_value('X', n, 'a', 1)\n") == []


def test_analyser_rejects_get_in_methods_list():
	src = ("@frappe.whitelist(methods=['GET','POST'])\ndef f(n):\n\tfrappe.has_permission('X', 'write', throw=True)\n"
	       "\tfrappe.db.set_value('X', n, 'a', 1)\n")
	assert [w for _f, w in _p(src)] == ['writes (set_value) but is not methods=["POST"]']


def test_analyser_ignores_cache_set_value_and_sees_extra_writers():
	cache = "@frappe.whitelist(methods=['POST'])\ndef f():\n\tfrappe.cache.set_value('k', 1)\n"
	assert _p(cache) == []
	extra = "@frappe.whitelist()\ndef f(self):\n\treturn self.run_and_save(lambda: 1)\n"
	assert [w for _f, w in _p(extra)] == ['writes (run_and_save) but is not methods=["POST"]']
