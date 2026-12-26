"""Server tests for home_api.py: who may read what (member, former member, kid seat, sitter, gift giver, tablet, other home,
outsider), midnight in the family's time zone, real deletion with moved dates, and the paid lock.

    python tools/testing/test_home.py   -> ALL OK
"""
import datetime as dt
import importlib
import json
import os
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
_tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(PROJECT / "server_code", _tmp / "app", ignore=shutil.ignore_patterns("__pycache__"))
(_tmp / "app" / "__init__.py").write_text("")
os.environ["ANVIL_APP_YAML"] = str(PROJECT / "anvil.yaml")
sys.path[:0] = [str(HERE / "mock"), str(_tmp)]
import anvil  # noqa: E402
import anvil.http  # noqa: E402
import anvil.secrets  # noqa: E402
import anvil.server  # noqa: E402
import anvil.users  # noqa: E402
from anvil.tables import app_tables as T  # noqa: E402

A = importlib.import_module("app.api")
H = importlib.import_module("app.home_api")
UTC = dt.timezone.utc
real_now = A._now
clock = [None]
A._now = lambda: clock[0] or real_now()
now = real_now()


def as_user(row):
    anvil.users.CURRENT[0] = row
    anvil.server.session.use(row.get_id() if row is not None else None)


def today():
    return A._now().astimezone(H._zone("America/Toronto")).date().isoformat()


def api(action, **p):
    p.setdefault("_today", today())
    p.setdefault("_tz", 300)
    p.setdefault("_zone", "America/Toronto")
    return json.loads(anvil.server.call("ftp_api", action, json.dumps(p)))


def guest(action, **p):
    return json.loads(anvil.server.call("ftp_guest", action, json.dumps(p)))


def ok(r):
    assert r.get("ok"), r
    return r["data"]


def bad(r, code=None):
    assert r.get("ok") is False and r.get("error"), r
    assert code is None or r["code"] == code, r


def user(name):
    return T.users.add_row(email=name + ".secret@example.com", enabled=True, signed_up=now)


mom, dad, other, stranger = user("mom"), user("dad"), user("other"), user("stranger")
as_user(mom)
st = ok(api("create_family", family_name="Rivera Family", display_name="", avatar="🦊", seed=False))["state"]
assert st["members"][0]["name"] == "Family member", "never the email"
ok(api("update_profile", display_name="Ana Rivera"))
code = st["family"]["code"]
assert st["x"]["ready"] and st["x"]["keep"]["cards"] == 365 and st["x"]["tz"] == "America/Toronto"
leo = ok(api("add_kid", display_name="Leo Rivera", avatar="🦖"))["kid"]
mia = ok(api("add_kid", display_name="Mia", avatar="🦄"))["kid"]
as_user(dad)
ok(api("join_family", code=code, display_name="Dan"))
dad_id = ok(api("bootstrap"))["state"]["me"]
as_user(mom)
mom_id = ok(api("bootstrap"))["state"]["me"]
X = lambda: ok(api("bootstrap"))["state"]["x"]

# ---- the door list: weekday, one date, matching event, fresh every morning
wd = dt.date.fromisoformat(today()).weekday()
line = ok(api("line_save", kind="leave", label="Library book", member=leo, days=[wd], pic="📚"))["line"]
ok(api("line_save", kind="leave", label="Snack money", member=mia, on_date=today()))
ok(api("line_save", kind="leave", label="Swimsuit", member=leo, event_word="swim"))
bad(api("line_save", kind="leave", label="Nothing"))
assert [x["label"] for x in X()["leave"]] == ["Library book", "Snack money"]
fam = T.members.get_by_id(mom_id)["family"]
noon = dt.datetime.combine(H.family_today(fam), dt.time(16, 0)).replace(tzinfo=H.zone_of(fam)).astimezone(UTC)
swim = ok(api("save_item", kind="event", title="Swimming lesson", event_at=noon.isoformat(), location="Secret street 5", notes="private note"))["saved"]
hit = [x for x in X()["leave"] if x["label"] == "Swimsuit"]
assert hit and hit[0]["why"] == "Swimming lesson at 16:00", hit
ok(api("leave_tick", key=line, on=True))
ok(api("leave_tick", key=line, on=True))
assert [x["done"] for x in X()["leave"] if x["key"] == line] == [True] and len(T.leave_ticks.search()) == 1
clock[0] = real_now() + dt.timedelta(days=7)
assert [x["done"] for x in X()["leave"] if x["key"] == line] == [False], "fresh next week"
clock[0] = None

# ---- the meeting
D = today()
ok(api("plan_set", day=D, slot="dinner", member=dad_id, text="Tacos"))
ok(api("plan_set", day=D, slot="dinner", member=dad_id, text="Soup"))
ok(api("plan_set", day=D, slot="drive:" + swim, member=mom_id))
bad(api("plan_set", day=D, slot="drive:" + swim, member=leo))
bad(api("plan_set", day=D, slot="hack", text="x"))
assert sorted(x["text"] for x in X()["plan"]) == ["", "Soup"]

# ---- reminding
bins = ok(api("save_item", kind="task", title="Bins", assignee=dad_id, due_date=D, notes="note about money"))["saved"]
teeth = ok(api("save_item", kind="task", title="Brush teeth", assignee=leo, due_date=D, points=5, picture="🪥"))["saved"]
ok(api("nudge", id=bins))
bad(api("nudge", id=bins))
ok(api("nudge", id=teeth))
x = X()
assert x["sent"] == {mom_id: 2} and x["nudges"] == []
as_user(dad)
assert X()["nudges"] == [{"item": bins, "sender": mom_id}]
bad(api("nudge", id=bins))
ok(api("nudge_seen"))
assert X()["nudges"] == []
as_user(mom)

# ---- the letter: only what was confirmed, all or nothing
n = len(T.items.search())
bad(api("letter_add", items=[{"kind": "event", "title": "Trip", "event_at": noon.isoformat()}, {"kind": "task", "title": ""}]))
assert len(T.items.search()) == n, "nothing half added"
r = ok(api("letter_add", items=[{"kind": "event", "title": "School trip", "event_at": noon.isoformat()},
                                {"kind": "task", "title": "Sign the form", "day": D}, {"kind": "bring", "title": "Packed lunch", "day": D, "member": leo}]))
assert [m["kind"] for m in r["made"]] == ["event", "task", "bring"]

# ---- photos: only me by default, really gone after their days
jpg = anvil.BlobMedia("image/jpeg", b"\xff\xd8\xff" + b"0" * 50, name="x.jpg")
assert anvil.server.call("ftp_photo_add", jpg, None, leo)["ok"]
assert not anvil.server.call("ftp_photo_add", anvil.BlobMedia("image/jpeg", b"<svg>", name="x"), None, leo)["ok"]
pid = X()["photos"][0]["id"]
assert anvil.server.call("ftp_photo", pid).get_bytes()[:2] == b"\xff\xd8"
as_user(dad)
assert X()["photos"] == [] and not anvil.server.call("ftp_photo", pid)["ok"], "only me"
bad(api("photo_delete", id=pid), "gone")
as_user(mom)
ok(api("privacy_save", photos_who="grownups"))
as_user(dad)
assert X()["photos"] == [], "a later setting doesn't open older photos"
bad(api("privacy_save", keep={"cards": 30}))
as_user(stranger)
assert ok(api("bootstrap"))["state"] is None
assert not anvil.server.call("ftp_photo", pid)["ok"]
as_user(None)
assert not anvil.server.call("ftp_photo", pid)["ok"]
bad(api("inventory"), "auth")
as_user(mom)

# ---- the sitter link
ok(api("line_save", kind="allergy", label="Peanuts", member=leo, value="EpiPen in the red bag"))
ok(api("line_save", kind="allergy", label="Mia secret", member=mia))
ok(api("line_save", kind="phone", label="Mom", value="+1 514 555 0100"))
ok(api("line_save", kind="routine", label="Teeth", at="19:30"))
ok(api("send_message", text="chat secret"))
ft = H.family_today(fam)
bad(api("sitter_link", day=ft.isoformat(), kids=[], parts=[]))
L = ok(api("sitter_link", day=ft.isoformat(), kids=[leo], parts=["allergy", "phone"], note="Back late"))["link"]
as_user(None)
g = ok(guest("sitter", token=L["token"]))
raw = json.dumps(g)
assert g["kids"][0]["name"] == "Leo" and "EpiPen" in raw and "0100" in raw
for secret in ("Mia", "Teeth", "chat secret", "Rivera", "Ana", "secret@", "Swimming", "Bins", code):
    assert secret not in raw, secret
midnight = dt.datetime.combine(ft + dt.timedelta(days=1), dt.time()).replace(tzinfo=H.zone_of(fam))
assert dt.datetime.fromisoformat(g["expires"]) == midnight and midnight.astimezone(H.zone_of(fam)).hour == 0
clock[0] = midnight - dt.timedelta(seconds=2)
ok(guest("sitter", token=L["token"]))
clock[0] = midnight
bad(guest("sitter", token=L["token"]), "gone")
clock[0] = None
for junk in ("", None, "0" * 32, L["token"][:-1], L["token"].upper(), 5, ["x"]):
    bad(guest("sitter", token=junk), "gone")
for a in ("tablet", "gifts", "tablet_done", "gift_claim"):
    bad(guest(a, token=L["token"]), "gone")
# the night the clocks go back has 25 hours
z = H._zone("America/Toronto")
assert H.midnight_after(dt.date(2026, 11, 1), z) - H.midnight_after(dt.date(2026, 10, 31), z) == dt.timedelta(hours=25)
as_user(mom)
ok(api("link_end", id=L["id"]))
as_user(None)
bad(guest("sitter", token=L["token"]), "gone")
as_user(dad)
L2 = ok(api("sitter_link", day=ft.isoformat(), kids=[leo], parts=["phone"]))["link"]

# ---- the kitchen tablet
as_user(mom)
bad(api("tablet_link"))
ok(api("tablet_save", pin="2468"))
assert "pin" in X()["tablet"] and X()["tablet"]["pin"] is True
TB = ok(api("tablet_link", name="Kitchen"))["link"]
as_user(None)
g = ok(guest("tablet", token=TB["token"]))
raw = json.dumps(g, ensure_ascii=False)
assert {j["title"] for j in g["jobs"]} >= {"Bins", "Brush teeth"} and g["dinner"]["text"] == "Soup"
for secret in ("private note", "note about money", "chat secret", "Secret street", "Leo", "Ana", "Peanuts", "0100", "secret@", code):
    assert secret not in raw, secret
bad(guest("tablet_done", token=TB["token"], id=bins))
pts = T.members.get_by_id(leo)["points"]
ok(guest("tablet_done", token=TB["token"], id=teeth))
ok(guest("tablet_done", token=TB["token"], id=teeth))
assert T.members.get_by_id(leo)["points"] == pts and T.items.get_by_id(teeth)["status"] == "review", "no points before a grown-up looks"
ok(guest("tablet_done", token=TB["token"], id=teeth, undo=True))
assert T.items.get_by_id(teeth)["status"] == "todo"
ok(guest("tablet_done", token=TB["token"], id=teeth))
ok(guest("tablet_tick", token=TB["token"], key=line, on=False))
for _ in range(4):
    assert ok(guest("tablet_exit", token=TB["token"], pin="0000"))["right"] is False
assert ok(guest("tablet_exit", token=TB["token"], pin="2468"))["right"] is True
for _ in range(5):
    guest("tablet_exit", token=TB["token"], pin="0000")
bad(guest("tablet_exit", token=TB["token"], pin="2468"), "wait")
as_user(mom)
ok(api("approve", id=teeth))
assert T.members.get_by_id(leo)["points"] == pts + 5
ok(api("tablet_save", hide=swim, on=True, names=True))
ok(api("privacy_save", kid=leo, tablet=False))
as_user(None)
raw = json.dumps(ok(guest("tablet", token=TB["token"])), ensure_ascii=False)
assert "Swimming" not in raw.replace("Swimming lesson at", "") and "Leo" not in raw and "Mia" in raw and "Library" not in raw

# ---- birthdays
as_user(mom)
far = (H.family_today(fam) + dt.timedelta(days=5)).isoformat()
P = ok(api("party_save", name="Leo Rivera", day=far, at="14:00", place="Our garden"))["party"]
ok(api("guest_save", party=P, name="Emma Johnson", food="no nuts"))
ok(api("gift_save", party=P, title="Kite", link="shop.example.com/kite"))
ok(api("gift_save", party=P, title="Book"))
bad(api("party_save", name="Me", day=far, member=mom_id))
surprise = ok(api("party_save", name="Dan", day=far, member=dad_id))["party"]
as_user(dad)
assert [p["id"] for p in X()["parties"]] == [P], "hidden from the one it is for"
bad(api("guest_save", party=surprise, name="X"), "gone")
bad(api("gift_link", party=surprise), "gone")
as_user(mom)
SG = ok(api("gift_link", party=surprise))["link"]
G = ok(api("gift_link", party=P))["link"]
assert ok(api("gift_link", party=P))["link"]["token"] == G["token"]
as_user(dad)
assert SG["token"] not in json.dumps(X())
as_user(None)
g = ok(guest("gifts", token=G["token"]))
assert g["name"] == "Leo" and "Emma" not in json.dumps(g) and "garden" not in json.dumps(g)
kite = g["gifts"][0]["id"]
c = ok(guest("gift_claim", token=G["token"], id=kite, name="Grandma", tell=True))["claim"]
bad(guest("gift_claim", token=G["token"], id=kite), "taken")
bad(guest("gift_release", token=G["token"], id=kite, claim="nope"))
bad(guest("gift_claim", token=SG["token"], id=kite), "gone")
raw = json.dumps(guest("gifts", token=G["token"]))
assert "Grandma" not in raw and c not in raw
assert ok(guest("gifts", token=G["token"], claims=[c]))["gifts"][0]["mine"] is True
as_user(mom)
assert "Grandma" not in json.dumps(X()) and X()["parties"][0]["gifts"][0]["taken"], "parents see taken, not by whom"
bad(api("gift_save", party=P, id=kite, remove=True), "taken")
clock[0] = real_now() + dt.timedelta(days=6, hours=6)
assert "Grandma" in json.dumps(X()), "after the party, for the thank-you card"
clock[0] = None

# ---- two homes
as_user(other)
st = ok(api("create_family", family_name="Hidden Name", display_name="Ola", avatar="🐻", seed=False))["state"]
ok(api("save_item", kind="task", title="Private thing", due_date=D))
as_user(mom)
ok(api("home_start", label="The blue house", kids=["Leo Rivera", "Mia"]))
hc = X()["homes"]["code"]
bad(api("home_join", code=hc, label="Self"))
as_user(other)
bad(api("home_join", code="0000000000", label="X"))
ok(api("home_join", code=hc, label="The flat"))
h = X()["homes"]
assert h["status"] == "asked" and not h["confirm"] and h["kids"] == [] and "blue" not in json.dumps(h), "nothing before both said yes"
bad(api("home_share", text="x"), "gone")
bad(api("home_confirm"))
as_user(mom)
ok(api("home_confirm"))
as_user(other)
raw = json.dumps(X()["homes"], ensure_ascii=False)
assert "blue house" in raw and '"Leo"' in raw
for secret in ("Rivera", "Ana", "Dan", "Bins", "Swimming", "Peanuts", "0100", "secret@", "Kite"):
    assert secret not in raw, secret
mon = H.family_today(fam) - dt.timedelta(days=H.family_today(fam).weekday())
bad(api("home_pattern", days=["a"] * 5, start=mon.isoformat()))
ok(api("home_pattern", days=["a"] * 7 + ["b"] * 7, start=mon.isoformat(), time="17:00", place="School gate"))
bad(api("home_answer", yes=True))
assert X()["homes"]["days"] == []
as_user(mom)
ok(api("home_answer", yes=True))
days = X()["homes"]["days"]
assert [d["here"] for d in days[:14]] == [True] * 7 + [False] * 7 and [d["handover"] for d in days[:14]].count(True) == 2
t7 = days[9]["day"]
ok(api("home_swap", day=t7))
bad(api("home_swap", day=t7))
sid = X()["homes"]["swaps"][0]["id"]
bad(api("home_swap_answer", id=sid, yes=True))
as_user(other)
ok(api("home_swap_answer", id=sid, yes=True))
assert [d["here"] for d in X()["homes"]["days"][7:11]] == [True, True, False, True]
as_user(mom)
ok(api("home_share", text="Swimming lesson", day=D, at="16:00", item=swim))
ok(api("save_item", id=swim, kind="event", title="Lawyer first, then swimming", event_at=noon.isoformat()))
as_user(other)
h = X()["homes"]
assert h["received"][0]["text"] == "Swimming lesson" and "Lawyer" not in json.dumps(h), "a copy: later changes stay home"
bad(api("home_unshare", id=h["received"][0]["id"]), "gone")
as_user(stranger)
ok(api("create_family", family_name="S", display_name="S", seed=False))
bad(api("home_share", text="x"), "gone")
bad(api("home_unshare", id=h["received"][0]["id"]), "gone")
as_user(other)
ok(api("home_end"))
assert X()["homes"] == {"status": "ended"} and not list(T.home_shared.search()) and not list(T.home_swaps.search())
row = list(T.home_links.search())[0]
assert row["kids"] is None and row["pattern"] is None and row["label_a"] is None

# ---- former member
as_user(mom)
ok(api("remove_member", member_id=dad_id))
as_user(None)
bad(guest("sitter", token=L2["token"]), "gone")
as_user(dad)
assert ok(api("bootstrap"))["state"] is None
for a in ("inventory", "leave_tick", "sitter_link", "home_start", "photo_delete", "nudge_seen", "assign"):
    bad(api(a, key=line), "nofamily")

# ---- deleting for real, with moved dates; points and the number of jobs stay
as_user(mom)
inv = ok(api("inventory"))["kids"][0]
assert inv["name"] == "Leo Rivera" and inv["allergy"] == 1 and inv["photos"] == 1 and inv["done"] == 1
ok(api("comment", id=teeth, text="well done secret"))
clock[0] = real_now() + dt.timedelta(days=31)
x = X()
assert x["photos"] == [] and not list(T.letter_photos.search()), "the photo is gone from the table, not only from the page"
assert T.items.get_by_id(teeth) is not None and list(T.messages.search(text="chat secret"))
clock[0] = real_now() + dt.timedelta(days=366)
x = X()
assert T.items.get_by_id(teeth) is None and not list(T.messages.search(text="well done secret")) and not list(T.messages.search(text="chat secret"))
assert "Brush teeth" not in json.dumps([[r["reason"]] for r in T.points_log.search()]) and x["counts"][leo] == 1
assert T.members.get_by_id(leo)["points"] == pts + 5
assert not list(T.parties.search()) and not list(T.party_guests.search()) and not list(T.leave_ticks.search()) and not list(T.week_plan.search(slot="dinner"))
assert T.items.get_by_id(bins) is not None, "open jobs never delete themselves"
clock[0] = None
ok(api("privacy_save", kid=leo, care=False))
assert not list(T.care_lines.search(kind="allergy", member=T.members.get_by_id(leo)))
bad(api("line_save", kind="allergy", label="x", member=leo))
ok(api("remove_member", member_id=mia))
assert not [r for r in T.care_lines.search() if r["label"] == "Mia secret"], "a removed kid seat takes its details along"

# ---- a board from before: nothing disappears until somebody chooses
as_user(other)
of = T.families.get(name="Hidden Name")
T.family_prefs.get(family=of).delete()
old = ok(api("save_item", kind="task", title="Ancient"))["saved"]
ok(api("complete", id=old))
T.items.get_by_id(old)["completed_at"] = now - dt.timedelta(days=900)
assert X()["keep"]["cards"] == 0 and T.items.get_by_id(old) is not None
ok(api("privacy_save", keep={"cards": 30}))
X()
assert T.items.get_by_id(old) is None

# ---- the weather: a typed town, and a service that is down
as_user(mom)
bad(api("town", town="Riga"))
anvil.http.REPLIES[H.GEO] = {"results": [{"name": "Riga", "country": "Latvia", "latitude": 56.95, "longitude": 24.1}]}
anvil.http.REPLIES[H.FORECAST] = {"daily": {"time": [D], "weather_code": [61], "temperature_2m_max": [4.4], "temperature_2m_min": [1.0], "precipitation_probability_max": [80]}}
x = ok(api("town", town="Riga"))["state"]["x"]
assert x["town"] == "Riga, Latvia" and x["weather"][D]["rain"] == 80 and [l for l in x["leave"] if l["key"] == "rain"]

# ---- the paid lock is on the server; one person pays, the family has it; everything else stays free
anvil.secrets.SECRETS["stripe_secret_key"] = "sk_test_x"
assert X()["unlocked"] is False
bad(api("tablet_link"), "paid")
P = ok(api("party_save", name="Leo", day=far))["party"]
bad(api("gift_link", party=P), "paid")
ok(api("sitter_link", day=H.family_today(fam).isoformat(), kids=[leo], parts=["phone"]))
ok(api("home_start", label="H", kids=[]))
as_user(None)
ok(guest("tablet", token=TB["token"]))
as_user(dad)
ok(api("join_family", code=code, display_name="Dan"))
T.lifetime_purchases.add_row(user=dad, email="x", status="paid", amount=19, currency="usd", created=now, updated=now)
as_user(mom)
assert X()["unlocked"] is True
ok(api("gift_link", party=P))
ok(api("tablet_link"))

# ---- before the new tables are accepted the board still works
saved = {n: getattr(T, n) for n in ("family_prefs", "party_gifts")}
for n in saved:
    delattr(T, n)
try:
    assert X() == {"ready": False}
    ok(api("save_item", kind="task", title="Still works"))
    bad(api("line_save", kind="rule", label="x"), "notready")
    bad(guest("sitter", token="0" * 32), "gone")
finally:
    for n, t in saved.items():
        setattr(T, n, t)
print("ALL OK")
