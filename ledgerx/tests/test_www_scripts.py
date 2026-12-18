import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_no_page_redefines_the_global_dollar():
	"""Frappe's web bundle loads jQuery AFTER a page's own inline script and takes over `$`. A page that defines its own
	`function $(id)` works while it loads, then every `$("x").value` is undefined once the bundle replaces it
	(the labels page was opened with item_group=undefined&size=undefined...)."""
	bad = []
	for path in glob.glob(os.path.join(ROOT, "www", "*.html")):
		text = open(path, encoding="utf-8").read()
		if re.search(r"function\s+\$\s*\(|(?:var|let|const)\s+\$\s*=|window\.\$\s*=", text):
			bad.append(os.path.basename(path))
	assert not bad, bad
