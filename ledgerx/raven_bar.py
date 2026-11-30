"""A call button inside Raven (/raven).

Raven is a standalone single-page app: it does not load the desk bundles, so the call button of
ledgerx_meet.js never reaches it. Every HTML response for /raven gets one small script injected,
without touching Raven's own files (its updates keep working). The button opens the Calls and
Meetings page of the desk, where audio, video and group calls are started.
"""

from ledgerx import __version__


def is_raven_path(path):
	path = (path or "").rstrip("/")
	return path == "/raven" or path.startswith("/raven/")


def inject(html):
	"""Return `html` (bytes) with the script tag added, or unchanged when it is not the Raven shell."""
	if b"</body>" not in html:
		return html
	tag = b'<script src="/assets/ledgerx/js/ledgerx_raven.js?v=' + __version__.encode() + b'" defer></script>'
	return html.replace(b"</body>", tag + b"</body>", 1)


def after_request(response=None, request=None):
	"""Frappe `after_request` hook. Must never break a response."""
	try:
		if response is None or request is None or not is_raven_path(request.path):
			return
		if "text/html" not in (response.headers.get("Content-Type") or ""):
			return
		if getattr(response, "direct_passthrough", False):
			return
		data = response.get_data()
		new = inject(data)
		if new != data:
			response.set_data(new)
	except Exception:
		pass
