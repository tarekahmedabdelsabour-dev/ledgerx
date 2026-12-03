"""Audit 1: no role may be able to write, create or submit a DocType without being able to read it.

Static (no bench). Walks every DocType JSON of every LedgerX repo (plus DocPerm / Custom DocPerm rows in fixtures) and
fails with one line per offence: repo | DocType | role | permlevel | what it has | what is missing.

Frappe treats each permission row on its own, so a row with `write` but no `read` gives a role an action it cannot
open the document to perform, or (worse) a permission that looks granted in the role manager but never works.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import audit_common as ac  # noqa: E402

NEEDS_READ = ("write", "create", "submit")


def _rows_of(doc):
	"""Yield (doctype_name, row) for a DocType JSON or a fixture list."""
	if isinstance(doc, dict) and doc.get("doctype") == "DocType":
		for row in doc.get("permissions") or []:
			yield doc.get("name"), row
	elif isinstance(doc, list):
		for item in doc:
			if isinstance(item, dict) and item.get("doctype") in ("DocPerm", "Custom DocPerm"):
				yield item.get("parent"), item


def collect():
	"""Return (offences, scanned_doctypes, scanned_rows)."""
	offences, doctypes, rows = [], set(), 0
	for repo, path, _pkg in ac.repos():
		for p in ac.iter_files(path, ".json"):
			doc = ac.load_json(p)
			if doc is None:
				continue
			for dt, row in _rows_of(doc):
				rows += 1
				doctypes.add((repo, dt))
				has = [k for k in NEEDS_READ if int(row.get(k) or 0)]
				if has and not int(row.get("read") or 0):
					offences.append((repo, dt, row.get("role"), int(row.get("permlevel") or 0), has, os.path.relpath(p, path)))
	return offences, len(doctypes), rows


def format_offences(offences):
	lines = [f"  {repo} | {dt} | role: {role} | permlevel {lvl} | has {', '.join(has)} but no read  ({rel})"
	         for repo, dt, role, lvl, has, rel in sorted(offences, key=lambda o: (o[0], str(o[1]), str(o[2])))]
	return "\n".join(lines)


def test_scan_is_not_vacuous():
	_off, doctypes, rows = collect()
	assert doctypes > 50 and rows > 100, f"scanned only {doctypes} DocTypes / {rows} permission rows: repository discovery is broken"


def test_no_role_writes_creates_or_submits_without_read():
	offences, doctypes, rows = collect()
	assert not offences, (
		f"{len(offences)} permission row(s) grant write/create/submit without read "
		f"(scanned {doctypes} DocTypes, {rows} rows):\n" + format_offences(offences)
	)


def test_detector_catches_a_bad_row_and_accepts_a_good_one():
	good = {"doctype": "DocType", "name": "X", "permissions": [{"role": "R", "read": 1, "write": 1, "create": 1, "submit": 1}]}
	bad = {"doctype": "DocType", "name": "Y", "permissions": [{"role": "R", "write": 1}, {"role": "S", "create": 1, "submit": 1, "read": 0}]}
	assert [r for _d, r in _rows_of(good) if any(r.get(k) for k in NEEDS_READ) and not r.get("read")] == []
	flagged = [r["role"] for _d, r in _rows_of(bad) if any(r.get(k) for k in NEEDS_READ) and not r.get("read")]
	assert flagged == ["R", "S"]
	fixture = [{"doctype": "Custom DocPerm", "parent": "Z", "role": "T", "write": 1}]
	assert [(d, r["role"]) for d, r in _rows_of(fixture)] == [("Z", "T")]
