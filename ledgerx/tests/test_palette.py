"""The plum/purple + champagne-gold palette is applied everywhere the old navy/teal/amber one was."""
import glob
import os
import re

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUB = os.path.join(PKG, "public")

OLD = ("0b2a5b", "0b5e78", "14b8a6", "0f766e", "0d9488", "115e59", "071a3a", "f0fdfa", "ccfbf1",
       "99f6e4", "ffd166", "f5a524", "e39a0b", "0a1a33", "12335a", "0f2a4a", "1d3557", "2a4a73", "f3f8fa", "1d4ed8", "0f172a", "1e3358", "16264a", "0f1b33")
THEME_FILES = ("css/ledgerx.css", "css/ledgerx_web.css", "css/ledgerx_odoo.css", "js/ledgerx_ai.js", "js/ledgerx_lang.js", "docs/docs.css",
               "js/ledgerx_meet.js", "js/ledgerx_portal_meet.js", "js/ledgerx_raven.js", "js/ledgerx_crm.js")
LOGOS = ("ledgerx-logo.svg", "ledgerx-logo-light.svg", "ledgerx-mark.svg", "ledgerx-favicon.svg")


def _read(rel):
	with open(os.path.join(PUB, rel), encoding="utf-8") as f:
		return f.read().lower()


def _lum(h):
	h = h.lstrip("#")
	ch = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
	ch = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
	return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def _ratio(a, b):
	la, lb = sorted((_lum(a), _lum(b)), reverse=True)
	return (la + 0.05) / (lb + 0.05)


def test_no_old_navy_teal_amber_hex_left_in_the_theme_files():
	for rel in THEME_FILES:
		text = _read(rel)
		left = [c for c in OLD if "#" + c in text]
		assert not left, (rel, left)


def test_old_token_names_are_gone_so_nothing_says_teal_for_a_purple():
	for rel in ("css/ledgerx.css", "css/ledgerx_web.css", "css/ledgerx_odoo.css"):
		assert "lx-teal" not in _read(rel) and "lx-navy" not in _read(rel), rel


def test_the_core_tokens_are_the_banner_colours():
	css = _read("css/ledgerx.css")
	assert "--lx-purple-700: #671c60" in css
	assert "--lx-gold-500: #d4a94f" in css
	assert re.search(r"--btn-primary:\s*var\(--lx-purple-700\)", css)


def test_logos_and_every_app_icon_use_the_new_palette_only():
	files = [os.path.join("images", n) for n in LOGOS] + sorted(
		os.path.relpath(p, PUB) for p in glob.glob(os.path.join(PUB, "images", "apps", "*.svg")))
	assert len(files) >= 30
	for rel in files:
		text = _read(rel)
		assert not [c for c in OLD if "#" + c in text], rel


def test_the_logo_mark_is_plum_to_purple_with_gold():
	svg = _read("images/ledgerx-mark.svg")
	assert "#4a1d49" in svg and "#a24aa6" in svg
	assert "#f1dda6" in svg and "#d4a94f" in svg


def test_primary_button_text_is_readable_in_both_themes():
	assert _ratio("#ffffff", "#671c60") >= 4.5        # light: white on purple
	assert _ratio("#240b22", "#c07cc2") >= 4.5        # dark: plum on light purple
	assert _ratio("#671c60", "#ffffff") >= 4.5        # links on white
	assert _ratio("#c07cc2", "#1c0d1b") >= 4.5        # links on the dark surface


def _src(*parts):
	with open(os.path.join(PKG, *parts), encoding="utf-8") as f:
		return f.read()


def test_every_branding_path_carries_the_version_so_a_cached_old_logo_is_never_shown():
	"""The navbar mark is stored by path in Navbar Settings; the browser keeps an unchanged URL for days."""
	install = _src("install.py")
	for name in ("LOGO", "MARK", "FAVICON"):
		line = re.search(r"^%s = (.+)$" % name, install, re.M).group(1)
		assert "?v=" in line and "__version__" in line, (name, line)
	hooks = _src("hooks.py")
	assert re.search(r'app_logo_url = f?"[^"]*\?v=', hooks)
	assert hooks.count("?v=") >= 3          # logo + favicon + splash


def test_the_app_colour_in_hooks_is_the_new_purple():
	assert 'app_color = "#671C60"' in _src("hooks.py")


def test_the_fallback_mark_and_the_crm_favicon_are_versioned_too():
	assert re.search(r'^MARK = f".*ledgerx-mark\.svg\?v=', _src("boot.py"), re.M)
	assert 'ledgerx-favicon.svg?v=' in _src("crm_branding.py")
