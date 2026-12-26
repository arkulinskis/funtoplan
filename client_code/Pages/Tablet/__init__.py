import json

from anvil import *
from anvil.js import window

from ._anvil_designer import TabletTemplate
from ... import dom, ftp, pictures, state
from ...dom import h

EVERY_MS = 30000


class Tablet(TabletTemplate):
    """The kitchen tablet (#tablet/<token>), signed out. The server sends only what the family ticked for a room that
    visitors stand in. One timer: the clock every 10 seconds, new data every 30, and the screen is only drawn again
    when something changed; once a night the page reloads itself. "Start on this device" locks the browser to this page
    (router._held) until somebody types the grown-ups' PIN, which the server checks."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self.token = args[0] if args else ""
        self.p = ftp.loose(None)
        self.sig = ""
        self.ticks = 0
        self.timer = ftp.loose(None)
        self.lock = ftp.loose(None)
        self.born = ftp.today_str()
        self.busy = False
        self.on = str(state.store_get("tablet") or "") == self.token
        self.add_event_handler("show", self._show)
        self.add_event_handler("hide", self._hide)
        if self.on:
            self._load(False)
        else:
            self._welcome()

    def _show(self, **event_args):
        if self.timer is None:
            self.timer = window.setInterval(self._beat, 10000)
        self._awake()

    def _hide(self, **event_args):
        if self.timer is not None:
            window.clearInterval(self.timer)
            self.timer = None

    def _awake(self):
        if not self.on or window.document.hidden:
            return
        wake = getattr(window.navigator, "wakeLock", None)
        if wake and (self.lock is None or self.lock.released):
            try:
                self.lock = wake.request("screen")
            except Exception:
                self.lock = None

    def _welcome(self):
        def go():
            state.store_set("tablet", self.token)
            self.on = True
            self._awake()
            self._load(False)
        dom.fill(self.d["body"], h("div", "neu hm-form hm-tstart", h("h1", "page-title", "Kitchen tablet"),
                 h("p", "hm-lead", "Start here and this device stays on the family's kitchen page. Only the grown-ups' PIN gets out."),
                 dom.btn("Start on this device", go, "btn btn-dark btn-lg", "play"),
                 h("p", "small muted", "The browser can't lock the whole tablet. On an iPad switch on Guided Access, on Android pin the screen. Keep it on its charger and set the screen to never sleep.")))

    def _beat(self, *args):
        if not self.on:
            return
        self.ticks += 1
        self._clock()
        self._awake()
        today = ftp.today_str()
        if today != self.born and ftp.jsdate().getHours() >= 3 and window.navigator.onLine:
            window.location.reload()
            return
        if self.ticks % (EVERY_MS // 10000) == 0:
            self._load(True)

    def _clock(self):
        node = self.d["body"].querySelector(".hm-tclock")
        if node:
            ftp.text(node, ftp.fmt_time(ftp.jsdate()))

    def _load(self, quiet):
        if self.busy:
            return
        self.busy = True
        try:
            p = ftp.loose(ftp.guest("tablet", {"token": self.token}, quiet))
        except ftp.ApiError as e:
            if e.code == "gone":
                self.on = False
                state.store_set("tablet", None)
                self.sig = ""
                dom.fill(self.d["body"], h("div", "neu hm-form hm-tstart", h("h1", "page-title", "This tablet was disconnected"), h("p", "hm-lead", str(e))))
            return
        except Exception:
            self.d["body"].classList.add("off")
            if not quiet and self.p is None:
                dom.fill(self.d["body"], h("p", "hm-lead", "No connection. Trying again on its own."))
            return
        finally:
            self.busy = False
        self.d["body"].classList.remove("off")
        now = p.pop("now", None)
        sig = json.dumps(p, sort_keys=True)
        if sig != self.sig and not self.d["body"].querySelector(".hm-sum"):  # never under somebody typing the PIN
            self.sig, self.p = sig, p
            self._draw(p)

    def _person(self, p, pid):
        return next((m for m in p["people"] if m["id"] == pid), None)

    def _draw(self, p):
        w = p["weather"]
        d = ftp.parse_ymd(p["day"])
        ticks = p["show"]["ticks"]
        top = h("header", "hm-ttop", h("div", None, h("div", "hm-tclock", ftp.fmt_time(ftp.jsdate())), h("div", "hm-tday", "%s %d %s" % (ftp.DOW_LONG[d.getDay()], d.getDate(), ftp.MON[d.getMonth()]))),
                h("div", "hm-tinfo", h("div", None, h("b", None, "%d° to %d°" % (w["min"], w["max"])), h("span", None, "%s, %d%% rain" % (w["place"], w.get("rain") or 0))) if w else None,
                  h("div", None, h("b", None, p["dinner"]["text"] or "Dinner"), h("span", None, "for dinner"), dom.face(self._person(p, p["dinner"]["who"]), "sm") if self._person(p, p["dinner"]["who"]) else None) if p["dinner"] else None))
        cols = []
        if p["show"]["events"]:
            cols.append(h("section", "hm-tcol", h("h2", "section-title", "Coming up"), [h("div", "hm-tnote ev", h("b", None, e["title"]), h("span", None, "%s, %s%s" % (ftp.day_text(e["day"]), e["at"], (", " + e["place"]) if e["place"] else ""))) for e in p["events"]]
                          or h("p", "hm-tnone", "Nothing planned.")))
        if p["show"]["leave"] and p["leave"]:
            cols.append(h("section", "hm-tcol", h("h2", "section-title", "Before we leave"), [self._item(p, r["pic"] or pictures.guess(r["label"], "🎒"), r["label"], self._person(p, r["member"]), r["done"], (lambda r=r: self._leave(r)) if ticks else None) for r in p["leave"]]))
        if p["show"]["jobs"]:
            jobs = []
            for j in p["jobs"]:
                m = self._person(p, j["who"])
                can = ticks and m and m["kid"]
                jobs.append(self._item(p, j["pic"] or pictures.guess(j["title"]), j["title"], m, j["status"] == "review", (lambda j=j: self._job(j)) if can else None))
            cols.append(h("section", "hm-tcol", h("h2", "section-title", "To do today"), jobs or h("p", "hm-tnone", "All done.")))
        if p["show"]["chat"] and p["chat"]:
            cols.append(h("section", "hm-tcol", h("h2", "section-title", "Said in the chat"), [h("div", "hm-tnote", h("b", None, c["text"])) for c in p["chat"]]))
        dom.fill(self.d["body"], top, h("div", "hm-tcols", cols), h("button", "hm-corner low", dom.ic("logout"), aria_label="Leave the kitchen page (PIN)", on=self._leave_page))

    def _item(self, p, pic, title, m, done, fn):
        kids = [h("span", "hm-pic", pic, aria_hidden="true"), h("span", "sp", h("b", None, title), h("small", None, m["name"]) if m and m["name"] else None), dom.face(m, "sm") if m else None, h("span", "hm-check", dom.ic("check") if done else None, aria_hidden="true")]
        if fn:
            return h("button", "hm-big" + (" on" if done else ""), kids, aria_pressed="true" if done else "false", on=fn)
        return h("div", "hm-big plain" + (" on" if done else ""), kids[:3])

    def _send(self, action, payload):
        try:
            ftp.guest(action, dict(payload, token=self.token), True)
        except ftp.ApiError as e:
            state.toast(str(e), "error")
        self._load(True)

    def _leave(self, r):
        self._send("tablet_tick", {"key": r["key"], "on": not r["done"]})

    def _job(self, j):
        self._send("tablet_done", {"id": j["id"], "undo": j["status"] == "review"})

    def _leave_page(self):
        pin = dom.inp("password", "", inputmode="numeric", autocomplete="off", maxlength="8", aria_label="The grown-ups' PIN")
        note = h("p", "small muted", "For grown-ups")
        sheet = h("div", "hm-sum", role="dialog", aria_modal="true", aria_label="The grown-ups' PIN")

        def out():
            try:
                good = ftp.guest("tablet_exit", {"token": self.token, "pin": dom.val(pin)})["right"]
            except ftp.ApiError as e:
                ftp.text(note, str(e))
                return
            if not good:
                pin.value = ""
                ftp.text(note, "That's not the PIN.")
                pin.focus()
                return
            state.store_set("tablet", None)
            if self.lock is not None:
                self.lock.release()
            from ... import router
            router.go(router.home_page())
        pin.addEventListener("keydown", lambda e: out() if str(e.key) == "Enter" else None)
        dom.fill(sheet, h("div", "neu hm-form", note, dom.field("PIN", pin), h("div", "row", dom.btn("Stay here", lambda: sheet.remove(), "btn"), dom.btn("Leave", out, "btn btn-dark"))))
        self.d["body"].appendChild(sheet)
        pin.focus()
