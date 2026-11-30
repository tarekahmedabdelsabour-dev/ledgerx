"""Calls and meetings between users. Each one is a LedgerX Meeting with a random Jitsi room name; the invited people are told in
real time (a ring dialog on any open desk page) and through a notification. Nothing here handles audio or video: Jitsi does."""
import re
import secrets
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, now_datetime

from ledgerx.shared import DOMAIN_RE

DEFAULT_DOMAIN = "meet.jit.si"


def settings():
	return frappe.get_cached_doc("LedgerX Meet Settings")


def enabled():
	return cint(settings().enabled)


def domain():
	d = (settings().jitsi_domain or DEFAULT_DOMAIN).strip().lower()
	d = re.sub(r"^https?://", "", d).strip("/")
	return d if DOMAIN_RE.match(d) else DEFAULT_DOMAIN


def _need_enabled():
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in"), frappe.AuthenticationError)
	if not enabled():
		frappe.throw(_("Calls and meetings are turned off"))


def _full_name(user):
	return frappe.db.get_value("User", user, "full_name") or user


def _valid_users(users, exclude=None):
	"""Keep enabled desk users only, without duplicates and without the caller."""
	users = frappe.parse_json(users) if isinstance(users, str) else (users or [])
	seen, out = set(), []
	for u in users:
		if not isinstance(u, str) or u in seen or u == (exclude or frappe.session.user):
			continue
		seen.add(u)
		if frappe.db.get_value("User", u, ["enabled", "user_type"]) == (1, "System User"):
			out.append(u)
	return out


def _meeting(name):
	m = frappe.get_doc("LedgerX Meeting", name)
	return m


def _is_member(m, user=None):
	user = user or frappe.session.user
	return m.host == user or any(p.user == user for p in m.participants)


def _room_url(m, user):
	hash_parts = ['userInfo.displayName="{0}"'.format(_full_name(user).replace('"', "'"))]
	if m.mode == "Audio":
		hash_parts += ["config.startWithVideoMuted=true", "config.startAudioOnly=true"]
	hash_parts.append("config.prejoinPageEnabled=false")
	return "https://{0}/{1}#{2}".format(domain(), m.room, "&".join(quote(p, safe="=.") for p in hash_parts))


def _alert(m, user, subject):
	frappe.get_doc({"doctype": "Notification Log", "for_user": user, "from_user": m.host, "type": "Alert", "subject": subject,
		"document_type": "LedgerX Meeting", "document_name": m.name}).insert(ignore_permissions=True)


def _ring(m, users):
	host = _full_name(m.host)
	label = m.title or (_("Call") if m.kind == "Call" else _("Meeting"))
	for u in users:
		_alert(m, u, _("{0} invited you to: {1}").format(host, label))
		if m.status == "Live":
			frappe.publish_realtime("ledgerx_call", {"meeting": m.name, "title": label, "host": host, "mode": m.mode, "kind": m.kind}, user=u)


def _push_update(m):
	for u in {m.host, *[p.user for p in m.participants]}:
		frappe.publish_realtime("ledgerx_meet_update", {"meeting": m.name, "status": m.status}, user=u)


@frappe.whitelist()
def people(search=None):
	"""Enabled desk users the caller can call (everyone except himself)."""
	_need_enabled()
	f = {"enabled": 1, "user_type": "System User", "name": ["not in", ["Administrator", "Guest", frappe.session.user]]}
	or_f = None
	if search:
		like = "%{0}%".format(search.strip()[:60])
		or_f = [["full_name", "like", like], ["name", "like", like]]
	return frappe.get_all("User", filters=f, or_filters=or_f, fields=["name", "full_name", "user_image"], order_by="full_name", limit=30)


@frappe.whitelist(methods=["POST"])
def start(users, mode="Video", title=None, scheduled_for=None, reference_doctype=None, reference_name=None):
	"""Start a call (one person) or a meeting (several), now or scheduled. Returns the meeting name."""
	_need_enabled()
	invited = _valid_users(users)
	if not invited:
		frappe.throw(_("Choose at least one person"))
	limit = cint(settings().max_people) or 25
	if len(invited) + 1 > limit:
		frappe.throw(_("A meeting can have at most {0} people").format(limit))
	if mode not in ("Video", "Audio"):
		mode = "Video"
	when = get_datetime(scheduled_for) if scheduled_for else None
	if when and when < now_datetime():
		frappe.throw(_("The scheduled time is in the past"))
	try:
		ok_ref = bool(reference_doctype and reference_name and frappe.has_permission(reference_doctype, "read", reference_name))
	except Exception:
		ok_ref = False
	if not ok_ref:
		reference_doctype = reference_name = None
	m = frappe.get_doc({"doctype": "LedgerX Meeting", "title": (title or "").strip()[:140], "kind": "Call" if len(invited) == 1 and not when else "Meeting",
		"mode": mode, "status": "Scheduled" if when else "Live", "host": frappe.session.user, "scheduled_for": when,
		"room": "lx" + secrets.token_hex(10), "started_at": None if when else now_datetime(),
		"reference_doctype": reference_doctype, "reference_name": reference_name,
		"participants": [{"user": u, "response": "Invited"} for u in invited]}).insert(ignore_permissions=True)
	_ring(m, invited)
	_push_update(m)
	return m.name


@frappe.whitelist(methods=["POST"])
def join(meeting):
	"""Join as the host or an invited person: returns the Jitsi URL to open."""
	_need_enabled()
	m = _meeting(meeting)
	if not _is_member(m):
		frappe.throw(_("You are not invited to this meeting"), frappe.PermissionError)
	if m.status in ("Ended", "Cancelled"):
		frappe.throw(_("This meeting has ended"))
	if m.status == "Scheduled" and m.host == frappe.session.user:
		m.db_set({"status": "Live", "started_at": now_datetime()})
		m.status = "Live"
		_ring(m, [p.user for p in m.participants])
	elif m.status == "Scheduled":
		frappe.throw(_("The host has not started this meeting yet"))
	for p in m.participants:
		if p.user == frappe.session.user and p.response != "Joined":
			frappe.db.set_value("LedgerX Meeting Participant", p.name, "response", "Joined")
	_push_update(m)
	return {"url": _room_url(m, frappe.session.user), "meeting": m.name}


@frappe.whitelist(methods=["POST"])
def decline(meeting):
	_need_enabled()
	m = _meeting(meeting)
	for p in m.participants:
		if p.user == frappe.session.user and p.response == "Invited":
			frappe.db.set_value("LedgerX Meeting Participant", p.name, "response", "Declined")
			frappe.publish_realtime("ledgerx_meet_declined", {"meeting": m.name, "user": _full_name(frappe.session.user)}, user=m.host)
	return True


@frappe.whitelist(methods=["POST"])
def end(meeting):
	"""Only the host closes a meeting (the Jitsi room itself closes when everybody leaves)."""
	_need_enabled()
	m = _meeting(meeting)
	if m.host != frappe.session.user and "System Manager" not in frappe.get_roles():
		frappe.throw(_("Only the host can end this meeting"), frappe.PermissionError)
	if m.status in ("Ended", "Cancelled"):
		return m.status
	status = "Cancelled" if m.status == "Scheduled" else "Ended"
	m.db_set({"status": status, "ended_at": now_datetime()})
	m.status = status
	_push_update(m)
	return status


@frappe.whitelist(methods=["POST"])
def add_people(meeting, users):
	"""The host invites more people while the meeting is open."""
	_need_enabled()
	m = _meeting(meeting)
	if m.host != frappe.session.user:
		frappe.throw(_("Only the host can add people"), frappe.PermissionError)
	if m.status in ("Ended", "Cancelled"):
		frappe.throw(_("This meeting has ended"))
	have = {p.user for p in m.participants}
	new = [u for u in _valid_users(users, exclude=m.host) if u not in have]
	if len(have) + len(new) + 1 > (cint(settings().max_people) or 25):
		frappe.throw(_("A meeting can have at most {0} people").format(cint(settings().max_people) or 25))
	for u in new:
		m.append("participants", {"user": u, "response": "Invited"})
	if new:
		m.kind = "Meeting"
		m.save(ignore_permissions=True)
		_ring(m, new)
		_push_update(m)
	return len(new)


@frappe.whitelist()
def recent(limit=25):
	"""My latest calls and meetings (as host or invited)."""
	_need_enabled()
	rows = frappe.get_list("LedgerX Meeting", fields=["name", "title", "kind", "mode", "status", "host", "scheduled_for", "creation"],
		order_by="creation desc", limit=min(cint(limit) or 25, 100))
	for r in rows:
		r["host_name"] = _full_name(r.host)
		r["people"] = frappe.get_all("LedgerX Meeting Participant", filters={"parent": r.name}, fields=["user", "response"])
		for p in r["people"]:
			p["full_name"] = _full_name(p.user)
		r["mine"] = r.host == frappe.session.user
	return rows


# ------------------------------------------------------------------ permissions
def query_conditions(user=None):
	"""A user lists only the meetings he hosts or is invited to (System Manager sees all)."""
	user = user or frappe.session.user
	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return ""
	u = frappe.db.escape(user)
	return "(`tabLedgerX Meeting`.host = {0} or exists (select 1 from `tabLedgerX Meeting Participant` p where p.parent = `tabLedgerX Meeting`.name and p.user = {0}))".format(u)


def has_permission(doc, ptype=None, user=None, **kwargs):
	user = user or frappe.session.user
	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return None
	return None if (doc.host == user or any(p.user == user for p in doc.get("participants") or [])) else False


def remind_scheduled():
	"""Every 5 minutes: tell the participants of a meeting that starts within 10 minutes (once)."""
	from datetime import timedelta

	soon = now_datetime() + timedelta(minutes=10)
	for name in frappe.get_all("LedgerX Meeting", filters={"status": "Scheduled", "scheduled_for": ["between", [now_datetime() - timedelta(minutes=30), soon]], "reminded": 0}, pluck="name"):
		m = _meeting(name)
		label = m.title or _("Meeting")
		for u in {m.host, *[p.user for p in m.participants]}:
			_alert(m, u, _("{0} starts soon").format(label))
		m.db_set("reminded", 1)
		frappe.db.commit()
