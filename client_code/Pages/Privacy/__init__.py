from anvil import *
from anvil.js import window

from ._anvil_designer import PrivacyTemplate
from ... import dom, ftp, helplines
from ...dom import h

KEEP = [(0, "Keep"), (30, "30 days"), (90, "3 months"), (180, "6 months"), (365, "A year")]
PHOTOS = [(7, "A week"), (30, "30 days"), (90, "3 months"), (365, "A year")]


class Privacy(PrivacyTemplate):
    """Child privacy (#privacy): per child seat, a count of what is really stored now (server: inventory), switches for
    health notes and for showing the child on the kitchen tablet, and buttons that delete for good. Then how long done
    cards, chat and letter photos stay. Deleting happens on the next visit of anybody in the family, not at night."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self.ver = ftp.loose(None)
        ftp.follow(self)
        self.refresh()

    def refresh(self):
        s = ftp.loose(ftp.st())
        if self.ver == s["version"] or dom.typing(self.d["keep"]):
            return
        self.ver = s["version"]
        wait = ftp.not_ready()
        if wait:
            dom.fill(self.d["kids"], wait)
            return
        try:
            inv = ftp.api("inventory")
        except ftp.ApiError as e:
            ftp.handle_error(e)
            return
        owner = ftp.is_owner()
        cards = [self._kid(k, owner) for k in inv["kids"]]
        dom.fill(self.d["kids"], h("p", "hm-lead", "Children never have an account here. A kid seat is a first name, an emoji and a colour."),
                 h("div", "hm-two", cards) if cards else dom.empty("🧒", "There is no kid seat on this board, so nothing is stored about a child."))
        self._times(owner)

    def _kid(self, k, owner):
        facts = [("Open jobs", k["open"]), ("Finished jobs", k["done"]), ("Brownie points", k["points"]), ("Allergy and health notes", k["allergy"]),
                 ("Door list and routine lines", k["lists"]), ("Photos of letters you can see", k["photos"])]

        def rule(name, on):
            if ftp.run("privacy_save", {"kid": k["id"], name: on}) is not None:
                self.ver = None
                self.refresh()
        off = None if owner else h("p", "small muted", "Only the person who made the board can change the switches.")
        return h("section", "neu hm-form", h("div", "row", dom.face(ftp.member(k["id"]) or k, "lg"), h("h2", "section-title", k["name"])),
                 h("dl", "hm-facts", [[h("dt", None, a), h("dd", None, str(b))] for a, b in facts]),
                 dom.toggle("Health notes", "Off deletes allergies noted for this child", k["rules"]["care"], lambda v: self._sure_care(k, v, rule)) if owner else None,
                 dom.toggle("On the kitchen tablet", "Jobs and door list in a room visitors see", k["rules"]["tablet"], lambda v: rule("tablet", v)) if owner else None, off,
                 h("div", "row wrap", dom.btn("Delete lists and notes", lambda: self._erase(k, "care", "the door list, routine and health notes"), "btn btn-sm"),
                   dom.btn("Delete photos", lambda: self._erase(k, "photos", "the photos of letters you can see"), "btn btn-sm"),
                   dom.btn("Delete finished jobs", lambda: self._erase(k, "done", "all finished jobs (points and stars stay)"), "btn btn-sm") if owner else None))

    def _sure_care(self, k, v, rule):
        if v or not k["allergy"] or ftp.ask("Switch health notes off?", "The allergy notes for %s are deleted for good. The babysitter page won't show them either." % k["name"], "Delete them", True):
            rule("care", v)

    def _erase(self, k, what, words):
        if ftp.ask("Delete for good?", "This deletes %s of %s. It can't be brought back." % (words, k["name"]), "Delete", True):
            r = ftp.run("erase", {"member": k["id"], "what": what})
            if r is not None:
                from ... import state
                state.toast("Deleted: %d" % r.get("erased", 0))

    def _times(self, owner):
        x = ftp.x()
        keep = x["keep"]

        def row(title, sub, name, opts):
            def pick(v):
                self._pick(name, v, dict(opts)[v])
            if not owner:
                return h("div", "hm-row", h("div", "sp", h("b", None, title), h("div", "small muted", sub)), h("b", None, dict(opts)[keep[name]]))
            return h("div", "hm-set", h("b", None, title), h("div", "small muted", sub), dom.chips(opts, keep[name], pick, title))
        parts = [row("Finished cards", "Done jobs, past events and their comments", "cards", KEEP), row("Family chat", "Messages older than this go", "chat", KEEP),
                 row("Photos of letters", "Counted from the day you kept them", "photos", PHOTOS)]
        if owner:
            parts.append(h("div", "hm-set", h("b", None, "Who sees a kept photo"), dom.chips([("me", "Only who added it"), ("grownups", "All grown-ups here")], x["photos_who"],
                         lambda v: self._save({"photos_who": v}), "Who sees a kept photo")))
            country = dom.select([("", "Not set")] + [(c, helplines.LINES[c][0]) for c in helplines.ORDER], x["country"] if x["country"] in helplines.LINES else "")
            country.addEventListener("change", lambda e: (country.blur(), self._save({"country": dom.val(country)})))
            zone = ftp.zone_name()
            parts.append(h("div", "form-row", dom.field("Country, for emergency numbers", country),
                         h("div", "field", h("span", "label", "Time zone"), h("div", "row wrap", h("b", None, x["tz"] or "Not set"),
                           dom.btn("Use " + zone, lambda: self._save({"tz": zone}), "btn btn-sm") if zone and zone != x["tz"] else None))))
        dom.fill(self.d["keep"], h("h2", "section-title", "How long things stay"), h("div", "neu hm-form", parts,
                 h("p", "small muted", "Old things are really deleted the next time somebody in the family opens the board. Boards that were here before this page keep everything until you choose a time.")))

    def _pick(self, name, v, label):
        old = ftp.x()["keep"][name]
        if v and (not old or v < old) and not ftp.ask("Delete older things?", "Everything older than “%s” is deleted for good, today and from now on. Points and stars stay." % label.lower(), "Yes, delete", True):
            return
        self._save({"keep": {name: v}})

    def _save(self, p):
        if ftp.do("privacy_save", p, "Saved") is not None:
            self.ver = None
            self.refresh()
            window.scrollBy(0, 0)
