import frappe
from frappe import _
from frappe.model.document import Document

# Filled by the reader only (ledgerx.api.scan sets flags.scan_system). A person editing the form, or calling the
# REST API, cannot move a scan to another status, point it at someone else's record or rewrite what the reader kept.
SYSTEM_FIELDS = ("status", "warnings", "error", "created_doctype", "created_name", "raw_result")
DEFAULTS = {"status": "New", "warnings": "", "error": "", "created_doctype": "", "created_name": "", "raw_result": ""}
LOCKED_AFTER_READING = ("file", "company", "document_type")  # the draft, the audit trail and the picture must stay together


class LedgerXDocumentScan(Document):
	def validate(self):
		if self.flags.get("scan_system"):
			return
		old = None if self.is_new() else self.get_doc_before_save()
		for f in SYSTEM_FIELDS:
			self.set(f, (old.get(f) if old else None) or DEFAULTS[f])
		if old and old.get("status") in ("Extracted", "Draft Created"):
			for f in LOCKED_AFTER_READING:
				if (self.get(f) or "") != (old.get(f) or ""):
					frappe.throw(_("Create a new scan for another file. This one was already read."), frappe.ValidationError)
		if self.file and (self.is_new() or self.has_value_changed("file")):
			self.check_file_is_usable()

	def check_file_is_usable(self):
		"""An Attach field takes any /files/ address, so someone else's private file could be named here. Accept only
		a file this user can read, or one that is attached to this scan."""
		rows = frappe.get_all("File", filters={"file_url": self.file}, fields=["name", "attached_to_doctype", "attached_to_name"])
		ok = any(
			(r.attached_to_doctype == self.doctype and r.attached_to_name == self.name)
			or frappe.has_permission("File", "read", doc=r.name)
			for r in rows
		)
		if not ok:
			frappe.throw(_("You cannot use this file."), frappe.PermissionError)
