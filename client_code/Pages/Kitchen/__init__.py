from anvil import *

from ._anvil_designer import KitchenTemplate
from ... import auth, dom, ftp, lifetime, state
from ...dom import h

FLAGS = [("events", "Events today and the next two days", ""), ("jobs", "Today's jobs", "Hide a single card in the card itself"), ("leave", "Door list", ""), ("dinner", "Dinner", ""), ("weather", "Weather", "For the town you type below"),
         ("ticks", "Children can tick things off", "Ticked jobs wait for a grown-up's look"), ("names", "First names", "Off: only emojis, better when visitors come by"),
         ("places", "Places of events", ""), ("chat", "The last chat messages", "Off unless you want visitors to read them")]


class Kitchen(KitchenTemplate):
    """Setting up the kitchen tablet (#kitchen): what a visitor in the kitchen may read, the town for the weather, the
    grown-ups' PIN, and the tablets that are connected (each has its own link that can be ended here)."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        ftp.follow(self)
        self.refresh()

    def refresh(self):
        if dom.typing(self.d["body"]):
            return
        wait = ftp.not_ready()
        if wait:
            dom.fill(self.d["body"], wait)
            return
        x, t = ftp.x(), ftp.x()["tablet"]
        links = [k for k in x["links"] if k["kind"] == "tablet"]
        locked = lifetime.gate_on() and not x["unlocked"]
        name = dom.inp(maxlength="30", placeholder="Kitchen", aria_label="Name of the tablet")
        pin = dom.inp("password", "", inputmode="numeric", autocomplete="new-password", maxlength="8", placeholder="New PIN" if t["pin"] else "4 to 8 digits")
        town = dom.inp(value=(x["town"] or "").split(",")[0], maxlength="80", placeholder="Your town")

        def save_pin():
            if ftp.do("tablet_save", {"pin": dom.val(pin)}, "PIN saved") is not None:
                pin.blur()
                pin.value = ""
                self.refresh()

        def save_town():
            if ftp.do("town", {"town": dom.val(town)}, "Saved") is not None:
                town.blur()
                self.refresh()

        def connect():
            name.blur()
            r = ftp.run("tablet_link", {"name": dom.val(name)})
            if r:
                state.toast("Now open the link on the tablet")
        dom.fill(self.d["body"], h("div", "hm-two",
                 h("section", "neu hm-form", h("h2", "section-title", "1. What may stand on it"), h("p", "small muted", "Think of a visitor at the kitchen table. Notes, comments and points never show."),
                   [dom.toggle(title, sub, t[k], lambda v, k=k: ftp.run("tablet_save", {k: v})) for k, title, sub in FLAGS]),
                 h("div", "hm-stack",
                   h("section", "neu hm-form", h("h2", "section-title", "2. The way out"), h("p", "small muted", "A PIN is set. Type a new one to change it." if t["pin"] else "Only this PIN leaves the kitchen page, so children can't."),
                     h("div", "hm-addrow", pin, dom.btn("Save PIN", save_pin, "btn"))),
                   h("section", "neu hm-form", h("h2", "section-title", "3. Weather"), h("p", "small muted", "Showing %s. Forecast by Open-Meteo; only the town's position is sent, never your address." % x["town"] if x["town"] else "Type a town. Your location is never asked for."),
                     h("div", "hm-addrow", town, dom.btn("Save town", save_town, "btn"))),
                   h("section", "neu hm-form", h("h2", "section-title", "4. Connect a tablet"),
                     h("p", None, "Kitchen tablet mode is part of the one-time family unlock. The board itself stays free.") if locked else None,
                     [self._tablet(k) for k in links], h("div", "hm-addrow", name, dom.btn("See the family unlock" if locked else "Make a link", connect, "btn btn-dark", "link")) if len(links) < 3 else None))))

    def _tablet(self, k):
        url = ftp.link_url("tablet", k["token"])

        def here():
            if ftp.ask("Use this device?", "You are signed out here first, so nobody in the kitchen can reach the board. The page then stays until the PIN is typed.", "Sign out and start"):
                from ... import router
                auth.sign_out()
                state.store_set("tablet", k["token"])
                router.go("tablet", k["token"])
        return h("div", "hm-live", h("div", "row", h("b", "sp", k["config"].get("name") or "Kitchen"), h("span", "small muted", "Seen " + ftp.ago(k["last_open"]) if k["last_open"] else "Not opened yet")), h("div", "hm-url", url),
                 h("div", "row wrap", dom.btn("Copy", lambda: ftp.copy_text(url), "btn btn-sm", "copy"), dom.btn("Share", lambda: ftp.share_url(url, "Kitchen tablet", "Open this on the kitchen tablet"), "btn btn-sm", "share"), dom.btn("Use this device", here, "btn btn-sm"),
                   dom.btn("Disconnect", lambda: ftp.do("link_end", {"id": k["id"]}, "Disconnected"), "btn btn-sm btn-danger")))
