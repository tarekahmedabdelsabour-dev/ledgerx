"""Shared helpers for the cross-repo audit tests (pure python: no frappe, no bench).

Which repositories are scanned
------------------------------
All sibling folders of the core `ledgerx` repository that look like a LedgerX app:
a name starting with "ledgerx" (or exactly "payment_network"), a git checkout, and a `<package>/hooks.py`.
On a bench this is `apps/`; in the cloud sandbox it is `/home/claude`.
If two folders hold the same package (a stale copy), the one with the newest commit wins.

Override with `LEDGERX_REPOS=/path/a,/path/b` (absolute paths) to scan something else.
"""
import json
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
CORE_REPO = os.path.abspath(os.path.join(HERE, "..", ".."))  # <repo>/ledgerx/tests -> <repo>
SKIP_PARTS = ("node_modules", "__pycache__", "/tests/", "/public/dist", "/.git/", "/tools/")


def _package_of(repo):
	for name in sorted(os.listdir(repo)):
		if os.path.isfile(os.path.join(repo, name, "hooks.py")):
			return name
	return None


def _head_time(repo):
	try:
		out = subprocess.run(["git", "-C", repo, "log", "-1", "--format=%ct"], capture_output=True, text=True, timeout=10)
		return int(out.stdout.strip() or 0)
	except Exception:
		return 0


def repos():
	"""[(repo_name, repo_path, package_name)] sorted by name."""
	env = os.environ.get("LEDGERX_REPOS")
	if env:
		paths = [p.strip() for p in env.split(",") if p.strip()]
	else:
		parent = os.path.dirname(CORE_REPO)
		paths = [os.path.join(parent, d) for d in sorted(os.listdir(parent))
		         if (d.startswith("ledgerx") or d == "payment_network") and os.path.exists(os.path.join(parent, d, ".git"))]
	best = {}
	for p in paths:
		pkg = _package_of(p) if os.path.isdir(p) else None
		if not pkg:
			continue
		if pkg not in best or _head_time(p) > _head_time(best[pkg]):
			best[pkg] = p
	return sorted(((os.path.basename(p), p, pkg) for pkg, p in best.items()), key=lambda x: x[0])


def iter_files(repo_path, ext):
	for d, _dn, fn in os.walk(repo_path):
		norm = d.replace(os.sep, "/") + "/"
		if any(s in norm for s in SKIP_PARTS):
			continue
		for f in fn:
			if f.endswith(ext):
				yield os.path.join(d, f)


def load_json(path):
	try:
		with open(path, encoding="utf-8") as fh:
			return json.load(fh)
	except Exception:
		return None
