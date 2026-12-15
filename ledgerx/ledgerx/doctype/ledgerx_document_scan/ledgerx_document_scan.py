from frappe.model.document import Document

# Filled by the reader only (ledgerx.api.scan sets flags.scan_system). A person editing the form, or calling the
# REST API, cannot move a scan to another status, point it at someone else's record or rewrite what the reader kept.
SYSTEM_FIELDS = ("status", "warnings", "error", "created_doctype", "created_name", "raw_result")
DEFAULTS = {"status": "New", "warnings": "", "error": "", "created_doctype": "", "created_name": "", "raw_result": ""}


class LedgerXDocumentScan(Document):
	def validate(self):
		if self.flags.get("scan_system"):
			return
		old = None if self.is_new() else self.get_doc_before_save()
		for f in SYSTEM_FIELDS:
			self.set(f, (old.get(f) if old else None) or DEFAULTS[f])
