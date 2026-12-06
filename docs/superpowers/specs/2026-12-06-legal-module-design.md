# LedgerX Legal (ledgerx_legal) — design

Date: 2026-12-06 · Status: all open questions answered; awaiting owner's final approval

## Intent and why
A general-purpose law-practice module of the LedgerX suite, for any law office from one lawyer to a large firm
(not built around one specific office). It is sold/installed like the other LedgerX apps (fleet, hospital...).
The owner (a non-programmer, Arabic speaker) wants it complete and tied into the other LedgerX modules.
Why: Arabic-market law-practice products (a market scan of five vendors' marketing pages, unverified by trials)
advertise no time tracking, no conflict-of-interest check, no client trust accounting, and no security
transparency; LedgerX can lead there because HR/time sheets, accounting, CRM, Raven chat and calls already exist.

## Goals
- Egypt by default; deadline rules and calendars configurable per country (rule sets, not code).
- Matters (cases) with parties, hearings, deadlines, documents, notes, tasks.
- Deadline calculator that SHOWS its working (rule, start date, holidays skipped, result); a lawyer confirms.
- Time tracking tied to the matter (reuses ERPNext Timesheet) and per-matter / per-lawyer profitability.
- Fees and invoicing (hourly, fixed, retainer, success fee) through ERPNext Sales Invoice; expenses per matter.
- Client trust (أمانات العملاء): per-client ledger kept separate from firm money; no spending beyond balance.
- Conflict-of-interest check when accepting a new client/matter, against indexed clients, opponents, related parties.
- Roles and per-matter access, access log, full data export. Hijri and Gregorian dates side by side.
- Scales: solo lawyer (one screen, few fields) up to branches/departments/approvals (phase 3).
- Arabic first (RTL, translations in ar.csv), English available.

## Non-goals
- No claimed integration with Najiz, courts, or tax authorities until an official written approval exists
  (the module may be "ready to connect" only).
- No automatic WhatsApp sending in phases 1-2 (needs a paid business account): prepare the message and open
  WhatsApp with one click.
- No AI legal advice. No offline desktop mode.

## Anti-goals (failure even if it works)
- A wrong deadline silently shown as certain. Money of a client mixed with firm money. A permission or
  double-click hole of the kind the shared audits catch. Marketing claims the product cannot back.

## Constraints
- Frappe 16 / ERPNext v16 on the owner's bench (Python 3.14); same conventions as other apps: generator-style
  DocTypes, `read` with any write permission, write methods POST-only with a permission check, row lock
  (`need_status`) on every state-changing or payment method, version bump per push, tests in repo.
- Must pass the shared audits in `ledgerx/tests` (permissions, whitelist writes, read-only-user, smoke install).
- Every push to `origin main`; tested on the owner's bench before the next phase.

## Approaches considered
1. One app `ledgerx_legal`, built in three phases (CHOSEN by the owner).
2. Small core plus separate add-on apps: lighter for small offices, but more installs, more cross-app links,
   more places for the kind of breakage seen before.
3. ERPNext Projects with no app: fast start, but hearings, legal deadlines and trust accounts fit badly and the
   product would look like a project tool, not a law tool.
Chosen 1: single install, consistent links; the cost is that the app grows over time.

## Decisions made (owner)
- A module inside LedgerX for general use. One app, phased. Deadline rules configurable per country, Egypt default.

- Egyptian deadline rules: a lawyer known to the owner will review them. We ship a first draft of the known rules
  (appeal, cassation, opposition...), every rule marked "Not reviewed"; the system refuses to CONFIRM a deadline
  that came from a not-reviewed rule until a reviewer (role "Legal Rules Reviewer") marks the rule "Reviewed".
- Trust money: no bank-account requirement. A separate liability sub-account per client in our books is the
  default; an OPTIONAL setting links a designated bank account per client (or one shared trust bank account).

## Decisions made by me (to be checked)
- Own DocTypes for Matter, Hearing, Deadline, Trust ledger, linked to ERPNext Customer, Employee, Timesheet,
  Sales Invoice, Payment Entry (accounting stays in ERPNext; no duplicated ledgers).
- Country rule set DocType ("Legal Jurisdiction"): weekend days, official and judicial holidays, deadline kinds
  (days, calendar type, extension rules). Egypt ships as the first, editable, clearly marked "to be verified by a lawyer".
- Deadline result is stored with its explanation; status "Proposed" until a lawyer confirms ("Confirmed").
- Trust ledger is a separate GL account structure per client, created by the module; withdrawal blocked when
  balance would go negative; every movement needs a reason and a user.

- Matter is a CONTAINER: one client engagement can hold several Court Cases (case number/year, court, circuit,
  level: first instance / appeal / cassation). Hearings and deadlines attach to the Court Case; fees, time and
  trust stay on the Matter. A solo lawyer sees one simple screen (a matter with one case).
- Per-matter access is in phase 1 (matter team child table + permission query conditions), because it is costly to
  retrofit; phase 3 only refines it (branches, departments).
- Phase 1 is built and tested in vertical slices, each pushed and tried on the owner's bench: (a) parties, matters,
  court cases, hearings, deadlines with jurisdiction rules; (b) time, fees, invoices, expenses; (c) trust accounts;
  (d) roles/access log/export, translation, demo data.

## Phases
1. Core: parties/clients, matters, hearings, deadlines (+ jurisdiction rules), time, fees/invoices/expenses,
   trust accounts, roles, access log, Arabic translation, demo data, tests.
2. Conflict check, client portal, WhatsApp message preparation, profitability reports, reminders.
3. Firm scale: branches/departments, approvals, per-matter access refinement, document archive.

## Left to the builder
Exact field lists and DocType names; screen layout; report formats; how trust sub-accounts map to ERPNext
accounts (must keep firm and client money separate and auditable); test data.
