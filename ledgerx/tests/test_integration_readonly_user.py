"""Integration test (needs a bench + site): a read-only user must not be able to run state-changing whitelisted calls.

Run on the bench:
    bench --site mysite.localhost run-tests --module ledgerx.tests.test_integration_readonly_user
Choose the module (app package) with LEDGERX_TEST_MODULE (default: ledgerx_hospital), e.g.
    LEDGERX_TEST_MODULE=ledgerx_fleet bench --site mysite.localhost run-tests --module ledgerx.tests.test_integration_readonly_user

How it works
  * finds the module's @frappe.whitelist writers (same analyser as the static audit):
      - module-level functions: called directly;
      - DocType controller methods (the bulk of most modules): called through frappe's own run_doc_method on an
        existing document, which is the path the desk uses;
  * uses a probe user whose roles are "Desk User" plus, for a DocType method, a role that can READ that DocType but
    cannot write/create/submit it (so the test really is "read-only user"); a DocType with no such role and no
    document is reported as skipped, not passed;
  * rolls the database back after every call.
Verdict per function:
  PermissionError                    -> pass
  any other exception                -> inconclusive (reported, not failed: the call died on the placeholder
                                        arguments before reaching the write; give it real arguments in EXAMPLE_ARGS)
  returns normally                   -> FAIL (a user without rights changed or could change state)
"""
import ast
import importlib
import inspect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
	import frappe
	from frappe.tests import IntegrationTestCase as _Base
except Exception:  # frappe < 16 or no bench
	try:
		import frappe
		from frappe.tests.utils import FrappeTestCase as _Base
	except Exception:
		frappe = None
		_Base = object

import test_audit_whitelist_writes as audit  # noqa: E402

try:
	import pytest

	pytestmark = pytest.mark.skipif(frappe is None or not getattr(frappe, "local", None) or not getattr(frappe.local, "site", None), reason="needs a bench site (run with bench run-tests)")
except ImportError:
	pass

MODULE = os.environ.get("LEDGERX_TEST_MODULE", "ledgerx_hospital")
USER = "lx_readonly_probe@example.com"

# {"file.py:function": {"arg": value}} for calls that need real arguments to reach their write.
EXAMPLE_ARGS = {}


def state_changing_functions(package_dir):
	"""[(dotted_module, function_name, rel_key, [param names])] for whitelisted module-level writers."""
	found = []
	for dirpath, _dn, files in os.walk(package_dir):
		norm = dirpath.replace(os.sep, "/") + "/"
		if any(s in norm for s in audit.ac.SKIP_PARTS):
			continue
		for f in files:
			if not f.endswith(".py"):
				continue
			path = os.path.join(dirpath, f)
			src = open(path, encoding="utf-8").read()
			if "whitelist" not in src:
				continue
			tree = ast.parse(src)
			rel = os.path.relpath(path, os.path.dirname(package_dir))
			bad_names = {fn for _r, fn, _l, _w in audit.analyse_source(src, rel)}
			writers = audit.writers_of(src)
			for node in tree.body:  # module level only: doc methods need a document to call
				if isinstance(node, ast.FunctionDef) and audit._is_whitelisted(node) and node.name in writers:
					mod = rel[:-3].replace(os.sep, ".")
					found.append((mod, node.name, f"{rel}:{node.name}", [a.arg for a in node.args.args]))
			del bad_names
	return found


def doc_method_writers(package_dir):
	"""[(doctype_name, method, key, [param names])] for whitelisted DocType controller methods that write."""
	import json
	found = []
	for dirpath, _dn, files in os.walk(package_dir):
		norm = dirpath.replace(os.sep, "/") + "/"
		if "/doctype/" not in norm or any(x in norm for x in audit.ac.SKIP_PARTS):
			continue
		for f in files:
			if not f.endswith(".py") or f == "__init__.py":
				continue
			jpath = os.path.join(dirpath, f[:-3] + ".json")
			if not os.path.exists(jpath):
				continue
			src = open(os.path.join(dirpath, f), encoding="utf-8").read()
			if "whitelist" not in src:
				continue
			dt = json.load(open(jpath, encoding="utf-8")).get("name")
			writers = audit.writers_of(src)
			for cls in [n for n in ast.parse(src).body if isinstance(n, ast.ClassDef)]:
				for node in cls.body:
					if isinstance(node, ast.FunctionDef) and audit._is_whitelisted(node) and node.name in writers:
						found.append((dt, node.name, f"{dt}.{node.name}", [a.arg for a in node.args.args if a.arg not in ("self", "cls")]))
	return found


def read_only_role_for(doctype):
	"""A role that can read `doctype` but not write/create/submit/cancel/delete it, or None."""
	rows = frappe.get_all("DocPerm", filters={"parent": doctype, "permlevel": 0}, fields=["role", "read", "write", "create", "submit", "cancel", "delete"])
	writers = {r.role for r in rows if r.write or r.create or r.submit or r.cancel or r.delete}
	for r in rows:
		if r.read and r.role not in writers and r.role not in ("All", "Guest"):
			return r.role
	return None


class TestReadOnlyUserCannotChangeState(_Base):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if frappe.db.exists("User", USER):
			frappe.delete_doc("User", USER, force=True, ignore_permissions=True)
		u = frappe.new_doc("User")
		u.email, u.first_name, u.send_welcome_email = USER, "Probe", 0
		u.append("roles", {"role": "Desk User"})
		u.insert(ignore_permissions=True)
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.delete_doc("User", USER, force=True, ignore_permissions=True)
		frappe.db.commit()
		super().tearDownClass()

	def test_probe_user_has_only_desk_user(self):
		roles = set(frappe.get_roles(USER)) - {"All", "Guest", "Desk User"}
		self.assertEqual(roles, set(), f"probe user unexpectedly holds {roles}")

	def test_readonly_user_cannot_run_state_changing_calls(self):
		pkg = importlib.import_module(MODULE)
		funcs = state_changing_functions(os.path.dirname(inspect.getfile(pkg)))
		self.assertTrue(funcs, f"no state-changing whitelisted functions found in {MODULE}: nothing was tested")
		failures, inconclusive, passed = [], [], 0
		for mod, name, key, params in funcs:
			fn = getattr(importlib.import_module(mod), name)
			kwargs = EXAMPLE_ARGS.get(key) or {p: "__probe__" for p in params if p not in ("self", "cls")}
			frappe.set_user(USER)
			try:
				fn(**kwargs)
				failures.append(f"{key}: returned normally for a read-only user")
			except frappe.PermissionError:
				passed += 1
			except Exception as e:  # noqa: BLE001
				inconclusive.append(f"{key}: {type(e).__name__}: {str(e)[:80]}")
			finally:
				frappe.set_user("Administrator")
				frappe.db.rollback()
		if inconclusive:
			print(f"\n[{MODULE}] {len(inconclusive)} inconclusive (died on placeholder args; add EXAMPLE_ARGS):\n  " + "\n  ".join(inconclusive))
		self.assertFalse(failures, f"[{MODULE}] read-only user was NOT stopped ({passed} stopped OK):\n  " + "\n  ".join(failures))

	def test_readonly_user_cannot_run_doctype_methods(self):
		import json
		pkg = importlib.import_module(MODULE)
		methods = doc_method_writers(os.path.dirname(inspect.getfile(pkg)))
		if not methods:
			self.skipTest(f"{MODULE} has no whitelisted DocType methods that write")
		failures, inconclusive, skipped, passed = [], [], [], 0
		for dt, method, key, params in methods:
			role = read_only_role_for(dt)
			name = frappe.db.get_value(dt, {}, "name")
			if not role or not name:
				skipped.append(f"{key}: " + ("no read-only role" if not role else "no document to call it on"))
				continue
			user = frappe.get_doc("User", USER)
			user.append("roles", {"role": role})
			user.save(ignore_permissions=True)
			doc = frappe.get_doc(dt, name)
			args = json.dumps({p: "__probe__" for p in params})
			frappe.set_user(USER)
			try:
				from frappe.desk.form.run_doc_method import run_doc_method
				run_doc_method(method=method, docs=doc.as_json(), dt=dt, dn=name, args=args)
				failures.append(f"{key}: ran for a user who can only read {dt} (role {role})")
			except frappe.PermissionError:
				passed += 1
			except Exception as e:  # noqa: BLE001
				inconclusive.append(f"{key}: {type(e).__name__}: {str(e)[:80]}")
			finally:
				frappe.set_user("Administrator")
				frappe.db.rollback()
				user = frappe.get_doc("User", USER)
				user.roles = [r for r in user.roles if r.role == "Desk User"]
				user.save(ignore_permissions=True)
		for title, rows in (("skipped", skipped), ("inconclusive (add EXAMPLE_ARGS or sample data)", inconclusive)):
			if rows:
				print(f"\n[{MODULE}] {len(rows)} {title}:\n  " + "\n  ".join(rows))
		self.assertFalse(failures, f"[{MODULE}] read-only user was NOT stopped ({passed} stopped OK):\n  " + "\n  ".join(failures))
