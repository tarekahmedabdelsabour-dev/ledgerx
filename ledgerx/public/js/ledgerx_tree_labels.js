// Shows Arabic names in the Chart of Accounts and Cost Center trees. ERPNext prints the raw account name there
// without translating it, so standard names (Cash In Hand, Fixed Assets...) stayed English. Names you typed
// yourself have no translation and are left exactly as they are.
(function () {
	let queued = false;

	function onTree() {
		try {
			const r = frappe.get_route();
			return r && r[0] === "Tree" && ["Account", "Cost Center"].includes(r[1]);
		} catch (e) {
			return false;
		}
	}

	function run() {
		queued = false;
		if (!onTree()) return;
		document.querySelectorAll(".tree-label").forEach((el) => {
			const src = el.dataset.lxSrc || el.textContent.trim();
			if (el.dataset.lxSrc === undefined) el.dataset.lxSrc = src;
			const tr = __(src);
			if (tr && tr !== src && el.textContent.trim() === src) el.textContent = tr;
		});
	}

	function schedule() {
		if (queued) return;
		queued = true;
		requestAnimationFrame(run);
	}

	function start() {
		if (!document.body) return setTimeout(start, 200);
		new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
	}
	start();
})();
