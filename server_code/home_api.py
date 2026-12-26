"""Fun To Plan: everything around the board (New Dawn, December 2026). Same rules as api.py: every request comes through
api.ftp_api, a member reads and changes only their own family, and changes run in a transaction.

    extras(member, family, p)   the "x" block of the board: door list, week plan, nudges, links, homes, birthdays, settings
    QUERIES / MUTATIONS         merged into api.ftp_api
    ftp_guest(action, payload)  the ONLY call for people without an account. A token (128 random bits) opens exactly one
                                thing: tonight's sitter page, one gift list, or one kitchen tablet
    visit() / sweep()           old things delete themselves on ordinary visits (there is no background job)

Who may read what
    member        their board. Letter photos marked "only me" go to nobody else. A birthday is hidden from the member it is for
    former member nothing (api._ctx finds no active seat), and the links they made end with the seat
    kid seat      has no account, so it reads nothing by itself
    sitter        only the parts a grown-up ticked, only until midnight in the family's time zone
    gift giver    the child's first name, the date and the gifts; never who gives what
    tablet        what a visitor in the kitchen may see: no notes, comments, wants, allergies or phone numbers
    other home    only its own label, the agreed days and the lines the first home typed or picked for it

Until the new tables are accepted in Anvil, extras() says {"ready": False} and the board works as before.
"""
import hashlib
import hmac
import json
import re
import uuid
from typing import Any
from datetime import date, datetime, timedelta, timezone

import anvil.http
import anvil.server
import anvil.tables as tables
import anvil.tables.query as q
from anvil.tables import app_tables

from . import api as A

try:
  from zoneinfo import ZoneInfo
except ImportError:  # an old runtime: UTC is used and the page says so
  ZoneInfo = None

LINE_KINDS = ("leave", "routine", "allergy", "phone", "rule", "address")
CARE_KINDS = ("routine", "allergy", "phone", "rule", "address")
KEEP_DAYS = (0, 30, 90, 180, 365)
PHOTO_DAYS = (7, 30, 90, 365)
KEEP_OLD = {"cards": 0, "chat": 0, "photos": 30}      # boards from before: nothing disappears until somebody chooses
KEEP_NEW = {"cards": 365, "chat": 365, "photos": 30}  # new boards
TABLET = {"events": True, "jobs": True, "dinner": True, "weather": True, "leave": True, "names": False, "places": False,
          "chat": False, "ticks": True}
SWEEP_HOURS, SWEEP_MAX = 12, 120
GONE = "This link has ended, or it was never right. Ask the family for a new one."
NOT_READY = "This part is almost ready: the app needs a small update by its owner first. The board works as usual."
GEO = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"


# ---------------------------------------------------------------- helpers
def table(name):
  try:
    return getattr(app_tables, name)
  except AttributeError:
    return None


def ready():
  return table("family_prefs") is not None and table("party_gifts") is not None


def need_ready():
  if not ready():
    raise A.ApiError(NOT_READY, "notready")


def _get(tbl, rid, family=None):
  """A row by id, only if it belongs to this family."""
  try:
    row = tbl.get_by_id(rid) if rid else None
  except Exception:
    row = None
  if row is None or (family is not None and A._mid(row["family"]) != A._mid(family)):
    raise A.ApiError("That isn't there any more.", "gone")
  return row


def _aware(d):
  return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def _zone(name):
  if ZoneInfo is not None and name:
    try:
      return ZoneInfo(str(name))
    except Exception:
      pass
  return None


def zone_of(family):
  pr = prefs(family)
  return (_zone(pr["tz"]) if pr is not None else None) or timezone.utc


def family_today(family):
  return A._now().astimezone(zone_of(family)).date()


def _day(value, label="date"):
  d = A._parse_date(value)
  if d is None:
    raise A.ApiError("Pick a %s." % label)
  if abs((d - A._now().date()).days) > 800:
    raise A.ApiError("That date is too far away.")
  return d.isoformat()


def _clock(value):
  m = re.match(r"^([01]?\d|2[0-3]):([0-5]\d)$", str(value or "").strip())
  return "%02d:%s" % (int(m.group(1)), m.group(2)) if m else ""


def first_name(value):
  """What may leave the family: "Emma Rivera" -> "Emma", "Emma R." stays."""
  parts = re.sub(r"\s+", " ", str(value or "")).strip().split(" ")
  if not parts or not parts[0]:
    return ""
  out = parts[0][:24]
  if len(parts) > 1 and re.match(r"^\w\.?$", parts[1]):
    out += " " + parts[1]
  return out


def outside_name(m):
  """A member's first name for a page outside the family; nothing when it is only the start of their email address."""
  name, user = m["display_name"] or "", m["user"]
  if user is not None and name.lower() == (user["email"] or "").split("@")[0][:24].lower():
    return ""
  return first_name(name)


def prefs(family):
  t = table("family_prefs")
  return t.get(family=family) if t is not None else None


def _prefs(family):
  """The settings row, made when missing (call inside a transaction)."""
  need_ready()
  row = prefs(family)
  if row is None:
    row = app_tables.family_prefs.add_row(
      family=family, tz=None, country=None, town=None, lat=None, lon=None, weather=None, keep=dict(KEEP_OLD),
      photos_who="me", kid_rules={}, tablet=dict(TABLET), counts={}, swept=None)
  return row


def _owner(me):
  if me["role"] != "owner":
    raise A.ApiError("Only the family owner can change this.")


def family_unlocked(family):
  """One pays, the whole board has it."""
  from . import Lifetime
  s = Lifetime.settings()
  if not Lifetime.gate_on(s):
    return True
  return any(Lifetime.unlocked(m["user"], s) for m in A._grownups(family) if m["user"] is not None)


def _paid(family, what):
  if not family_unlocked(family):
    raise A.ApiError("%s is part of the one-time family unlock." % what, "paid")


def on_create(family, p):
  """A new board starts with the protective defaults."""
  if not ready():
    return
  row = _prefs(family)
  row["keep"] = dict(KEEP_NEW)
  if _zone(p.get("_zone")):
    row["tz"] = str(p["_zone"])


# ---------------------------------------------------------------- the door list
def _events_on(family, day, zone):
  lo = datetime.combine(day, datetime.min.time()).replace(tzinfo=zone)
  rows = app_tables.items.search(family=family, kind="event", event_at=q.between(lo, lo + timedelta(days=1), min_inclusive=True, max_inclusive=False))
  return sorted(rows, key=lambda r: r["event_at"])


def leave_list(family, day, lines=None, wx=None):
  """What each child needs on `day`: lines for that weekday, for that one date, or for a day with a matching event."""
  zone = zone_of(family)
  events = [(r["title"] or "", _aware(r["event_at"]).astimezone(zone).strftime("%H:%M")) for r in _events_on(family, day, zone)]
  iso = day.isoformat()
  if lines is None:
    lines = list(app_tables.care_lines.search(family=family, kind="leave"))
  done = set(r["key"] for r in app_tables.leave_ticks.search(family=family, day=iso))
  kids = set(A._mid(m) for m in A._active_members(family))
  out = []
  for r in sorted((x for x in lines if x["kind"] == "leave"), key=lambda x: (A._n(x["sort"]), _aware(x["created"]) or A._now())):
    who = A._mid(r["member"])
    if who and who not in kids:
      continue
    why = None
    if r["on_date"]:
      why = "only today" if r["on_date"] == iso else None
    elif r["event_word"]:
      word = r["event_word"].lower()
      hit = next((e for e in events if word in e[0].lower()), None)
      why = "%s at %s" % (hit[0], hit[1]) if hit else None
    elif day.weekday() in (r["days"] or []):
      why = ""
    if why is None:
      continue
    out.append({"key": A._mid(r), "member": who, "label": r["label"], "pic": r["pic"] or "", "why": why, "done": A._mid(r) in done})
  rain = ((wx or {}).get("days") or {}).get(iso, {}).get("rain")
  if out and rain is not None and rain >= 60:
    out.append({"key": "rain", "member": None, "label": "Rain jacket", "pic": "🧥", "why": "%d%% chance of rain" % rain, "done": "rain" in done})
  return out


def _line_dict(r):
  return {"id": A._mid(r), "kind": r["kind"], "member": A._mid(r["member"]), "label": r["label"] or "", "value": r["value"] or "",
          "days": list(r["days"] or []), "on_date": r["on_date"] or "", "event_word": r["event_word"] or "", "at": r["at"] or "",
          "pic": r["pic"] or "", "sort": A._n(r["sort"])}


def m_line_save(p, user, me, family):
  need_ready()
  kind = p.get("kind")
  if kind not in LINE_KINDS:
    raise A.ApiError("Pick what kind of line this is.")
  member = A._member_in(family, p.get("member"))
  if kind == "allergy" and member is not None and not (kid_rule(family, member)["care"]):
    raise A.ApiError("Health notes are switched off for %s in Child privacy." % member["display_name"])
  f = dict(kind=kind, member=member, label=A._txt(p.get("label"), 80, True, "A few words"), value=A._txt(p.get("value"), 300),
           at=_clock(p.get("at")), pic=A._txt(p.get("pic"), 8), days=None, on_date=None, event_word=None)
  if kind == "leave":
    if p.get("on_date"):
      f["on_date"] = _day(p["on_date"])
    elif A._txt(p.get("event_word"), 40):
      f["event_word"] = A._txt(p.get("event_word"), 40)
    else:
      days = sorted(set(d for d in (p.get("days") or []) if isinstance(d, int) and 0 <= d <= 6))
      if not days:
        raise A.ApiError("Pick the days it is needed.")
      f["days"] = days
  if p.get("id"):
    row = _get(app_tables.care_lines, p["id"], family)
    row.update(**f)
  else:
    if len(app_tables.care_lines.search(family=family)) >= 200:
      raise A.ApiError("That's 200 lines already. Remove some first.")
    row = app_tables.care_lines.add_row(family=family, sort=A._n(p.get("sort")), created=A._now(), created_by=me, **f)
  return {"line": A._mid(row)}


def m_line_delete(p, user, me, family):
  need_ready()
  _get(app_tables.care_lines, p.get("id"), family).delete()
  return {}


def _tick(family, key, on, day):
  key = str(key or "")[:80]
  if key != "rain":
    _get(app_tables.care_lines, key, family)
  rows = list(app_tables.leave_ticks.search(family=family, day=day, key=key))
  if on and not rows:
    app_tables.leave_ticks.add_row(family=family, day=day, key=key, created=A._now())
  if not on:
    for r in rows:
      r.delete()


def m_leave_tick(p, user, me, family):
  need_ready()
  _tick(family, p.get("key"), bool(p.get("on")), A._client_today(p).isoformat())
  return {}


# ---------------------------------------------------------------- the Sunday meeting: dinners and rides
SLOT = re.compile(r"^(dinner|meeting|drive:.{1,60})$")


def m_plan_set(p, user, me, family):
  """One slot of one day. Everything sits in its own row, so two people can plan at the same moment."""
  need_ready()
  day, slot = _day(p.get("day")), str(p.get("slot") or "")
  if not SLOT.match(slot):
    raise A.ApiError("That can't be planned.")
  if slot.startswith("drive:"):
    A._item({"id": slot[6:]}, family)
  member = A._member_in(family, p.get("member"))
  if member is not None and A._is_kid(member) and slot != "dinner":
    raise A.ApiError("A grown-up has to drive.")
  text = A._txt(p.get("text"), 80)
  rows = list(app_tables.week_plan.search(family=family, day=day, slot=slot))
  for extra in rows[1:]:
    extra.delete()
  if member is None and not text:
    if rows:
      rows[0].delete()
    return {}
  if rows:
    rows[0].update(member=member, text=text, set_by=me, created=A._now())
  else:
    app_tables.week_plan.add_row(family=family, day=day, slot=slot, member=member, text=text, set_by=me, created=A._now())
  return {}


# ---------------------------------------------------------------- reminding (Fair share)
def m_nudge(p, user, me, family):
  """A reminder is work too. To a grown-up: a line on their Today. To a kid (no phone): it only records "I reminded them"."""
  need_ready()
  row = A._item(p, family)
  target = row["assignee"]
  if row["kind"] != "task" or row["status"] not in ("todo", "doing") or target is None or not target["active"]:
    raise A.ApiError("Only an open job on somebody's name can get a reminder.")
  if A._mid(target) == A._mid(me):
    raise A.ApiError("That one is yours.")
  if len(app_tables.nudges.search(item=row, sender=me, created=q.greater_than(A._now() - timedelta(hours=12)))):
    raise A.ApiError("You already did, less than 12 hours ago.")
  app_tables.nudges.add_row(family=family, item=row, sender=me, target=target, created=A._now(), seen=A._is_kid(target))
  return {}


def m_nudge_seen(p, user, me, family):
  need_ready()
  for r in app_tables.nudges.search(family=family, target=me, seen=False):
    r["seen"] = True
  return {}


# ---------------------------------------------------------------- the school letter (read in the browser; only checked lines arrive)
def m_letter_add(p, user, me, family):
  need_ready()
  rows = p.get("items")
  if not isinstance(rows, list) or not rows:
    raise A.ApiError("Tick at least one line first.")
  if len(rows) > 25:
    raise A.ApiError("That's more than 25 lines. Add them in two goes.")
  for x in rows:  # look at every line before the first one is saved
    if not isinstance(x, dict) or x.get("kind") not in ("event", "task", "bring"):
      raise A.ApiError("Pick what each line is.")
    A._txt(x.get("title"), 140, True, "A title")
    if x["kind"] == "bring" or x.get("day"):
      _day(x.get("day"))
    if x["kind"] == "event" and A._parse_datetime(x.get("event_at")) is None:
      raise A.ApiError("Events need a date and time.")
    A._member_in(family, x.get("member"))
  made = []
  for x in rows:
    title = A._txt(x.get("title"), 140, True, "A title")
    if x.get("kind") == "bring":
      r = m_line_save({"kind": "leave", "label": title, "on_date": x.get("day"), "member": x.get("member"), "pic": x.get("pic")}, user, me, family)
      made.append({"kind": "bring", "id": r["line"]})
    elif x.get("kind") in ("event", "task"):
      r = A.m_save_item({"kind": x["kind"], "title": title, "assignee": x.get("member") if x["kind"] == "event" else None,
                         "notes": "From the school letter", "event_at": x.get("event_at"), "due_date": x.get("day"),
                         "_today": p.get("_today")}, user, me, family)
      made.append({"kind": x["kind"], "id": r["saved"]})
    else:
      raise A.ApiError("Pick what each line is.")
  return {"made": made}


@anvil.server.callable
def ftp_photo_add(media: Any, item_id=None, member_id=None):
  """Keep the letter's photo (only when the person asks for it). It deletes itself after the family's photo days."""
  try:
    user, me, family = A._ctx()
    need_ready()
    data = media.get_bytes() if media is not None else b""
    if not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"):
      raise A.ApiError("That isn't a photo.")
    if len(data) > 3000000:
      raise A.ApiError("That photo is too big (3 MB at most).")

    def tx():
      pr = _prefs(family)
      if len(app_tables.letter_photos.search(family=family)) >= 60:
        raise A.ApiError("60 photos are kept already. Delete some first.")
      item = A._item({"id": item_id}, family) if item_id else None
      member = A._member_in(family, member_id)
      days = A._n((pr["keep"] or KEEP_OLD).get("photos")) or 30
      app_tables.letter_photos.add_row(
        family=family, item=item, member=member, media=anvil.BlobMedia("image/jpeg", data, name="letter.jpg"), created=A._now(),
        created_by=me, delete_on=((family_today(family) + timedelta(days=days)).isoformat()) + ("|all" if pr["photos_who"] == "grownups" else "|me"))
      A._bump(family)
    tables.in_transaction(tx)()
    return {"ok": True}
  except A.ApiError as e:
    return {"ok": False, "error": str(e), "code": e.code}


def _photo_ok(r, me, today):
  until, who = ((r["delete_on"] or "|me").split("|") + ["me"])[:2]
  return until > today and (who == "all" or A._mid(r["created_by"]) == A._mid(me))


@anvil.server.callable
def ftp_photo(photo_id):
  try:
    user, me, family = A._ctx()
    need_ready()
    r = _get(app_tables.letter_photos, photo_id, family)
    if not _photo_ok(r, me, family_today(family).isoformat()):
      raise A.ApiError("That isn't there any more.", "gone")
    return anvil.BlobMedia("image/jpeg", r["media"].get_bytes(), name="letter.jpg")
  except A.ApiError as e:
    return {"ok": False, "error": str(e), "code": e.code}


def m_photo_delete(p, user, me, family):
  need_ready()
  r = _get(app_tables.letter_photos, p.get("id"), family)
  if not _photo_ok(r, me, "0"):
    raise A.ApiError("That isn't there any more.", "gone")
  r.delete()
  return {}


# ---------------------------------------------------------------- child privacy
def kid_rule(family, kid, pr=None):
  pr = pr if pr is not None else prefs(family)
  r = ((pr["kid_rules"] if pr is not None else None) or {}).get(A._mid(kid)) or {}
  return {"care": r.get("care", True), "tablet": r.get("tablet", True)}


def m_privacy_save(p, user, me, family):
  _owner(me)
  pr = _prefs(family)
  if "keep" in p:
    k = dict(pr["keep"] or KEEP_OLD)
    for name, allowed in (("cards", KEEP_DAYS), ("chat", KEEP_DAYS), ("photos", PHOTO_DAYS)):
      if name in p["keep"]:
        if p["keep"][name] not in allowed:
          raise A.ApiError("Pick one of the times in the list.")
        k[name] = p["keep"][name]
    pr["keep"] = k
    pr["swept"] = None  # the new times count from the next visit on
  if p.get("photos_who") in ("me", "grownups"):
    pr["photos_who"] = p["photos_who"]
  if p.get("tz"):
    if not _zone(p["tz"]):
      raise A.ApiError("We don't know that time zone.")
    pr["tz"] = str(p["tz"])
  if "country" in p:
    pr["country"] = A._txt(p.get("country"), 2).upper()
  if p.get("kid"):
    kid = A._member_in(family, p["kid"], allow_none=False)
    rules = dict(pr["kid_rules"] or {})
    now = kid_rule(family, kid, pr)
    for k in ("care", "tablet"):
      if k in p:
        now[k] = bool(p[k])
    rules[A._mid(kid)] = now
    pr["kid_rules"] = rules
    if not now["care"]:
      for r in app_tables.care_lines.search(family=family, member=kid, kind="allergy"):
        r.delete()
  return {}


def a_inventory(p):
  """What is stored about each child, counted now."""
  user, me, family = A._ctx()
  need_ready()
  today = family_today(family).isoformat()
  out = []
  for k in A._active_members(family):
    if not A._is_kid(k):
      continue
    lines = list(app_tables.care_lines.search(family=family, member=k))
    photos = [r for r in app_tables.letter_photos.search(family=family, member=k)]
    out.append({"id": A._mid(k), "name": k["display_name"], "avatar": k["avatar"], "points": A._n(k["points"]),
                "open": len(app_tables.items.search(family=family, assignee=k, status=q.any_of(*A.OPEN_STATUSES))),
                "done": len(app_tables.items.search(family=family, completed_by=k, status="done")),
                "allergy": len([r for r in lines if r["kind"] == "allergy"]), "lists": len([r for r in lines if r["kind"] != "allergy"]),
                "photos": len([r for r in photos if _photo_ok(r, me, today)]),
                "rules": kid_rule(family, k)})
  return {"kids": out}


def m_erase(p, user, me, family):
  need_ready()
  kid = A._member_in(family, p.get("member"), allow_none=False)
  if not A._is_kid(kid):
    raise A.ApiError("This is only for kid seats.")
  n, what = 0, p.get("what")
  if what == "care":
    for r in app_tables.care_lines.search(family=family, member=kid):
      r.delete()
      n += 1
  elif what == "photos":
    for r in app_tables.letter_photos.search(family=family, member=kid):
      if _photo_ok(r, me, "0"):
        r.delete()
        n += 1
  elif what == "done":
    _owner(me)
    for r in list(app_tables.items.search(family=family, completed_by=kid, status="done"))[:300]:
      _drop_card(r, family)
      n += 1
  else:
    raise A.ApiError("Pick what to delete.")
  return {"erased": n}


def _drop_card(row, family):
  """Delete a finished card for good: its comments, its lines in the feed, its photo and its title in the ledger.
  The points stay, and so does the number of jobs a child has done."""
  key = A._key(row)
  for m in app_tables.messages.search(item=row):
    m.delete()
  for log in app_tables.points_log.search(item=row):
    log.update(item=None, reason=key)
  for t in ("nudges", "letter_photos", "home_shared"):
    for r in getattr(app_tables, t).search(item=row):
      r.delete()
  who = A._mid(row["completed_by"])
  if who and row["kind"] == "task" and row["status"] == "done":
    pr = _prefs(family)
    c = dict(pr["counts"] or {})
    c[who] = A._n(c.get(who)) + 1
    pr["counts"] = c
  row.delete()


def sweep(family):
  """Delete what is older than the family chose. True when nothing is left to delete today."""
  now, left = A._now(), SWEEP_MAX
  pr = _prefs(family)
  keep = pr["keep"] or KEEP_OLD
  today = family_today(family)

  def some(rows):
    out = []
    for r in rows:
      if len(out) >= max(0, left):
        break
      out.append(r)
    return out
  days = A._n(keep.get("cards"))
  if days:
    cut = now - timedelta(days=days)
    old = some(app_tables.items.search(family=family, status="done", completed_at=q.less_than(cut)))
    left -= len(old)
    events = some(app_tables.items.search(family=family, kind="event", event_at=q.less_than(cut)))
    left -= len(events)
    for r in old + events:
      _drop_card(r, family)
  days = A._n(keep.get("chat"))
  if days:
    old = some(app_tables.messages.search(family=family, kind=q.any_of("chat", "system"), created=q.less_than(now - timedelta(days=days))))
    left -= len(old)
    for r in old:
      r.delete()
  for r in list(app_tables.letter_photos.search(family=family)):
    if (r["delete_on"] or "").split("|")[0] <= today.isoformat():
      r.delete()
  for t, col, n in (("leave_ticks", "day", 14), ("week_plan", "day", 60)):
    for r in some(getattr(app_tables, t).search(family=family, **{col: q.less_than((today - timedelta(days=n)).isoformat())})):
      r.delete()
      left -= 1
  for r in some(app_tables.care_lines.search(family=family, on_date=q.less_than((today - timedelta(days=14)).isoformat()))):
    r.delete()
    left -= 1
  for r in some(app_tables.nudges.search(family=family, created=q.less_than(now - timedelta(days=60)))):
    r.delete()
    left -= 1
  for r in list(app_tables.share_links.search(family=family)):
    over = r["ended"] or (r["expires"] is not None and _aware(r["expires"]) < now)
    since = _aware(r["expires"] or r["created"])
    if over and since < now - timedelta(days=7):
      r.delete()
  for party in list(app_tables.parties.search(family=family, day=q.less_than((today - timedelta(days=60)).isoformat()))):
    _drop_party(party)
  return left > 0


def visit(member, family, p):
  """Runs with an ordinary visit: remembers the time zone the first time and sweeps twice a day."""
  if not ready():
    return
  pr = prefs(family)
  now = A._now()
  if pr is not None and pr["tz"] and pr["swept"] is not None and _aware(pr["swept"]) > now - timedelta(hours=SWEEP_HOURS):
    return

  def tx():
    row = _prefs(family)
    if not row["tz"] and _zone(p.get("_zone")):
      row["tz"] = str(p["_zone"])
    if row["swept"] is None or _aware(row["swept"]) < now - timedelta(hours=SWEEP_HOURS):
      if sweep(family):
        row["swept"] = now
      A._bump(family)
  try:
    tables.in_transaction(tx)()
  except Exception as e:  # never keep somebody from their board; the next visit tries again
    print("sweep failed: %s %r" % (type(e).__name__, e))


# ---------------------------------------------------------------- weather (Open-Meteo, for a town somebody typed)
def _weather(pr, refresh=True):
  if pr is None or pr["lat"] is None:
    return None
  c = pr["weather"] or {}
  age = (A._now() - datetime.fromisoformat(c["at"])).total_seconds() if c.get("at") else None
  if refresh and (age is None or age > (600 if c.get("failed") else 3600)):
    try:
      r: Any = anvil.http.request(FORECAST + "?latitude=%s&longitude=%s&timezone=auto&forecast_days=7&daily=weather_code,temperature_2m_max,"
                             "temperature_2m_min,precipitation_probability_max" % (pr["lat"], pr["lon"]), json=True, timeout=4)
      d = r["daily"]
      days = {t: {"code": d["weather_code"][i], "max": round(d["temperature_2m_max"][i]), "min": round(d["temperature_2m_min"][i]),
                  "rain": d["precipitation_probability_max"][i]} for i, t in enumerate(d["time"])}
      c = {"at": A._now().isoformat(), "days": days}
    except Exception as e:
      print("weather failed: %r" % (e,))
      c = {"at": A._now().isoformat(), "days": c.get("days") or {}, "failed": True}
    try:
      pr["weather"] = c
    except Exception as e:  # another device saved a fresh one at the same moment
      print("weather not stored: %r" % (e,))
  return c


def a_town(p):
  """Find a typed town and keep it. No location request, ever."""
  user, me, family = A._ctx()
  need_ready()
  name = A._txt(p.get("town"), 80).split(",")[0].strip()
  found = None
  if name:
    if len(name) < 2:
      raise A.ApiError("Type the name of your town.")
    try:
      r: Any = anvil.http.request(GEO + "?count=1&language=en&format=json&name=" + anvil.http.url_encode(name), json=True, timeout=8)
      found = (r.get("results") or [None])[0]
    except Exception as e:
      print("geocode failed: %r" % (e,))
      raise A.ApiError("The weather service didn't answer. Try again in a minute.")
    if not found:
      raise A.ApiError("We couldn't find that town. Try a bigger one nearby.")

  def tx():
    pr = _prefs(family)
    if found is None:
      pr.update(town=None, lat=None, lon=None, weather=None)
    else:
      place = [x for x in (found.get("name"), found.get("admin1"), found.get("country")) if x]
      pr.update(town=", ".join(dict.fromkeys(place))[:120], lat=round(float(found["latitude"]), 2), lon=round(float(found["longitude"]), 2), weather=None)
    A._bump(family)
  tables.in_transaction(tx)()
  _weather(prefs(family))
  return {"state": A._state(me, family)}


# ---------------------------------------------------------------- links without an account
def _link_dict(r):
  return {"id": A._mid(r), "kind": r["kind"], "token": r["token"], "by": A._mid(r["made_by"]), "created": A._iso(r["created"]),
          "expires": A._iso(r["expires"]), "last_open": A._iso(r["last_open"]), "config": r["config"] or {}}


def live_link(token, kind):
  """The link behind a token, or None: wrong, ended, too late, or made by somebody who is no longer in the family."""
  t = table("share_links")
  if t is None or not re.match(r"^[0-9a-f]{32}$", str(token or "")):
    return None
  r = t.get(token=str(token), kind=kind)
  if r is None or r["ended"] or r["family"] is None:
    return None
  if r["expires"] is not None and _aware(r["expires"]) <= A._now():
    return None
  m = r["made_by"]
  if m is None or not m["active"] or A._mid(m["family"]) != A._mid(r["family"]):
    return None
  return r


def _new_link(family, me, kind, expires, config):
  return app_tables.share_links.add_row(family=family, kind=kind, token=uuid.uuid4().hex, made_by=me, created=A._now(),
                                        expires=expires, ended=False, config=config, last_open=None)


def midnight_after(day, zone):
  """The instant `day` ends in the family's time zone (also right on the nights the clocks change)."""
  return datetime.combine(day + timedelta(days=1), datetime.min.time()).replace(tzinfo=zone).astimezone(timezone.utc)


def m_sitter_link(p, user, me, family):
  pr = _prefs(family)
  zone = _zone(pr["tz"])
  if zone is None:
    raise A.ApiError("Set your time zone in Child privacy first, so the link knows when midnight is.")
  day = date.fromisoformat(_day(p.get("day"), "evening"))
  today = family_today(family)
  if not 0 <= (day - today).days <= 14:
    raise A.ApiError("Pick an evening in the next two weeks.")
  kids = [A._mid(A._member_in(family, k, allow_none=False)) for k in (p.get("kids") or [])]
  parts = [k for k in CARE_KINDS if k in (p.get("parts") or [])]
  if not kids and not parts:
    raise A.ApiError("Tick what the sitter should see.")
  if len([r for r in app_tables.share_links.search(family=family, kind="sitter", ended=False)
          if _aware(r["expires"]) > A._now()]) >= 5:
    raise A.ApiError("Five links are open already. End one first.")
  r = _new_link(family, me, "sitter", midnight_after(day, zone),
                {"kids": kids, "parts": parts, "note": A._txt(p.get("note"), 500), "day": day.isoformat()})
  return {"link": _link_dict(r)}


def m_link_end(p, user, me, family):
  need_ready()
  r = _get(app_tables.share_links, p.get("id"), family)
  if r["kind"] == "gifts":
    _party((r["config"] or {}).get("party"), family, me)
  r.update(ended=True, expires=A._now(), config={})
  return {}


def g_sitter(r, p):
  family, c = r["family"], r["config"] or {}
  pr = prefs(family)
  kids = [m for m in A._active_members(family) if A._mid(m) in (c.get("kids") or [])]
  ids = [A._mid(m) for m in kids]
  lines = []
  for x in app_tables.care_lines.search(family=family, kind=q.any_of(*CARE_KINDS)):
    who = A._mid(x["member"])
    if x["kind"] in (c.get("parts") or []) and (who is None or who in ids):
      d = _line_dict(x)
      lines.append({k: d[k] for k in ("kind", "member", "label", "value", "at", "pic", "sort")})
  lines.sort(key=lambda d: (d["at"] or "99", d["sort"]))
  r["last_open"] = A._now()
  return {"kids": [{"id": A._mid(m), "name": first_name(m["display_name"]), "avatar": m["avatar"], "color": m["color"]} for m in kids],
          "lines": lines, "note": c.get("note") or "", "day": c.get("day"), "expires": A._iso(r["expires"]),
          "country": (pr["country"] if pr is not None else "") or ""}


# ---------------------------------------------------------------- the kitchen tablet
def tablet_flags(pr):
  t = dict(TABLET)
  t.update({k: bool(v) for k, v in ((pr["tablet"] if pr is not None else None) or {}).items() if k in TABLET})
  return t


def _pin_hash(salt, pin):
  return hashlib.pbkdf2_hmac("sha256", str(pin).encode(), salt.encode(), 60000).hex()


def m_tablet_save(p, user, me, family):
  pr = _prefs(family)
  t: dict = dict(pr["tablet"] or TABLET)
  for k in TABLET:
    if k in p:
      t[k] = bool(p[k])
  if p.get("pin") is not None:
    if not re.match(r"^\d{4,8}$", str(p["pin"])):
      raise A.ApiError("The PIN needs 4 to 8 digits.")
    salt = uuid.uuid4().hex
    t["pin"] = [salt, _pin_hash(salt, p["pin"])]
  if p.get("hide"):
    item = A._mid(A._item({"id": p["hide"]}, family))
    hidden = [x for x in (t.get("hidden") or []) if x != item][-200:]
    t["hidden"] = hidden + ([item] if p.get("on") else [])
  pr["tablet"] = t
  return {}


def m_tablet_link(p, user, me, family):
  _paid(family, "Kitchen tablet mode")
  pr = _prefs(family)
  if not (pr["tablet"] or {}).get("pin"):
    raise A.ApiError("Set a PIN first, so only a grown-up can leave the tablet page.")
  if len(app_tables.share_links.search(family=family, kind="tablet", ended=False)) >= 3:
    raise A.ApiError("Three tablets are connected. Disconnect one first.")
  r = _new_link(family, me, "tablet", None, {"name": A._txt(p.get("name"), 30) or "Kitchen"})
  return {"link": _link_dict(r)}


def _jobs_today(family, day):
  rows = app_tables.items.search(family=family, kind="task", status=q.any_of(*A.OPEN_STATUSES), due_date=q.less_than_or_equal_to(day))
  return sorted(rows, key=lambda r: (r["due_date"], A._n(r["seq"])))


def g_tablet(r, p):
  """Built from a short list of allowed fields: a new column never shows up here by accident."""
  family = r["family"]
  pr = prefs(family)
  f, zone = tablet_flags(pr), zone_of(family)
  hidden = set(((pr["tablet"] if pr is not None else None) or {}).get("hidden") or [])
  day = family_today(family)
  iso = day.isoformat()
  wx: Any = _weather(pr, refresh=False) if f["weather"] else None  # refreshed by ftp_guest, outside the transaction
  people = [m for m in A._active_members(family) if not A._is_kid(m) or kid_rule(family, m, pr)["tablet"]]
  ids = [A._mid(m) for m in people]
  out = {"day": iso, "now": A._now().astimezone(zone).strftime("%H:%M"), "tz": str(pr["tz"] or "UTC") if pr is not None else "UTC", "show": f,
         "people": [{"id": A._mid(m), "name": outside_name(m) if f["names"] else "", "avatar": m["avatar"], "color": m["color"],
                     "kid": A._is_kid(m)} for m in people], "events": [], "jobs": [], "leave": [], "dinner": None, "weather": None, "chat": []}
  if f["events"]:
    for d in range(3):
      for e in _events_on(family, day + timedelta(days=d), zone):
        if A._mid(e) not in hidden:
          out["events"].append({"id": A._mid(e), "day": (day + timedelta(days=d)).isoformat(), "at": _aware(e["event_at"]).astimezone(zone).strftime("%H:%M"),
                                "title": e["title"], "place": (e["location"] or "") if f["places"] else ""})
  if f["jobs"]:
    for t in _jobs_today(family, day):
      who = A._mid(t["assignee"])
      if A._mid(t) in hidden or (who and who not in ids):
        continue
      out["jobs"].append({"id": A._mid(t), "title": t["title"], "who": who, "pic": A.picture(t), "status": "review" if t["status"] == "review" else "todo"})
  if f["leave"]:
    out["leave"] = [x for x in leave_list(family, day, wx=wx) if not x["member"] or x["member"] in ids]
  if f["dinner"]:
    d = app_tables.week_plan.get(family=family, day=iso, slot="dinner")
    if d is not None:
      out["dinner"] = {"text": d["text"] or "", "who": A._mid(d["member"]) if A._mid(d["member"]) in ids else None}
  if wx and (wx.get("days") or {}).get(iso):
    out["weather"] = dict(wx["days"][iso], place=(pr["town"] or "").split(",")[0])
  if f["chat"]:
    msgs = list(app_tables.messages.search(tables.order_by("created", ascending=False), family=family, kind="chat",
                                           created=q.greater_than(A._now() - timedelta(days=2))))[:3]
    out["chat"] = [{"who": A._mid(m["author"]), "text": m["text"][:200]} for m in msgs if A._mid(m["author"]) in ids]
  if r["last_open"] is None or _aware(r["last_open"]) < A._now() - timedelta(minutes=10):
    r["last_open"] = A._now()
  return out


def g_tablet_tick(r, p):
  family = r["family"]
  f = tablet_flags(prefs(family))
  if not f["ticks"] or not f["leave"]:
    raise A.ApiError("Ticking is switched off on this tablet.")
  _tick(family, p.get("key"), bool(p.get("on")), family_today(family).isoformat())
  A._bump(family)
  return {}


def g_tablet_done(r, p):
  """A child presses "done" in the kitchen: the job waits for a grown-up's look, points come after that."""
  family = r["family"]
  pr = prefs(family)
  f = tablet_flags(pr)
  row = A._item(p, family)
  kid = row["assignee"]
  if not f["ticks"] or not f["jobs"] or row["kind"] != "task" or not A._is_kid(kid) or not kid_rule(family, kid, pr)["tablet"] \
      or A._mid(row) in (((pr["tablet"] if pr is not None else None) or {}).get("hidden") or []):
    raise A.ApiError("Only a child's own job can be ticked here.")
  now = A._now()
  if p.get("undo"):
    if row["status"] == "review" and A._mid(row["completed_by"]) == A._mid(kid):
      row.update(status="todo", completed_by=None, completed_at=None, updated=now)
      A._bump(family)
    return {}
  if row["status"] in ("todo", "doing"):
    row.update(status="review", completed_by=kid, completed_at=now, updated=now)
    A._sys(family, kid, "ticked off %s · %s on the kitchen tablet. A grown-up has a look ✋" % (A._key(row), row["title"]), row)
    A._bump(family)
  return {}


def g_tablet_exit(r, p):
  c = dict(r["config"] or {})
  until = c.get("wait")
  if until and until > A._now().isoformat():
    raise A.ApiError("Too many tries. Wait five minutes.", "wait")
  pin = ((prefs(r["family"])["tablet"]) or {}).get("pin")
  good = bool(pin) and hmac.compare_digest(pin[1], _pin_hash(pin[0], str(p.get("pin") or "")[:8]))
  if good:
    c.pop("tries", None)
    c.pop("wait", None)
  else:
    c["tries"] = A._n(c.get("tries")) + 1
    if c["tries"] >= 5:
      c["wait"] = (A._now() + timedelta(minutes=5)).isoformat()
      c["tries"] = 0
  r["config"] = c
  return {"right": good}


# ---------------------------------------------------------------- birthdays
def _party(pid, family, me):
  r = _get(app_tables.parties, pid, family)
  if r["member"] is not None and A._mid(r["member"]) == A._mid(me):
    raise A.ApiError("That isn't there any more.", "gone")
  return r


def _drop_party(r):
  pid = A._mid(r)
  for t in ("party_guests", "party_gifts"):
    for x in getattr(app_tables, t).search(party=r):
      x.delete()
  for x in app_tables.share_links.search(family=r["family"], kind="gifts"):
    if (x["config"] or {}).get("party") == pid:
      x.delete()
  r.delete()


def m_party_save(p, user, me, family):
  need_ready()
  f = dict(name=first_name(A._txt(p.get("name"), 40, True, "The first name")), day=_day(p.get("day")), at=_clock(p.get("at")),
           place=A._txt(p.get("place"), 120), member=A._member_in(family, p.get("member")))
  if f["member"] is not None and A._mid(f["member"]) == A._mid(me):
    raise A.ApiError("A birthday is hidden from the person it's for, so somebody else has to plan yours.")
  if p.get("id"):
    r = _party(p["id"], family, me)
    r.update(**f)
  else:
    if len(app_tables.parties.search(family=family)) >= 12:
      raise A.ApiError("That's twelve birthdays. Delete an old one first.")
    r = app_tables.parties.add_row(family=family, made_by=me, created=A._now(), **f)
  return {"party": A._mid(r)}


def m_party_delete(p, user, me, family):
  need_ready()
  _drop_party(_party(p.get("id"), family, me))
  return {}


def m_guest_save(p, user, me, family):
  need_ready()
  party = _party(p.get("party"), family, me)
  f = dict(name=first_name(A._txt(p.get("name"), 40, True, "A first name")), coming=p.get("coming") if p.get("coming") in ("yes", "no") else "",
           food=A._txt(p.get("food"), 80))
  if p.get("id"):
    r = _get(app_tables.party_guests, p["id"])
    if A._mid(r["party"]) != A._mid(party):
      raise A.ApiError("That isn't there any more.", "gone")
    if p.get("remove"):
      r.delete()
    else:
      r.update(**f)
  else:
    if len(app_tables.party_guests.search(party=party)) >= 60:
      raise A.ApiError("60 guests is the most this list holds.")
    app_tables.party_guests.add_row(party=party, created=A._now(), **f)
  return {}


def m_gift_save(p, user, me, family):
  need_ready()
  party = _party(p.get("party"), family, me)
  if p.get("id"):
    r = _get(app_tables.party_gifts, p["id"])
    if A._mid(r["party"]) != A._mid(party):
      raise A.ApiError("That isn't there any more.", "gone")
    if p.get("remove"):
      if r["taken"] and not p.get("sure"):
        raise A.ApiError("Somebody has already chosen this gift. Remove it anyway?", "taken")
      r.delete()
    return {}
  if len(app_tables.party_gifts.search(party=party)) >= 40:
    raise A.ApiError("40 ideas is the most this list holds.")
  link = A._txt(p.get("link"), 400)
  if link and not re.match(r"^https?://", link, re.I):
    link = "https://" + link
  app_tables.party_gifts.add_row(party=party, title=A._txt(p.get("title"), 100, True, "The gift"), link=link, taken=False, claim=None, giver=None,
                                 tell=False, claimed_at=None, created=A._now())
  return {}


def m_gift_link(p, user, me, family):
  need_ready()
  party = _party(p.get("party"), family, me)
  for r in app_tables.share_links.search(family=family, kind="gifts", ended=False):
    if (r["config"] or {}).get("party") == A._mid(party) and live_link(r["token"], "gifts") is not None:
      return {"link": _link_dict(r)}
  _paid(family, "The gift list for relatives")
  until = midnight_after(date.fromisoformat(party["day"]) + timedelta(days=1), zone_of(family))
  if until <= A._now():
    raise A.ApiError("That birthday is over. Change the date first.")
  return {"link": _link_dict(_new_link(family, me, "gifts", until, {"party": A._mid(party)}))}


def g_gifts(r, p):
  try:
    party = _get(app_tables.parties, (r["config"] or {}).get("party"), r["family"])
  except A.ApiError:
    raise A.ApiError(GONE, "gone")
  mine = p.get("claims") if isinstance(p.get("claims"), list) else []
  return {"name": party["name"], "day": party["day"], "gifts": [
    {"id": A._mid(g), "title": g["title"], "link": g["link"] or "", "taken": bool(g["taken"]), "mine": bool(g["claim"]) and g["claim"] in mine}
    for g in sorted(app_tables.party_gifts.search(party=party), key=lambda g: _aware(g["created"]))]}


def g_gift_claim(r, p):
  g = _get(app_tables.party_gifts, p.get("id"))
  if A._mid(g["party"]) != (r["config"] or {}).get("party"):
    raise A.ApiError("That gift isn't on this list.", "gone")
  if g["taken"]:
    raise A.ApiError("Somebody was a moment faster. Pick another one.", "taken")
  key = uuid.uuid4().hex
  tell = bool(p.get("tell"))
  g.update(taken=True, claim=key, giver=A._txt(p.get("name"), 30) if tell else None, tell=tell, claimed_at=A._now())
  A._bump(r["family"])
  return {"claim": key}


def g_gift_release(r, p):
  g = _get(app_tables.party_gifts, p.get("id"))
  if A._mid(g["party"]) != (r["config"] or {}).get("party") or not g["claim"] or not hmac.compare_digest(g["claim"], str(p.get("claim") or "")):
    raise A.ApiError("Only the person who chose it can give it back, on the same phone.")
  g.update(taken=False, claim=None, giver=None, tell=False, claimed_at=None)
  A._bump(r["family"])
  return {}


def _party_dict(r, today):
  over = r["day"] < today
  return {"id": A._mid(r), "name": r["name"], "day": r["day"], "at": r["at"] or "", "place": r["place"] or "", "member": A._mid(r["member"]),
          "guests": [{"id": A._mid(g), "name": g["name"], "coming": g["coming"] or "", "food": g["food"] or ""}
                     for g in sorted(app_tables.party_guests.search(party=r), key=lambda g: _aware(g["created"]))],
          # who gives what stays secret until the day after; then only for givers who said yes to a thank-you card
          "gifts": [{"id": A._mid(g), "title": g["title"], "link": g["link"] or "", "taken": bool(g["taken"]),
                     "giver": (g["giver"] or "") if over and g["tell"] else ""}
                    for g in sorted(app_tables.party_gifts.search(party=r), key=lambda g: _aware(g["created"]))]}


# ---------------------------------------------------------------- two homes: two separate boards and a narrow bridge
def _homes(family):
  """(link row, my side, other family) of the live or waiting link, else (None, None, None)."""
  t = table("home_links")
  for col, side, other in (("family_a", "a", "family_b"), ("family_b", "b", "family_a")):
    for r in t.search(**{col: family}):
      if r["status"] in ("invited", "asked", "on"):
        return r, side, r[other]
  return None, None, None


def _link_on(family):
  r, side, other = _homes(family)
  if r is None or r["status"] != "on":
    raise A.ApiError("The two homes aren't linked.", "gone")
  return r, side, other


def _touch(other):
  if other is not None:
    A._bump(other)


def m_home_start(p, user, me, family):
  need_ready()
  if _homes(family)[0] is not None:
    raise A.ApiError("There is a link already. End it first.")
  label = A._txt(p.get("label"), 30, True, "A name for your home")
  kids = [x for x in (first_name(k) for k in (p.get("kids") or [])[:6]) if x]
  app_tables.home_links.add_row(family_a=family, family_b=None, code=uuid.uuid4().hex[:10].upper(), code_until=A._now() + timedelta(hours=48),
                                status="invited", label_a=label, label_b=None, kids=kids, pattern=None, proposal=None, created=A._now(), ended=None)
  return {}


def m_home_join(p, user, me, family):
  need_ready()
  if _homes(family)[0] is not None:
    raise A.ApiError("There is a link already. End it first.")
  code = re.sub(r"[^0-9A-F]", "", str(p.get("code") or "").upper())
  label = A._txt(p.get("label"), 30, True, "A name for your home")
  r = app_tables.home_links.get(code=code, status="invited") if len(code) == 10 else None
  if r is None or _aware(r["code_until"]) < A._now() or A._mid(r["family_a"]) == A._mid(family):
    raise A.ApiError("That code isn't right, or it is older than two days.")
  r.update(family_b=family, label_b=label, status="asked", code=None)
  _touch(r["family_a"])
  return {}


def m_home_confirm(p, user, me, family):
  need_ready()
  r, side, other = _homes(family)
  if r is None or r["status"] != "asked" or side != "a":
    raise A.ApiError("There is nothing to confirm.")
  r["status"] = "on"
  _touch(other)
  return {}


def end_homes(family):
  if not ready():
    return
  r, side, other = _homes(family)
  if r is None:
    return
  for t in ("home_swaps", "home_shared"):
    for x in getattr(app_tables, t).search(link=r):
      x.delete()
  r.update(status="ended", code=None, kids=None, pattern=None, proposal=None, label_a=None, label_b=None, ended=A._now())
  _touch(other)


def m_home_end(p, user, me, family):
  need_ready()
  end_homes(family)
  return {}


def m_home_label(p, user, me, family):
  need_ready()
  r, side, other = _homes(family)
  if r is None:
    raise A.ApiError("The two homes aren't linked.", "gone")
  r["label_" + side] = A._txt(p.get("label"), 30, True, "A name for your home")
  _touch(other)
  return {}


def m_home_pattern(p, user, me, family):
  """Propose the rhythm. It counts only when the other home says yes; until then the old one stays."""
  r, side, other = _link_on(family)
  days = p.get("days")
  if not isinstance(days, list) or len(days) not in (7, 14, 28) or any(d not in ("a", "b") for d in days):
    raise A.ApiError("Pick a rhythm.")
  start = date.fromisoformat(_day(p.get("start")))
  if start.weekday() != 0:
    raise A.ApiError("The rhythm starts on a Monday.")
  r["proposal"] = {"by": side, "days": days, "start": start.isoformat(), "time": _clock(p.get("time")), "place": A._txt(p.get("place"), 80)}
  _touch(other)
  return {}


def m_home_answer(p, user, me, family):
  r, side, other = _link_on(family)
  pr = r["proposal"]
  if not pr:
    raise A.ApiError("There is no proposal any more.", "gone")
  if pr["by"] == side and p.get("yes"):
    raise A.ApiError("The other home answers this one.")
  if p.get("yes"):
    r["pattern"] = {k: pr[k] for k in ("days", "start", "time", "place")}
  r["proposal"] = None
  _touch(other)
  return {}


def side_on(r, day, swaps=None):
  pt = r["pattern"]
  if not pt:
    return None
  iso = day.isoformat()
  swaps = swaps if swaps is not None else {s["day"]: s["to"] for s in app_tables.home_swaps.search(link=r, status="yes")}
  if iso in swaps:
    return swaps[iso]
  n = (day - date.fromisoformat(pt["start"])).days
  return pt["days"][n % len(pt["days"])]


def m_home_swap(p, user, me, family):
  """Ask to change one day. No reason is asked or stored."""
  r, side, other = _link_on(family)
  day = _day(p.get("day"))
  if day < A._client_today(p).isoformat():
    raise A.ApiError("That day is over.")
  now = side_on(r, date.fromisoformat(day))
  if now is None:
    raise A.ApiError("Agree on a rhythm first.")
  for x in app_tables.home_swaps.search(link=r, day=day, status="asked"):
    raise A.ApiError("There is a question about that day already.")
  app_tables.home_swaps.add_row(link=r, day=day, to="b" if now == "a" else "a", asked_by=side, status="asked", created=A._now())
  _touch(other)
  return {}


def m_home_swap_answer(p, user, me, family):
  r, side, other = _link_on(family)
  x = _get(app_tables.home_swaps, p.get("id"))
  if A._mid(x["link"]) != A._mid(r) or x["status"] != "asked":
    raise A.ApiError("That isn't there any more.", "gone")
  if x["asked_by"] == side or not p.get("yes"):
    if x["asked_by"] == side and p.get("yes"):
      raise A.ApiError("The other home answers this one.")
    x.delete()
  else:
    for old in app_tables.home_swaps.search(link=r, day=x["day"], status="yes"):
      old.delete()
    x["status"] = "yes"
  _touch(other)
  return {}


def m_home_share(p, user, me, family):
  """One line for the other home: a COPY of what was typed or picked. Later changes to the card don't cross over."""
  r, side, other = _link_on(family)
  item = A._item({"id": p["item"]}, family) if p.get("item") else None
  if len(app_tables.home_shared.search(link=r, side=side)) >= 40:
    raise A.ApiError("40 lines is the most. Take some back first.")
  app_tables.home_shared.add_row(link=r, side=side, item=item, text=A._txt(p.get("text"), 140, True, "The line"),
                                 day=_day(p["day"]) if p.get("day") else None, at=_clock(p.get("at")), created=A._now())
  _touch(other)
  return {}


def m_home_unshare(p, user, me, family):
  r, side, other = _link_on(family)
  x = _get(app_tables.home_shared, p.get("id"))
  if A._mid(x["link"]) != A._mid(r) or x["side"] != side:
    raise A.ApiError("That isn't there any more.", "gone")
  x.delete()
  _touch(other)
  return {}


def homes_dict(family, today):
  r, side, other = _homes(family)
  if r is None:
    for col in ("family_a", "family_b"):
      for x in app_tables.home_links.search(**{col: family, "status": "ended"}):
        if x["ended"] is not None and _aware(x["ended"]) > A._now() - timedelta(days=7) and x["family_b"] is not None:
          return {"status": "ended"}
    return None
  o = "b" if side == "a" else "a"
  if r["status"] == "invited":
    fresh = _aware(r["code_until"]) > A._now()
    return {"status": "invited", "code": r["code"] if fresh else "", "until": A._iso(r["code_until"]), "mine": r["label_" + side], "kids": r["kids"] or []}
  if r["status"] == "asked":
    return {"status": "asked", "confirm": side == "a", "mine": r["label_" + side], "theirs": r["label_" + o] if side == "a" else "", "kids": (r["kids"] or []) if side == "a" else []}
  sw = list(app_tables.home_swaps.search(link=r))
  yes = {s["day"]: s["to"] for s in sw if s["status"] == "yes"}
  monday = today - timedelta(days=today.weekday())
  days = []
  if r["pattern"]:
    for i in range(35):
      d = monday + timedelta(days=i)
      s = side_on(r, d, yes)
      days.append({"day": d.isoformat(), "here": s == side, "changed": d.isoformat() in yes, "handover": s != side_on(r, d - timedelta(days=1), yes)})
  pt, pp = r["pattern"], r["proposal"]

  def lines(which):
    rows = [x for x in app_tables.home_shared.search(link=r, side=which)]
    return [{"id": A._mid(x), "text": x["text"], "day": x["day"] or "", "at": x["at"] or ""} for x in sorted(rows, key=lambda x: (x["day"] or "9", x["at"] or ""))]
  return {"status": "on", "side": side, "mine": r["label_" + side], "theirs": r["label_" + o], "kids": r["kids"] or [], "days": days,
          "time": (pt or {}).get("time") or "", "place": (pt or {}).get("place") or "", "pattern": pt,
          "proposal": dict(pp, mine=pp["by"] == side) if pp else None,
          "swaps": [{"id": A._mid(s), "day": s["day"], "here": s["to"] == side, "mine": s["asked_by"] == side}
                    for s in sorted(sw, key=lambda s: s["day"]) if s["status"] == "asked" and s["day"] >= today.isoformat()],
          "shared": lines(side), "received": lines(o)}


# ---------------------------------------------------------------- the "x" block of the board
def extras(member, family, p=None):
  if not ready():
    return {"ready": False}
  today = A._client_today(p or {})
  iso, now = today.isoformat(), A._now()
  pr = prefs(family)
  wx: Any = _weather(pr)
  lines = list(app_tables.care_lines.search(family=family))
  me = A._mid(member)
  t: Any = (pr["tablet"] if pr is not None else None) or {}
  nudges = list(app_tables.nudges.search(family=family, created=q.greater_than(now - timedelta(days=30))))
  sent = {}
  for r in nudges:
    k = A._mid(r["sender"])
    sent[k] = sent.get(k, 0) + 1
  arranged = {}
  plan = []
  for r in app_tables.week_plan.search(family=family, day=q.greater_than_or_equal_to((today - timedelta(days=35)).isoformat())):
    plan.append({"day": r["day"], "slot": r["slot"], "member": A._mid(r["member"]), "text": r["text"] or ""})
    if r["slot"] != "meeting" and _aware(r["created"]) > now - timedelta(days=30):
      k = A._mid(r["set_by"])
      arranged[k] = arranged.get(k, 0) + 1
  for r in lines:
    if _aware(r["created"]) > now - timedelta(days=30) and r["created_by"] is not None:
      k = A._mid(r["created_by"])
      arranged[k] = arranged.get(k, 0) + 1
  links = [r for r in app_tables.share_links.search(family=family, ended=False) if live_link(r["token"], r["kind"]) is not None]
  parties = [r for r in app_tables.parties.search(family=family) if r["member"] is None or A._mid(r["member"]) != me]
  party_ids = set(A._mid(r) for r in parties)
  links = [r for r in links if r["kind"] != "gifts" or (r["config"] or {}).get("party") in party_ids]
  return {
    "ready": True, "day": iso, "tz": (pr["tz"] if pr is not None else "") or "", "country": (pr["country"] if pr is not None else "") or "",
    "town": (pr["town"] if pr is not None else "") or "", "weather": (wx or {}).get("days") or {},
    "lines": sorted((_line_dict(r) for r in lines), key=lambda d: (d["at"] or "99", d["sort"], d["label"])),
    "leave": leave_list(family, today, lines, wx), "plan": plan, "sent": sent, "arranged": arranged,
    "nudges": [{"item": A._mid(r["item"]), "sender": A._mid(r["sender"])} for r in nudges if A._mid(r["target"]) == me and not r["seen"] and r["item"] is not None],
    "keep": dict(KEEP_OLD, **((pr["keep"] if pr is not None else None) or {})), "photos_who": (pr["photos_who"] if pr is not None else "") or "me",
    "tablet": dict(tablet_flags(pr), pin=bool(t.get("pin")), hidden=t.get("hidden") or []),
    "counts": (pr["counts"] if pr is not None else None) or {},
    "links": [_link_dict(r) for r in links],
    "photos": [{"id": A._mid(r), "item": A._mid(r["item"]), "member": A._mid(r["member"]), "created": A._iso(r["created"]), "until": r["delete_on"].split("|")[0]}
               for r in app_tables.letter_photos.search(family=family) if _photo_ok(r, member, iso)],
    "homes": homes_dict(family, today), "parties": [_party_dict(r, iso) for r in sorted(parties, key=lambda r: r["day"])],
    "unlocked": family_unlocked(family),
  }


def release(member, family):
  """A seat is given up: their links end; a kid's details and photos go; the bridge to the other home closes with the last grown-up."""
  if not ready():
    return
  for r in app_tables.share_links.search(made_by=member):
    r.update(ended=True, expires=A._now(), config={})
  if A._is_kid(member):
    for t in ("care_lines", "letter_photos"):
      for r in getattr(app_tables, t).search(family=family, member=member):
        r.delete()
  if not [m for m in A._grownups(family) if A._mid(m) != A._mid(member)]:
    end_homes(family)


QUERIES = {"inventory": a_inventory, "town": a_town}
MUTATIONS = {n[2:]: (f, True) for n, f in list(globals().items()) if n.startswith("m_")}

GUEST = {
  # action: (kind of link, handler)
  "sitter": ("sitter", g_sitter), "gifts": ("gifts", g_gifts), "gift_claim": ("gifts", g_gift_claim), "gift_release": ("gifts", g_gift_release),
  "tablet": ("tablet", g_tablet), "tablet_tick": ("tablet", g_tablet_tick), "tablet_done": ("tablet", g_tablet_done),
  "tablet_exit": ("tablet", g_tablet_exit),
}


@anvil.server.callable
def ftp_guest(action, payload_json=None):
  """For people without an account: one token, one page."""
  try:
    p = json.loads(payload_json) if payload_json else {}
    if action not in GUEST or not isinstance(p, dict):
      raise A.ApiError(GONE, "gone")
    kind, fn = GUEST[action]
    if action == "tablet":
      r0 = live_link(p.get("token"), kind)
      if r0 is not None:
        _weather(prefs(r0["family"]))

    def tx():
      r = live_link(p.get("token"), kind)
      if r is None:
        raise A.ApiError(GONE, "gone")
      return fn(r, p)
    return json.dumps({"ok": True, "data": tables.in_transaction(tx)()})
  except A.ApiError as e:
    return json.dumps({"ok": False, "error": str(e), "code": e.code})
