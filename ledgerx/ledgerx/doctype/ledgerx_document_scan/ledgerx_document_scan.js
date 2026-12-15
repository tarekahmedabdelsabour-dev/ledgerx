frappe.ui.form.on("LedgerX Document Scan", {
	setup(frm) {
		const accounts = () => ({ filters: { company: frm.doc.company, is_group: 0 } });
		["expense_account", "bank_account", "counter_account"].forEach((f) => frm.set_query(f, accounts));
	},

	refresh(frm) {
		render_preview(frm);
		frm.set_intro("");
		const done = frm.doc.status === "Draft Created";
		if (!frm.is_new() && frm.doc.file && !done) {
			frm.add_custom_button(__("Read Document"), () => read_document(frm));
		}
		if (frm.doc.status === "Extracted" && frm.doc.document_type !== "Other Document") {
			frm.add_custom_button(__("Create Draft"), () => create_draft(frm)).addClass("btn-primary");
		}
		if (done && frm.doc.created_doctype && frm.doc.created_name) {
			frm.add_custom_button(__("Open Draft"), () => frappe.set_route("Form", frm.doc.created_doctype, frm.doc.created_name));
			frm.set_intro(__("A draft was created. Open it, check it and submit it yourself."), "green");
		} else if (frm.doc.error) {
			frm.set_intro(frappe.utils.escape_html(frm.doc.error), "red");
		} else if (frm.doc.status === "Extracted" && frm.doc.warnings) {
			const items = frm.doc.warnings.split("\n").map((w) => "<li>" + frappe.utils.escape_html(w) + "</li>").join("");
			frm.set_intro("<ul style='margin:0;padding-inline-start:18px'>" + items + "</ul>", "orange");
		} else if (frm.doc.status === "New" && !frm.is_new() && frm.doc.file) {
			frm.set_intro(__("Press Read Document. Check what was read before creating a draft."), "blue");
		}
	},

	file(frm) {
		render_preview(frm);
	},
});

function render_preview(frm) {
	const wrap = frm.fields_dict.preview && frm.fields_dict.preview.$wrapper;
	if (!wrap) return;
	const url = frm.doc.file || "";
	if (!/^\/(private\/)?files\/[^?#]*$/.test(url) || url.includes("..")) {
		wrap.html("");
		return;
	}
	const safe = frappe.utils.escape_html(url);
	if (/\.pdf$/i.test(url)) {
		wrap.html(`<a href="${safe}" target="_blank" rel="noopener">${__("Open the PDF")}</a>`);
	} else {
		wrap.html(`<img src="${safe}" alt="" style="max-width:100%;max-height:480px;border:1px solid var(--border-color);border-radius:6px">`);
	}
}

function with_saved(frm, then) {
	if (frm.is_dirty()) {
		frm.save().then(then);
	} else {
		then();
	}
}

function read_document(frm) {
	const go = () => {
		frappe.call({
			method: "ledgerx.api.scan.read_document",
			type: "POST",
			args: { name: frm.doc.name },
			freeze: true,
			freeze_message: __("Reading the document..."),
		}).then(() => frm.reload_doc());
	};
	if (frm.doc.status === "Extracted") {
		frappe.confirm(__("Reading again replaces what is in the fields. Continue?"), () => with_saved(frm, go));
	} else {
		with_saved(frm, go);
	}
}

function create_draft(frm) {
	with_saved(frm, () => {
		frappe.call({
			method: "ledgerx.api.scan.create_draft",
			type: "POST",
			args: { name: frm.doc.name },
			freeze: true,
			freeze_message: __("Creating the draft..."),
		}).then((r) => {
			frm.reload_doc();
			const m = r.message;
			if (!m) return;
			frappe.show_alert({ message: __("Draft created: {0}", [m.name]), indicator: "green" });
			if (m.tax_total) {
				frappe.msgprint(__("The tax printed on the document ({0}) is NOT in the draft. Add the tax template yourself before you submit it.", [m.tax_total]));
			}
		});
	});
}
