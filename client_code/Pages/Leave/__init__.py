from anvil import *

from ._anvil_designer import LeaveTemplate
from ... import dom, ftp, pictures
from ...dom import h

DAYS = [(0, "Mon"), (1, "Tue"), (2, "Wed"), (3, "Thu"), (4, "Fri"), (5, "Sat"), (6, "Sun")]


class Leave(LeaveTemplate):
    """Leaving the house (#leave): what each child needs today, with big ticks that are fresh every morning (the server
    keeps ticks per date). It is worked out from the weekday, one-off dates and the calendar ("swim" in an event's
    title brings the swimming bag), plus a rain jacket when rain is likely. Below: the whole list, add and change."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self._edit = ftp.loose(None)
        self._blank()
        ftp.follow(self)
        self.refresh()
        self._form()

    def _blank(self):
        self.e: dict = {"id": None, "member": "", "label": "", "pic": "", "when": "days", "days": [0, 1, 2, 3, 4], "on_date": "", "event_word": ""}

    def refresh(self):
        x = ftp.x()
        wait = ftp.not_ready()
        if wait:
            dom.fill(self.d["today"], wait)
            return
        now = ftp.jsdate()
        w = x["weather"].get(ftp.today_str())
        ftp.text(self.d["sub"], "%s %d %s" % (ftp.DOW_LONG[now.getDay()], now.getDate(), ftp.MON[now.getMonth()])
                 + (" · %d° to %d°, %d%% rain" % (w["min"], w["max"], w.get("rain") or 0) if w else ""))
        rows = x["leave"]
        cards = []
        for m in ftp.kids() + [None] + ftp.grownups():
            mine = [r for r in rows if (r["member"] or None) == (m["id"] if m else None)]
            if not mine and not (m and ftp.is_kid(m)):
                continue
            left = len([r for r in mine if not r["done"]])
            head = h("div", "hm-door-head", dom.face(m, "lg") if m else h("span", "hm-all", "👪", aria_hidden="true"),
                     h("div", "sp", h("h2", "section-title", m["name"] if m else "For everyone"),
                       h("div", "small muted b", "Nothing special today" if not mine else ("All packed" if not left else "%d to go" % left))))
            cards.append(h("section", "hm-door-card" + (" ready" if mine and not left else ""), head, [self._big(r) for r in mine]))
        dom.fill(self.d["today"], cards if cards else dom.empty("🎒", "Nothing on the door list yet. Add what your children need on which day, below."))
        self._list(x["lines"])

    def _big(self, r):
        node = h("button", "hm-big" + (" on" if r["done"] else ""), h("span", "hm-pic", r["pic"] or pictures.guess(r["label"], "🎒"), aria_hidden="true"),
                 h("span", "sp", h("b", None, r["label"]), h("small", None, r["why"]) if r["why"] else None),
                 h("span", "hm-check", dom.ic("check") if r["done"] else None, aria_hidden="true"),
                 aria_pressed="true" if r["done"] else "false", data_key=r["key"], on=lambda: self._tick(r))
        return node

    def _tick(self, r):
        if ftp.run("leave_tick", {"key": r["key"], "on": not r["done"]}):
            el = self.d["today"].querySelector('[data-key="%s"]' % r["key"])
            if el:
                getattr(el, "focus")()

    def _when(self, r):
        if r["on_date"]:
            return ftp.day_text(r["on_date"])
        if r["event_word"]:
            return "when the calendar says “%s”" % r["event_word"]
        days = r["days"]
        if days == [0, 1, 2, 3, 4]:
            return "school days"
        return "every day" if len(days) == 7 else ", ".join(n for k, n in DAYS if k in days)

    def _list(self, lines):
        rows = []
        for r in [x for x in lines if x["kind"] == "leave"]:
            m = ftp.member(r["member"])
            rows.append(h("div", "hm-row", h("span", "hm-pic s", r["pic"] or pictures.guess(r["label"], "🎒"), aria_hidden="true"),
                          h("div", "sp", h("b", None, r["label"]), h("div", "small muted", "%s, %s" % (m["name"] if m else "Everyone", self._when(r)))),
                          dom.btn("Change", lambda r=r: self._change(r), "btn btn-sm"),
                          h("button", "icon-btn", dom.ic("trash"), aria_label="Remove " + r["label"], on=lambda r=r: self._remove(r))))
        dom.fill(self.d["all"], [h("h2", "section-title", "Everything on the list"), h("div", "neu hm-list", rows)] if rows else None)

    def _change(self, r):
        self.e = {"id": r["id"], "member": r["member"] or "", "label": r["label"], "pic": r["pic"],
                  "when": "date" if r["on_date"] else ("event" if r["event_word"] else "days"), "days": list(r["days"]) or [0, 1, 2, 3, 4],
                  "on_date": r["on_date"], "event_word": r["event_word"]}
        self._form()
        self.d["form"].scrollIntoView({"block": "center"})
        dom.focus_first(self.d["form"])

    def _remove(self, r):
        ftp.do("line_delete", {"id": r["id"]}, "Taken off the list")

    def _keep(self):
        self.e["label"], self.e["member"] = dom.val(self.i_label), dom.val(self.i_who)
        if self.i_when is not None:
            self.e["on_date" if self.e["when"] == "date" else "event_word"] = dom.val(self.i_when)

    def _set(self, key, value):
        self._keep()
        if key == "day":
            days = self.e["days"]
            self.e["days"] = [d for d in days if d != value] if value in days else sorted(days + [value])
        else:
            self.e[key] = value
        self._form()

    def _form(self):
        if not ftp.x().get("ready"):
            return
        e = self.e
        self.i_label = dom.inp(value=e["label"], maxlength="80", placeholder="Swimming bag")
        self.i_who = dom.select([(m["id"], m["name"]) for m in ftp.kids()] + [("", "Everyone")] + [(m["id"], m["name"]) for m in ftp.grownups()],
                                e["member"] or ("" if e["id"] or not ftp.kids() else ftp.kids()[0]["id"]))
        self.i_when = None
        if e["when"] == "date":
            self.i_when = dom.inp("date", e["on_date"] or ftp.today_str())
            part = dom.field("Which day", self.i_when)
        elif e["when"] == "event":
            self.i_when = dom.inp(value=e["event_word"], maxlength="40", placeholder="swim")
            part = dom.field("A word in the event's title", self.i_when, "When an event with this word is in the calendar, it shows up that morning.")
        else:
            part = dom.chips(DAYS, e["days"], lambda k: self._set("day", k), "Days", many=True)
        dom.fill(self.d["form"], h("div", "neu hm-form", h("h2", "section-title", "Change this line" if e["id"] else "Add something"),
                 h("div", "form-row", dom.field("What", self.i_label), dom.field("For", self.i_who)),
                 dom.chips([("days", "Weekdays"), ("date", "One day"), ("event", "From the calendar")], e["when"], lambda k: self._set("when", k), "When"),
                 part, h("div", "row wrap", dom.btn("Save" if e["id"] else "Add to the list", self._save, "btn btn-dark", "check"),
                         dom.btn("Cancel", self._cancel, "btn") if e["id"] else None)))

    def _cancel(self):
        self._blank()
        self._form()

    def _save(self):
        self._keep()
        e = self.e
        p = {"id": e["id"], "kind": "leave", "label": e["label"], "member": e["member"] or None, "pic": e["pic"]}
        p[{"days": "days", "date": "on_date", "event": "event_word"}[e["when"]]] = e[{"days": "days", "date": "on_date", "event": "event_word"}[e["when"]]]
        if e["when"] == "event" and not e["event_word"]:
            ftp.loose(self.i_when).focus()
            return
        if ftp.do("line_save", p, "On the list"):
            self._cancel()
