from anvil import *

from ._anvil_designer import GiftsGuestTemplate
from ... import dom, ftp, state
from ...dom import h


class GiftsGuest(GiftsGuestTemplate):
    """The gift list relatives open (#gifts/<token>), no account. Choosing a present marks it as taken for everyone
    else without saying by whom; the key to give it back stays on this phone only."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self.token = args[0] if args else ""
        self.picking = ftp.loose(None)
        self.claims: dict = dict(ftp.loose(state.store_get("gifts")) or {})
        self._load()

    def _load(self):
        try:
            p = ftp.loose(ftp.guest("gifts", {"token": self.token, "claims": [str(v) for v in self.claims.values()]}))
        except ftp.ApiError as e:
            dom.fill(self.d["body"], h("h1", "page-title", "This list has ended"), h("p", "hm-lead", str(e)))
            return
        self.p = p
        self._draw()

    def _draw(self):
        p = self.p
        free = len([g for g in p["gifts"] if not g["taken"]])
        dom.fill(self.d["body"], h("h1", "page-title", "Gift ideas for %s" % p["name"]),
                 h("p", "hm-lead", "The birthday is on %s. Choose one and it's marked as taken for the others. Nobody sees that it was you." % ftp.day_text(p["day"], True)),
                 h("div", "hm-gifts", [self._gift(g) for g in p["gifts"]]) if p["gifts"] else dom.empty("🎁", "The family hasn't written any ideas yet. Look again later."),
                 h("p", "small muted", "%s still free. To give one back, open this page on the same phone." % ftp.plural(free, "idea is", "ideas are")) if p["gifts"] else None)

    def _gift(self, g):
        shop = h("a", "btn btn-sm", "See it", href=g["link"], target="_blank", rel="noopener nofollow") if g["link"] else None
        if g["mine"]:
            foot = [h("b", "hm-mine", "You're giving this"), dom.btn("Give it back", lambda: self._release(g), "btn btn-sm")]
        elif g["taken"]:
            foot = [h("span", "muted b", "Taken")]
        elif self.picking == g["id"]:
            lab, box = dom.tick("Tell the family after the birthday, so they can thank me", False)
            name = dom.inp(maxlength="30", placeholder="Your first name", aria_label="Your first name")
            wrap = h("div", None, name)
            wrap.style.display = "none"
            box.addEventListener("change", lambda e: dom.show(wrap, box.checked))
            foot = [h("div", "hm-form", lab, wrap, h("div", "row", dom.btn("Yes, I'll give this", lambda: self._claim(g, box, name), "btn btn-dark btn-sm", "check"), dom.btn("Cancel", lambda: self._pick(None), "btn btn-sm")))]
        else:
            foot = [dom.btn("I'll give this", lambda: self._pick(g["id"]), "btn btn-dark btn-sm")]
        return h("article", "neu hm-gift" + (" taken" if g["taken"] and not g["mine"] else ""), h("div", "row", h("b", "sp", g["title"]), shop), foot)

    def _pick(self, gid):
        self.picking = gid
        self._draw()

    def _claim(self, g, box, name):
        tell = bool(box.checked)
        if tell and not dom.val(name):
            name.focus()
            return
        try:
            r = ftp.guest("gift_claim", {"token": self.token, "id": g["id"], "tell": tell, "name": dom.val(name) if tell else ""})
        except ftp.ApiError as e:
            state.toast(str(e), "error")
            self.picking = None
            self._load()
            return
        self.claims[g["id"]] = r["claim"]
        state.store_set("gifts", self.claims)
        self.picking = None
        state.toast("It's yours to give. The others see it's taken.")
        self._load()

    def _release(self, g):
        try:
            ftp.guest("gift_release", {"token": self.token, "id": g["id"], "claim": self.claims.get(g["id"], "")})
        except ftp.ApiError as e:
            state.toast(str(e), "error")
            return
        self.claims.pop(g["id"], None)
        state.store_set("gifts", self.claims)
        self._load()
