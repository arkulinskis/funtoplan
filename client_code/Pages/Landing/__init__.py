import json

from anvil import *
from anvil.js import report_exceptions, window

from ._anvil_designer import LandingTemplate
from ... import dom, ftp, lifetime, state

# the example family on the 3D door (made up)
PEOPLE = [{"id": "a", "name": "Alex", "avatar": "🦊", "color": "#f07c2a"}, {"id": "s", "name": "Sam", "avatar": "🐻", "color": "#3a7be0"}, {"id": "l", "name": "Leo", "avatar": "🦖", "color": "#2fa36b"}]
NOTES = [{"id": "1", "title": "Take out the recycling", "kind": "task", "who": "", "pts": 10}, {"id": "2", "title": "Swimming bag", "kind": "task", "who": "l", "pts": 5},
         {"id": "3", "title": "Pick up at school", "kind": "task", "who": "s", "pts": 5}, {"id": "4", "title": "Dentist", "kind": "event", "who": "a", "at": "16:00"},
         {"id": "5", "title": "Water the plants", "kind": "task", "who": "", "pts": 15}, {"id": "6", "title": "Cook soup", "kind": "task", "who": "a", "pts": 10}]

# The app's video on the Addanapp YouTube channel (APP_MAKER/youtube/manifest.json), shown in the Watch section.
YT_VIDEO = "qWP3bxxPTWE"
# The step-by-step how-to video (APP_MAKER/youtube/watch_both.py), the second frame in the Watch section.
YT_HOWTO = "1pzPE9DrlPw"


class Landing(LandingTemplate):
    """What visitors see first (#landing): what the app is and how it works, before they log in or sign up.
    Opened from an invite link (#join=ABC123), it says so and the buttons read "Join your family"."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        invited = bool(ftp.S["pending_join"])
        self.invited_note.visible = invited
        signed_in = bool(state.me())
        self.nav_login.visible = not signed_in
        self.nav_open.visible = signed_in
        if invited:
            for node in (self.dom_nodes["cta_main"], self.dom_nodes["cta_final"]):
                node.firstChild.textContent = "Join your family "
            self.dom_nodes["final_h"].textContent = "Your family is waiting."
            self.dom_nodes["final_p"].textContent = "Create an account or log in, pick an avatar, and you're on the board."
        self.door = ftp.loose(None)
        self.notes: list = [dict(n, done=False) for n in NOTES]
        self.dom_nodes["faq_price"].addEventListener("toggle", report_exceptions(self._price))
        self.add_event_handler("show", self._mount)
        self.add_event_handler("hide", self._unmount)
        self._buttons()
        self.dom_nodes["yt_cover"].addEventListener("click", self._play)
        self.dom_nodes["yt_cover_howto"].addEventListener("click", self._play_howto)

    # ---- the fridge door a guest can play with; the buttons under it do the same without dragging
    def _mount(self, **event_args):
        make = getattr(window, "FTPDoor", None)
        if make and self.door is None:
            data = json.dumps({"demo": True, "jar": 0.3, "people": PEOPLE, "notes": self.notes})
            self.door = make.mount(self.dom_nodes["door"], data, {"give": report_exceptions(self._given), "tick": report_exceptions(self._ticked), "hint": report_exceptions(self._hinted)})

    def _unmount(self, **event_args):
        if self.door is not None:
            self.door.dispose()
            self.door = None

    def _note(self, nid):
        return next(n for n in self.notes if n["id"] == str(nid))

    def _say(self, text):
        ftp.text(self.dom_nodes["hint"], text)

    def _given(self, nid, pid):
        n = self._note(nid)
        n["who"] = str(pid or "")
        who = next((p["name"] for p in PEOPLE if p["id"] == n["who"]), "")
        self._say("%s has “%s”. Tap the note to tick it off." % (who, n["title"]) if who else "“%s” is open for anyone." % n["title"])
        self._buttons()

    def _ticked(self, nid):
        n = self._note(nid)
        n["done"] = True
        who = next((p["name"] for p in PEOPLE if p["id"] == n["who"]), "Somebody")
        left = len([x for x in self.notes if not x["done"] and x["kind"] == "task"])
        self._say("Done! %d brownie points for %s." % (n["pts"], who) if left else "Everything is done. That's the feeling.")
        self._buttons()

    def _hinted(self, nid):
        self._say("Nobody has “%s” yet. Stick it on somebody first." % self._note(nid)["title"])

    def _buttons(self):
        box = self.dom_nodes["try_buttons"]
        free = next((n for n in self.notes if n["kind"] == "task" and not n["who"] and not n["done"]), None)
        todo = next((n for n in self.notes if n["kind"] == "task" and n["who"] and not n["done"]), None)
        out = []
        if free:
            out.append(dom.btn("Give “%s” to Leo" % free["title"], lambda: self.door.give(free["id"], "l") if self.door is not None else self._given(free["id"], "l"), "btn btn-sm"))
        if todo:
            out.append(dom.btn("Tick off “%s”" % todo["title"], lambda: self.door.tick(todo["id"]) if self.door is not None else self._ticked(todo["id"]), "btn btn-sm", "check"))
        if not out:
            out.append(dom.btn("Hang them up again", self._reset, "btn btn-sm"))
        dom.fill(box, out)

    def _reset(self):
        self.notes = [dict(n, done=False) for n in NOTES]
        if self.door is not None:
            self.door.update(json.dumps({"demo": True, "jar": 0.3, "people": PEOPLE, "notes": self.notes}))
        self._say("Pull a note off the door and stick it on somebody.")
        self._buttons()

    def _price(self, event):
        if lifetime.gate_on():
            ftp.text(self.dom_nodes["price_text"], "The board, the week, chat, kid seats, the letter reader, the babysitter page, two homes and all privacy settings are free. "
                     "Kitchen tablets and the gift list for relatives are $%s once for the whole family. No subscription." % lifetime.status().get("price"))
        else:
            ftp.text(self.dom_nodes["price_text"], "Nothing. Everything is free right now.")

    def _play(self, event):
        self.dom_nodes["yt_frame"].innerHTML = (
            '<iframe src="https://www.youtube-nocookie.com/embed/' + YT_VIDEO + '?autoplay=1&rel=0&playsinline=1" '
            'title="Fun To Plan video" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" '
            'allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>')

    def _play_howto(self, event):
        self.dom_nodes["yt_frame_howto"].innerHTML = (
            '<iframe src="https://www.youtube-nocookie.com/embed/' + YT_HOWTO + '?autoplay=1&rel=0&playsinline=1" '
            'title="Fun To Plan how-to video" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" '
            'allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>')
    @handle("theme_button", "click")
    def theme_button_click(self, **event_args):
        ftp.toggle_theme()
