from anvil import *

from ._anvil_designer import SitterGuestTemplate
from ... import dom, ftp, helplines
from ...dom import h
from ..Babysitter import emergency

TITLES = [("allergy", "Allergies and health"), ("routine", "Tonight"), ("phone", "Phone numbers"), ("rule", "House rules"), ("address", "Address and keys")]


class SitterGuest(SitterGuestTemplate):
    """What the babysitter opens (#sitter/<token>), no account. Everything comes from ftp_guest("sitter"), which sends
    only the ticked children and notes and stops at midnight. Checked again every few minutes, so a page left open
    goes blank when the evening or the link is over."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self.token = args[0] if args else ""
        self.timer = ftp.loose(None)
        self.add_event_handler("show", self._start)
        self.add_event_handler("hide", self._stop)
        self._load()

    def _start(self, **event_args):
        from anvil.js import window
        self.timer = window.setInterval(lambda *a: self._load(True), 180000)

    def _stop(self, **event_args):
        from anvil.js import window
        window.clearInterval(self.timer)

    def _load(self, quiet=False):
        try:
            p = ftp.loose(ftp.guest("sitter", {"token": self.token}, quiet))
        except ftp.ApiError as e:
            self._stop()
            dom.fill(self.d["body"], h("h1", "page-title", "This page has ended"), h("p", "hm-lead", str(e)))
            return
        except Exception:
            if quiet:
                return  # offline for a moment: what is on the screen stays readable
            raise
        until = ftp.jsdate(p["expires"])
        names = {k["id"]: k["name"] for k in p["kids"]}
        parts = []
        for kind, title in TITLES:
            rows = [r for r in p["lines"] if r["kind"] == kind]
            if rows:
                parts.append(h("section", "neu hm-form g-" + kind, h("h2", "section-title", title), [self._line(kind, r, names) for r in rows]))
        dom.fill(self.d["body"], h("h1", "page-title", "Everything for tonight"),
                 h("p", "hm-lead", "%s. This page ends at midnight%s." % (ftp.day_text(p["day"], True), "" if until.getHours() == 0 else " there (%s for you)" % ftp.fmt_time(until))),
                 h("div", "hm-faces", [h("span", None, dom.face(k, "lg"), h("b", None, k["name"])) for k in p["kids"]]) if p["kids"] else None,
                 h("p", "hm-note", p["note"]) if p["note"] else None, parts,
                 h("section", "neu hm-form", h("h2", "section-title", "In an emergency"), emergency(p["country"])) if p["country"] in helplines.LINES
                 else h("section", "neu hm-form", h("h2", "section-title", "In an emergency"), h("p", None, "Call your local emergency number first, then the parents.")))

    def _line(self, kind, r, names):
        who = names.get(r["member"], "")
        if kind == "phone":
            return h("a", "hm-sosrow plain", h("b", "sp", r["label"]), h("strong", None, r["value"]), href="tel:" + "".join(c for c in r["value"] if c in "+0123456789"))
        return h("div", "hm-row", h("b", "hm-at", r["at"]) if r["at"] else None, h("div", "sp", h("b", None, r["label"]), h("div", None, r["value"]) if r["value"] else None), h("span", "pill", who) if who else None)
