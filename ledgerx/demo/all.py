"""Run the demo data of every installed LedgerX app, in dependency order.

    bench --site mysite.localhost execute ledgerx.demo.all.run

Take a backup first. Restoring that backup is how the demo is removed. Each app runs on its own: if one fails the others still run,
and a summary is printed at the end. Safe to run again (every script adds only what is missing)."""
import importlib

import frappe

ORDER = [
	("ledgerx.demo.foundation", "ledgerx", "Foundation (companies, branches, employees, items)"),
	("ledgerx_manufacturing.demo", "ledgerx_manufacturing", "Manufacturing"),
	("ledgerx_research.demo", "ledgerx_research", "Research"),
	("ledgerx_hospital.demo", "ledgerx_hospital", "Hospital"),
	("ledgerx_pharmacy.demo", "ledgerx_pharmacy", "Pharmacy"),
	("ledgerx_malls.demo", "ledgerx_malls", "Malls"),
	("ledgerx_tax.demo", "ledgerx_tax", "Tax"),
	("ledgerx_store.demo", "ledgerx_store", "Store"),
	("ledgerx_sales.demo", "ledgerx_sales", "Sales"),
	("ledgerx_fleet.demo", "ledgerx_fleet", "Fleet"),
	("ledgerx_showroom.demo", "ledgerx_showroom", "Showroom"),
	("ledgerx_hotels.demo", "ledgerx_hotels", "Hotels"),
	("ledgerx_education.demo", "ledgerx_education", "Education"),
	("ledgerx_realestate.demo", "ledgerx_realestate", "Real estate"),
	("payment_network.demo", "payment_network", "Payments"),
]


def run(only=None):
	installed = set(frappe.get_installed_apps())
	wanted = set(only.split(",")) if only else None
	results = []
	for module, app, label in ORDER:
		if app not in installed or (wanted and app not in wanted):
			continue
		print(f"\n=== {label}")
		try:
			importlib.import_module(module).run()
			frappe.db.commit()
			results.append((label, "finished"))
		except Exception as e:
			frappe.db.rollback()
			frappe.log_error(title=f"Demo {label}")
			print(f"  STOPPED: {str(e)[:200]}")
			results.append((label, "stopped"))
	print("\nSummary")
	for label, state in results:
		print(f"  {label}: {state}")
	print("A 'finished' app can still show failed steps above. Details are in Error Log (titles start with 'Demo').")
