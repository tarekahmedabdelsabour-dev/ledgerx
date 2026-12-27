/* Call and desk buttons inside Raven (/raven). Raven has no desk scripts, so this is injected by ledgerx/raven_bar.py. */
(function () {
	if (window.__lx_raven) return;
	window.__lx_raven = 1;
	var ar = /^ar/i.test(document.documentElement.lang || navigator.language || "");
	function btn(id, bottom, bg, title, href, svg) {
		var b = document.createElement("a");
		b.id = id;
		b.href = href;
		b.target = "_blank";
		b.rel = "noopener";
		b.title = title;
		b.setAttribute("aria-label", title);
		b.style.cssText = "position:fixed;bottom:" + bottom + "px;left:8px;z-index:10000;width:44px;height:44px;border-radius:50%;" +
			"background:" + bg + ";box-shadow:0 4px 14px rgba(36, 11, 34,.3);display:flex;align-items:center;justify-content:center";
		b.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + svg + "</svg>";
		document.body.appendChild(b);
	}
	function add() {
		if (!document.body || document.getElementById("lx-raven-call")) return;
		btn("lx-raven-call", 120, "#671c60", ar ? "مكالمات واجتماعات" : "Calls and meetings", "/app/ledgerx-meet",
			'<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6 19.8 19.8 0 0 1-3.1-8.7A2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z"/>');
		btn("lx-raven-desk", 172, "#240b22", ar ? "العودة للنظام" : "Back to the system", "/app",
			'<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>');
	}
	var n = 0, t = setInterval(function () { add(); if (document.getElementById("lx-raven-call") || ++n > 40) clearInterval(t); }, 500);
})();
