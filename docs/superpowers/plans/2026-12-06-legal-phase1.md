# LedgerX Legal — Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship phase 1 of `ledgerx_legal`: parties, matters, court cases, hearings, configurable deadline rules (Egypt default), time/fees/invoices/expenses, client trust accounts, roles, access log, Arabic translation, demo data.

**Architecture:** A new Frappe app `ledgerx_legal` in its own repo `ledgerx-legal`, mirroring `ledgerx-fleet` (spec-driven DocType generator in `tools/`, `hooks.py`, `install.py`, `translations/ar.csv`). Pure-Python engines (`engine/deadlines.py`, `engine/trust.py`) hold the rules and are unit-tested without a bench; DocType controllers are thin and call them. Accounting stays in ERPNext (Timesheet, Sales Invoice, Journal Entry, Account); the app stores no duplicate ledgers.

**Tech Stack:** Frappe 16 / ERPNext v16 / HRMS, Python 3.14, pytest, `hijri-converter` (pure Python; the implementer confirms its current API before use).

**Spec:** `docs/superpowers/specs/2026-12-06-legal-module-design.md`

## Global Constraints

- App/package name `ledgerx_legal`, repo `ledgerx-legal`, `required_apps = ["erpnext", "hrms"]`, version starts `0.1.0`, bump patch per push.
- Every DocType with any write/create/submit permission row also has `read` (generator enforces).
- Every `@frappe.whitelist()` function that writes is `methods=["POST"]` and checks permission (`doc.check_permission("write")` or `frappe.has_permission(..., throw=True)`).
- Every state-changing or money method locks the row first: `ledgerx.shared.need_status(doc, *statuses, message=...)`.
- Egypt is the default jurisdiction; all Egyptian rules ship with `review_status = "Not reviewed"`; a deadline from a not-reviewed rule can never reach status `Confirmed`.
- Client trust money is never mixed with firm money; a withdrawal that would make a client's balance negative is rejected.
- Arabic first: every label has an entry in `ledgerx_legal/translations/ar.csv`.
- No claim of Najiz / tax-authority integration, no automatic WhatsApp sending, no AI legal advice.
- Must pass `python3 -m pytest ledgerx/tests -q` in the core repo (the shared audits scan sibling `ledgerx*` repos automatically) and the app's own tests.
- Push with `git push origin HEAD:main`; commits end with the standing `Co-Authored-By` / `Claude-Session` lines.

## Review Focus

1. A deadline whose last day is a weekend day or holiday: expected to roll to the next working day, with the roll shown in the explanation.
2. A deadline with no start date, a start date in the past, or a rule with 0 days: rejected with a clear message, never a silent result.
3. Double-click / retry on "Confirm deadline" and on trust "Post" (two users or two clicks): the second attempt must not post twice or confirm twice.
4. A solo lawyer who creates a matter without adding a team: must still see their own matter; a lawyer not on the team must not.
5. A trust withdrawal larger than the balance, a zero or negative amount, and a transfer to fees larger than the open invoice: all rejected.
6. A matter with zero court cases and a case with no hearings: screens and reports must still open.
7. Hijri conversion at month ends and Hijri-based rules crossing a year boundary.

---

## File Structure (repo `ledgerx-legal`)

- `pyproject.toml`, `README.md`, `license.txt`, `tools/{gen.py,spec.py,ar.py}` (copied from fleet, retargeted)
- `ledgerx_legal/hooks.py`, `install.py`, `modules.txt`, `patches.txt`, `tasks.py`
- `ledgerx_legal/engine/deadlines.py` — pure rules engine
- `ledgerx_legal/engine/trust.py` — pure balance/withdrawal checks
- `ledgerx_legal/legal_practice/doctype/...` — generated DocTypes (module "Legal Practice")
- `ledgerx_legal/utils/scope.py` — matter-team permission conditions
- `ledgerx_legal/api.py` — POST actions (confirm deadline, invoice time, post trust)
- `ledgerx_legal/report/matter_profitability/`
- `ledgerx_legal/tests/` — `test_deadlines.py`, `test_trust.py`, `test_scope.py`, `test_static_guards.py`
- Core repo edits: `ledgerx/boot.py` (app title and icon maps), `ledgerx/public/images/apps/legal.svg`

---

### Task 1: Scaffold the app and wire it into LedgerX

**Files:**
- Create: whole skeleton above (repo `ledgerx-legal`, `git init`, remote `origin` on the owner's GitHub as `ledgerx-legal`)
- Modify: `ledgerx/boot.py` (RENAMED_APPS, APP_ICONS), add `ledgerx/public/images/apps/legal.svg`
- Test: `ledgerx_legal/tests/test_static_guards.py`

**Interfaces:**
- Produces: package `ledgerx_legal` importable, `__version__ = "0.1.0"`; `install.after_install()` / `after_migrate()` (idempotent); `install.check_app_permission() -> bool`.

- [ ] **Step 1: Write the failing test** `test_package_is_a_ledgerx_app`: `hooks.py` exists, `required_apps` contains `erpnext` and `hrms`, `add_to_apps_screen[0]["name"] == "ledgerx_legal"`, `modules.txt` lists `Legal Practice`.
- [ ] **Step 2: Run** `python3 -m pytest ledgerx_legal/tests -q` → FAIL (no package).
- [ ] **Step 3: Create the skeleton** by copying the fleet layout; retarget `APP`, `MODULE = "Legal Practice"` in `tools/gen.py`; tile route `/desk/legal-practice`.
- [ ] **Step 4: Run** the test → PASS; run the core audits (`python3 -m pytest ledgerx/tests -q` in `ledgerx`) → still `passed`.
- [ ] **Step 5: Create the GitHub repo** (`gh repo create <owner>/ledgerx-legal --private --source . --push`; if `gh` is not permitted, stop and ask the owner to create the empty repo). Commit, push `main`.

### Task 2: Deadline engine (pure)

**Files:**
- Create: `ledgerx_legal/engine/deadlines.py`
- Test: `ledgerx_legal/tests/test_deadlines.py`

**Interfaces:**
- Produces:
  - `@dataclass Rule(days:int, unit:str="days", calendar:str="gregorian", exclude_start:bool=True, roll_forward:bool=True, recess_policy:str="none")` (`unit` in days|months|years; `calendar` in gregorian|hijri; `recess_policy` in none|extend_to_end)
  - `@dataclass Calendar(weekend_days:set[int], holidays:set[date], recess:list[tuple[date,date]])` (weekday numbers as `date.weekday()`; Egypt weekend `{4,5}`)
  - `@dataclass Result(due:date, steps:list[str])`
  - `compute_deadline(start:date, rule:Rule, cal:Calendar) -> Result` raising `ValueError` for `rule.days <= 0` or invalid unit/calendar/policy.

- [ ] **Step 1: Write failing tests** (all with `Calendar({4,5}, set(), [])` unless stated):
  - `test_days_exclude_start`: start 2026-03-01, 30 days → due 2026-03-31.
  - `test_roll_off_weekend`: start 2026-03-04, 30 days → due 2026-04-05 and `steps` mentions the roll.
  - `test_roll_off_holiday`: same plus holiday 2026-04-05 → due 2026-04-06.
  - `test_no_roll_when_disabled`: `roll_forward=False` → due 2026-04-03.
  - `test_include_start_day`: `exclude_start=False`, start 2026-03-01, 30 days → 2026-03-30.
  - `test_recess_extend_to_end`: recess (2026-07-01, 2026-09-30), due 2026-07-15 with `extend_to_end` → first working day after 2026-09-30.
  - `test_months_end_of_month_clamps`: start 2026-01-31, 1 month → 2026-02-28.
  - `test_zero_days_rejected`, `test_unknown_unit_rejected` (`ValueError`).
  - `test_hijri_month_rule`: one Hijri month from 1447-01-15 equals 1447-02-15 converted to Gregorian (value computed with the library inside the test, not hard-coded).
  - `test_steps_explain_every_adjustment`: `steps` non-empty and one line per adjustment.
- [ ] **Step 2: Run** → FAIL (module missing).
- [ ] **Step 3: Implement** `compute_deadline`; count in the rule's calendar, convert to Gregorian, then apply weekend/holiday roll, then recess (loop until stable, bounded at 366 iterations).
- [ ] **Step 4: Run** → all PASS.
- [ ] **Step 5: Commit** `feat: deadline engine`.

### Task 3: Jurisdiction rule sets and the review gate

**Files:**
- Create DocTypes (via `tools/spec.py` + `tools/gen.py`): `Legal Jurisdiction` (country, weekend days, `is_default`), child `Legal Holiday` (date, label, kind official|judicial), child `Legal Recess` (from, to), `Legal Deadline Rule` (jurisdiction, name, days, unit, calendar, exclude_start, roll_forward, recess_policy, `review_status` Not reviewed|Reviewed, `reviewed_by`, `reviewed_on`)
- Create: `ledgerx_legal/seed/egypt.py` (draft Egyptian rule set), roles `Legal Admin`, `Legal Rules Reviewer` created in `install.py`
- Modify: `install.py` (`seed_egypt()` idempotent, called from `after_migrate`)
- Test: `ledgerx_legal/tests/test_static_guards.py`, `test_seed.py`

**Interfaces:**
- Consumes: `engine.deadlines.Rule/Calendar`.
- Produces: `api.rule_and_calendar(rule_name:str) -> tuple[Rule, Calendar]`; `api.mark_rule_reviewed(rule:str) -> None` (POST, role `Legal Rules Reviewer`, sets reviewer and date, row-locked).

- [ ] **Step 1: Failing tests:** `test_egypt_seed_marks_every_rule_not_reviewed` (all seeded rules have `review_status == "Not reviewed"`), `test_egypt_is_default_and_weekend_is_friday_saturday`, `test_only_reviewer_role_can_mark_reviewed` (static guard: `mark_rule_reviewed` is POST and contains a role/permission check).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** DocType specs, seed module, `rule_and_calendar`, `mark_rule_reviewed`. Seed content: the implementer drafts the well-known Egyptian procedural periods and cites the source of each in the rule's description; none is marked Reviewed.
- [ ] **Step 4: Run** → PASS; run `python3 tools/gen.py`.
- [ ] **Step 5: Commit.**

### Task 4: Parties, matters, court cases, team access

**Files:**
- Create DocTypes: `Legal Party` (name, `party_type` Client|Opponent|Related|Witness, national id / commercial register, contacts, optional `customer` link to ERPNext Customer, created for clients), `Legal Matter` (title, client, practice area, status Open|On hold|Closed, `team` child `Legal Matter Team` (user, role Lead|Member), `opened_on`), `Court Case` (matter, court, circuit, case number, case year, level First instance|Appeal|Cassation, status), `Legal Hearing` (court case, date, time, result, next hearing date)
- Create: `ledgerx_legal/utils/scope.py` (`cond_legal_matter(user)`, `has_permission(doc, user, permission_type)` and equivalents for Court Case, Legal Hearing, Legal Deadline)
- Modify: `hooks.py` (`permission_query_conditions`, `has_permission`)
- Test: `ledgerx_legal/tests/test_scope.py`

**Interfaces:**
- Produces: `scope.visible_matters_sql(user:str) -> str` (SQL fragment; `Legal Admin` and System Manager see all; others see matters where they are in `team` **or** are `owner`).

- [ ] **Step 1: Failing tests** (pure, on the SQL builder): `test_admin_sees_all` returns `""`; `test_member_condition_mentions_team_and_owner`; `test_solo_creator_keeps_access` (owner clause present even with empty team); `test_user_is_escaped` (a quote in the user name is escaped).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** specs, controllers (`validate`: matter needs a client party of type Client; new matter adds creator to the team as Lead), scope module, hooks.
- [ ] **Step 4: Run** → PASS; run audits.
- [ ] **Step 5: Commit.**

### Task 5: Deadlines and hearings → deadlines

**Files:**
- Create DocType `Legal Deadline` (court case, rule, start date, due date, `explanation` Long Text, `status` Proposed|Confirmed|Missed|Done, `confirmed_by`, `confirmed_on`)
- Modify: `api.py`, `tasks.py` (daily reminders: deadlines due within 7 days → ToDo/notification for the matter team)
- Test: `ledgerx_legal/tests/test_static_guards.py`, `test_deadline_flow.py`

**Interfaces:**
- Consumes: `api.rule_and_calendar`, `engine.deadlines.compute_deadline`.
- Produces: `api.propose_deadline(court_case:str, rule:str, start_date:str) -> str` (POST; creates a `Proposed` deadline with `due_date` and `explanation`, returns its name); `api.confirm_deadline(name:str) -> str` (POST; `check_permission("write")`; `need_status(doc, "Proposed")`; raises if the rule is `Not reviewed`; sets `Confirmed`).

- [ ] **Step 1: Failing tests:** `test_confirm_refused_for_not_reviewed_rule` (pure helper `can_confirm(rule_review_status:str) -> bool` is False for `"Not reviewed"`, True for `"Reviewed"`); `test_confirm_and_propose_are_post_and_checked` (static guard); `test_confirm_locks_the_row` (static guard that `confirm_deadline` calls `need_status`).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the DocType, the two API methods, `can_confirm`, the daily task; reject missing/invalid start date with `frappe.throw`.
- [ ] **Step 4: Run** → PASS; run audits.
- [ ] **Step 5: Commit; push; owner tries slice (a) on his bench** (migrate, open Legal Practice, create a client, matter, case, propose a deadline from an Egyptian rule, confirm it is refused until the rule is reviewed).

### Task 6: Time, fees, invoices, expenses, profitability

**Files:**
- Create DocTypes: `Legal Fee Agreement` (matter, type Hourly|Fixed|Retainer|Success fee, rate / amount, currency), `Legal Expense` (matter, date, amount, description, `billable`, `invoiced`)
- Create: custom field `legal_matter` (Link) on `Timesheet Detail` via `install.py`; `report/matter_profitability/` (script report: billed fees, expenses, cost of time at employee costing rate, margin per matter and per lawyer)
- Modify: `api.py`
- Test: `ledgerx_legal/tests/test_billing.py`

**Interfaces:**
- Produces: `api.invoice_matter_time(matter:str) -> str` (POST; permission check; `need_status` on the matter being `Open`/`On hold`; builds a Sales Invoice from unbilled Timesheet rows of that matter at the agreement's hourly rate plus billable uninvoiced expenses; marks them invoiced; returns the invoice name); pure `engine.billing.price_hours(rows:list[tuple[float,float]]) -> float` (hours × rate sum, rounded to 2).

- [ ] **Step 1: Failing tests:** `test_price_hours_rounds_to_two_places` (`[(1.5, 200.0), (0.25, 333.33)] → 383.33`); `test_invoice_matter_time_is_post_checked_and_locked` (static guard); `test_matter_with_no_billable_rows_raises` (pure helper raises `ValueError` on an empty list).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** engine helper, DocTypes, custom field, API, report.
- [ ] **Step 4: Run** → PASS; audits.
- [ ] **Step 5: Commit; push; owner tries slice (b).**

### Task 7: Client trust accounts

**Files:**
- Create DocTypes: `Legal Trust Account` (client party, company, `account` link to an ERPNext liability Account created per client under a parent "Client Trust Funds", optional `bank_account` link, `balance` read-only), `Legal Trust Transaction` (trust account, kind Deposit|Withdrawal|Transfer to fees, amount, reason, `status` Draft|Posted, `journal_entry`, optional invoice for transfers)
- Create: `ledgerx_legal/engine/trust.py`
- Modify: `api.py`, `install.py` (create the parent account group per company on demand, never at install without a company)
- Test: `ledgerx_legal/tests/test_trust.py`

**Interfaces:**
- Produces: `engine.trust.check_withdrawal(balance:float, amount:float) -> None` (raises `ValueError` if `amount <= 0` or `amount > balance`); `engine.trust.check_fee_transfer(balance:float, amount:float, invoice_outstanding:float) -> None` (also raises if `amount > invoice_outstanding`); `api.post_trust_transaction(name:str) -> str` (POST; permission check; `need_status(doc, "Draft")`; re-reads the balance under the lock; creates the Journal Entry; sets `Posted`).

- [ ] **Step 1: Failing tests:** `test_withdrawal_over_balance_rejected`, `test_withdrawal_exact_balance_allowed`, `test_zero_and_negative_amounts_rejected`, `test_fee_transfer_over_invoice_rejected`, `test_post_is_post_checked_and_locked` (static guard), `test_posting_twice_is_impossible` (static guard that status is rechecked under lock).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** engine, DocTypes, API; balance = sum of Posted transactions (deposits minus withdrawals minus transfers), computed from rows, not stored authoritative.
- [ ] **Step 4: Run** → PASS; audits.
- [ ] **Step 5: Commit; push; owner tries slice (c).**

### Task 8: Roles, access log, export, translation, demo data, release

**Files:**
- Create: DocType `Legal Access Log` (user, doctype, name, timestamp); `api.log_access(doctype:str, name:str) -> None` (POST, permission read on the document); `api.export_matter(matter:str) -> dict` (POST-less read allowed as GET; permission read; returns the matter with cases, hearings, deadlines, time, expenses, trust summary as JSON); matter form JS calling `log_access` on load
- Create: `ledgerx_legal/translations/ar.csv` (every label and message), `demo/` seed (`install.load_demo()` idempotent: 1 client, 1 matter, 2 cases, hearings, a proposed deadline)
- Modify: `README.md`, docs for the owner (Arabic), `hooks.py` version, core `ledgerx` tests allowlists only if the audits flag a justified exemption (each with a reason)
- Test: `test_static_guards.py` (translation coverage: every DocType label and field label has an Arabic entry), `test_export.py`

- Also create `ledgerx_legal/utils/dates.py` with `hijri_label(d: date) -> str` (e.g. "1447-09-01 هـ") and show it beside the Gregorian date on Hearing and Deadline forms (spec: Hijri and Gregorian side by side).

- [ ] **Step 1: Failing tests:** `test_hijri_label_matches_converter` (a fixed Gregorian date's label equals the library's conversion computed in the test), `test_every_label_has_arabic`, `test_log_access_is_post_and_checked`, `test_export_requires_read_permission` (static guard).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** the above; run `tools/gen.py`; bump version to `0.1.1`.
- [ ] **Step 4: Run** the app tests, the core audits, and the opt-in smoke install (`LEDGERX_SMOKE=1`) → all PASS.
- [ ] **Step 5: Commit, push `main`; give the owner the install commands (backup, `bench get-app`, `bench --site mysite.localhost install-app ledgerx_legal`, migrate, restart), and the checklist for him and his lawyer: review the Egyptian rules, mark reviewed, confirm a deadline.**
