import json
import math

from anvil import *
from anvil.js import report_exceptions, window

from ._anvil_designer import HomeTemplate
from ... import dom, ftp, router, state
from ...dom import h


class Home(HomeTemplate):
    """Today (#home). One glance: the fridge door (3D, ftp-nd.js) with today's real notes, and beside it the same thing
    in plain words, person by person, with a tick on every job. Below: dinner, weather, handover and the door list, then
    what needs you, open bounties, what is coming up, and the drawer with everything else. Redraws when the board syncs."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.door = ftp.loose(None)
        self.last = ""
        self.refresh()

    @handle("", "show")
    def form_show(self, **event_args):
        ftp.listen(self.refresh)
        make = getattr(window, "FTPDoor", None)
        if make and self.door is None:
            self.last = json.dumps(self._notes())
            self.door = make.mount(self.dom_nodes["door"], self.last, {"give": report_exceptions(self._give), "tick": report_exceptions(self._tick),
                                                                       "open": report_exceptions(lambda iid: ftp.open_detail(str(iid)))})

    @handle("", "hide")
    def form_hide(self, **event_args):
        ftp.unlisten(self.refresh)
        if self.door is not None:
            self.door.dispose()
            self.door = None

    # ---- what is on today
    def _today(self):
        """Events of today, open jobs due by today, open jobs without a date that somebody took, and what got done today."""
        today, out = ftp.today_str(), []
        for it in ftp.loose(ftp.st())["items"]:
            if it["kind"] == "event" and it.get("event_at") and ftp.ymd(ftp.jsdate(it["event_at"])) == today:
                out.append((0, it["event_at"], it))
            elif it["kind"] == "task" and it["status"] in ("todo", "doing", "review"):
                due = (it.get("due_date") or "")[:10]
                if (due and due <= today) or (not due and it.get("assignee")):
                    out.append((1 if due else 2, due, it))
            elif it["kind"] == "task" and it["status"] == "done" and it.get("completed_at") and ftp.ymd(ftp.jsdate(it["completed_at"])) == today:
                out.append((3, "", it))
        return [t[2] for t in sorted(out, key=lambda t: (t[0], t[1]))]

    def _notes(self):
        s, wide = ftp.loose(ftp.st()), window.innerWidth > 760
        today = self._today()
        if len(today) < 4:  # a quiet day: open bounties keep the door from being empty
            today = today + [it for it in ftp.sort_open(s["items"]) if it["kind"] == "task" and it["status"] == "todo" and it not in today][:4 - len(today)]
        notes = []
        for it in today[:9 if wide else 6]:
            done = it["status"] in ("done", "review") and it["kind"] != "event"
            notes.append({"id": it["id"], "title": it["title"], "kind": it["kind"], "who": (it.get("completed_by") if done else it.get("assignee")) or "", "done": done,
                          "pts": it["points"] or 0, "at": ftp.fmt_time(ftp.jsdate(it["event_at"])) if it["kind"] == "event" else ""})
        people = [{"id": m["id"], "name": m["name"], "avatar": m["avatar"], "color": m["color"]} for m in ftp.active_members()]
        return {"jar": min(1, ftp.week_total() / float(s["family"]["weekly_goal"] or 100)), "people": people, "notes": notes}

    def _give(self, iid, pid):
        if not ftp.give(str(iid), str(pid) if pid else None):
            self._door(True)

    def _tick(self, iid, el=None):
        it = ftp.item_by_id(str(iid))
        if not it:
            return
        who = ftp.member(it.get("assignee"))
        ok = ftp.item_act("complete", it["id"], el if el is not None else self.dom_nodes["door"], {"for_member": who["id"]} if who and ftp.is_kid(who) else None)
        if ok and self.door is not None:
            self.door.cheer(it["id"], it["points"] or 0)
        elif not ok:
            self._door(True)

    def _door(self, force=False):
        if self.door is None:
            return
        now = json.dumps(self._notes())
        if force or now != self.last:
            self.last = now
            self.door.update(now)

    # ---- the page
    def refresh(self):
        s = ftp.st()
        m = ftp.me()
        if not s or not m:
            return
        fam, lv, d, x = s["family"], ftp.level_of(m["points"]), ftp.loose(self.dom_nodes), ftp.x()
        now = ftp.jsdate()
        ftp.text(d["day_line"], "%s %d %s · %s" % (ftp.DOW_LONG[now.getDay()], now.getDate(), ftp.MON[now.getMonth()], fam["name"]))
        self._door()
        self._asks(d, x)
        self._people(d, x)
        self._facts(d, x)
        if not d["tools"].firstChild:
            dom.fill(d["tools"], [h("a", "hm-tool", h("span", "hm-pic s", pic, aria_hidden="true"), h("span", None, h("b", None, t), h("small", None, sub)), href="#" + page) for page, pic, t, sub in router.TOOLS])

        needs = [it for it in ftp.needs_you() if it["status"] == "review" or it["kind"] == "event"]
        ftp.text(d["needs_count"], len(needs) or "")
        self.needs_panel.items = [{"it": it, "status": it["status"] == "review", "cta": "approve" if it["status"] == "review" else "ack"} for it in needs[:8]]
        self.needs_empty.visible = not needs
        bounties = ftp.sort_open([it for it in s["items"] if it["kind"] == "task" and it["status"] == "todo"
                                  and not it.get("assignee") and it["points"] > 0])
        ftp.text(d["bounty_count"], len(bounties) or "")
        self.bounty_panel.items = [{"it": it, "cta": "claim"} for it in bounties[:3]]
        self.bounty_empty.visible = not bounties
        events = sorted([it for it in s["items"] if it["kind"] == "event" and ftp.eff(it) == "todo"
                         and 1 <= ftp.day_diff(ftp.jsdate(it["event_at"])) <= 14], key=lambda it: it["event_at"])
        ftp.text(d["event_count"], len(events) or "")
        self.event_panel.items = [{"it": it} for it in events[:4]]
        self.event_empty.visible = not events
        recent = ftp.sort_done([it for it in s["items"] if it["kind"] != "event" and it["status"] == "done"])[:3]
        self.recent_part.visible = bool(recent)
        self.recent_panel.items = recent

        c = 2 * math.pi * 38
        d["ring_fill"].setAttribute("stroke-dashoffset", "%.1f" % (c * (1 - max(0.02, min(1, lv["pct"])))))
        ftp.text(d["level_num"], lv["n"])
        ftp.text(d["level_title"], "%s, %d brownie points" % (lv["title"], m["points"]))
        ftp.text(d["next"], ("%d more to level %d" % (lv["to_next"], lv["n"] + 1)) if lv["next"] else "The top level")
        wt, goal = ftp.week_total(), fam["weekly_goal"] or 100
        pct = int(round(min(1, wt / goal) * 100))
        ftp.text(d["week_total"], "%d of %d" % (wt, goal))
        d["goal_bar"].style.width = "%d%%" % pct
        d["goal_bar_box"].setAttribute("aria-valuenow", str(pct))
        ftp.text(d["goal_text"], "Goal reached. Treat yourselves 🎉" if wt >= goal else "%d brownie points to go together" % (goal - wt))

    def _asks(self, d, x):
        rows = []
        for n in x.get("nudges") or []:
            it, who = ftp.item_by_id(n["item"]), ftp.member(n["sender"])
            if it:
                rows.append(h("div", "hm-asked", dom.face(who, "sm") if who else None, h("span", "sp", "%s asks if you could look at “%s”." % (who["name"] if who else "Someone", it["title"])),
                              dom.btn("Open", lambda it=it: ftp.open_detail(it["id"]), "btn btn-sm"), dom.btn("Seen", lambda: ftp.run("nudge_seen"), "btn btn-sm")))
        o = x.get("homes")
        if o and ((o["status"] == "asked" and o["confirm"]) or (o["status"] == "on" and ((o["proposal"] and not o["proposal"]["mine"]) or [s for s in o["swaps"] if not s["mine"]]))):
            rows.append(h("div", "hm-asked", h("span", "hm-pic s", "🏠", aria_hidden="true"), h("span", "sp", "The other home has a question for you."), h("a", "btn btn-sm", "Look", href="#homes")))
        dom.fill(d["asks"], rows)

    def _people(self, d, x):
        mine = self._today()
        drives = {}
        today = ftp.today_str()
        for r in x.get("plan") or []:
            if r["day"] == today and r["slot"].startswith("drive:") and r["member"]:
                drives[r["slot"][6:]] = r["member"]
        blocks = []
        events = [it for it in mine if it["kind"] == "event"]
        if events:
            blocks.append(h("section", "hm-person", h("h2", None, h("span", "avatar sm hm-cal-ic", dom.ic("calendar"), aria_hidden="true"), "Today's plans"), h("ul", None, [self._event(it, drives) for it in events])))
        for m in ftp.active_members() + [None]:
            jobs = [it for it in mine if it["kind"] == "task" and ((it.get("completed_by") if it["status"] in ("done", "review") else it.get("assignee")) or None) == (m["id"] if m else None)]
            if m is None and not jobs:
                continue
            left = len([it for it in jobs if it["status"] in ("todo", "doing")])
            blocks.append(h("section", "hm-person", h("h2", None, dom.face(m, "sm") if m else h("span", "avatar sm", "✋", style="--c:#9aa8b6", aria_hidden="true"), m["name"] if m else "Anyone",
                            h("small", None, "nothing today" if not jobs else ("all done" if not left else "%d to do" % left))), h("ul", None, [self._job(it, m) for it in jobs[:6]]) if jobs else None))
        dom.fill(d["people"], blocks)

    def _event(self, it, drives):
        who = ftp.member(drives.get(it["id"]))
        return h("li", "hm-job", h("b", "hm-at", ftp.fmt_time(ftp.jsdate(it["event_at"]))), h("button", "hm-jt", it["title"], h("small", None, "with " + who["name"]) if who else None, on=lambda: ftp.open_detail(it["id"])))

    def _job(self, it, m):
        done = it["status"] in ("done", "review")
        late = not done and it.get("due_date") and it["due_date"][:10] < ftp.today_str()
        tick = h("button", "hm-tickb" + (" on" if done else ""), dom.ic("check") if done else None, aria_label=("Done: " if done else "Tick off: ") + it["title"], disabled=done)
        if not done:
            tick.addEventListener("click", report_exceptions(lambda e: self._tick(it["id"], tick)))
        note = "waits for a look" if it["status"] == "review" else ("since " + ftp.day_text(it["due_date"]) if late else ("+%d" % it["points"] if it["points"] and not done else None))
        return h("li", "hm-job" + (" done" if done else "") + (" late" if late else ""), tick, h("button", "hm-jt", it["title"], h("small", None, note) if note else None, on=lambda: ftp.open_detail(it["id"])),
                 dom.btn("I'll do it", lambda: ftp.item_act("claim", it["id"], self.dom_nodes["people"]), "btn btn-sm") if m is None and not done else None)

    def _facts(self, d, x):
        out, today = [], ftp.today_str()
        if x.get("ready"):
            din = next((r for r in x["plan"] if r["day"] == today and r["slot"] == "dinner"), None)
            cook = ftp.member(din["member"]) if din else None
            out.append(self._fact("🍲", (din["text"] or "Dinner") if din else "No dinner plan yet", ("%s cooks" % cook["name"]) if cook else "Dinner", "#meeting"))
            pack = [r for r in x["leave"]]
            left = len([r for r in pack if not r["done"]])
            if pack:
                out.append(self._fact("🎒", "All packed" if not left else ftp.plural(left, "thing") + " to pack", "Door list", "#leave"))
            w = x["weather"].get(today)
            if w:
                out.append(self._fact("🌦️", "%d° to %d°" % (w["min"], w["max"]), "%d%% rain in %s" % (w.get("rain") or 0, x["town"].split(",")[0]), "#kitchen"))
            o = x["homes"]
            now = next((q for q in o["days"] if q["day"] == today), None) if o and o["status"] == "on" else None
            if now:
                out.append(self._fact("🏠", "%s%s" % (" and ".join(o["kids"]) + ": " if o["kids"] else "", o["mine"] if now["here"] else o["theirs"]), "Handover today" + (" at " + o["time"] if o["time"] else "") if now["handover"] else "Two homes", "#homes"))
            if [k for k in x["links"] if k["kind"] == "sitter"]:
                out.append(self._fact("🌙", "Babysitter page is open", "Ends at midnight", "#babysitter"))
        dom.fill(d["facts"], out)

    def _fact(self, pic, title, sub, href):
        return h("a", "hm-fact", h("span", "hm-pic s", pic, aria_hidden="true"), h("span", None, h("b", None, title), h("small", None, sub)), href=href)

    @handle("theme_button", "click")
    def theme_button_click(self, **event_args):
        ftp.toggle_theme()
