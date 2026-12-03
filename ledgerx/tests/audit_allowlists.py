"""Allowlists for test_audit_whitelist_writes.py.

Keep these SMALL and justified: every entry is a place where the audit is told "trust this".
"""

# Helper functions (last dotted name) that check permissions internally. A whitelisted function that calls one of
# them is treated as permission-checked. Add a helper here only after reading it and confirming it raises
# PermissionError (or frappe.throw(..., frappe.PermissionError)) for a caller without rights.
PERMISSION_HELPERS = {
	# Frappe core
	"has_permission", "check_permission", "only_for", "has_website_permission", "validate_auth",
	"check_doctype_permission", "has_permission_for_doc",
	# Verified helpers: constant-time compare of the shared secret, raises AuthenticationError otherwise
	# (ledgerx_fleet/api/gps.py::_check_token, used by the token-authenticated GPS ingest endpoint).
	"_check_token",
}

# Helpers defined in OTHER files that persist the document (a same-file call graph cannot see into them).
# ledgerx_research/plan_base.py::run_and_save does `self.save()`.
EXTRA_WRITERS = {"run_and_save"}

# Whitelisted functions (module-relative "file.py:function") that write but are deliberately open.
# Each needs a reason.
WRITE_WITHOUT_CHECK_OK = {
	"ledgerx/api/lang.py:set_language": "only ever changes the caller's own User.language (frappe.session.user); Guest returns early",
	"ledgerx/meet.py:decline": "only touches the caller's own participant row (p.user == frappe.session.user); _need_enabled rejects Guest",
}

# Whitelisted functions that write but are deliberately GET-callable (idempotent logging, etc.). Needs a reason.
GET_WRITE_OK = {
	# "ledgerx/api.py:some_function": "why this is safe",
}
