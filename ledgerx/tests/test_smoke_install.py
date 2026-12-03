"""Smoke test: install a LedgerX module with its dependencies, run migrate, and check that every DocType loads.

OPT-IN (it changes the site!). Run it on a scratch site, never on production:
    LEDGERX_SMOKE=1 LEDGERX_SMOKE_SITE=smoke.localhost LEDGERX_SMOKE_APP=ledgerx_hospital \\
        python -m pytest apps/ledgerx/ledgerx/tests/test_smoke_install.py -s
or just the DocType check on an already installed app:
    bench --site mysite.localhost execute ledgerx.tests.test_smoke_install.verify_doctypes --kwargs '{"app": "ledgerx_hospital"}'

Steps (each shells out to `bench`, from LEDGERX_BENCH or the bench that contains this file):
  1. read required_apps from the module's hooks.py and install the missing ones first, in dependency order;
  2. bench install-app <app>   (skipped for apps already on the site);
  3. bench migrate;
  4. verify_doctypes: every DocType of the app has meta, a table, and every Link/Table field points at a DocType that exists.
The static parts (dependency order, DocType discovery) are pure python and are tested without a bench.
"""
import ast
import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import audit_common as ac  # noqa: E402

BASE_APPS = ("frappe", "erpnext", "hrms")


def required_apps(hooks_path):
	src = open(hooks_path, encoding="utf-8").read()
	for n in ast.walk(ast.parse(src)):
		if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "required_apps" for t in n.targets):
			return list(ast.literal_eval(n.value))
	return []


def install_order(app, catalogue=None):
	"""Apps to install before `app` (dependencies first), then `app` itself. catalogue: {package: hooks.py path}."""
	cat = catalogue if catalogue is not None else {pkg: os.path.join(path, pkg, "hooks.py") for _r, path, pkg in ac.repos()}
	order, seen = [], set()

	def visit(a):
		if a in seen:
			return
		seen.add(a)
		hp = cat.get(a)
		for dep in (required_apps(hp) if hp and os.path.exists(hp) else []):
			visit(dep)
		order.append(a)

	visit(app)
	return order


def doctype_names(app):
	"""DocType names shipped by `app` (from the JSON files)."""
	for _r, path, pkg in ac.repos():
		if pkg == app:
			out = []
			for p in ac.iter_files(path, ".json"):
				doc = ac.load_json(p)
				if isinstance(doc, dict) and doc.get("doctype") == "DocType":
					out.append(doc["name"])
			return sorted(out)
	return []


def verify_doctypes(app):
	"""Run through `bench execute`: every DocType of `app` must load. Raises with the full list of problems."""
	import frappe
	problems, names = [], doctype_names(app)
	if not names:
		raise AssertionError(f"no DocTypes found for {app}")
	for dt in names:
		try:
			if not frappe.db.exists("DocType", dt):
				problems.append(f"{dt}: not installed")
				continue
			meta = frappe.get_meta(dt)
			if not meta.istable and not meta.issingle and not frappe.db.table_exists(dt):
				problems.append(f"{dt}: table missing")
			for f in meta.fields:
				if f.fieldtype in ("Link", "Table", "Table MultiSelect") and f.options and not frappe.db.exists("DocType", f.options):
					problems.append(f"{dt}.{f.fieldname}: points at missing DocType '{f.options}'")
			if not meta.istable and not meta.issingle:
				frappe.get_list(dt, limit=1)  # loads the list view path too
		except Exception as e:  # noqa: BLE001
			problems.append(f"{dt}: {type(e).__name__}: {str(e)[:100]}")
	print(f"verified {len(names)} DocTypes of {app}: {len(problems)} problem(s)")
	if problems:
		raise AssertionError("\n  ".join([f"{len(problems)} problem(s) in {app}:"] + problems))
	return len(names)


# ------------------------------------------------------------------ static self-tests (no bench)
def test_install_order_puts_dependencies_first(tmp_path):
	def hooks(name, deps):
		p = tmp_path / f"{name}.py"
		p.write_text(f"required_apps = {deps!r}\n")
		return str(p)
	cat = {"a": hooks("a", ["erpnext", "b"]), "b": hooks("b", ["erpnext", "c"]), "c": hooks("c", [])}
	assert install_order("a", cat) == ["erpnext", "c", "b", "a"]


def test_install_order_survives_a_cycle(tmp_path):
	p = tmp_path / "x.py"
	p.write_text("required_apps = ['y']\n")
	q = tmp_path / "y.py"
	q.write_text("required_apps = ['x']\n")
	assert install_order("x", {"x": str(p), "y": str(q)}) == ["y", "x"]


def test_every_module_declares_resolvable_dependencies():
	cat = {pkg: os.path.join(path, pkg, "hooks.py") for _r, path, pkg in ac.repos()}
	assert len(cat) >= 10
	for app in cat:
		for dep in install_order(app, cat):
			assert dep in cat or dep in BASE_APPS, f"{app} requires {dep}, which is neither a LedgerX app nor frappe/erpnext/hrms"


def test_doctype_discovery_finds_doctypes():
	assert len(doctype_names("ledgerx_hospital")) > 5


# ------------------------------------------------------------------ the real smoke (opt-in)
def _bench():
	bench = os.environ.get("LEDGERX_BENCH") or os.path.abspath(os.path.join(ac.CORE_REPO, "..", ".."))
	if not os.path.isdir(os.path.join(bench, "sites")):
		pytest.skip("not inside a bench (set LEDGERX_BENCH)")
	return bench


def _run(bench, *args):
	r = subprocess.run(["bench", *args], cwd=bench, capture_output=True, text=True, timeout=3600)
	assert r.returncode == 0, f"bench {' '.join(args)} failed:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}"
	return r.stdout


@pytest.mark.skipif(os.environ.get("LEDGERX_SMOKE") != "1", reason="opt-in: set LEDGERX_SMOKE=1 (changes the site)")
def test_install_migrate_and_every_doctype_loads():
	bench = _bench()
	site = os.environ.get("LEDGERX_SMOKE_SITE", "smoke.localhost")
	app = os.environ.get("LEDGERX_SMOKE_APP", "ledgerx_hospital")
	installed = _run(bench, "--site", site, "list-apps")
	for dep in install_order(app):
		if dep not in installed:
			_run(bench, "--site", site, "install-app", dep)
	_run(bench, "--site", site, "migrate")
	out = _run(bench, "--site", site, "execute", "ledgerx.tests.test_smoke_install.verify_doctypes", "--kwargs", json.dumps({"app": app}))
	assert "problem(s)" in out and " 0 problem(s)" in out, out[-500:]
