// A visible "arrange icons" button on the home screen. Frappe already supports dragging icons (each user's layout is
// saved on their own), but only through a right-click menu on empty space; this button opens the same mode.
(function () {
	const ID = "lx-arrange-icons";

	function page() {
		try {
			return frappe.pages && frappe.pages["desktop"] && frappe.pages["desktop"].desktop_page;
		} catch (e) {
			return null;
		}
	}

	function ensure() {
		try {
			const grid = document.querySelector(".desktop-container .icons");
			const existing = document.getElementById(ID);
			const p = page();
			if (!grid || !p || p.edit_mode || !p.start_editing_layout) {
				if (existing) existing.remove();
				return;
			}
			if (existing) return;
			const btn = document.createElement("button");
			btn.id = ID;
			btn.type = "button";
			btn.className = "btn btn-default btn-sm";
			btn.title = __("Arrange icons");
			btn.textContent = "✎ " + __("Arrange icons");
			btn.style.cssText = "position:fixed;bottom:16px;inset-inline-end:16px;z-index:1000;box-shadow:0 2px 8px rgba(0,0,0,.15)";
			btn.addEventListener("click", () => {
				frappe.new_desktop_icons = JSON.parse(JSON.stringify(frappe.desktop_icons));
				p.start_editing_layout();
				btn.remove();
			});
			document.body.appendChild(btn);
		} catch (e) {
			/* never break the page */
		}
	}

	setInterval(ensure, 1000);
})();
