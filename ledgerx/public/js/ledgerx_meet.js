/* LedgerX calls and meetings: the incoming-call dialog and a call button on every desk page.
   The call room itself is a Jitsi room (opened in a new tab); the server side is ledgerx/meet.py. */
(function () {
	if (window.__lx_meet) return;
	window.__lx_meet = 1;
	var rings = {};

	function joinMeeting(name) {
		var w = window.open("", "_blank"); // opened on the click so the browser does not block it
		frappe.call({ method: "ledgerx.meet.join", args: { meeting: name } }).then(function (r) {
			var url = r.message && r.message.url;
			if (!url) { if (w) w.close(); return; }
			if (w && !w.closed) w.location = url; else window.open(url, "_blank");
		}).catch(function () { if (w) w.close(); });
	}
	window.ledgerx_join_meeting = joinMeeting;

	function ring(d) {
		if (!d || !d.meeting || rings[d.meeting]) return;
		var label = d.kind === "Call" ? __("{0} is calling you", [frappe.utils.escape_html(d.host)]) : __("{0} invited you to a meeting", [frappe.utils.escape_html(d.host)]);
		var dlg = new frappe.ui.Dialog({
			title: d.kind === "Call" ? __("Incoming call") : __("Meeting invitation"),
			primary_action_label: __("Join"),
			primary_action: function () { close(); joinMeeting(d.meeting); },
			secondary_action_label: __("Decline"),
			secondary_action: function () { close(); frappe.call({ method: "ledgerx.meet.decline", args: { meeting: d.meeting } }); },
		});
		dlg.$body.html('<div style="padding:8px 0;font-size:15px"><b>' + label + '</b><div class="text-muted" style="margin-top:4px">' +
			frappe.utils.escape_html(d.title || "") + " &middot; " + (d.mode === "Audio" ? __("Audio") : __("Video")) + "</div></div>");
		var timer = setTimeout(close, 60000);
		function close() { clearTimeout(timer); delete rings[d.meeting]; try { dlg.hide(); } catch (e) {} }
		dlg.onhide = function () { clearTimeout(timer); delete rings[d.meeting]; };
		rings[d.meeting] = dlg;
		dlg.show();
	}

	function fab() {
		if (document.getElementById("lx-meet-fab")) return;
		var b = document.createElement("button");
		b.id = "lx-meet-fab";
		b.type = "button";
		b.title = __("Calls and meetings");
		b.setAttribute("aria-label", __("Calls and meetings"));
		b.style.cssText = "position:fixed;bottom:76px;inset-inline-end:20px;z-index:10000;width:44px;height:44px;border-radius:50%;border:0;cursor:pointer;padding:0;" +
			"background:#671c60;box-shadow:0 4px 14px rgba(36, 11, 34,.3);display:flex;align-items:center;justify-content:center";
		b.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6 19.8 19.8 0 0 1-3.1-8.7A2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z"/></svg>';
		b.onclick = function () { frappe.set_route("ledgerx-meet"); };
		document.body.appendChild(b);
	}

	function chatFab() {
		if (document.getElementById("lx-chat-fab")) return;
		var b = document.createElement("button");
		b.id = "lx-chat-fab";
		b.type = "button";
		b.title = __("Chat");
		b.setAttribute("aria-label", __("Chat"));
		b.style.cssText = "position:fixed;bottom:128px;inset-inline-end:20px;z-index:10000;width:44px;height:44px;border-radius:50%;border:0;cursor:pointer;padding:0;" +
			"background:#c134b5;box-shadow:0 4px 14px rgba(36, 11, 34,.3);display:flex;align-items:center;justify-content:center";
		b.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';
		b.onclick = function () { window.open("/raven", "_blank"); };
		document.body.appendChild(b);
	}

	var tries = 0;
	var wait = setInterval(function () {
		if (++tries > 120) return clearInterval(wait);
		if (!(window.frappe && frappe.boot && frappe.realtime && frappe.ui && frappe.ui.Dialog && document.body)) return;
		clearInterval(wait);
		if (!(frappe.boot.ledgerx_meet && frappe.boot.ledgerx_meet.enabled)) return;
		frappe.realtime.on("ledgerx_call", ring);
		frappe.realtime.on("ledgerx_meet_declined", function (d) { frappe.show_alert({ message: __("{0} declined", [d.user]), indicator: "orange" }, 6); });
		fab();
		if (frappe.boot.ledgerx_meet.chat) chatFab();
	}, 500);
})();
