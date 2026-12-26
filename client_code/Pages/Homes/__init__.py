from anvil import *

from ._anvil_designer import HomesTemplate
from ... import dom, ftp, state
from ...dom import h

A, B = "a", "b"
RHYTHMS = [("week", "Week and week", [A] * 7 + [B] * 7), ("223", "2, 2, 3 days", [A, A, B, B, A, A, A, B, B, A, A, B, B, B]),
           ("2255", "2, 2, 5, 5 days", [A, A, B, B, A, A, A, A, A, B, B, B, B, B]), ("weekend", "Every other weekend", [A] * 11 + [B] * 3), ("own", "Our own", [])]


class Homes(HomesTemplate):
    """Two homes (#homes). Each home keeps its own board; this page is a narrow bridge between two of them, joined with
    a code that lives two days and confirmed by the home that made it. The other home sees: the agreed rhythm, the
    handover time and place, questions about single days, and lines somebody here chose to share (a copy, one by one).
    Never cards, chat, points, members or who did what. Either home can end it at any moment."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self.rhythm, self.days, self.open = "week", list(RHYTHMS[0][2]), False
        self.sig = ftp.loose(None)
        ftp.follow(self)
        self.refresh()

    def refresh(self):
        if dom.typing(self.d["body"]) or dom.typing(self.d["form"]):
            return
        wait = ftp.not_ready()
        if wait:
            dom.fill(self.d["body"], wait)
            return
        o = ftp.x()["homes"]
        st = o["status"] if o else None
        sig = str(o)
        if sig == self.sig:
            return
        self.sig = sig
        dom.fill(self.d["form"], None)
        if st == "on":
            self._linked(o)
        elif st == "asked":
            self._asked(o)
        elif st == "invited":
            self._invited(o)
        else:
            self._start(st == "ended")
        dom.fill(self.d["foot"], h("div", "hm-plain", h("p", None, "This page is a shared calendar, not a legal record. It proves nothing in court and replaces no agreement or order."),
                 h("p", None, "If you don't feel safe with the other parent, don't link the homes. Your own board works without it.")))

    def _again(self):
        self.sig = None
        self.refresh()

    # ---- before the link
    def _start(self, ended):
        label = dom.inp(maxlength="30", placeholder="Maple Street", aria_label="Name for your home")
        code, label2 = dom.inp(maxlength="14", placeholder="10 letters and digits", autocapitalize="characters", spellcheck="false"), dom.inp(maxlength="30", placeholder="Oak Road")
        boxes = [(k, dom.tick(k["name"], True)) for k in ftp.kids()]

        def start():
            if not dom.val(label):
                label.focus()
                return
            label.blur()
            ftp.run("home_start", {"label": dom.val(label), "kids": [k["name"] for k, (lab, box) in boxes if box.checked]})

        def join():
            if not dom.val(code) or not dom.val(label2):
                (code if not dom.val(code) else label2).focus()
                return
            label2.blur()
            code.blur()
            ftp.do("home_join", {"code": dom.val(code), "label": dom.val(label2)}, "Now the other home confirms")
        dom.fill(self.d["body"], h("div", "notice", "The link between the homes has ended. What was shared is deleted on both sides.") if ended else None,
                 h("div", "hm-two",
                   h("section", "neu hm-form", h("h2", "section-title", "What crosses over"), h("ul", "hm-list-plain", h("li", None, "Which home the children are in, on which day"), h("li", None, "Time and place of the handover"),
                     h("li", None, "Lines you share one by one, such as “Swimming bag is with Leo”")), h("h2", "section-title", "What never does"), h("ul", "hm-list-plain", h("li", None, "Your cards, chat, comments and points"),
                     h("li", None, "Who lives here and who does what"), h("li", None, "When you look at this page"))),
                   h("div", "hm-stack", h("section", "neu hm-form", h("h2", "section-title", "Make a code"), dom.field("What the other home may call yours", label),
                     h("div", "field", h("span", "label", "Children"), h("div", "row wrap", [lab for k, (lab, box) in boxes]), h("span", "small muted", "Only their first names cross over.")) if boxes else None, dom.btn("Make a code", start, "btn btn-dark")),
                     h("section", "neu hm-form", h("h2", "section-title", "Enter a code"), dom.field("Code from the other home", code), dom.field("What they may call your home", label2), dom.btn("Join", join, "btn")))))

    def _invited(self, o):
        dom.fill(self.d["body"], h("section", "neu hm-form", h("h2", "section-title", "Give this code to the other home"),
                 h("div", "hm-code", o["code"][:5] + " " + o["code"][5:]) if o["code"] else h("p", None, "The code is older than two days. Take it back and make a new one."),
                 h("p", "small muted", "It works once and for two days. They type it on this page of their own board, and then you confirm.") if o["code"] else None,
                 h("div", "row wrap", dom.btn("Copy", lambda: ftp.copy_text(o["code"]), "btn", "copy") if o["code"] else None, dom.btn("Take it back", lambda: ftp.run("home_end"), "btn"))))

    def _asked(self, o):
        if o["confirm"]:
            dom.fill(self.d["body"], h("section", "neu hm-form", h("h2", "section-title", "“%s” entered your code" % o["theirs"]), h("p", None, "Confirm only if you gave the code to them yourself."),
                     h("div", "row wrap", dom.btn("Yes, link the homes", lambda: ftp.run("home_confirm"), "btn btn-dark", "check"), dom.btn("No", lambda: ftp.run("home_end"), "btn"))))
        else:
            dom.fill(self.d["body"], h("section", "neu hm-form", h("h2", "section-title", "Waiting for the other home"), h("p", None, "They still have to confirm."), dom.btn("Stop", lambda: ftp.run("home_end"), "btn")))

    # ---- linked
    def _where(self, here, o):
        return o["mine"] if here else o["theirs"]

    def _linked(self, o):
        today = ftp.today_str()
        kids = " and ".join(o["kids"]) or "The children"
        now = next((d for d in o["days"] if d["day"] == today), None)
        after = next((d for d in o["days"] if d["day"] > today and d["handover"]), None)
        head = None
        if now:
            head = h("div", "hm-now" + (" here" if now["here"] else ""), h("b", None, "%s: at %s today" % (kids, self._where(now["here"], o))),
                     h("span", None, "Next handover: %s%s%s" % (ftp.day_text(after["day"], True), (", " + o["time"]) if o["time"] else "", (", " + o["place"]) if o["place"] else "")) if after else None)
        self.picked = ftp.loose(None)
        cal = None
        if o["days"]:
            cal = h("section", "neu hm-form", h("div", "row wrap", h("h2", "section-title", "The next five weeks"), h("span", "sp"), h("span", "hm-key here", o["mine"]), h("span", "hm-key", o["theirs"])),
                    h("div", "hm-cal", [h("span", "hm-cd", n, aria_hidden="true") for n in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")], [self._cell(d, o, today) for d in o["days"]]),
                    h("p", "small muted", "Tap a day to ask for a change. No reason is asked or kept."))
        pr = o["proposal"]
        ask = None
        if pr:
            ask = h("section", "neu hm-form hm-ask", h("h2", "section-title", "A new rhythm is proposed"), self._strip(pr["days"], o), h("p", None, "From %s%s%s." % (ftp.day_text(pr["start"], True), (", handover " + pr["time"]) if pr["time"] else "", (", " + pr["place"]) if pr["place"] else "")),
                    h("div", "row wrap", dom.btn("Take it back", lambda: ftp.run("home_answer", {"yes": False}), "btn")) if pr["mine"] else
                    h("div", "row wrap", dom.btn("Agree", lambda: ftp.run("home_answer", {"yes": True}), "btn btn-dark", "check"), dom.btn("Not like this", lambda: ftp.run("home_answer", {"yes": False}), "btn")))
        swaps = [h("div", "neu hm-form hm-ask", h("b", None, "%s: at %s instead?" % (ftp.day_text(s["day"], True), self._where(s["here"], o))),
                   h("div", "row wrap", dom.btn("Take it back", lambda s=s: ftp.run("home_swap_answer", {"id": s["id"], "yes": False}), "btn btn-sm")) if s["mine"] else
                   h("div", "row wrap", dom.btn("Agree", lambda s=s: ftp.run("home_swap_answer", {"id": s["id"], "yes": True}), "btn btn-dark btn-sm", "check"), dom.btn("No", lambda s=s: ftp.run("home_swap_answer", {"id": s["id"], "yes": False}), "btn btn-sm")))
                 for s in o["swaps"]]
        dom.fill(self.d["body"], head, swaps, ask, cal, None if o["days"] or pr else h("p", "hm-lead", "The homes are linked. Now propose a rhythm."), h("div", "hm-two", self._lines(o), self._received(o)))
        self._pattern(o)

    def _cell(self, d, o, today):
        n = int(d["day"][8:])
        text = "%s: at %s%s%s" % (ftp.day_text(d["day"], True), self._where(d["here"], o), ", handover" if d["handover"] else "", ", changed" if d["changed"] else "")
        cls = "hm-day" + (" here" if d["here"] else "") + (" today" if d["day"] == today else "") + (" hand" if d["handover"] else "") + (" changed" if d["changed"] else "")
        if d["day"] < today:
            return h("span", cls + " past", str(n), aria_label=text, role="img")
        return h("button", cls, str(n), aria_label=text + ". Ask for a change", on=lambda: self._swap(d, o))

    def _swap(self, d, o):
        if ftp.ask("Ask to change %s?" % ftp.day_text(d["day"], True), "The children would be at %s that day. The other home answers yes or no." % self._where(not d["here"], o), "Ask"):
            ftp.do("home_swap", {"day": d["day"]}, "Asked")

    def _strip(self, days, o):
        side = o["side"]
        return h("div", "hm-strip", [h("span", "hm-day" + (" here" if x == side else ""), ("M", "T", "W", "T", "F", "S", "S")[i % 7]) for i, x in enumerate(days)],
                 role="img", aria_label="%d days at %s, %d at %s" % (len([x for x in days if x == side]), o["mine"], len([x for x in days if x != side]), o["theirs"]))

    def _pattern(self, o):
        side = o["side"]
        if o["pattern"] and not self.open:
            dom.fill(self.d["form"], h("div", "row wrap", dom.btn("Propose another rhythm", lambda: self._open(o), "btn btn-sm"), dom.btn("Rename our home", lambda: self._rename(o), "btn btn-sm"), h("span", "sp"),
                     dom.btn("End the link", self._end, "btn btn-sm btn-danger")))
            return
        start = dom.inp("date", ftp.ymd(ftp.add_days(ftp.week_start(ftp.jsdate()), 7)))
        time, place = dom.inp("time", o["time"] or "17:00"), dom.inp(value=o["place"], maxlength="80", placeholder="At school")
        box = h("div")

        def draw():
            days = self.days
            cells = [h("button", "hm-day" + (" here" if x == side else ""), ("M", "T", "W", "T", "F", "S", "S")[i % 7],
                       aria_label="Week %d, %s: %s" % (i // 7 + 1, ftp.DOW_LONG[(i + 1) % 7], o["mine"] if x == side else o["theirs"]), on=lambda i=i: flip(i)) for i, x in enumerate(days)]
            dom.fill(box, dom.chips([(k, n) for k, n, dd in RHYTHMS], self.rhythm, pick, "Rhythm"), h("div", "hm-strip", cells),
                     h("div", "row wrap", h("span", "hm-key here", o["mine"]), h("span", "hm-key", o["theirs"]), dom.btn("Start with the other home", turn, "btn btn-sm")))

        def pick(k):
            self.rhythm = k
            base = next(dd for kk, n, dd in RHYTHMS if kk == k)
            if base:
                self.days = [side if x == A else (B if side == A else A) for x in base]
            draw()

        def flip(i):
            self.rhythm = "own"
            self.days[i] = B if self.days[i] == A else A
            draw()

        def turn():
            self.days = [B if x == A else A for x in self.days]
            draw()

        def send():
            d = ftp.parse_ymd(dom.val(start))
            if d is None or d.getDay() != 1:
                state.toast("Pick a Monday to start on.", "error")
                return
            self.open = False
            for el in (start, time, place):
                el.blur()
            ftp.do("home_pattern", {"days": self.days, "start": dom.val(start), "time": dom.val(time), "place": dom.val(place)}, "Sent to the other home")
        pick(self.rhythm if self.rhythm != "own" else "week")
        dom.fill(self.d["form"], h("section", "neu hm-form", h("h2", "section-title", "Propose a rhythm"), h("p", "small muted", "Two weeks that repeat. Tap a day to change it. It counts once the other home agrees."), box,
                 h("div", "form-row", dom.field("From Monday", start), dom.field("Handover at", time)), dom.field("Where", place), h("div", "row wrap", dom.btn("Propose it", send, "btn btn-dark"), h("span", "sp"), dom.btn("End the link", self._end, "btn btn-sm btn-danger"))))

    def _open(self, o):
        self.open = True
        self._pattern(o)

    def _rename(self, o):
        from ...Dialogs.Prompt import Prompt
        v = ftp._sheet(Prompt(title="What may the other home call yours?", placeholder=o["mine"], ok="Save"))
        if v:
            ftp.run("home_label", {"label": v[:30]})

    def _end(self):
        if ftp.ask("End the link between the homes?", "The shared calendar and all shared lines are deleted on both sides, now. Your own board stays as it is.", "End it", True):
            ftp.do("home_end", None, "The link has ended")

    def _line(self, r, mine):
        when = ", ".join(t for t in (ftp.day_text(r["day"], True) if r["day"] else "", r["at"]) if t)
        return h("div", "hm-row", h("div", "sp", h("b", None, r["text"]), h("div", "small muted", when) if when else None),
                 dom.btn("Take back", lambda: ftp.run("home_unshare", {"id": r["id"]}), "btn btn-sm") if mine else None)

    def _lines(self, o):
        text, day, at = dom.inp(maxlength="140", placeholder="Swimming bag is with Leo", aria_label="A line for the other home"), dom.inp("date", aria_label="Day"), dom.inp("time", aria_label="Time")

        def send():
            if not dom.val(text):
                text.focus()
                return
            for el in (text, day, at):
                el.blur()
            ftp.do("home_share", {"text": dom.val(text), "day": dom.val(day), "at": dom.val(at)}, "The other home sees it now")
        return h("section", "neu hm-form", h("h2", "section-title", "What they see from us"), [self._line(r, True) for r in o["shared"]] or h("p", "small muted", "Nothing. Only what you write here crosses over."), text, h("div", "form-row", day, at), dom.btn("Share this line", send, "btn", "send"))

    def _received(self, o):
        return h("section", "neu hm-form", h("h2", "section-title", "From %s" % o["theirs"]), [self._line(r, False) for r in o["received"]] or h("p", "small muted", "Nothing shared yet."))
