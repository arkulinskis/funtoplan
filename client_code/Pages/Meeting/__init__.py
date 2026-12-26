from anvil import *
from anvil.js import window

from ._anvil_designer import MeetingTemplate
from ... import dom, ftp
from ...dom import h

STEPS = ["Look back", "Who takes whom", "Dinners", "Open jobs"]
MINUTES = 10


class Meeting(MeetingTemplate):
    """The Sunday family meeting (#meeting): four steps for the week ahead (from Thursday on it plans next week).
    1 what got done and what stayed open, 2 every event with who takes the children (events within an hour of each
    other are pointed out), 3 a dinner per day, 4 jobs nobody has yet. Everything saves as it is chosen (plan_set,
    assign), so the meeting can stop at any moment; Today, the week page and the tablet show the result."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self.step = 0
        self.started = ftp.loose(None)
        self.timer = ftp.loose(None)
        self.start_day = ftp.week_start(ftp.jsdate())
        if (ftp.jsdate().getDay() + 6) % 7 >= 3:
            self.start_day = ftp.add_days(self.start_day, 7)
        ftp.follow(self)
        self.add_event_handler("show", self._begin)
        self.add_event_handler("hide", self._stop)
        self.refresh()

    def _begin(self, **event_args):
        if self.started is None:
            self.started = ftp.now_ms()
        if self.timer is None:
            self.timer = window.setInterval(self._clock, 1000)

    def _stop(self, **event_args):
        if self.timer is not None:
            window.clearInterval(self.timer)
            self.timer = None

    def _clock(self, *args):
        node = getattr(self, "clock", None)
        if node is None or self.started is None:
            return
        left = MINUTES * 60 - int((ftp.now_ms() - self.started) / 1000)
        ftp.text(node, "%d:%s left" % (left // 60, ftp.pad(left % 60)) if left > 0 else "Ten minutes are up. The rest can wait.")

    def _days(self):
        return [ftp.ymd(ftp.add_days(self.start_day, i)) for i in range(7)]

    def _plan(self, day, slot):
        return next((r for r in ftp.x()["plan"] if r["day"] == day and r["slot"] == slot), None)

    def refresh(self):
        if dom.typing(self.d["body"]):
            return
        wait = ftp.not_ready()
        if wait:
            dom.fill(self.d["body"], wait)
            return
        days = self._days()
        ftp.text(self.d["sub"], "For the week of %s to %s." % (ftp.day_text(days[0], True), ftp.day_text(days[6], True)))
        self.clock = h("span", "pill hm-clock", "10:00 left")
        dom.fill(self.d["steps"], [h("button", "hm-step" + (" on" if i == self.step else "") + (" past" if i < self.step else ""),
                                     h("span", "hm-n", str(i + 1)), name, aria_current="step" if i == self.step else None, on=lambda i=i: self._go(i))
                                   for i, name in enumerate(STEPS)], self.clock)
        self._clock()
        body = [self._back, self._drive, self._dinner, self._open][self.step](days)
        last = self.step == len(STEPS) - 1
        dom.fill(self.d["body"], body, h("div", "row hm-next", dom.btn("Back", lambda: self._go(self.step - 1), "btn") if self.step else None, h("span", "sp"),
                 dom.btn("Done, the week is planned" if last else "Next: " + STEPS[self.step + 1].lower(), self._finish if last else (lambda: self._go(self.step + 1)),
                         "btn btn-dark btn-lg", "check" if last else "arrow")))

    def _go(self, i):
        self.step = max(0, min(len(STEPS) - 1, i))
        self.refresh()
        window.scrollTo(0, 0)

    def _finish(self):
        day = self._days()[0]
        if ftp.do("plan_set", {"day": day, "slot": "meeting", "text": "Planned"}, "The week is on the fridge"):
            from ... import router
            router.go("week", day)

    def _back(self, days):
        since = ftp.jsdate(ftp.now_ms() - 7 * 864e5).toISOString()
        items = ftp.loose(ftp.st())["items"]
        done = [it for it in items if it["kind"] != "event" and it["status"] == "done" and (it.get("completed_at") or "") >= since]
        late = [it for it in items if it["kind"] == "task" and it["status"] in ("todo", "doing") and it.get("due_date") and it["due_date"][:10] < ftp.today_str()]
        names = sorted(set(it["title"] for it in done))
        return h("div", "neu hm-form", h("h2", "section-title", "This got done in the last seven days"),
                 h("p", "hm-lead", "%s. Say thank you before you plan anything." % ftp.plural(len(done), "thing")) if done else h("p", "hm-lead", "A quiet week on the board. That's fine too."),
                 h("ul", "hm-tags", [h("li", None, n) for n in names[:14]]),
                 h("h2", "section-title", "Still open from before") if late else None,
                 [self._job(it) for it in late[:8]])

    def _job(self, it):
        who = dom.select([("", "Anyone")] + [(m["id"], m["name"]) for m in ftp.active_members()], it.get("assignee") or "", aria_label="Who does " + it["title"])
        who.addEventListener("change", lambda e: self._assign(it, who))
        return h("div", "hm-row", h("div", "sp", h("b", None, it["title"]), h("div", "small muted", ftp.day_text(it["due_date"]) if it.get("due_date") else "No date")), who)

    def _assign(self, it, who):
        who.blur()
        ftp.do("assign", {"id": it["id"], "member": dom.val(who) or None}, "Saved")

    def _drive(self, days):
        events = sorted([it for it in ftp.loose(ftp.st())["items"] if it["kind"] == "event" and it.get("event_at") and ftp.ymd(ftp.jsdate(it["event_at"])) in days],
                        key=lambda it: it["event_at"])
        rows, prev = [], ftp.loose(None)
        for it in events:
            t = ftp.jsdate(it["event_at"])
            day = ftp.ymd(t)
            close = prev is not None and t.getTime() - ftp.jsdate(prev["event_at"]).getTime() < 3600e3
            p = self._plan(day, "drive:" + it["id"])
            pick = dom.select([("", "Nobody yet")] + [(m["id"], m["name"]) for m in ftp.grownups()], (p or {}).get("member") or "", aria_label="Who takes " + it["title"])
            pick.addEventListener("change", lambda e, it=it, day=day, pick=pick: self._set(day, "drive:" + it["id"], pick, None))
            rows.append(h("div", "hm-row" + (" clash" if close else ""), h("div", "sp", h("b", None, it["title"]),
                          h("div", "small muted", "%s, %s%s" % (ftp.day_text(day, True), ftp.fmt_time(t), (", " + it["location"]) if it.get("location") else "")),
                          h("div", "small b hm-warn", "Less than an hour after “%s”" % prev["title"]) if close and prev else None), pick))
            prev = it
        return h("div", "neu hm-form", h("h2", "section-title", "Who takes whom?"), rows or h("p", "hm-lead", "No events that week. Add one with the red magnet if something is missing."))

    def _set(self, day, slot, pick, text):
        pick.blur()
        old = self._plan(day, slot) or {}
        ftp.run("plan_set", {"day": day, "slot": slot, "member": dom.val(pick) or None, "text": old.get("text", "") if text is None else text})

    def _dinner(self, days):
        rows = []
        for day in days:
            p = self._plan(day, "dinner") or {}
            what = dom.inp(value=p.get("text", ""), maxlength="80", placeholder="Soup, leftovers, pizza", aria_label="Dinner on " + ftp.day_text(day, True))
            who = dom.select([("", "Who cooks?")] + [(m["id"], m["name"]) for m in ftp.active_members()], p.get("member") or "", aria_label="Who cooks on " + ftp.day_text(day, True))
            save = lambda e, day=day, what=what, who=who: self._save_dinner(day, what, who)
            what.addEventListener("change", save)
            who.addEventListener("change", save)
            rows.append(h("div", "hm-row hm-dinner", h("b", "hm-dow", ftp.day_text(day, True).rsplit(" ", 2)[0]), what, who))
        return h("div", "neu hm-form", h("h2", "section-title", "What's for dinner?"), h("p", "small muted", "Empty days are fine. It saves as you go."), rows)

    def _save_dinner(self, day, what, who):
        ftp.run("plan_set", {"day": day, "slot": "dinner", "member": dom.val(who) or None, "text": dom.val(what)})

    def _open(self, days):
        jobs = ftp.sort_open([it for it in ftp.loose(ftp.st())["items"] if it["kind"] == "task" and it["status"] == "todo" and not it.get("assignee")])
        return h("div", "neu hm-form", h("h2", "section-title", "Nobody has these yet"),
                 [self._job(it) for it in jobs[:12]] or h("p", "hm-lead", "Every job has somebody. Lovely."),
                 dom.btn("Add a job", lambda: ftp.open_editor(None, "task", {"due": days[0]}), "btn btn-sm", "plus"))
