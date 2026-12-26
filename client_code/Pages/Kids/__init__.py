from anvil import *
from anvil.js import window

from ._anvil_designer import KidsTemplate
from ... import dom, ftp, pictures, state
from ...dom import h

OOPS_MS = 5000


class Kids(KidsTemplate):
    """The young child's view (#kids, #kids/<seat id>): one picture at a time and one big done button, no reading needed.
    Done waits five seconds with a big way back before anything is saved. Stars are the jobs this child has ever
    finished, so a day off never takes one away. While it is open the device stays here (router._held), also after
    Back or a reload; a grown-up leaves by holding the corner for three seconds and answering a small sum."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self.kid: dict = ftp.loose(ftp.member(args[0]) if args else None)
        self.wait = ftp.loose(None)
        self.hold = ftp.loose(None)
        self.at = 0
        self.sig = ftp.loose(None)
        if self.kid is None or not ftp.is_kid(self.kid) or not self.kid["active"]:
            self.kid = ftp.loose(None)
            state.store_set("kids", None)
            ftp.loose(window.document.body).classList.remove("hm-full")
        else:
            state.store_set("kids", self.kid["id"])  # also when the page is opened by its address
        ftp.follow(self)
        self.add_event_handler("hide", self._stop)
        self.refresh()

    def _stop(self, **event_args):
        if self.wait is not None:
            window.clearTimeout(self.wait)
            self.wait = None

    def refresh(self):
        if self.kid is None:
            self._choose()
            return
        if self.wait is not None or self.d["body"].querySelector(".hm-sum"):
            return
        self.kid = ftp.loose(ftp.member(self.kid["id"]))
        todo = self._todo()
        stars = self._stars()
        sig = str([(t["id"], t["title"], t["pic"]) for t in todo]) + str(stars)
        if sig != self.sig:
            self.sig = sig
            self._draw(todo, stars)

    # ---- which child (for the grown-up)
    def _choose(self):
        kids = ftp.kids()
        dom.fill(self.d["body"], h("div", "hm-page", h("a", "btn btn-sm hm-back", "Back to Today", href="#home"), h("h1", "page-title", "Kids' view"),
                 h("p", "hm-lead", "Pick a child, hand over the phone or tablet. They see one picture at a time and one big button. To get out again, hold the corner for three seconds and solve a small sum."),
                 h("div", "hm-kidpick", [h("button", "neu", dom.face(k, "xl"), h("b", None, k["name"]), on=lambda k=k: self._open(k)) for k in kids])
                 if kids else h("div", None, dom.empty("🧒", "There is no kid seat on this board yet."), dom.btn("Add a kid", self._add_kid, "btn btn-dark", "plus"))))

    def _add_kid(self):
        ftp.open_kid_seat()
        self.refresh()

    def _open(self, k):
        from ... import router
        state.store_set("kids", k["id"])
        router.go("kids", k["id"])

    # ---- what is there to do
    def _todo(self):
        s, today, out = ftp.loose(ftp.st()), ftp.today_str(), []
        for r in ftp.x().get("leave") or []:
            if r["member"] == self.kid["id"] and not r["done"]:
                out.append({"id": r["key"], "leave": True, "title": r["label"], "pic": r["pic"] or pictures.guess(r["label"], "🎒"), "pts": 0})
        for it in ftp.sort_open([i for i in s["items"] if i["kind"] == "task" and i["status"] in ("todo", "doing") and i.get("assignee") == self.kid["id"]]):
            if not it.get("due_date") or it["due_date"][:10] <= today:
                out.append({"id": it["id"], "leave": False, "title": it["title"], "pic": it.get("picture") or pictures.guess(it["title"]), "pts": it["points"]})
        return out

    def _stars(self):
        n = len([i for i in ftp.loose(ftp.st())["items"] if i["kind"] == "task" and i.get("completed_by") == self.kid["id"] and i["status"] in ("done", "review")])
        return n + int((ftp.x().get("counts") or {}).get(self.kid["id"], 0) or 0)

    def _draw(self, todo, stars):
        corner = h("button", "hm-corner", dom.ic("logout"), aria_label="For grown-ups: hold for three seconds to leave")
        for name in ("pointerdown", "keydown"):
            corner.addEventListener(name, self._down)
        for name in ("pointerup", "pointerleave", "pointercancel", "keyup", "blur"):
            corner.addEventListener(name, self._up)
        top = h("header", "hm-ktop", dom.face(self.kid, "lg"), h("div", "hm-stars", h("span", None, "⭐", aria_hidden="true"), h("b", None, str(stars)), role="img", aria_label="%d stars" % stars), corner)
        if not todo:
            dom.fill(self.d["body"], top, h("div", "hm-kmain done", h("div", "hm-kpic", "🎉", role="img", aria_label="All done"), h("div", "hm-kconf", ["⭐"] * min(stars, 24), aria_hidden="true")))
            return
        self.at = self.at % len(todo)
        t = todo[self.at]
        many = len(todo) > 1
        dom.fill(self.d["body"], top, h("div", "hm-kmain",
                 h("div", "hm-krow", h("button", "hm-karrow", "◀", aria_label="The one before", on=lambda: self._turn(-1)) if many else None,
                   h("button", "hm-kpic", t["pic"], aria_label="%s. Say it out loud" % t["title"], on=lambda: self._say(t["title"])),
                   h("button", "hm-karrow", "▶", aria_label="The next one", on=lambda: self._turn(1)) if many else None),
                 h("div", "hm-ktitle", t["title"]),
                 h("div", "hm-dots", [h("i", "on" if i == self.at else None) for i in range(len(todo))], aria_hidden="true") if many else None,
                 h("button", "hm-kdone", dom.ic("check"), aria_label="Done: " + t["title"], on=lambda: self._done(t))))

    def _turn(self, n):
        self.at += n
        self.sig = None
        self.refresh()

    def _say(self, text):
        """Only voices that live on this device: the title never goes to an online voice."""
        synth = getattr(window, "speechSynthesis", None)
        if not synth:
            return
        voices = [v for v in list(synth.getVoices()) if v.localService]
        lang = str(window.navigator.language or "en")[:2]
        voice = next((v for v in voices if str(v.lang).startswith(lang)), voices[0] if voices else None)
        if voice:
            u = window.SpeechSynthesisUtterance(text)
            u.voice, u.rate = voice, 0.9
            synth.cancel()
            synth.speak(u)

    # ---- done, with a way back
    def _done(self, t):
        box = h("div", "hm-kmain yes", h("div", "hm-kpic", "🌟", role="img", aria_label="Well done"), h("div", "hm-kwait", h("i")),
                h("button", "hm-koops", "↩", aria_label="Oops, not done yet", on=self._oops))
        old = self.d["body"].querySelector(".hm-kmain")
        old.replaceWith(box)
        getattr(box.querySelector("button"), "focus")()
        self.wait = window.setTimeout(lambda *a: self._save(t), OOPS_MS)

    def _oops(self):
        self._stop()
        self.sig = None
        self.refresh()

    def _save(self, t):
        self.wait = None
        self.sig = None
        self.at = 0
        try:
            if t["leave"]:
                ftp.run("leave_tick", {"key": t["id"], "on": True})
            else:
                ftp.run("complete", {"id": t["id"], "for_member": self.kid["id"]})
        finally:
            self.refresh()

    # ---- the way out
    def _down(self, event):
        if str(event.type) == "keydown" and str(event.key) not in ("Enter", " "):
            return
        if self.hold is None:
            event.currentTarget.classList.add("held")
            self.hold = window.setTimeout(self._sum, 3000)

    def _up(self, event):
        event.currentTarget.classList.remove("held")
        if self.hold is not None:
            window.clearTimeout(self.hold)
            self.hold = None

    def _sum(self, *args):
        self.hold = None
        a, b = 6 + int(window.Math.random() * 4), 6 + int(window.Math.random() * 4)
        box = dom.inp("number", "", inputmode="numeric", aria_label="%d times %d" % (a, b))
        note = h("p", "small muted", "For grown-ups")
        sheet = h("div", "hm-sum", role="dialog", aria_modal="true", aria_label="For grown-ups")

        def leave():
            if dom.val(box) == str(a * b):
                from ... import router
                state.store_set("kids", None)
                router.go("home")
            else:
                box.value = ""
                ftp.text(note, "Not quite")
                box.focus()
        box.addEventListener("keydown", lambda e: leave() if str(e.key) == "Enter" else None)
        dom.fill(sheet, h("div", "neu hm-form", note, h("b", "hm-kq", "%d × %d = ?" % (a, b)), box, h("div", "row", dom.btn("Stay here", lambda: sheet.remove(), "btn"), dom.btn("Leave", leave, "btn btn-dark"))))
        self.d["body"].appendChild(sheet)
        box.focus()
