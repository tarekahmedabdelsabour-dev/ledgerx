frappe.pages["ledgerx-meet"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Calls and Meetings"), single_column: true });
	const esc = frappe.utils.escape_html;
	let chosen = []; // [{name, full_name}]

	$(wrapper).find(".layout-main-section").html(
		'<div style="display:flex;gap:16px;flex-wrap:wrap">' +
		'<div class="lm-new" style="flex:1 1 320px;max-width:420px"></div>' +
		'<div class="lm-recent" style="flex:2 1 380px"></div></div>'
	);
	const $new = $(wrapper).find(".lm-new");
	$new.html(
		'<div class="frappe-card" style="padding:16px">' +
		"<h5>" + __("New call or meeting") + "</h5>" +
		'<div class="lm-title"></div><div class="lm-mode"></div><div class="lm-when"></div><div class="lm-user"></div>' +
		'<div class="lm-chips" style="margin:8px 0;min-height:28px"></div>' +
		'<button class="btn btn-primary btn-sm lm-start" style="width:100%">' + __("Start") + "</button>" +
		'<div class="text-muted small" style="margin-top:8px">' + __("One person is a call. Two or more is a group meeting. Leave the time empty to start now.") + "</div></div>"
	);
	const f = (sel, df) => { const c = frappe.ui.form.make_control({ df: df, parent: $new.find(sel), render_input: true }); return c; };
	const title = f(".lm-title", { fieldtype: "Data", fieldname: "title", label: __("Title (optional)") });
	const mode = f(".lm-mode", { fieldtype: "Select", fieldname: "mode", label: __("Mode"), options: ["Video", "Audio"], default: "Video" });
	mode.set_value("Video");
	const when = f(".lm-when", { fieldtype: "Datetime", fieldname: "when", label: __("Schedule for (optional)") });
	const who = f(".lm-user", { fieldtype: "Link", fieldname: "who", label: __("Add people"), options: "User",
		get_query: () => ({ filters: { enabled: 1, user_type: "System User" } }),
		change: () => { const v = who.get_value(); if (v && v !== frappe.session.user && !chosen.find((c) => c.name === v)) { chosen.push({ name: v, full_name: frappe.user.full_name(v) || v }); } who.set_value(""); chips(); } });

	function chips() {
		const $c = $new.find(".lm-chips").empty();
		chosen.forEach((c) => {
			$('<span class="badge" style="margin:2px;padding:6px 8px;font-size:12px;background:var(--control-bg);color:var(--text-color)"></span>')
				.html(esc(c.full_name) + ' <a href="#" style="margin-inline-start:6px">&times;</a>')
				.find("a").on("click", (e) => { e.preventDefault(); chosen = chosen.filter((x) => x.name !== c.name); chips(); }).end()
				.appendTo($c);
		});
	}

	$new.find(".lm-start").on("click", () => {
		if (!chosen.length) return frappe.msgprint(__("Choose at least one person"));
		const scheduled = when.get_value();
		const w = scheduled ? null : window.open("", "_blank");
		frappe.call({ method: "ledgerx.meet.start", type: "POST", freeze: true, args: { users: chosen.map((c) => c.name), mode: mode.get_value(), title: title.get_value(), scheduled_for: scheduled || undefined } })
			.then((r) => {
				chosen = []; chips(); title.set_value(""); when.set_value("");
				if (scheduled) { frappe.show_alert({ message: __("Meeting scheduled. The people were notified."), indicator: "green" }); load(); return; }
				return frappe.call({ method: "ledgerx.meet.join", type: "POST", args: { meeting: r.message } }).then((j) => {
					if (j.message && j.message.url) { if (w && !w.closed) w.location = j.message.url; else window.open(j.message.url, "_blank"); }
					load();
				});
			}).catch(() => { if (w) w.close(); });
	});

	function badge(s) {
		const c = { Live: "green", Scheduled: "blue", Ended: "gray", Cancelled: "red" }[s] || "gray";
		return '<span class="indicator-pill ' + c + '">' + __(s) + "</span>";
	}
	const resp = { Invited: "&#8943;", Joined: "&#10003;", Declined: "&#10007;" };

	function load() {
		frappe.call({ method: "ledgerx.meet.recent" }).then((r) => {
			const $r = $(wrapper).find(".lm-recent").empty();
			const rows = r.message || [];
			if (!rows.length) return $r.html('<div class="text-muted" style="padding:16px">' + __("No calls or meetings yet.") + "</div>");
			rows.forEach((m) => {
				const ppl = m.people.map((p) => esc(p.full_name) + " " + (resp[p.response] || "")).join("، ");
				const $c = $('<div class="frappe-card" style="padding:12px 14px;margin-bottom:8px"></div>');
				const when = m.scheduled_for ? " &middot; " + frappe.datetime.str_to_user(m.scheduled_for) : " &middot; " + frappe.datetime.prettyDate(m.creation);
				$c.html('<div style="display:flex;justify-content:space-between;gap:8px;align-items:center"><b>' + esc(m.title || (m.kind === "Call" ? __("Call") : __("Meeting"))) + "</b>" + badge(m.status) + "</div>" +
					'<div class="text-muted small">' + esc(m.host_name) + " &middot; " + (m.mode === "Audio" ? __("Audio") : __("Video")) + when + "</div>" +
					'<div class="small" style="margin:6px 0">' + ppl + '</div><div class="lm-btns"></div>');
				const $b = $c.find(".lm-btns");
				const btn = (label, cls, fn) => $('<button class="btn btn-xs ' + cls + '" style="margin-inline-end:6px"></button>').text(label).on("click", fn).appendTo($b);
				if (m.status === "Live" || (m.status === "Scheduled" && m.mine)) btn(m.status === "Scheduled" ? __("Start now") : __("Join"), "btn-primary", () => window.ledgerx_join_meeting(m.name));
				if (m.mine && (m.status === "Live" || m.status === "Scheduled")) {
					btn(__("Add people"), "btn-default", () => addPeople(m.name));
					btn(m.status === "Scheduled" ? __("Cancel") : __("End"), "btn-default", () => frappe.call({ method: "ledgerx.meet.end", type: "POST", args: { meeting: m.name } }).then(load));
				}
				$r.append($c);
			});
		});
	}

	function addPeople(name) {
		const d = new frappe.ui.Dialog({ title: __("Add people"), fields: [{ fieldtype: "Table MultiSelect", fieldname: "users", label: __("People"), options: "LedgerX Meeting Participant", reqd: 1 }],
			primary_action_label: __("Invite"), primary_action: (v) => {
				const users = (v.users || []).map((x) => x.user).filter(Boolean);
				frappe.call({ method: "ledgerx.meet.add_people", type: "POST", args: { meeting: name, users: users } }).then((r) => { d.hide(); frappe.show_alert({ message: __("{0} invited", [r.message]), indicator: "green" }); load(); });
			} });
		d.show();
	}

	frappe.realtime.on("ledgerx_meet_update", () => { if (wrapper.is_visible !== false) load(); });
	$(wrapper).on("show", load);
	load();
};
