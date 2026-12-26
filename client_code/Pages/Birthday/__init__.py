from anvil import *

from ._anvil_designer import BirthdayTemplate
from ... import dom, ftp, state
from ...dom import h

COMING = [("", "Not yet"), ("yes", "Coming"), ("no", "Can't")]


class Birthday(BirthdayTemplate):
    """Birthdays (#birthday, #birthday/<id>): a guest list with first names only, gift ideas, and a link for relatives
    where they choose a present without an account. The family sees that something is taken, never by whom until the day
    is over (and then only from givers who said yes to a thank-you). The birthday person's own login sees none of it."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.d = ftp.loose(self.dom_nodes)
        self.id = args[0] if args else None
        self.edit = False
        ftp.follow(self)
        self.refresh()

    def _go(self, pid):
        from ... import router
        self.id, self.edit = pid, False
        router.replace("birthday", pid)
        self.refresh()

    def refresh(self):
        if dom.typing(self.d["body"]) or dom.typing(self.d["form"]):
            return
        wait = ftp.not_ready()
        if wait:
            dom.fill(self.d["body"], wait)
            return
        parties = ftp.x()["parties"]
        p = next((q for q in parties if q["id"] == self.id), None)
        if p:
            self._party(p)
            return
        today = ftp.today_str()
        cards = [h("button", "neu hm-party" + (" over" if q["day"] < today else ""), h("span", "hm-pic", "🎂", aria_hidden="true"), h("span", "sp", h("b", None, q["name"]),
                   h("small", None, "%s, %s, %d of %d gifts chosen" % (ftp.day_text(q["day"], True), ftp.plural(len(q["guests"]), "guest"), len([g for g in q["gifts"] if g["taken"]]), len(q["gifts"])))),
                   on=lambda q=q: self._go(q["id"])) for q in sorted(parties, key=lambda q: (q["day"] < today, q["day"]))]
        dom.fill(self.d["body"], cards or dom.empty("🎂", "No birthday planned yet."))
        self._form(None)

    def _form(self, p):
        q = p or {}
        people = [("", "Somebody else")] + [(m["id"], m["name"]) for m in ftp.active_members() if m["id"] != ftp.loose(ftp.me())["id"]]
        name = dom.inp(value=q.get("name", ""), maxlength="40", placeholder="First name")
        who = dom.select(people, q.get("member") or "")
        who.addEventListener("change", lambda e: setattr(name, "value", ftp.loose(ftp.member(dom.val(who)))["name"]) if dom.val(who) and not dom.val(name) else None)
        day, at, place = dom.inp("date", q.get("day", "")), dom.inp("time", q.get("at", "")), dom.inp(value=q.get("place", ""), maxlength="120", placeholder="At home, the pool")

        def save():
            if not dom.val(name) or not dom.val(day):
                state.toast("A first name and a date, please.", "error")
                return
            r = ftp.run("party_save", {"id": q.get("id"), "name": dom.val(name), "member": dom.val(who) or None, "day": dom.val(day), "at": dom.val(at), "place": dom.val(place)})
            if r:
                name.blur()
                dom.fill(self.d["form"], None)
                self._go(r["party"])
        dom.fill(self.d["form"], h("div", "neu hm-form", h("h2", "section-title", "Change the birthday" if p else "Plan a birthday"),
                 h("div", "form-row", dom.field("Whose birthday", who), dom.field("First name", name)), h("div", "form-row", dom.field("Day", day), dom.field("Time", at)), dom.field("Where", place),
                 h("div", "row wrap", dom.btn("Save" if p else "Start planning", save, "btn btn-dark", "check"), dom.btn("Cancel", lambda: self._go(p["id"]), "btn") if p else None),
                 h("p", "small muted", "If the birthday person has their own login here, they won't see any of this. Your own birthday has to be planned by somebody else.")))

    # ---- one birthday
    def _party(self, p):
        over = p["day"] < ftp.today_str()
        come = len([g for g in p["guests"] if g["coming"] == "yes"])
        taken = len([g for g in p["gifts"] if g["taken"]])
        head = h("div", "hm-phead", h("div", "sp", h("h2", "hm-ptitle", "%s's birthday" % p["name"]),
                 h("p", "small b muted", "%s%s%s" % (ftp.day_text(p["day"], True), (", " + p["at"]) if p["at"] else "", (", " + p["place"]) if p["place"] else ""))),
                 dom.btn("All birthdays", lambda: self._go(None), "btn btn-sm"), dom.btn("Change", lambda: self._form(p), "btn btn-sm", "edit"),
                 h("button", "icon-btn", dom.ic("trash"), aria_label="Delete this birthday", on=lambda: self._delete(p)))
        g_name, g_food = dom.inp(maxlength="40", placeholder="First name", aria_label="Guest's first name"), dom.inp(maxlength="80", placeholder="Food to avoid (optional)", aria_label="Food to avoid")

        def add_guest():
            if dom.val(g_name) and ftp.run("guest_save", {"party": p["id"], "name": dom.val(g_name), "food": dom.val(g_food)}) is not None:
                self._again("hm-g-new")
        g_name.setAttribute("id", "hm-g-new")
        guests = h("section", "neu hm-form", h("h2", "section-title", "Guests"), h("p", "small muted", "%d coming, %d asked. First names only, please." % (come, len(p["guests"]))),
                   [self._guest(p, g) for g in p["guests"]], h("div", "hm-addrow", g_name, g_food, dom.btn("Add", add_guest, "btn", "plus")),
                   h("a", "btn btn-sm", "Find a day with everyone on Plan Friday", href="https://planfriday.com", target="_blank", rel="noopener"))
        t_title, t_link = dom.inp(maxlength="100", placeholder="A gift idea", aria_label="Gift idea", id="hm-t-new"), dom.inp("url", maxlength="400", placeholder="Link (optional)", aria_label="Link to the gift")

        def add_gift():
            if dom.val(t_title) and ftp.run("gift_save", {"party": p["id"], "title": dom.val(t_title), "link": dom.val(t_link)}) is not None:
                self._again("hm-t-new")
        gifts = h("section", "neu hm-form", h("h2", "section-title", "Gift ideas"),
                  h("p", "small muted", "%d of %d chosen. %s" % (taken, len(p["gifts"]), "Now you can see who to thank." if over else "Who gives what stays secret until the day after, even for you.")),
                  [h("div", "hm-row", h("div", "sp", h("b", None, g["title"]), h("div", "small muted", ("Chosen" + (", from " + g["giver"] if g["giver"] else "")) if g["taken"] else "Still free")),
                     h("a", "btn btn-sm", "Shop", href=g["link"], target="_blank", rel="noopener nofollow") if g["link"] else None,
                     h("button", "icon-btn", dom.ic("trash"), aria_label="Remove " + g["title"], on=lambda g=g: self._drop_gift(p, g))) for g in p["gifts"]],
                  h("div", "hm-addrow", t_title, t_link, dom.btn("Add", add_gift, "btn", "plus")), self._link(p) if not over else None)
        dom.fill(self.d["form"], None)
        dom.fill(self.d["body"], head, h("div", "hm-two", guests, gifts))

    def _again(self, focus_id):
        from anvil.js import window
        ftp.loose(window.document.activeElement).blur()
        self.refresh()
        el = ftp.loose(window.document.getElementById(focus_id))
        if el:
            el.focus()

    def _guest(self, p, g):
        return h("div", "hm-row hm-guestrow", h("div", "sp", h("b", None, g["name"]), h("div", "small b hm-warn", g["food"]) if g["food"] else None),
                 dom.chips(COMING, g["coming"], lambda v: ftp.run("guest_save", {"party": p["id"], "id": g["id"], "name": g["name"], "food": g["food"], "coming": v}), g["name"] + " is"),
                 h("button", "icon-btn", dom.ic("trash"), aria_label="Remove " + g["name"], on=lambda: ftp.run("guest_save", {"party": p["id"], "id": g["id"], "name": g["name"], "remove": True})))

    def _drop_gift(self, p, g):
        if g["taken"] and not ftp.ask("Somebody has chosen this", "Remove “%s” anyway? They may have bought it already." % g["title"], "Remove", True):
            return
        ftp.run("gift_save", {"party": p["id"], "id": g["id"], "remove": True, "sure": True})

    def _link(self, p):
        link = next((k for k in ftp.x()["links"] if k["kind"] == "gifts" and k["config"].get("party") == p["id"]), None)
        if not link:
            return h("div", "hm-share", h("p", None, "Give relatives a link. They choose a present there, without an account and without seeing who takes what."),
                     dom.btn("Make the link for relatives", lambda: ftp.run("gift_link", {"party": p["id"]}), "btn btn-dark", "link"))
        url = ftp.link_url("gifts", link["token"])
        return h("div", "hm-share", h("b", None, "The link for relatives works until the day after."), h("div", "hm-url", url),
                 h("div", "row wrap", dom.btn("Share", lambda: ftp.share_url(url, "Gift ideas", "Gift ideas for %s's birthday" % p["name"]), "btn btn-sm btn-dark", "share"),
                   dom.btn("Copy", lambda: ftp.copy_text(url), "btn btn-sm", "copy"), dom.btn("End the link", lambda: ftp.do("link_end", {"id": link["id"]}, "The link has ended"), "btn btn-sm")))

    def _delete(self, p):
        if ftp.ask("Delete this birthday?", "Guests, gift ideas and the link for relatives are deleted for good.", "Delete", True):
            if ftp.do("party_delete", {"id": p["id"]}, "Deleted") is not None:
                self._go(None)
