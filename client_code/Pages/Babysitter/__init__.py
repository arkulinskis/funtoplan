from anvil import *

from ._anvil_designer import BabysitterTemplate
from ... import dom, ftp, helplines, state
from ...dom import h

PARTS = [("routine", "Tonight's routine", "Bath, story, lights out"), ("allergy", "Allergies and health", "Peanuts: the pen is in the hall"), ("phone", "Phone numbers", "Grandma"),
         ("rule", "House rules", "Screens off at seven"), ("address", "Address and keys", "12 Maple Street, code at the door")]


class Babysitter(BabysitterTemplate):
    """The babysitter link (#babysitter): the notes a sitter needs (kept for next time), then "make tonight's link":
    which children, which notes, one line for tonight. The link opens without an account, stops at midnight in the
    family's time zone (the server checks) and can be ended at once. The sitter sees nothing else of the board."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self.kids = [m["id"] for m in ftp.kids()]
        self.parts = [k for k, a, b in PARTS]
        self.day = ftp.today_str()
        self.note = ""
        self.adding = ""
        ftp.follow(self)
        self.refresh()

    def refresh(self):
        if any(dom.typing(self.d[k]) for k in ("make", "notes")):
            return
        wait = ftp.not_ready()
        if wait:
            dom.fill(self.d["links"], wait)
            return
        x = ftp.x()
        links = [k for k in x["links"] if k["kind"] == "sitter"]
        dom.fill(self.d["links"], [self._link(k) for k in links])
        self._make(x)
        self._notes(x)

    def _link(self, k):
        url = ftp.link_url("sitter", k["token"])
        day = k["config"].get("day") or ""
        return h("div", "neu hm-form hm-live", h("div", "row", h("span", "hm-pic s", "🌙", aria_hidden="true"), h("div", "sp", h("b", None, "Open until midnight, " + ftp.day_text(day, True)),
                 h("div", "small muted", "Opened " + ftp.ago(k["last_open"]) if k["last_open"] else "Not opened yet"))), h("div", "hm-url", url),
                 h("div", "row wrap", dom.btn("Share", lambda: ftp.share_url(url, "For tonight", "Everything for tonight. The page ends at midnight."), "btn btn-dark btn-sm", "share"),
                   dom.btn("Copy", lambda: ftp.copy_text(url), "btn btn-sm", "copy"), h("a", "btn btn-sm", "See it", href=url, target="_blank", rel="noopener"),
                   dom.btn("End it now", lambda: ftp.do("link_end", {"id": k["id"]}, "The link has ended"), "btn btn-sm btn-danger")))

    def _make(self, x):
        kids = ftp.kids()
        count = {k: len([r for r in x["lines"] if r["kind"] == k]) for k, a, b in PARTS}
        have = [(k, "%s (%d)" % (a, count[k])) for k, a, b in PARTS if count[k]]
        day = dom.inp("date", self.day, min=ftp.today_str())
        note = dom.inp("textarea", self.note, rows="2", maxlength="500", placeholder="Back at eleven. Pizza is in the freezer.")

        def keep():
            self.day, self.note = dom.val(day), dom.val(note)

        def flip(name, k):
            keep()
            now = getattr(self, name)
            setattr(self, name, [v for v in now if v != k] if k in now else now + [k])
            self.refresh()

        def make():
            keep()
            r = ftp.run("sitter_link", {"day": self.day, "kids": self.kids, "parts": [k for k, a in have if k in self.parts], "note": self.note})
            if r:
                self.note = ""
                self.d["links"].scrollIntoView({"block": "center"})
        dom.fill(self.d["make"], h("div", "neu hm-form", h("h2", "section-title", "Make the link for an evening"),
                 h("div", "field", h("span", "label", "Which children"), dom.chips([(m["id"], m["avatar"] + " " + m["name"]) for m in kids], self.kids, lambda k: flip("kids", k), "Children", many=True)) if kids else None,
                 h("div", "field", h("span", "label", "What the sitter sees"), dom.chips(have, self.parts, lambda k: flip("parts", k), "What the sitter sees", many=True)) if have
                 else h("p", "small muted", "Write a few notes below first: they are kept for next time."),
                 h("div", "form-row", dom.field("Evening", day), dom.field("A line for that evening", note)), dom.btn("Make the link", make, "btn btn-dark", "link"),
                 h("p", "small muted", "Anyone with the link can open it until midnight, so send it to the sitter only.")))

    def _notes(self, x):
        blocks = []
        for kind, title, example in PARTS:
            rows = []
            for r in [q for q in x["lines"] if q["kind"] == kind]:
                m = ftp.member(r["member"])
                rows.append(h("div", "hm-row", h("b", "hm-at", r["at"]) if r["at"] else None, h("div", "sp", h("b", None, r["label"]), h("div", "small muted", ", ".join(t for t in (m["name"] if m else "", r["value"]) if t))),
                              h("button", "icon-btn", dom.ic("trash"), aria_label="Delete " + r["label"], on=lambda r=r: ftp.run("line_delete", {"id": r["id"]}))))
            blocks.append(h("section", "neu hm-form", h("h2", "section-title", title), rows, self._add(kind, example) if self.adding == kind else dom.btn("Add", lambda kind=kind: self._open(kind), "btn btn-sm", "plus")))
        country = x["country"]
        blocks.append(h("section", "neu hm-form", h("h2", "section-title", "Emergency numbers"), emergency(country) if country in helplines.LINES
                        else h("p", "small muted", "Choose your country in Child privacy and the page shows the right numbers with their official source."), h("a", "btn btn-sm", "Choose the country", href="#privacy")))
        dom.fill(self.d["notes"], h("h2", "section-title", "Notes for sitters"), h("div", "hm-two", blocks))

    def _open(self, kind):
        self.adding = kind
        self._notes(ftp.x())
        dom.focus_first(self.d["notes"].querySelector(".hm-addform"))

    def _add(self, kind, example):
        label = dom.inp(maxlength="80", placeholder=example)
        value = dom.inp("tel" if kind == "phone" else "text", maxlength="300")
        who = dom.select([("", "All children")] + [(m["id"], m["name"]) for m in ftp.kids()])
        at = dom.inp("time")

        def save():
            if not dom.val(label):
                label.focus()
                return
            if kind == "phone" and not dom.val(value):
                state.toast("The number is missing.", "error")
                value.focus()
                return
            label.blur()
            if ftp.run("line_save", {"kind": kind, "label": dom.val(label), "value": dom.val(value), "member": dom.val(who) or None, "at": dom.val(at)}) is not None:
                self.adding = ""
                self.refresh()
        return h("div", "hm-addform", dom.field({"phone": "Who", "address": "Address or key"}.get(kind, "What"), label), dom.field("Number" if kind == "phone" else "More (optional)", value),
                 dom.field("Time", at) if kind == "routine" else None, dom.field("For", who) if kind in ("routine", "allergy") and ftp.kids() else None,
                 h("div", "row", dom.btn("Save", save, "btn btn-dark btn-sm", "check"), dom.btn("Cancel", self._close, "btn btn-sm")))

    def _close(self):
        self.adding = ""
        self._notes(ftp.x())


def emergency(country):
    """The official numbers as big call links, with where they were read."""
    name, lines, sources = helplines.LINES[country]
    return h("div", "hm-sos", [h("a", "hm-sosrow", h("span", "sp", h("b", None, what), h("small", None, more) if more else None), h("strong", None, number), href="tel:" + number.replace(" ", "").replace("-", ""))
                               for what, number, more in lines],
             h("p", "small muted", "%s, checked %s: " % (name, helplines.CHECKED), [[" " if i else None, h("a", None, s, href=u, target="_blank", rel="noopener")] for i, (s, u) in enumerate(sources)]))
