/* Calls from the phone pages (driver and salesman). These pages have no desk, so: a call button, a list of
   who to call (supervisor, managers), and a check for incoming calls every few seconds.
   Server side: ledgerx/meet.py (people, start, join, decline, incoming). The call itself is a Jitsi room. */
(function () {
	if (window.__lx_pmeet) return;
	window.__lx_pmeet = 1;
	var me = document.currentScript, CSRF = (me && me.getAttribute("data-csrf")) || "";
	var $ = function (id) { return document.getElementById(id); };
	var seen = {}, panel, bar, ringing = null;

	function esc(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : s; return d.innerHTML; }
	function api(method, args, post) {
		var opt = { credentials: "same-origin", headers: { "Accept": "application/json", "X-Frappe-CSRF-Token": CSRF } };
		var url = "/api/method/ledgerx.meet." + method;
		if (post) { var fd = new FormData(); for (var k in (args || {})) fd.append(k, args[k]); opt.method = "POST"; opt.body = fd; }
		else if (args) { url += "?" + Object.keys(args).map(function (k) { return k + "=" + encodeURIComponent(args[k]); }).join("&"); }
		return fetch(url, opt).then(function (r) { return r.json().then(function (j) { if (!r.ok || j.exc) throw j; return j.message; }); });
	}
	function toast(t) {
		var d = document.createElement("div");
		d.textContent = t;
		d.style.cssText = "position:fixed;left:50%;transform:translateX(-50%);bottom:150px;background:#240b22;color:#fff;padding:10px 16px;border-radius:10px;z-index:100001;font-size:14px;max-width:90%";
		document.body.appendChild(d); setTimeout(function () { d.remove(); }, 3500);
	}
	function open_room(meeting) {
		var w = window.open("", "_blank"); // opened on the tap so the phone browser does not block it
		api("join", { meeting: meeting }, true).then(function (r) {
			if (r && r.url) { if (w && !w.closed) w.location = r.url; else window.location = r.url; } else if (w) w.close();
		}).catch(function () { if (w) w.close(); toast("تعذر فتح المكالمة"); });
	}

	function ring(c) {
		if (seen[c.meeting]) return;
		seen[c.meeting] = 1; ringing = c.meeting;
		try { navigator.vibrate && navigator.vibrate([300, 150, 300, 150, 300]); } catch (e) {}
		bar.innerHTML = '<div style="font-weight:700;font-size:16px">' + esc(c.host) + (c.kind === "Call" ? " بيتصل بك" : " دعاك لاجتماع") + '</div>' +
			'<div style="opacity:.8;font-size:13px;margin:2px 0 10px">' + (c.mode === "Audio" ? "مكالمة صوت" : "مكالمة فيديو") + (c.title ? " · " + esc(c.title) : "") + '</div>' +
			'<button id="lxp-join" style="background:#16A34A;color:#fff;border:0;border-radius:10px;padding:12px 22px;font-size:16px;margin-inline-end:8px">رد</button>' +
			'<button id="lxp-no" style="background:#DC2626;color:#fff;border:0;border-radius:10px;padding:12px 22px;font-size:16px">رفض</button>';
		bar.style.display = "block";
		$("lxp-join").onclick = function () { hideBar(); open_room(c.meeting); };
		$("lxp-no").onclick = function () { hideBar(); api("decline", { meeting: c.meeting }, true).catch(function () {}); };
		setTimeout(function () { if (ringing === c.meeting) hideBar(); }, 60000);
	}
	function hideBar() { ringing = null; bar.style.display = "none"; }
	function poll() {
		if (document.hidden || ringing) return;
		api("incoming").then(function (rows) { (rows || []).forEach(ring); }).catch(function () {});
	}

	function call(user, mode) {
		panel.style.display = "none";
		api("start", { users: JSON.stringify([user]), mode: mode }, true).then(open_room).catch(function (e) {
			var m = "تعذر بدء المكالمة";
			try { var sm = JSON.parse(e._server_messages || "[]"); if (sm.length) m = JSON.parse(sm[0]).message.replace(/<[^>]+>/g, ""); } catch (x) {}
			toast(m);
		});
	}
	function showPanel() {
		panel.style.display = "block";
		panel.innerHTML = '<div style="font-weight:700;font-size:17px;margin-bottom:10px">اتصال</div><div id="lxp-list" style="color:#866984">جاري التحميل...</div>' +
			'<button id="lxp-x" style="margin-top:12px;width:100%;padding:12px;border:0;border-radius:10px;background:#ede5ec;font-size:15px">إغلاق</button>';
		$("lxp-x").onclick = function () { panel.style.display = "none"; };
		api("people").then(function (rows) {
			var box = $("lxp-list");
			if (!rows || !rows.length) { box.textContent = "مفيش حد متاح للاتصال. اطلب من المدير يحدد لك مشرفاً."; return; }
			box.innerHTML = rows.map(function (r, i) {
				return '<div style="display:flex;align-items:center;gap:8px;padding:10px 0;border-top:1px solid #ede5ec"><div style="flex:1"><div style="font-weight:600;color:#271225">' + esc(r.full_name) +
					'</div><div style="font-size:12px;color:#866984">' + esc(r.tag || "") + '</div></div>' +
					'<button data-i="' + i + '" data-m="Audio" style="border:0;border-radius:10px;padding:10px 14px;background:#671c60;color:#fff;font-size:14px">صوت</button>' +
					'<button data-i="' + i + '" data-m="Video" style="border:0;border-radius:10px;padding:10px 14px;background:#c134b5;color:#fff;font-size:14px">فيديو</button></div>';
			}).join("");
			box.querySelectorAll("button").forEach(function (b) { b.onclick = function () { call(rows[+b.getAttribute("data-i")].name, b.getAttribute("data-m")); }; });
		}).catch(function () { $("lxp-list").textContent = "المكالمات غير متاحة حالياً"; });
	}

	function build() {
		var fab = document.createElement("button");
		fab.type = "button"; fab.title = "اتصال"; fab.setAttribute("aria-label", "اتصال");
		fab.style.cssText = "position:fixed;bottom:84px;inset-inline-end:14px;z-index:9999;width:52px;height:52px;border-radius:50%;border:0;background:#671c60;box-shadow:0 4px 14px rgba(36, 11, 34,.35);display:flex;align-items:center;justify-content:center;padding:0";
		fab.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6 19.8 19.8 0 0 1-3.1-8.7A2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z"/></svg>';
		fab.onclick = showPanel;
		panel = document.createElement("div");
		panel.style.cssText = "display:none;position:fixed;left:0;right:0;bottom:0;z-index:100000;background:#fff;border-radius:18px 18px 0 0;padding:18px 16px 22px;box-shadow:0 -8px 30px rgba(0,0,0,.25);max-height:70vh;overflow:auto;direction:rtl;font-family:inherit";
		bar = document.createElement("div");
		bar.style.cssText = "display:none;position:fixed;left:12px;right:12px;top:12px;z-index:100002;background:#240b22;color:#fff;border-radius:14px;padding:14px 16px;direction:rtl;box-shadow:0 8px 30px rgba(0,0,0,.4);font-family:inherit";
		document.body.appendChild(fab); document.body.appendChild(panel); document.body.appendChild(bar);
		poll(); setInterval(poll, 8000);
	}
	// only for a logged-in user whose calls are turned on: the server answers 401/403 otherwise and nothing is shown
	function start() {
		api("incoming").then(function (rows) { build(); (rows || []).forEach(ring); }).catch(function () {});
	}
	if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
